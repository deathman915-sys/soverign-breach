"""Build the SOVEREIGN SHELL system voice lines (one OGG per event key).

Recipe (same as tools/build_tutorial_audio.py):
  * lines live in VOICE_LINES below (key -> plain text for Piper)
  * Piper voice en-gb-x-rp via D:/models/tts/tts_gpu_file.py (DirectML, one WAV
    per sentence). It must run from the Hermes scratch cwd because of the
    numpy import path, so this script chdirs there for the synth call.
  * ffmpeg concat demuxer joins the sentence WAVs and encodes libopus 48 kHz mono.

Output: web/assets/audio/voice/<key>.ogg

Usage:
  python tools/build_voice_lines.py             # all lines
  python tools/build_voice_lines.py --only trace  # one key while iterating
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Keep each line under ~2.5 s; the JS cue map in web/js/os.js uses these keys.
VOICE_LINES: dict[str, str] = {
    "boot": "Sovereign Shell online.",
    "connect": "Link established.",
    "disconnect": "Link closed.",
    "trace": "Trace initiated. Sever the link.",
    "trace_half": "Trace at fifty percent.",
    "cracked": "Password cracked. You're in.",
    "accepted": "Contract accepted.",
    "complete": "Contract satisfied. Payment received.",
    "failed": "Contract failed.",
    "arrest": "You've been made.",
    "released": "You're out. Stay clean.",
    "warning": "Warning issued. Watch your trace.",
}

DEFAULT_SCRATCH = r"C:/Users/death/AppData/Local/hermes/cache/scratch"
DEFAULT_PYTHON = r"C:/Program Files/Python312/python.exe"
DEFAULT_TTS = r"D:/models/tts/tts_gpu_file.py"
DEFAULT_FFMPEG = (
    r"C:/Users/death/AppData/Local/Microsoft/WinGet/Packages/"
    r"Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.0.2-full_build/bin/ffmpeg.exe"
)
DEFAULT_OUT = ROOT / "web" / "assets" / "audio" / "voice"


def build_line(key: str, text: str, scratch: Path, python_exe: str, tts_script: str,
               ffmpeg: str, out_dir: Path) -> Path:
    work = scratch / "voice_build" / key
    if work.exists():
        for old in work.glob("gpu_*.wav"):
            old.unlink()
    work.mkdir(parents=True, exist_ok=True)

    text_file = work / "line.txt"
    text_file.write_text(text + "\n", encoding="utf-8")

    subprocess.run([python_exe, tts_script, str(text_file), str(work)],
                   cwd=str(scratch), check=True)

    wavs = sorted(work.glob("gpu_*.wav"))
    if not wavs:
        raise RuntimeError(f"no WAVs produced for voice line {key!r}")
    concat = work / "list.txt"
    concat.write_text(
        "".join(f"file '{w.as_posix()}'\n" for w in wavs), encoding="utf-8", newline="\n"
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{key}.ogg"
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(concat), "-c:a", "libopus", "-b:a", "48k", "-ar", "48000", "-ac", "1",
         str(out_path)],
        check=True,
    )
    return out_path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", default=None, help="build just this voice key")
    ap.add_argument("--scratch", default=DEFAULT_SCRATCH)
    ap.add_argument("--python", default=DEFAULT_PYTHON)
    ap.add_argument("--tts-script", default=DEFAULT_TTS)
    ap.add_argument("--ffmpeg", default=DEFAULT_FFMPEG)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    if args.only is not None and args.only not in VOICE_LINES:
        ap.error(f"unknown voice key {args.only!r}; choose from {', '.join(VOICE_LINES)}")

    scratch = Path(args.scratch)
    out_dir = Path(args.out)
    keys = [args.only] if args.only is not None else list(VOICE_LINES)
    for key in keys:
        out = build_line(key, VOICE_LINES[key], scratch, args.python, args.tts_script,
                         args.ffmpeg, out_dir)
        print(f"{key}: {out.name}  ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
