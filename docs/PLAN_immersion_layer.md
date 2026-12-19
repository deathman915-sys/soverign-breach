# Immersion layer — plan (Sovereign Breach)

Goal (docs/ARCHITECTURE_AND_FUTURE_SCOPE.md, SOVEREIGN_BREACH_COMPARISON.md): a more immersive
Uplink/Onlink-style game. The systems are largely in place; what is thin is the *feel* — the machine
never speaks, notifications are three WebAudio beeps, and contracts are one-line descriptions.

Three slices. Do them in order; C3 last because it touches mission generation and persistence.

---

## C1 — The SOVEREIGN SHELL system voice (Piper `en-gb-x-rp`)

The tutorial already narrates in this voice (`web/assets/audio/tutorial/step_NN.ogg`,
`tools/build_tutorial_audio.py`). Extend the same voice to the live game as short event lines.

**Assets.** `web/assets/audio/voice/<key>.ogg` (libopus 48 kHz mono), built by a new
`tools/build_voice_lines.py` that reuses the tutorial recipe (Piper via
`D:/models/tts/tts_gpu_file.py` from the Hermes scratch cwd, ffmpeg concat demuxer → ogg) over a
`VOICE_LINES: dict[key, text]` table in the script. Suggested keys (text is a starting point —
keep each line under ~2.5 s):

| key | line |
|---|---|
| `boot` | "Sovereign Shell online." |
| `connect` | "Link established." |
| `disconnect` | "Link closed." |
| `trace` | "Trace initiated. Sever the link." |
| `trace_half` | "Trace at fifty percent." |
| `cracked` | "Password cracked. You're in." |
| `accepted` | "Contract accepted." |
| `complete` | "Contract satisfied. Payment received." |
| `failed` | "Contract failed." |
| `arrest` | "You've been made." |
| `released` | "You're out. Stay clean." |
| `warning` | "Warning issued. Watch your trace." |

**JS module** (in `web/js/os.js`, next to the tutorial audio helpers): a small `VoiceSystem` with
`play(key)`, a single reusable `Audio` element (or `new Audio` per play), a queue so two lines never
talk over each other (drop a line that has been waiting > 1.5 s), a per-key anti-spam window
(~3 s), and a persisted master switch `localStorage['sb.voiceMuted']` (default OFF = voice ON).

**Toggle.** A small `VOICE` button in the top HUD (near the clock / SIM controls) — lit when voice
is on, dim when muted; clicking flips it. Give it an `id` and an `aria-label`; keep the a11y tests
happy (role="button", tabindex, Enter/Space — follow the existing HUD cell pattern).

**Wiring** (find each hook in `web/js/os.js`; all of these already exist as success paths or toasts):
- login / `initOS` → `boot` (delay ~0.8 s so it lands after the boot log)
- connect success: `remoteConnect()`, `mapConnectSelected()`, the map marker `dblclick` → `connect`
- `remoteDisconnect()` → `disconnect`
- the "Password cracked — you're in" toast (password_unlocked from the polish commit) → `cracked`
- `update_hud` trace transitions: `trace.active` false→true → `trace`; crossing 0.5 → `trace_half`
- `serverAcceptMission` success → `accepted`; `completeMission` success → `complete`;
  any mission-failed path you can find (e.g. expiry / NPC-claimed notification) → `failed`
- `trigger_event` handler: `arrest` → `arrest`; `released` → `released`
- any warning/fine notification (search for the warnings path in web_main/task_engine) → `warning`

Voice must respect the tutorial's own VOICE toggle independently (they are separate features) and
must never play before the user has interacted with the page (WebAudio/Audio autoplay policy).

---

## C2 — SFX polish with a master mute

`playUISound(type)` in os.js is a three-oscillator WebAudio synth (`click`, `notify`, `alert`) with
no mute switch. Extend it rather than adding files:

- add synth types: `connect` (rising two-tone blip), `crack` (short rising sweep), `trace`
  (urgent double pulse), `mission` (two-note up chime), `fail` (two-note down), `cash` (bright
  three-note), `disconnect` (falling blip);
- add a persisted `localStorage['sb.sfxMuted']` guard at the top of `playUISound` and a small `SFX`
  toggle button beside the `VOICE` one in the top HUD;
- hook the new types to the same events as C1 but **don't double up on the same event**: pick one
  cue per event. Guidance: voice on the narrative milestones (`boot`, `trace`, `cracked`,
  `arrest`, `released`, `complete`, `failed`, `accepted`); SFX on the mechanical ones (`connect`,
  `disconnect`, `trace_half` optional, `mission`/`cash` only if no voice line fired for it).
  Keep all levels subtle (same gain range as the existing ones; these already are ~0.03–0.05).

---

## C3 — Richer mission briefs (and check the news body)

Contracts are a single generated sentence today (`core/mission_engine.py` `description`), shown in
one line in `renderMissions` (os.js ~line 1375).

- Add `brief: str = ""` to the `Mission` dataclass (`core/game_state.py` ~line 441). Check how
  missions are serialised (`core/persistence.py`) — a new field with a default must round-trip old
  profiles without breaking (`from_dict` tolerates unknown/missing keys? verify + test).
- In `mission_engine.py`, build a 2–3 line brief per mission from small pools + the concrete data,
  e.g.:
  - `Client: <employer>. Target: <company name> (<ip>).`
  - `The job: <description>` / the operational note: "Quiet job — leave no trace." /
    "They want it done before <due tick>." / "No collateral."
  - `Fee: <payment>c · Due: <due_at_tick - created_at_tick> ticks`
  Keep it deterministic per mission (use the same `rng` passed into the generator), short, and in
  the game's clipped voice.
- In `renderMissions` (os.js) show the brief under the description in a dim small font (or a
  details toggle that expands it). Keep the ACCEPT / COMPLETE buttons and click targets as they are.
- Look at `core/news_engine.py` + `renderNews` — `NewsItem.body` already exists; if the UI only
  shows the headline, render the body (dim, one paragraph) so the feed reads like a feed.

---

## Rules

- Branch `feat/immersion-layer` (this plan doc is its first commit). Do not merge/push.
- Tests: `D:/pyth/.venv/Scripts/python.exe -m pytest tests/ -q` from the repo dir. Baseline on main:
  643 collected — 638 passed / 5 skipped (skip count varies 4–9; the known flake is
  `tests/test_world_alive.py::test_computer_self_repairs_security`, ~1%).
  Add `tests/test_immersion_layer.py`: every VOICE_LINES key has an OGG file with the OggS magic
  and non-trivial size; the JS wiring keys exist in os.js; `Mission.brief` is non-empty for
  generated missions; persistence round-trips a Mission with a brief.
- `node --check web/js/os.js`, `ruff check` on changed Python.
- Don't regress the tutorial voice (its own toggle + per-step audio) or the UI a11y tests.
- Docs: `docs/CHANGES_immersion_layer.md` (what, the line table, the build recipe), a README bullet.
- Live smoke optional (headless server + throwaway profile; eel.start returns when the tab
  disconnects; delete the throwaway profile and stop the server afterwards; never stop the main
  game server that the Architect may have open).
