# Onboarding polish — improvement plan (from a full 11-step playthrough)

Written after an actual off-screen playthrough of the new tutorial on a throwaway profile
(2026-12-19): login → step 1 … FINISH, accepting a contract, altering a record, getting paid,
buying Password Breaker v2. Everything below was observed in that run unless marked otherwise.

Baseline: branch `main` @ 365964b (tutorial + voice merged), pytest 615 collected / 611 passed /
4 skipped (skips vary 4–9: unseeded mission generation; one known ~1% flake
`tests/test_world_alive.py::test_computer_self_repairs_security`).

## P0 — bugs that break the flow

### 1. Remote window goes stale after a connect made from World Map
- **Repro:** connect to InterNIC from World Map (`CONNECT` with the node selected, or double-click a
  node); the Remote window opens and shows it. Go back to World Map, select another node, `CONNECT`.
  The Remote window still shows the *previous* server (its LINKS screen / "NOT CONNECTED").
  My workaround was closing and reopening the Remote window.
- **Cause:** `mapConnectSelected()` (web/js/os.js ~line 949) and the Leaflet `dblclick` handler
  (~line 1004) both do `if (res.success) { showNotification(...); openApp('remote'); }`.
  `openApp('remote')` on an already-open window only focuses it — `renderRemote()` / `refreshRemote()`
  is not called again, so the old DOM stays. (`remoteConnect()` from the panel works because it
  calls `refreshRemote()` itself.)
- **Fix:** after a successful `attempt_connect` from the map (both paths) refresh the Remote view even
  when the window already exists (e.g. `refreshRemote()` after `openApp('remote')`, or make
  `openApp()` re-render on re-open for apps that track `currentRemoteIp`).

### 2. No way back from a server sub-screen (dead end)
- **Repro:** Remote → InterNIC → `LINKS` / on a server `LOGS` → you are stuck: the screen content
  has no control that returns to the server menu; after the log was deleted the content is literally
  "Log buffer empty". The only escape is DISCONNECT / reconnect (I reached the menu by calling
  `remoteNavigate(3)` from the JS console).
- **Fix:** a shared **BACK** control on every server sub-screen rendered by `core/remote_controller.py`
  (`_render_log_screen`, `_render_academic_screen`, `_render_file_server`, `_render_console_screen`,
  `_render_links_screen`, `_render_bbs_screen`, `_render_news_screen`, `_render_ranking_screen`, and
  the empty-log state), calling `remoteNavigate(3)` (`SCREEN_MENUSCREEN = 3`). Only show it when the
  computer actually has another screen to go back to (it has a menu screen) — never on the
  PASSWORD REQUIRED screen (navigation is refused while locked) and not on the menu screen itself.
  `build_password_html` is a static method, so the helper must not assume `self`; pass a flag.
- **Test:** assert the back control is present on a sub-screen (log/academic/file server) and absent
  on the password screen / menu screen.

### 3. Password Breaker finish is silent and the step copy promises a "log in" that never comes
- **Observed:** after `RUN PASSWORD BREAKER` the screen went from PASSWORD REQUIRED straight to the
  server menu in under 2 s — the task completed (`_complete_password_breaker` stores
  `known_passwords[ip]`) and `get_screen_data` then auto-advances past the password screen
  (`elif screen_type == SCREEN_PASSWORDSCREEN and comp.ip in known_passwords: _goto_first_unlocked_screen`).
  The step 5 copy says "Wait for the crack to finish, then log in." — no login prompt ever appears.
- **Fix:** either (a) a completion notification ("Password cracked — you're in") fired when the
  screen auto-advances, and (b) reword the step copy to match: the cracked characters appear on the
  PASSWORD REQUIRED screen while the breaker runs, and when it finishes the server opens.
  Keep the existing behaviour (auto-login) — do not add a manual login step.

## P1 — tutorial UX from the playthrough

### 4. The Tutorial window gets buried under the apps it tells you to use
- **Observed:** step 2 says "Open World Map on the rail…" — World Map opens above the Tutorial
  window, so the player cannot read the step while doing it; I clicked the Tutorial rail button
  after every app switch.
- **Fix:** while the Tutorial window is open, keep it above other app windows (a pinned window:
  bump its z-index after `focusWindow`/`openApp` bumps another; windows use a `zIndexCounter`).
  Minimising eligibility etc. stay the same; closing the Tutorial ends the pin. Check the tutorial's
  default position leaves the World Map list panel and Remote controls usable.

### 5. Map node hit target is tiny and the click semantics are under-explained
- **Observed:** node markers are `L.circleMarker(…, {radius: n.type===1 ? 6 : 3})` — 6 or 12 px
  across. A single click toggles the bounce hop (`toggle_bounce`); a double-click connects.
  Step 2 says only "double-click its node to connect" and step 4 only "click nodes to add bounce
  hops"; a first-time player (me) single-clicked first and silently changed the chain.
- **Fix:** (a) give the markers a bigger hit area (e.g. an invisible circle radius ~10–12 px under
  the visible dot, or raise the visible radius a little); (b) say it plainly in the step copy:
  "Click a node to add or remove a bounce hop; double-click it to connect." Also mention the
  SELECTED NODE → CONNECT button as the alternative in step 2.

### 6. The Cleanup step says "your IP" but the log shows the first hop
- **Observed:** the access log entry reads `Connection Established | 10.0.0.1 | 875` — that is the
  first bounce hop, not the player's 127.0.0.1. Step 6 says "…press DELETE on every entry bearing
  your IP". 
- **Fix:** reword the step (e.g. "every entry that carries an address from your bounce chain —
  the first hop is what they record") **and**, if cheap, highlight rows in the LOGS screen whose IP
  is in the bounce chain (or mark them "YOURS") so the target is obvious.

### 7. Delivery step needs the "where" nudge
- **Observed:** after accepting the contract the player has to work out that the target sits on
  World Map and the brief in the Missions window. It worked (the tutorial path happens to have the
  player already inside the target server from step 3), but the copy leaves it implicit.
- **Fix:** add one line: "The target is pinned on your World Map and the brief is in Missions."

## P2 — nice to have

8. After FINISH, reopening Tutorial starts at step 1 with no hint that it was completed. Add a
   one-line "Tutorial complete — replaying from the top." state on step 0 when `state.tutorial.done`.
9. Consider a "BACK" affordance also for the LINKS screen of InterNIC (it is a sub-screen too —
   covered by item 2 if the InterNIC computer has a menu screen).

## Not problems (verified in the run — do not "fix")
- NEXT gating: locked until the state matched on every verified step; SKIP never needed.
- Tutorial state persistence: after a tab crash mid-run the Tutorial reopened at STEP 2.
- Auto-open: fired on first login only; a second login did not auto-open.
- `RUN PASSWORD BREAKER` while the task runs does show revealed characters (build_password_html
  `cracking` branch) — I simply missed it because the crack finished fast.
