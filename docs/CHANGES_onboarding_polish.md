# Change log: Onboarding polish (P0/P1/P2)

Branch `feat/tutorial-polish`, off `main` at `365964b` (11-step tutorial + voice).
Implements every item in `docs/PLAN_onboarding_polish.md`, written after a full
off-screen playthrough on a throwaway profile.

## What changed

| Item | Area | Files | What it does |
|---|---|---|---|
| P0-1 | Stale Remote after World Map connect | `web/js/os.js` | `mapConnectSelected()` and the marker `dblclick` handler now `await openApp('remote'); refreshRemote();` (new helper flow `onDoubleClick` / `onSingleClick`). `openApp()` only focuses an already-open Remote; the explicit `refreshRemote()` re-renders the new target's header, security stack and screen. |
| P0-2 | No way back from a server sub-screen | `core/remote_controller.py` | `ScreenHTMLBuilder.build_back_html(show_back)` renders a shared `BACK` button calling `remoteNavigate(3)` (`SCREEN_MENUSCREEN`). Every sub-screen builder accepts `show_back` and prepends it, including empty states (`Log buffer empty`, no files/links/missions/news/rankings, no records, no manifest). `RemoteController._has_menu_screen(comp)` gates it: BACK appears only when the computer has a menu screen; never on the password screen, the menu screen, or a menu-less server. Sub-screen renderers (`_render_links_screen`, `_render_log_screen`, `_render_file_server`, `_render_console_screen`, `_render_bbs_screen`, `_render_academic_screen`, `_render_news_screen`, `_render_ranking_screen`, `_render_sw_sales_screen`, `_render_hw_sales_screen`, `_render_company_info`, `_render_logistics_control`, record banks) pass the flag. |
| P0-3 | Silent Password Breaker finish / wrong copy | `core/remote_controller.py`, `web/js/os.js`, `core/apps/tutorial.py` | `get_remote_state()` compares `_current_screen` before/after `get_screen_data()` and sets `password_unlocked: True` once for the password → unlocked auto-advance (existing auto-login behaviour unchanged; manual `submit_password` does not set it). `refreshRemote()` shows `Password cracked — you're in`. Step 4 copy now says the cracked characters appear while cracking and the server opens on its own when it finishes — no "then log in". |
| P1-4 | Tutorial buried under apps | `web/js/os.js` | `pinTutorialAbove()` keeps the Tutorial window one z-layer above the focused app (`zIndexCounter + 1`, without consuming the counter, so the focused app still owns `zIndexCounter` for ACTIVE/STANDBY, the taskbar chip and click-to-minimise). Called from `focusWindow()` (when focusing anything else) and `startDrag()` (when dragging another window). Closing the Tutorial removes the element, ending the pin. Tutorial opens bottom-left by default (`left: 16px`, `top: area.height - h - 16`) so Remote's top-left controls and the World Map right-hand list panel stay usable, and its own buttons stay on top and clickable. |
| P1-5 | Tiny map hit target / cryptic click semantics | `web/js/os.js`, `core/apps/tutorial.py` | Node markers are slightly larger (7px / 5px radius) and each gets an invisible 13px radius hit circle (`stroke: false, fillOpacity: 0`) carrying the same click (toggle bounce hop) and double-click (connect + refresh Remote) handlers; `mapHitMarkers` is reset with `mapMarkers`. Step 2 now says "Click a node to add or remove a bounce hop; double-click it to connect." and names `CONNECT` under `SELECTED NODE`; step 4 says "add or remove". |
| P1-6 | Cleanup copy said "your IP"; log rows not obvious | `core/remote_controller.py`, `core/apps/tutorial.py` | `RemoteController._bounce_chain_ips()` collects bounce hops + localhost + active connection nodes (excluding the target). `_render_log_screen` adds `yours: bool` per log entry; `build_logs_html` tints matching rows and tags them `[YOURS]`. Step 6 copy: "every entry that carries an address from your bounce chain — the first hop is what they record. Matching rows are tagged [YOURS]." |
| P1-7 | Delivery "where" nudge | `core/apps/tutorial.py` | Step 8 (Delivery) opens with "The target is pinned on your World Map and the brief is in Missions." |
| P2-8 | Replay hint after FINISH | `web/js/os.js` | `renderTutorial` captures `replaying = !!(data && data.done)` from `TutorialApp.init()` (which already returns `done`) and shows "Tutorial complete — replaying from the top." on step 0 only. |
| — | Narration audio | `core/apps/tutorial.py`, `web/assets/audio/tutorial/step_01,03,04,05,07.ogg` | Narration text updated with the copy for steps 1, 3, 4, 5 and 7 and those five OGGs rebuilt with `tools/build_tutorial_audio.py` (Piper en-gb-x-rp, libopus 48 kHz mono). Total narration now 115.2 s (see `CHANGES_tutorial.md`). |

## Tests

New file `tests/test_onboarding_polish.py` covers:

- BACK present on log, console, empty-log, links, company info, academic, BBS,
  software/hardware sales, news, rankings and file-server sub-screens; absent on
  the password screen, the menu screen, `build_password_html`, and a server
  without a menu screen.
- `[YOURS]` tagging for bounce-chain hops, connection nodes and localhost, and
  absence for unrelated addresses.
- `password_unlocked` fires once on the password → unlocked auto-advance and not
  afterwards; the JS notification string is wired.
- Tutorial copy: click semantics + SELECTED NODE/CONNECT in step 2, add/remove in
  step 4, no "then log in" in step 5 text or narration, bounce-chain/first-hop
  wording in step 6, World Map + Missions nudge in step 8, still 11 steps.
- Completed tutorial opens at step 0 with `done: True` and the JS replay note.
- JS wiring: both map-connect paths refresh Remote, larger marker hit target and
  `mapHitMarkers`, `pinTutorialAbove` in `focusWindow`/`startDrag`, tutorial
  bottom-left placement.

Verification run (from the repo directory with `D:/pyth/.venv/Scripts/python.exe`):

- `python -m pytest tests/ -q` → **643 collected; 639 passed, 4 skipped** on one
  run and **635 passed, 8 skipped** on the final run (unseeded mission-generation
  skips vary 4–9, same as the 615-collected baseline; 28 new tests).
- `node --check web/js/os.js` → clean.
- `ruff check core/remote_controller.py core/apps/tutorial.py tests/test_onboarding_polish.py`
  → all checks passed.
