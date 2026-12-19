# Change log: Tutorial onboarding + spoken narration

Branch `feat/tutorial-voice`, off `main` at `bf5a114` (Shell Direction 3).

The Tutorial app is now a guided onboarding of the whole game loop — the
verified first-hack chain, then the mission loop — with per-step narration in
the SOVEREIGN SHELL voice (Piper `en-gb-x-rp`), a first-login auto-open, a
progress row, NEXT/SKIP controls, a remembered mute toggle and a replay button.
The step copy, audio filename and verification all come from one list,
`STEPS` in `core/apps/tutorial.py`; the JS renders whatever the backend sends.

## What changed

| Area | File | What it does |
|---|---|---|
| Step list + verification | `core/apps/tutorial.py` | `STEPS` (11 steps: title, HTML copy, action line, audio file, `informational`, build-only `narration`). `verify_step` keeps steps 1–5 (InterNIC, LINKS, bounce, Password Breaker, Log Deleter) and adds 6 accept contract, 7 complete contract, 9 store purchase; steps 0, 8, 10 are informational. `get_state`, `mark_seen`, `set_step`, `mark_done` manage onboarding progress. `init()` sends the steps (with the InterNIC IP filled in), resume step and flags. |
| Progress flags | `core/game_state.py` | New `TutorialState` dataclass (`seen`, `done`, `step`) on `GameState`; saved and loaded with the profile by `core/persistence.py` (older profiles default to `seen=False`, so their first login auto-opens). New `PlayerState.purchases` counter. |
| Purchase counter | `core/store_engine.py` | Every successful `buy_*` (software, gateway, cooling, PSU, addon, CPU, modem, memory) increments `player.purchases`; refused purchases do not. Step 9 verifies `purchases > 0`. |
| Eel bridge | `web_main.py` | Exposes `tutorial_get_state`, `tutorial_mark_seen`, `tutorial_set_step`, `tutorial_mark_done`; each flag change saves the profile. |
| UI | `web/js/os.js` | `renderTutorial` renders backend steps with “STEP N OF M”, a segmented progress bar (`role="progressbar"`), NEXT (unlocks when `verify_step` returns true, or at once for informational steps), SKIP STEP, VOICE ON/OFF (persisted as `sb.tutorialMuted`, default on), REPLAY, and one `<audio>` element that plays `assets/audio/tutorial/step_NN.ogg` on every step change. `maybeOpenTutorial()` runs after login: if `tutorial_get_state().seen` is false it marks seen and opens the window once. `closeApp('tutorial')` stops the audio and the poll timer. FINISH marks the tutorial done and closes it; the Tutorial app stays on the rail for re-opening, and `tutorial.exe` can still be deleted in Memory Banks. |
| Audio | `web/assets/audio/tutorial/step_00.ogg` … `step_10.ogg` | 48 kHz mono libopus, one per step, ~100 s total (see below). |
| Audio build script | `tools/build_tutorial_audio.py` | Reproduces the OGGs from `STEPS[i]["narration"]` (Piper TTS + ffmpeg concat/encode). |

## The steps (11)

| # | Title | Where | Verified by `verify_step` | Audio |
|---|---|---|---|---|
| 0 | Boot Sequence | — (welcome; reopen from Tutorial on the rail) | informational → true | `step_00.ogg` (8.0 s) |
| 1 | The Backbone | World Map → double-click InterNIC (or click it, then SELECTED NODE → CONNECT) | `connection.target_ip == InterNIC and is_active` | `step_01.ogg` (14.4 s) |
| 2 | The Directory | Remote → InterNIC **LINKS** screen | on InterNIC with `_current_screen == SCREEN_LINKSSCREEN` | `step_02.ogg` (7.4 s) |
| 3 | Stealth | World Map → click nodes to add/remove bounce hops | `len(bounce.hops) > 1` | `step_03.ogg` (9.8 s) |
| 4 | Breach | World Map to connect, Remote → RUN PASSWORD BREAKER (server opens on its own when cracked) | active `Password_Breaker` task | `step_04.ogg` (11.6 s) |
| 5 | Cleanup | Remote → LOGS → DELETE entries carrying a bounce-chain address (tagged `[YOURS]`) | active `Log_Deleter` task | `step_05.ogg` (12.4 s) |
| 6 | The Board | Missions → ACCEPT | any mission with `is_accepted` | `step_06.ogg` (7.6 s) |
| 7 | Delivery | Missions → COMPLETE (target pinned on World Map, brief in Missions) | a `"Mission Completed"` receipt in `state.messages` (a `"Mission Failed"` message does not count) | `step_07.ogg` (13.5 s) |
| 8 | Payday | top bar credits + Messages receipt | informational → true | `step_08.ogg` (8.8 s) |
| 9 | Upgrades | Upgrades → buy software or hardware | `player.purchases > 0` | `step_09.ogg` (8.6 s) |
| 10 | Graduation | Tutorial on the rail; Memory Banks to delete `tutorial.exe` | informational → true | `step_10.ogg` (13.0 s) |

Total narration: 115.2 s.

> Follow-up: the onboarding polish pass (`feat/tutorial-polish`, P0/P1/P2 fixes) is
> documented in [`CHANGES_onboarding_polish.md`](CHANGES_onboarding_polish.md); it
> reworded steps 1, 3, 4, 5 and 7 and regenerated those five OGGs.

## UX details

- **First-login auto-open:** `initOS()` → `maybeOpenTutorial()` → `eel.tutorial_get_state()`;
  if `seen` is false it calls `eel.tutorial_mark_seen()` and opens the Tutorial. The flag
  is saved on the profile, so later logins do not reopen it. The rail entry (“?” in TOOLS)
  always reopens it. Reopening resumes at the saved step; a finished tutorial restarts at
  the welcome card.
- **Verification polling:** every second `eel.call_app_func('tutorial', 'verify_step', step)`;
  NEXT is disabled on verifiable steps until true. SKIP STEP advances without verifying.
- **Audio:** plays on step change unless muted; mute state lives in `localStorage`
  (`sb.tutorialMuted`), default on; REPLAY replays the current step; closing the window
  stops playback and the poll interval.
- Window chrome (ACTIVE/STANDBY badge, title bar, controls) comes from the shared
  `openApp` code and is unchanged.

## Audio build recipe

Narration text is the `narration` field of each step in `core/apps/tutorial.py`.
The script runs the same recipe used for the Hermes voice notes:

1. Write each step's narration to a plain-text file (symbols spelled out, e.g. `tutorial dot E X E`).
2. Synthesize with the local Piper voice `en-gb-x-rp` via DirectML. `tts_gpu_file.py`
   must run with cwd = Hermes scratch dir (numpy import path):

   ```
   cd C:/Users/death/AppData/Local/hermes/cache/scratch
   "C:/Program Files/Python312/python.exe" D:/models/tts/tts_gpu_file.py <narration.txt> <work_dir>
   ```

   → one `gpu_000.wav`, `gpu_001.wav`, … per sentence.
3. Concatenate the WAVs with the ffmpeg concat demuxer (list.txt with native
   `C:/...` paths, `file '...'`) and encode libopus 48 kHz mono:

   ```
   ffmpeg -y -f concat -safe 0 -i list.txt -c:a libopus -b:a 48k -ar 48000 -ac 1 web/assets/audio/tutorial/step_NN.ogg
   ```

ffmpeg used:
`C:/Users/death/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.0.2-full_build/bin/ffmpeg.exe`.

All of the above is wrapped in `tools/build_tutorial_audio.py`:

```
D:/pyth/.venv/Scripts/python.exe tools/build_tutorial_audio.py            # all steps
D:/pyth/.venv/Scripts/python.exe tools/build_tutorial_audio.py --only 4   # one step
```

The resulting OGG files are committed under `web/assets/audio/tutorial/`.

## Tests

`tests/test_tutorial.py` (21 tests): the original five `verify_step` checks, step count
and payload (11 steps, unique audio names, InterNIC IP filled in), every step names an
app label from the rail, informational steps verify true, out-of-range steps are false,
accept/complete contract verification through `mission_engine` (including a failed
mission not counting), store purchase verification (software, hardware, refused
purchase), the first-login `seen` flag, resume/clamp and `done` reset, profile
persistence of the flags (and legacy profiles defaulting to `seen=False`), every step's
OGG exists / is Opus / 48 kHz mono, and the JS/bridge wiring (auto-open, mute, replay,
skip, progress, audio stop).

Verification run:

```
D:/pyth/.venv/Scripts/python.exe -m pytest tests/test_tutorial.py -q   # 21 passed
D:/pyth/.venv/Scripts/python.exe -m pytest tests/                      # 609 passed, 6–9 skipped
```

Skip count varies between runs because some mission tests skip when the unseeded
generator does not produce a mission type (see `CHANGES_MISSION_LOOP_TEST.md`), and
`test_world_alive.py::test_computer_self_repairs_security` is probabilistic (20% per
maintenance tick over 20 tries, ~1% flake, untouched by this branch).
