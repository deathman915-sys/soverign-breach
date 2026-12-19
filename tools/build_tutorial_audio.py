"""Build the Tutorial narration OGGs (one per step) at build time.

Recipe (this host):
  * narration text per step lives in core/apps/tutorial.py (STEPS[i]["narration"])
  * Piper voice en-gb-x-rp via D:/models/tts/tts_gpu_file.py (DirectML, one WAV
    per sentence). It must run from the Hermes scratch cwd because of the
    numpy import path, so this script chdirs there for the synth call.
  * ffmpeg concat demuxer joins the sentence WAVs and encodes libopus 48 kHz mono.

Usage:
  python tools/build_tutorial_audio.py            # all steps
  python tools/build_tutorial_audio.py --only 0   # one step while iterating
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.apps.tutorial import STEPS  # noqa: E402

DEFAULT_SCRATCH = r"C:/Users/death/AppData/Local/hermes/cache/scratch"
DEFAULT_PYTHON = r"C:/Program Files/Python312/python.exe"
DEFAULT_TTS = r"D:/models/tts/tts_gpu_file.py"
DEFAULT_FFMPEG = (
    r"C:/Users/death/AppData/Local/Microsoft/WinGet/Packages/"
    r"Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.0.2-full_build/bin/ffmpeg.exe"
)
DEFAULT_OUT = ROOT / "web" / "assets" / "audio" / "tutorial"


def build_step(index: int, step: dict, scratch: Path, python_exe: str, tts_script: str,
               ffmpeg: str, out_dir: Path) -> Path:
    work = scratch / "tutorial_build" / f"step_{index:02d}"
    if work.exists():
        for old in work.glob("gpu_*.wav"):
            old.unlink()
    work.mkdir(parents=True, exist_ok=True)

    text_file = work / "narration.txt"
    text_file.write_text(step["narration"] + "\n", encoding="utf-8")

    subprocess.run([python_exe, tts_script, str(text_file), str(work)],
                   cwd=str(scratch), check=True)

    wavs = sorted(work.glob("gpu_*.wav"))
    if not wavs:
        raise RuntimeError(f"no WAVs produced for step {index}")
    concat = work / "list.txt"
    concat.write_text(
        "".join(f"file '{w.as_posix()}'\n" for w in wavs), encoding="utf-8", newline="\n"
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / step["audio"]
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(concat), "-c:a", "libopus", "-b:a", "48k", "-ar", "48000", "-ac", "1",
         str(out_path)],
        check=True,
    )
    return out_path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", type=int, default=None, help="build just this step index")
    ap.add_argument("--scratch", default=DEFAULT_SCRATCH)
    ap.add_argument("--python", default=DEFAULT_PYTHON)
    ap.add_argument("--tts-script", default=DEFAULT_TTS)
    ap.add_argument("--ffmpeg", default=DEFAULT_FFMPEG)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    scratch = Path(args.scratch)
    out_dir = Path(args.out)
    indices = [args.only] if args.only is not None else range(len(STEPS))
    for i in indices:
        step = STEPS[i]
        out = build_step(i, step, scratch, args.python, args.tts_script, args.ffmpeg, out_dir)
        print(f"step {i:02d}: {out.name}  ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
