# netplay — reusable local client/server transport

This folder documents the app-agnostic transport layer that lives in `net/`
(`net/server.py`, `net/session.py`, `net/protocol.py`) plus its browser client
`web/js/netclient.js`. It has **no imports from `core/`**: the game supplies an
`OPS` mapping and event names, so the same code can be lifted into
`D:\pyth\netplay` as its own package for the other projects.

Built on `bottle` + `gevent-websocket` (both are already installed with Eel —
no new pip dependencies).

## Wire protocol

JSON text frames over a WebSocket at `GET /ws`.

Client → server:

```json
{"id": 12, "op": "get_game_state", "args": []}
{"op": "__hello__", "args": [null]}
```

`__hello__` is the first frame; `args[0]` may carry the pairing token
(`null` for loopback / cookie-authenticated clients).

Server → client:

```json
{"id": 12, "ok": true, "result": {...}}
{"id": 12, "ok": false, "error": "unknown op: foo"}
{"ev": "hud", "data": {...}}
{"ev": "game_event", "data": {...}}
{"ev": "tasks", "data": {...}}
{"ev": "__hello__", "data": {"session": "s-3", "role": "host"|"client"}}
```

- Unknown op → `ok:false`, `"unknown op: <name>"`.
- Any exception in a handler → caught, logged, `ok:false`,
  `"<ExceptionClass>: <msg>"`. The socket stays up.
- Malformed JSON → `ok:false` with a `ProtocolError` message; socket stays up.
- Ping every 15 s (protocol-level); idle > 60 s → close with code 4408.
- Close code 4401 = unauthorized (missing/wrong pairing).

## Server

```python
from net import LocalServer

def hello_op(session, name):        # every op gets the Session first
    return {"hello": name, "session": session.id}

server = LocalServer(
    ops={"hello_op": hello_op},     # name -> fn(session, *args)
    static_dir="web",               # GET / and /<path> serve files from here
    host="127.0.0.1",               # resolve_host(lan) -> "0.0.0.0" only in LAN mode
    port=8765,                      # 0 picks a free port; server.port is updated
    lock=engine_lock,               # every op runs inside `with lock:`
    lan_mode=False,                 # True generates a 6-digit pairing code
)
server.on_last_host_disconnect = server.stop
server.start_background()           # or server.serve_forever() in the main thread
...
server.stop()
```

- **Sessions**: `server.sessions: dict[str, Session]`, ids `s-1`, `s-2`, ...
  `Session(id, token, peer, role, handle, connected_at)`; `role` is `"host"`
  for a trusted loopback peer (desktop window) and `"client"` otherwise.
  Hooks: `on_connect(s)`, `on_disconnect(s)`.
- **Events**: `server.broadcast(ev, data)` to every session (thread-safe: the
  server drains per-connection queues in writer greenlets, so the game's tick
  thread can push HUD updates), `server.push(session_or_id, ev, data)` to one.
- **Pairing / LAN**: default bind stays loopback. In LAN mode a 6-digit code
  is generated for the process lifetime (`generate_pairing_code()`), written to
  `pairing_code.txt` (`write_pairing_code`) and printed. `GET /?pair=<code>`
  sets the HttpOnly `sb_pair` cookie; a non-loopback `/ws` handshake without it
  (or a wrong token in `__hello__`) closes with 4401. Loopback skips the gate.
  `GET /api/config` reports `{"lan": bool, "pairing_code": ...}` but only
  reveals the code to a trusted loopback request.
- **Shutdown**: the server lives until the last **host** disconnects plus a
  grace period (`host_grace`, default 15 s). A reconnecting host cancels the
  timer; a tablet dropping never stops the server. The app sets
  `on_last_host_disconnect` (Sovereign Breach calls `server.stop()` then
  `engine.stop()`).

## Browser client (`web/js/netclient.js`)

```js
LocalNet.connect()            // -> Promise<{session, role}>
LocalNet.call('op', a, b)     // -> Promise<result> (rejects with Error(msg) on ok:false)
LocalNet.on('hud', fn)        // -> unsubscribe()
LocalNet.on('__close__', fn)  // fired on every close; close 4401 is not retried
```

Reconnects 3 times with 1 s / 2 s backoff after an unexpected close and shows a
"link lost — reconnecting" veil (`#net-veil`). A 4401 close shows the pairing
veil instead.

Sovereign Breach's `web/js/os.js` keeps its existing ``eel.foo(a)().then()``
calls by putting a Proxy in front of `LocalNet.call`; `eel.expose` maps
`update_hud` → `hud`, `trigger_event` → `game_event`, `update_tasks` → `tasks`.

## Lifting into its own package

1. Move `net/` to `netplay/` (keep `server.py`, `session.py`, `protocol.py`;
   export them from `netplay/__init__.py`).
2. Move `web/js/netclient.js` to `netplay.js` and `netplay/README.md` beside it.
3. Rename the imports in the consuming app (`from netplay import LocalServer`).
   Nothing in the layer knows about `core/`, the game ops or the event names.

## Multiplayer hook (documented, not built)

Phase 1 is a transport refactor: every session reads the same `engine.state`
(the tablet is a second screen / remote control), and ops ignore the `Session`
argument. The wire format already carries `session` and roles, so the
multiplayer phase can:

1. add a session → `PlayerState` map in `web_main.py` and use the `session`
   argument the handlers already receive;
2. send per-session events with `server.push(session, ev, data)`;
3. move the two module-level globals that currently make one world per process
   true — `core.lan_engine._lan_states` and `core.warning_events._warned_logs`
   — onto `GameState` before two players share a world.
