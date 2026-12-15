# New look: Sovereign Breach shell

Branch `ui/hacker-desktop`, stacked on `fix/playable-core-loop` (PR #9).
Merge PR #9 first; this branch contains its two commits plus one commit for the UI.

## What it is

An original hacker-desktop look for the game window, in the spirit of the
genre (dark terminal desktop, windowed tools, a status bar that keeps your
money, link and trace in view). It does not copy any other game's art,
layout, logos or names. The old "Onlink OS" / "Uplink Agent" branding in the
shell is gone; the shell is now "Sovereign Shell" with an `S//B` mark.

Game logic is untouched apart from a headless start switch in `web_main.py`
for the probe script. Every element id that the scripts and tests use is kept.

## Changes

### 1. One theme file instead of two
- **Files:** `web/css/style.css`, `web/index.html`
- **Old:** a 160-line `<style>` block inside `index.html` (blue Onlink theme)
  overrode most of `style.css`, so the look lived in two places.
- **New:** `index.html` has no `<style>` block; everything is in `style.css`.
  Palette: near-black blue-green background, phosphor green for your own
  machine and actions, cyan for remote systems and headings, amber for
  warnings, red for danger. The old variable names (`--cyan`, `--p-blue`,
  `--d-blue`, `--b-blue`, `--green`, `--text-dim`, ...) are mapped onto the new
  palette, so every app screen and server screen recolours without touching
  their inline styles.
- **Verify:** open the game; no screen should show the old bright blue.

### 2. Login screen
- **Files:** `web/index.html`, `web/js/os.js` (`initLogin`, new `playBootLog`), `web/css/style.css`
- **Old:** big glowing "ONLINK" title, "If you are registered as an Uplink
  Agent..." text, blue gradient buttons.
- **New:** one framed panel: `SOVEREIGN//BREACH` header, a start-up log that
  prints line by line on the left (all at once if the system asks for reduced
  motion), and on the right stored identities, `handle>` and `passphrase>`
  prompts, and Connect / New / Retire. Enter in either field connects.
- **Ids kept:** `login-screen`, `user-list`, `login-name`, `login-code`,
  `login-proceed`, `login-new-user`, `login-retire`.
- **Verify:** start the game; the log prints, pick or type an identity, press Enter.

### 3. Status bar (top)
- **Files:** `web/index.html`, `web/css/style.css`
- **Old:** one line of loose text.
- **New:** cells: `S//B` mark, handle with a status light, credits (click opens
  Finance), link (`LOCAL: ip`), credit score, clock (click opens News), and the
  speed buttons with tooltips. The trace meter is now a red panel under the bar
  that says "TRACE IN PROGRESS / DISCONNECT NOW".
- **Ids kept:** `hud-top`, `clock-display`, `player-handle`, `player-balance`,
  `connection-status`, `neuromancer-display`, `trace-indicator`, `trace-bar-fill`.

### 4. Launcher rail (left) — new
- **Files:** `web/index.html` (`#launcher-rail`), `web/js/os.js`
  (`buildLauncherRail`, `showRailTip`, `hideRailTip`, `markRunningApps`), `web/css/style.css`
- **New:** a column of program buttons down the left edge, built from the
  installed programs after login and grouped network / tools / system /
  finance. Hover shows the name; a green bar marks programs with an open
  window. It is part of the shell, not icons on the desktop, so
  `tests/test_ui_fixes.py::test_html_no_desktop_icons` still holds.
- **Verify:** after login, click a rail button; the window opens and the bar lights.

### 5. Windows
- **Files:** `web/js/os.js` (`openApp`, `toggleMaximize`, new `setWindowFill`,
  `startDrag`, the drag `mouseup` handler), `web/css/style.css`
- **Old:** title was the bare name; buttons □ _ X; the active window had a blue glow.
  Maximise and the map's full-screen start set `top: 30px` and
  `height: calc(100% - 66px)` inside a container that already sits below the
  status bar, so maximised windows left a gap at the top and stopped well short
  of the dock. Snapping after a drag used whole-screen coordinates against
  container positions, so windows snapped 30px off.
- **New:** title shows the program's glyph, name and `~/bin/<id>`; buttons are
  – □ × with tooltips; the active window gets a green edge. Double-click the
  title bar to maximise. Maximise fills exactly the area between the status
  bar, rail and dock. New windows cascade from the top-left of that area and
  are shrunk to fit if the window is small. Drag snapping works in the work
  area's own coordinates and always leaves the title bar on screen. Maximised
  windows can't be dragged, and pressing a title-bar button no longer starts a drag.
- **Verify:** open two programs, drag one near an edge (it snaps flush),
  double-click a title (fills the work area), double-click again (restores).

### 6. Dock (bottom) and launcher menu
- **Files:** `web/index.html`, `web/js/os.js` (`toggleStartMenu`,
  `closeStartMenu`, new `filterStartMenu`, `updateTaskbar`), `web/css/style.css`
- **Old:** START button, plain text buttons, RESET.
- **New:** green `APPS` button opens the launcher menu, which has a filter box
  (type to narrow, Enter opens the first match, Esc closes). Running programs
  show as tabs with their glyph; minimised ones are dashed. RESET is now
  DISCONNECT (same action: drop the remote link and return to your gateway).
- **Ids kept:** `taskbar`, `start-btn`, `taskbar-buttons`, `taskbar-clock`,
  `start-menu`, `start-apps`.

### 7. Desktop and right-click menu
- **Files:** `web/index.html`, `web/js/os.js` (`setBackground`, new
  `restoreBackground`, `showDesktopMenu`), `web/css/style.css`
- **Old:** wallpaper options pointed at `assets/wallpapers/default.jpg` and
  `tactical.jpg`, which don't exist, so they showed black. The menu items were
  injected by script the first time it opened.
- **New:** three backdrops drawn in CSS (Grid, Rings, Plain), remembered
  between sessions. The menu is plain HTML and is kept on screen near the edges.
  A faint `S//B` mark sits in the middle of the empty desktop, and a very light
  scanline and vignette cover the screen.

### 8. Colours inside screens
- **Files:** `web/js/os.js`, `core/remote_controller.py`
- **Old:** a few hard-coded blues (`#00aaff`, `#0000ff`, `rgba(0,170,255,…)`)
  in map markers, the password box and record panels.
- **New:** map servers are cyan (`#56c8e6`) and other nodes teal (`#2f7f8f`);
  the panels use the new cyan tint; the server password box border uses `var(--b-blue)`.

### 9. Text that named other games
- **File:** `web/js/os.js`
- "Querying Uplink database..." → "Reading identity store...";
  "Awaiting Uplink Bridge..." → "Waiting for the game bridge...";
  "Welcome to Onlink Terminal." → "Sovereign shell. Type help for commands.";
  "Select an agent to retire." → "Select an identity to retire."
- Names inside the game world (companies, servers, the "Uplink" software
  shop and so on) are not changed here.

### 10. Headless start and UI probe script
- **Files:** `web_main.py` (`start_game`), new `tools/probe_ui.py`, `.gitignore`
- **New:** `SB_HEADLESS=1` serves the game on `SB_PORT` (default 8765)
  without opening a window. `tools/probe_ui.py` uses that to open the game in
  Chromium through Playwright, log in as a throwaway identity, open every
  program, the launcher menu, the right-click menu, several windows at once and
  two remote screens, save a screenshot of each to `probe-output/`, and list
  browser console errors in `probe-output/report.txt` (exit code 1 if any).
  It deletes the throwaway identity at the end. Playwright is a dev tool only
  and is not added to `requirements.txt`. `probe-output/` is ignored by git.

## How it was checked

- `pytest`: 548 tests, all pass (a few skips vary from run to run because
  missions are random, as on PR #9).
- `ruff check .`: clean. `node --check web/js/os.js`: clean.
- Every `onclick` handler in the HTML and server screens resolves to a
  function in `os.js`, and every `eel.*` call is exposed by `web_main.py`.
- **Not checked by eye.** The cloud machine this was built on has no browser
  and can't download one, so nobody has looked at the new screens yet.
  Run the probe on your PC to see them:

```
pip install playwright
python -m playwright install chromium
python tools/probe_ui.py
```

Then look through `probe-output/*.png` and `probe-output/report.txt`.
`SB_PROBE_HEADED=1` shows the browser while it runs. Or just play:
`python web_main.py`.

## Things to look for

- Fonts: the shell asks for JetBrains Mono or Cascadia Mono and falls back to
  Consolas, which every Windows PC has.
- The map loads tiles and Leaflet from the internet, as before.
- App screens still carry many small inline styles from before; they pick up
  the new colours through the variables, but spacing inside each program is unchanged.
