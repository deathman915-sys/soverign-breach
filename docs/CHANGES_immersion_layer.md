# Change log: Immersion layer (C1 voice lines, C2 SFX mute, C3 mission briefs)

Branch `feat/immersion-layer`, off `main` at `36355da` (plan doc commit `ddc5977`).
Implements every slice of `docs/PLAN_immersion_layer.md`: the SOVEREIGN SHELL
speaks on narrative events, `playUISound` grows the missing dedicated cues and
gets a persisted master mute, and contracts carry a three-line brief (the News
feed now shows article bodies too).

## What changed

| Slice | Area | Files | What it does |
|---|---|---|---|
| C1 | Voice assets | `tools/build_voice_lines.py`, `web/assets/audio/voice/*.ogg` | `VOICE_LINES` table (12 keys) and a build script reusing the tutorial recipe: Piper `en-gb-x-rp` via `D:/models/tts/tts_gpu_file.py` run from the Hermes scratch cwd (numpy path), then ffmpeg concat demuxer → libopus 48 kHz mono. Produces `<key>.ogg` for every key. |
| C1 | `VoiceSystem` | `web/js/os.js` | Single reusable-queue player: one `Audio` at a time (`drain()`), 1.5 s max wait so stale lines are dropped, 3 s per-key anti-spam, 4 s watchdog so a stalled element can't block the queue, persisted master mute `localStorage['sb.voiceMuted']` (OFF = voice ON), and an interaction gate — nothing plays before the first pointer/key/touch gesture. Independent of the tutorial's own `sb.tutorialMuted` toggle. |
| C1 | HUD toggle | `web/index.html`, `web/css/style.css` | `#voice-toggle` HUD cell (`role="button" tabindex="0"`, `aria-label`, `aria-pressed`) next to the clock/SIM cells — lit accent when on, dimmed when muted; flips `sb.voiceMuted`. |
| C1 | Wiring | `web/js/os.js`, `web_main.py` | `initOS` → `boot` (after 0.8 s); all three connect paths (`remoteConnect`, `mapConnectSelected`, marker `dblclick`) → `connect`; `remoteDisconnect` → `disconnect`; password-unlocked toast → `cracked`; `update_hud` trace false→true → `trace` and crossing 0.5 → `trace_half` (reset when the trace ends); accept/complete → `accepted`/`complete`; `trigger_event` handles `mission_failed`, `npc_claimed_mission`, `warning`/`bank_robbery_warning`, `fine`, `arrest`, `released`. `web_main.py` now has `on_world_event` connected to `engine.events` `world_event`, forwarding the shell-relevant event types to the existing `eel.trigger_event` handler (previously only `game_over` crossed the bridge). |
| C2 | Synth cues | `web/js/os.js` | `playUISound` gains `connect` (rising two-tone), `crack` (rising sweep), `trace` (urgent double pulse), `mission` (two-note up), `fail` (two-note down), `cash` (bright three-note), `disconnect` (falling blip). Existing `click`/`notify`/`alert` tones are unchanged (same frequencies, gains, envelopes). |
| C2 | SFX master mute | `web/js/os.js`, `web/index.html`, `web/css/style.css` | `localStorage['sb.sfxMuted']` guard at the top of `playUISound` (returns before creating any oscillator); `#sfx-toggle` HUD cell beside `#voice-toggle`; `toggleSfxMuted` / `syncSfxToggle`; turning SFX back on plays the notify blip as confirmation. |
| C2 | One cue per event | `web/js/os.js` | `playCue(voiceKey, sfxType)` plays the voice line if it can (not muted, interacted, not anti-spammed, queued), otherwise the synth fallback. No event fires both. |
| C3 | Mission brief | `core/game_state.py`, `core/mission_engine.py` | `Mission.brief: str = ""`; `_build_brief()` builds three deterministic lines from the generator's `rng`: `Client: … Target: … (ip).` / `The job: <description>` / `Fee: <payment>c · Due: <ticks> ticks. <note>` with one of `Quiet job — leave no trace.` / `They want it done before tick <due>.` / `No collateral.` Both record and file generators use it; `get_available_missions` and `get_active_missions` expose `brief`. |
| C3 | Brief persistence | `core/persistence.py` (verified, no change needed) | `asdict` writes `brief`; `_update_dataclass_from_dict` skips unknown keys and leaves missing fields at their defaults, so pre-brief profiles load with `brief=""`. Covered by tests. |
| C3 | Brief + news body render | `web/js/os.js` | `renderMissions` shows the brief under the description in dim 9px text with `white-space: pre-line`; ACCEPT/COMPLETE buttons and target-IP click targets unchanged. `renderNews` renders `NewsItem.body` as one dim paragraph under the date. |

## Voice line table

| key | line | file |
|---|---|---|
| `boot` | "Sovereign Shell online." | `web/assets/audio/voice/boot.ogg` |
| `connect` | "Link established." | `web/assets/audio/voice/connect.ogg` |
| `disconnect` | "Link closed." | `web/assets/audio/voice/disconnect.ogg` |
| `trace` | "Trace initiated. Sever the link." | `web/assets/audio/voice/trace.ogg` |
| `trace_half` | "Trace at fifty percent." | `web/assets/audio/voice/trace_half.ogg` |
| `cracked` | "Password cracked. You're in." | `web/assets/audio/voice/cracked.ogg` |
| `accepted` | "Contract accepted." | `web/assets/audio/voice/accepted.ogg` |
| `complete` | "Contract satisfied. Payment received." | `web/assets/audio/voice/complete.ogg` |
| `failed` | "Contract failed." | `web/assets/audio/voice/failed.ogg` |
| `arrest` | "You've been made." | `web/assets/audio/voice/arrest.ogg` |
| `released` | "You're out. Stay clean." | `web/assets/audio/voice/released.ogg` |
| `warning` | "Warning issued. Watch your trace." | `web/assets/audio/voice/warning.ogg` |

All twelve are Ogg Opus, mono, 48 kHz, 5.5–16.8 kB each.

## Cue map (one cue per event)

| event | cue | fallback SFX |
|---|---|---|
| login / `initOS` (0.8 s delay) | voice `boot` | — |
| connect success (Remote, map button, marker dblclick) | voice `connect` | `connect` |
| `remoteDisconnect()` | voice `disconnect` | `disconnect` |
| password unlocked toast | voice `cracked` | `crack` |
| trace starts (`update_hud`) | voice `trace` | `trace` |
| trace crosses 0.5 | voice `trace_half` | `trace` |
| contract accepted | voice `accepted` | `mission` |
| contract completed | voice `complete` | `cash` |
| mission failed / rival claimed | voice `failed` | `fail` |
| arrested | voice `arrest` | `fail` |
| released | voice `released` | — |
| warning / fine / bank-robbery warning | voice `warning` | — |

The voice line and the SFX synth for an event are alternatives (`playCue`), not
layers: when voice is muted/blocked the synth fallback keeps the event audible,
and when voice is on nothing doubles up.

## Build recipe (voice lines)

```bash
# from the repo root; requires the Hermes scratch dir and the Piper environment
D:/pyth/.venv/Scripts/python.exe tools/build_voice_lines.py            # all 12
D:/pyth/.venv/Scripts/python.exe tools/build_voice_lines.py --only trace
```

Per key: text → `C:/Users/death/AppData/Local/hermes/cache/scratch/voice_build/<key>/line.txt`;
`C:/Program Files/Python312/python.exe D:/models/tts/tts_gpu_file.py <line.txt> <work-dir>`
run with `cwd` = Hermes scratch (22.05 kHz mono WAVs `gpu_*.wav`); ffmpeg concat
demuxer with native `C:/…` paths → `-c:a libopus -b:a 48k -ar 48000 -ac 1` →
`web/assets/audio/voice/<key>.ogg`.

## Tests

New file `tests/test_immersion_layer.py` (11 tests):

- `VOICE_LINES` matches the plan's 12 keys; every key has a >1 kB Ogg Opus file with
  `OggS`/`OpusHead` magic, mono, 48 kHz.
- `VoiceSystem` has queue/drain, 1.5 s stale drop, 3 s anti-spam, `sb.voiceMuted`,
  interaction gate; HUD `#voice-toggle` / `#sfx-toggle` carry `role="button"
  tabindex="0"`, `aria-label`, and the dimmed CSS; each voice key and each new SFX
  type is wired; every event cue appears exactly once and falls back via `playCue`.
- `playUISound` starts with the `sb.sfxMuted` guard before creating oscillators.
- `web_main.py` forwards `world_event` to `trigger_event` for the shell types.
- Generated missions (15 per run) all have a non-empty 3-line brief with
  `Client:` / `The job:` / `Fee:` and correct due ticks; available and active
  mission dicts carry `brief`; briefs are deterministic for a seeded rng.
- Persistence round-trips `Mission.brief`; a legacy profile without `brief` (and
  with an unknown key) loads with `brief == ""`.
- `renderMissions` renders `m.brief` (`mission-brief`, `pre-line`) and keeps
  ACCEPT/COMPLETE; `renderNews` renders `a.body`.

Full suite: `654 collected — 649 passed, 5 skipped` (baseline was 643 / 638
passed / 5 skipped; +11 tests). `node --check web/js/os.js` clean; `ruff check`
clean on all changed Python.

## Notes / choices

- C1's wiring bullet lists `connect`/`disconnect`/`trace_half` voice lines while
  C2's guidance puts those mechanical events on SFX. Both are satisfied with
  `playCue`: each event references its voice key and its SFX type, and exactly
  one fires (voice preferred; SFX when voice is muted or anti-spammed). All
  twelve voice assets are therefore reachable.
- `web_main.py` previously forwarded only `game_over` to `trigger_event`; the
  `arrest`/`released`/`warning` hooks in `os.js` were dead without it. A
  whitelisted `on_world_event` bridge now forwards those world events.
- Live smoke was skipped (optional in the plan); verified headlessly via pytest,
  `node --check`, the Opus header check and the build script run.
