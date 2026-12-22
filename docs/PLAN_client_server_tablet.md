# Client–server core + tablet UI — plan (Sovereign Breach)

Goal (Architect, 2026-12-23): make the game a **proper client–server app** — one authoritative
server owning the game state, session-bearing clients — and add a **tablet UI** so the Galaxy
Tab (S6 / S4, S Pen) plays it over the LAN. The transport/session layer is built as a small
reusable package so the other projects can get local multiplayer from the same work.

Three things are wrong with the present setup for this: the server binds **localhost only**,
every client shares one global engine with **no session identity**, and the shell has **no
responsive/touch CSS**. Everything else (server-side state, a browser front-end, a websocket
bridge) is already in place.

---

## What exists today (evidence, verified 2026-12-23)

- `web_main.py` (740 lines): module-level `engine = GameEngine()`; **78 `@eel.expose`** module
  functions operate on `engine.state`; server→client pushes are `eel.update_hud(data)()` (l.653,
  from `on_tick` l.619), `eel.trigger_event(...)` (l.669 / l.694 in `on_world_event`, filtered by
  `FORWARDED_WORLD_EVENTS` l.677), `eel.update_tasks(data)` (l.704). `start_game()` (l.709) runs
  `eel.start("index.html", mode="edge", size=(1300, 850), port=0)`; `SB_HEADLESS=1` runs
  `eel.start("index.html", mode=None, port=SB_PORT, block=True)` — **no `host=` argument**, so
  Eel's default `host='localhost'` applies.
- `D:/pyth/.venv/Lib/site-packages/eel/__init__.py`: `_websockets: List[Tuple[page, ws]]` (l.35);
  `_call_object` loops over `_websockets` (l.602) → **every `eel.fn(args)()` is a broadcast**; an
  exposed Python function receives no caller identity. `start(host='localhost')` (l.190).
  Installed stack: Eel 0.18.2, bottle 0.13.4, gevent 25.9.1, gevent-websocket 0.10.1 —
  no FastAPI/uvicorn/starlette (so the new server should sit on bottle + gevent).
- `core/engine.py`: `GameEngine.state: GameState`; a 1 Hz daemon thread (`_loop`, `_tick`) guarded
  by `self._lock`; `new_game()` resets two **module-level** globals —
  `core.lan_engine._lan_states` (lan_engine.py:42) and `core.warning_events._warned_logs`
  (warning_events.py:17). These are the only things that make "one world per process" true.
- `core/persistence.py`: `save_profile(state, file_path)`, `load_profile(state, file_path)`,
  `list_profiles()`, `delete_profile(handle)`; profiles are JSON files in `profiles/`.
  `load_player_profile(handle, password)` swaps `engine.state` in place.
- `web/js/os.js` (125 KB): calls `eel.foo(a, b)().then(...)` (positional args); exposes three JS
  functions back to Python: `eel.expose(update_hud)` (l.1691), `update_tasks` (l.1723),
  `trigger_event` (l.1726). Window drag/resize use **`onmousedown`** (`startDrag` l.580,
  `startResize` l.592) — not pointer events.
- `web/css/style.css` (31 KB): **no `@media` breakpoints** except `prefers-reduced-motion` (l.658);
  20 `:hover` rules; `.hud-segment` etc. sized for 1300×850. `index.html` already has
  `<meta name="viewport" content="width=device-width, initial-scale=1.0">`.
- Tests: 654 collected → **651 passed / 3 skipped** (run 2026-12-23, 20 s).
  `tests/test_eel_bridges.py` AST-scans `@eel.expose` in `web_main.py` and `eel.foo(` in
  `web/js/*.js` — it must stay green, or be updated deliberately with the change.

---

## Design

### 1. Transport: a JSON WebSocket protocol on bottle + gevent (no new pip deps)

`net/server.py` — a bottle app + gevent-websocket:

- `GET /` (and any static path) → `web/` (bottle `static_file`).
- `GET /ws` → WebSocket. JSON text frames only.

Client → server:

```json
{"id": 12, "op": "get_game_state", "args": []}
{"op": "__hello__", "args": [null]}          // first frame, may carry the pairing token
```

Server → client:

```json
{"id": 12, "ok": true, "result": {...}}
{"id": 12, "ok": false, "error": "unknown op: foo"}
{"ev": "hud", "data": {...}}                   // replaces eel.update_hud
{"ev": "game_event", "data": {...}}            // replaces eel.trigger_event
{"ev": "tasks", "data": {...}}                 // replaces eel.update_tasks
{"ev": "__hello__", "data": {"session": "s-3", "role": "host"|"client"}}
```

- Unknown op → `ok:false, "unknown op: <name>"`. Any exception in a handler → caught, logged,
  `ok:false, error:"<ExceptionClass>: <msg>"` (never a dropped socket).
- `ping`/`pong` every 15 s (the tablet's Wi-Fi drops often); idle > 60 s → close.
- Op handlers run with `engine.lock` held (the tick thread also takes it):
  `with engine.lock: return fn(*args)` inside the dispatcher — today's eel calls take no lock.
- The dispatcher passes the `Session` to the handler only via a wrapper
  (`HANDLERS[name](session, *args)`) so phase 1 can ignore it and the multiplayer phase gets it
  for free. Register the current 78 functions in one dict `OPS` (`OPS = {name: fn}` built from
  the module namespace, or a tiny `@op` decorator that also keeps `@eel.expose` during migration).

### 2. Sessions and pairing

- `Session(id, token, peer, role, handle, connected_at)`; `role`: `host` for a loopback
  connection (the desktop window) — auto-trusted, no code; `client` for LAN.
- `SB_LAN=1` (or `--lan`) is the only way to bind `0.0.0.0`. **Default stays 127.0.0.1.**
  On start in LAN mode a 6-digit **pairing code** is generated for the process lifetime; it is
  printed to the console, written to `pairing_code.txt` (repo root, gitignored), and shown on
  the login gate (a `#pairing-code` block, LAN mode only).
- `GET /?pair=123456` → sets an HttpOnly cookie `sb_pair`; the `/ws` handshake from a
  non-loopback peer without the cookie (or a wrong token in `__hello__`) is closed with code
  4401. Loopback connections skip the gate.
- Registry: `server.sessions: dict[str, Session]`; hooks `on_connect(s)`, `on_disconnect(s)`.
- **Shutdown**: the server lives until the last **host** session disconnects (grace 15 s) —
  replaces Eel's "last websocket closes → exit". A tablet dropping never kills the game.
- Session-scoped state: for now every session reads the same `engine.state` (tablet = second
  screen / remote control). The protocol carries `session`, so the multiplayer phase can give each
  session its own `PlayerState` without touching the wire format.

### 3. Front-end client (`web/js/netclient.js`, ~120 lines, no framework)

- `LocalNet.connect()` → Promise of `{session, role}`; `LocalNet.call(op, ...args)` → Promise;
  `LocalNet.on(ev, fn)`.
- Reconnect: 3 tries with 1 s/2 s backoff; on `close` fire `on('__close__')` so the shell can show
  a "link lost — reconnecting" veil instead of freezing.
- **Migration shim** so `os.js` barely changes: `const eel = new Proxy({}, { get: (_, name) =>
  (...args) => () => LocalNet.call(String(name), ...args) })` reproduces the `eel.foo(a)().then()`
  call shape; `eel.expose(fn)` maps the three known names
  (`update_hud`→`on('hud')`, `trigger_event`→`on('game_event')`, `update_tasks`→`on('tasks')`).
  Keep `tests/test_eel_bridges.py` green (it greps for `eel.foo(` and `@eel.expose`); rename
  code later, not in this pass.
- Desktop window: still launched by `eel.start(...)`, or — final form — the plain Edge app
  window `msedge --app=http://127.0.0.1:<port>/index.html` via subprocess (eel's own launcher
  does exactly this). The URL gets the host token in the query so loopback is trusted anyway.

### 4. Tablet UI

- CSS: a `@media (max-width: 1100px), (pointer: coarse)` block in `style.css`:
  - rail starts collapsed (56 px icon column; `[` toggles);
  - dock buttons and rail rows ≥ 44 px hit target; `touch-action: manipulation`;
    `-webkit-tap-highlight-color: transparent`; `user-select: none` on the chrome;
  - HUD: drop the low-value cells to a second row (or hide labels), keep the clock;
  - window title bar becomes the drag handle on touch: extend `startDrag`/`startResize`
    (`os.js` l.580/592) to Pointer Events (`pointerdown/pointermove/pointerup` + `setPointerCapture`)
    — `onmousedown` does not drag on a touch screen;
  - `:hover`-only affordances get a `:active` twin (the 20 `:hover` rules).
- PWA: `web/manifest.webmanifest` (`display: standalone`, `orientation: landscape`,
  `theme_color`, 192/512 icons — generate from `web/`'s existing icon asset), `<link rel="manifest">`,
  `<meta name="theme-color">`. "Add to Home screen" on the tablet → fullscreen, no browser chrome.
- Portrait → a CSS-only "rotate your tablet" overlay (the shell is landscape-only).
- Inputs: `font-size ≥ 16px` on login fields (no zoom on focus), `autocapitalize="off"`.
- Target: Galaxy Tab S6 landscape = 2560×1600 @2× → **1280×800 CSS px**, almost exactly the shell's
  1300×850 design size — the desktop layout should fit nearly untouched; the work is touch + chrome
  removal, not a new layout.

### 5. Reusable package (`netplay/`, zero new deps)

- Keep the layer app-agnostic: `LocalServer(ops, static_dir, host, port)`, `Session`, event
  registry, pairing, `netplay.js` client. Nothing imports `core/` — the app supplies `OPS` and
  event names. Documented in `netplay/README.md`; later movable to `D:\pyth\netplay` as its own
  package for the other projects.
- Multiplayer hook (documented, not built here): a session→player map, per-session event
  audience (`server.push(session, ev, data)`), and — before two players can share a world —
  moving the two module globals (`lan_engine._lan_states`, `warning_events._warned_logs`) onto
  `GameState`.

---

## Work order

1. `net/server.py` + `net/session.py` + `net/protocol.py`; `tests/test_net_server.py`
   (gevent ws test client: hello → op call → error → event broadcast → bad-token close 4401).
2. `web_main.py`: `OPS` registry + dispatcher (lock + session argument); keep `@eel.expose`.
3. `web/js/netclient.js` + the `eel` Proxy shim in `os.js`; existing suite green.
4. LAN: `SB_LAN=1` → `host='0.0.0.0'`; pairing code, cookie gate, `#pairing-code` on the gate.
5. Shutdown semantics (host disconnects → exit; grace) + window launcher URL.
6. Tablet CSS + manifest + rotate overlay + pointer-event drag/resize; verify on the Tab S6 via
   `http://<pc-lan-ip>:8765/`.
7. `netplay/README.md`; update `AGENTS.md` "Eel Bridge" paragraph and `DEVELOPMENT_LOG.md`.

## Tests to keep green

- `pytest tests/ -q` → 654 collected (651 pass / 3 skip at time of writing).
- `tests/test_eel_bridges.py` — AST bridge parity (deliberate update only).
- New: `tests/test_net_server.py` (protocol + auth), `tests/test_net_ops_parity.py`
  (every `@eel.expose` name is in `OPS`), `tests/test_tablet_css.py` (the media block exists and
  the manifest parses).

## Not to change (verified fine)

- The 78 op signatures — args are positional today (`eel.foo(a, b)()`) and a JSON array maps 1:1.
- `core/` game logic: this is a transport refactor; no engine behaviour changes.
- Desktop window 1300×850 Edge app-mode launch; `SB_HEADLESS=1 SB_PORT=…` stays the probe path.
- Profile save/load (`core/persistence.py`) — one live `engine.state` per process, switched by
  `load_player_profile`, remains the model until the multiplayer phase.
