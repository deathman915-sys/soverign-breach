"""Local JSON-over-WebSocket server (bottle + gevent-websocket).

App-agnostic: the caller supplies ``ops`` (``{name: fn(session, *args)}``) and a
static directory. Session ids, pairing, the event broadcast and shutdown
semantics live here; nothing imports ``core``.

Design notes
------------
* The gevent WSGI server runs in one thread and owns one hub. Every socket has a
  reader greenlet (the WSGI request), a writer greenlet draining a stdlib
  ``queue.Queue`` (safe to ``put`` from the simulation's tick thread) and a
  pinger greenlet (15 s ping, close after 60 s idle).
* Op handlers are invoked under ``self.lock`` (the application passes
  ``engine.lock``).
* Non-loopback peers need the pairing cookie (or a valid token in
  ``__hello__``); otherwise the socket is closed with code 4401.
* The server keeps running until the last **host** session disconnects plus a
  grace period (default 15 s). A tablet dropping never stops the game.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import secrets
import socket
import struct
import threading
import time
from collections.abc import Callable, Mapping
from http.cookies import SimpleCookie
from typing import Any

import gevent
from bottle import Bottle, HTTPResponse, request, response, static_file
from gevent.pywsgi import WSGIServer
from geventwebsocket.handler import WebSocketHandler

from .protocol import (
    CLOSE_IDLE,
    CLOSE_UNAUTHORIZED,
    HELLO_OP,
    ProtocolError,
    decode_frame,
    encode_frame,
    error_frame,
    error_text,
    event_frame,
    hello_event,
    reply_frame,
)
from .session import Session

log = logging.getLogger(__name__)

PAIR_COOKIE = "sb_pair"
_TIMEOUT = object()


def resolve_host(lan: bool) -> str:
    """Bind address: loopback by default, all interfaces only in LAN mode."""
    return "0.0.0.0" if lan else "127.0.0.1"


def is_loopback(peer: str | None) -> bool:
    if not peer:
        return False
    peer = str(peer)
    if peer in ("::1", "::ffff:127.0.0.1", "localhost"):
        return True
    return peer.startswith("127.")


def generate_pairing_code() -> str:
    """Six-digit pairing code for the lifetime of a LAN process."""
    return f"{secrets.randbelow(1_000_000):06d}"


def write_pairing_code(code: str, path: str | os.PathLike | None = None) -> str | None:
    """Write the pairing code to disk (repo root by default) for the operator."""
    target = str(path) if path is not None else os.path.join(os.getcwd(), "pairing_code.txt")
    try:
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(code + "\n")
        return target
    except OSError as exc:  # pragma: no cover - disk/permission failure
        log.warning("Could not write pairing code file %s: %s", target, exc)
        return None


class _ConnState:
    """Per-connection plumbing shared by reader, writer and pinger greenlets."""

    __slots__ = ("session", "ws", "trusted", "outbox", "closing", "closed", "last_seen", "hello_received")

    def __init__(self, session: Session, ws: Any, trusted: bool) -> None:
        self.session = session
        self.ws = ws
        self.trusted = trusted
        self.outbox: queue.Queue = queue.Queue()
        self.closing = False
        self.closed = False
        self.last_seen = time.monotonic()
        self.hello_received = False
        session.ws = ws
        session.outbox = self.outbox

    def touch(self) -> None:
        self.last_seen = time.monotonic()


class LocalServer:
    """Bottle app + gevent-websocket server with sessions and pairing."""

    def __init__(
        self,
        ops: Mapping[str, Callable[..., Any]] | None = None,
        static_dir: str | None = None,
        host: str = "127.0.0.1",
        port: int = 8765,
        lock: Any = None,
        lan_mode: bool = False,
        pairing_code: str | None = None,
        trust_loopback: bool = True,
        host_grace: float = 15.0,
        ping_interval: float = 15.0,
        idle_timeout: float = 60.0,
        on_connect: Callable[[Session], Any] | None = None,
        on_disconnect: Callable[[Session], Any] | None = None,
        on_last_host_disconnect: Callable[[], Any] | None = None,
        pairing_file: str | None = None,
    ) -> None:
        self.ops: dict[str, Callable[..., Any]] = dict(ops or {})
        self.static_dir = os.path.abspath(static_dir) if static_dir else None
        self.host = host
        self.port = port
        self.lock = lock if lock is not None else threading.RLock()
        self.lan_mode = bool(lan_mode)
        if pairing_code is None and lan_mode:
            pairing_code = generate_pairing_code()
        self.pairing_code = pairing_code
        self.pairing_file = pairing_file
        self.trust_loopback = bool(trust_loopback)
        self.host_grace = host_grace
        self.ping_interval = ping_interval
        self.idle_timeout = idle_timeout
        self.on_connect = on_connect
        self.on_disconnect = on_disconnect
        self.on_last_host_disconnect = on_last_host_disconnect

        self.host_token = secrets.token_urlsafe(16)
        # Cookie carries a random token, never the pairing code itself, so
        # a leaked cookie does not reveal the code and rotating the code
        # does not require re-pairing every device.
        self.pair_token = secrets.token_urlsafe(24)
        # Brute-force guard: failed pairing attempts per peer IP.
        self._pair_failures: dict[str, list[float]] = {}
        self._pair_locked_until: dict[str, float] = {}
        self._pair_lock = threading.Lock()
        self.sessions: dict[str, Session] = {}
        self._states: dict[str, _ConnState] = {}
        self._sessions_lock = threading.Lock()
        self._counter = 0
        self._host_seen = False
        self._grace_greenlet = None
        self._stopping = threading.Event()
        self._started = threading.Event()
        self._http: WSGIServer | None = None
        self._thread: threading.Thread | None = None
        self._app = self._build_app()

    # ------------------------------------------------------------------
    # HTTP routes
    # ------------------------------------------------------------------
    def _build_app(self) -> Bottle:
        app = Bottle()

        @app.route("/ws")
        def _ws_route():
            ws = request.environ.get("wsgi.websocket")
            if ws is None:
                return HTTPResponse(status=400, body="WebSocket upgrade required")
            peer = request.environ.get("REMOTE_ADDR", "")
            trusted = self.trust_loopback and is_loopback(peer)
            if not trusted and self.pairing_code is not None and not self._cookie_ok(request.environ):
                self._reject_ws(ws, CLOSE_UNAUTHORIZED)
                return ""
            self._serve_ws(ws, peer, "host" if trusted else "client", trusted)
            return ""

        @app.route("/api/config")
        def _config_route():
            peer = request.environ.get("REMOTE_ADDR", "")
            trusted = self.trust_loopback and is_loopback(peer)
            payload = {
                "lan": self.lan_mode,
                "pairing_code": self.pairing_code if (self.lan_mode and trusted) else None,
            }
            response.content_type = "application/json"
            return json.dumps(payload)

        @app.route("/")
        @app.route("/index.html")
        def _index_route():
            if self.static_dir is None:
                return HTTPResponse(status=404, body="no static directory")
            resp = static_file("index.html", root=self.static_dir)
            self._maybe_set_pair_cookie(resp)
            return resp

        @app.route("/<path:path>")
        def _static_route(path: str):
            if self.static_dir is None:
                return HTTPResponse(status=404, body="no static directory")
            return static_file(path, root=self.static_dir)

        return app

    # Pairing brute-force guard: 5 failures in 5 minutes locks the peer
    # out of pairing attempts for 60 s. Already-paired cookies are
    # unaffected; this only throttles guessing the 6-digit code.
    _PAIR_MAX_FAILURES = 5
    _PAIR_WINDOW = 300.0
    _PAIR_LOCKOUT = 60.0

    def _pair_attempt_allowed(self, peer: str) -> bool:
        with self._pair_lock:
            return time.monotonic() >= self._pair_locked_until.get(peer, 0.0)

    def _record_pair_failure(self, peer: str) -> None:
        now = time.monotonic()
        with self._pair_lock:
            fails = [t for t in self._pair_failures.get(peer, []) if now - t < self._PAIR_WINDOW]
            fails.append(now)
            self._pair_failures[peer] = fails
            if len(fails) >= self._PAIR_MAX_FAILURES:
                self._pair_locked_until[peer] = now + self._PAIR_LOCKOUT
                log.warning("pairing lockout for %s after %d failures", peer, len(fails))

    def _record_pair_success(self, peer: str) -> None:
        with self._pair_lock:
            self._pair_failures.pop(peer, None)
            self._pair_locked_until.pop(peer, None)

    def _maybe_set_pair_cookie(self, target: Any) -> None:
        pair = request.query.get("pair")
        if pair is None or self.pairing_code is None:
            return
        peer = request.environ.get("REMOTE_ADDR", "")
        if not self._pair_attempt_allowed(peer):
            return
        if secrets.compare_digest(str(pair), str(self.pairing_code)):
            self._record_pair_success(peer)
            target.set_cookie(PAIR_COOKIE, self.pair_token, path="/", httponly=True, samesite="Lax")
        else:
            self._record_pair_failure(peer)

    def _cookie_ok(self, environ: Mapping[str, Any]) -> bool:
        raw = environ.get("HTTP_COOKIE", "")
        if not raw:
            return False
        jar = SimpleCookie()
        try:
            jar.load(raw)
        except Exception:
            return False
        morsel = jar.get(PAIR_COOKIE)
        if morsel is None or self.pairing_code is None:
            return False
        return secrets.compare_digest(str(morsel.value), self.pair_token)

    # ------------------------------------------------------------------
    # WebSocket lifecycle
    # ------------------------------------------------------------------
    @staticmethod
    def _shutdown_socket(ws: Any) -> None:
        handler = getattr(ws, "handler", None)
        sock = getattr(handler, "socket", None)
        if sock is None:
            return
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass

    @staticmethod
    def _send_close(ws: Any, code: int, reason: bytes = b"") -> None:
        """Send a close frame carrying ``code``.

        gevent-websocket 0.10.1's ``WebSocket.close(code)`` ignores ``code`` (it
        only writes the message), so encode the 2-byte status ourselves.
        """
        payload = struct.pack(">H", int(code)) + (reason or b"")
        try:
            ws.send_frame(payload, ws.OPCODE_CLOSE)
        except Exception:
            pass
        try:
            ws.closed = True
        except Exception:
            pass

    def _reject_ws(self, ws: Any, code: int) -> None:
        self._send_close(ws, code)
        self._shutdown_socket(ws)

    def _serve_ws(self, ws: Any, peer: str, role: str, trusted: bool) -> None:
        session = self._register(ws, peer, role)
        state = _ConnState(session, ws, trusted)
        with self._sessions_lock:
            self._states[session.id] = state
        # Pong frames are consumed inside gevent-websocket's read loop and never
        # reach receive(); wrap the low-level reads so any traffic (including a
        # pong) refreshes the idle clock.
        stream = ws.stream
        original_stream_read = stream.read
        original_raw_read = ws.raw_read

        def _stream_read(size=-1):
            data = original_stream_read(size)
            if data:
                state.touch()
            return data

        def _raw_read(size=-1):
            data = original_raw_read(size)
            if data:
                state.touch()
            return data

        try:
            stream.read = _stream_read
            ws.raw_read = _raw_read
        except Exception:
            log.debug("could not wrap websocket reads for idle tracking", exc_info=True)
        writer = gevent.spawn(self._writer_loop, state)
        pinger = gevent.spawn(self._pinger_loop, state)
        try:
            while not state.closing:
                try:
                    msg = ws.receive()
                except Exception:
                    break
                if msg is None:
                    break
                if msg is _TIMEOUT:
                    continue
                state.touch()
                if not self._handle_message(state, msg):
                    break
        finally:
            state.closing = True
            state.closed = True
            pinger.kill(block=False)
            writer.kill(block=False)
            try:
                if not ws.closed:
                    ws.close()
            except Exception:
                pass
            self._shutdown_socket(ws)
            self._unregister(session)

    def _register(self, ws: Any, peer: str, role: str) -> Session:
        with self._sessions_lock:
            self._counter += 1
            session = Session(
                id=f"s-{self._counter}",
                token=secrets.token_urlsafe(12),
                peer=peer,
                role=role,
            )
            self.sessions[session.id] = session
            if role == "host":
                self._host_seen = True
                if self._grace_greenlet is not None:
                    self._grace_greenlet.kill(block=False)
                    self._grace_greenlet = None
        self._invoke(self.on_connect, session)
        return session

    def _unregister(self, session: Session) -> None:
        with self._sessions_lock:
            self.sessions.pop(session.id, None)
            self._states.pop(session.id, None)
            is_host = session.role == "host"
            has_hosts = any(s.role == "host" for s in self.sessions.values())
        self._invoke(self.on_disconnect, session)
        if is_host and not has_hosts:
            self._start_grace()

    def _invoke(self, hook: Callable[[Any], Any] | None, *args: Any) -> None:
        if hook is None:
            return
        try:
            hook(*args)
        except Exception:
            log.exception("session hook failed")

    def _start_grace(self) -> None:
        if self._stopping.is_set() or self._grace_greenlet is not None:
            return
        self._grace_greenlet = gevent.spawn(self._grace_watch)

    def _grace_watch(self) -> None:
        try:
            gevent.sleep(self.host_grace)
        except gevent.GreenletExit:
            return
        self._grace_greenlet = None
        if self._stopping.is_set():
            return
        with self._sessions_lock:
            hosts = [s for s in self.sessions.values() if s.role == "host"]
        if hosts:
            return
        cb = self.on_last_host_disconnect
        if cb is not None:
            try:
                cb()
            except Exception:
                log.exception("on_last_host_disconnect failed")

    # ------------------------------------------------------------------
    # Greenlets per connection
    # ------------------------------------------------------------------
    def _writer_loop(self, state: _ConnState) -> None:
        ws = state.ws
        try:
            while not state.closed:
                try:
                    kind, payload = state.outbox.get_nowait()
                except queue.Empty:
                    gevent.sleep(0.01)
                    continue
                try:
                    if kind == "text":
                        ws.send(payload)
                    elif kind == "ping":
                        ws.send_frame(b"", ws.OPCODE_PING)
                    elif kind == "close":
                        self._send_close(ws, payload)
                        self._shutdown_socket(ws)
                        return
                except Exception:
                    self._shutdown_socket(ws)
                    return
        finally:
            state.closed = True

    def _pinger_loop(self, state: _ConnState) -> None:
        try:
            while not state.closing:
                gevent.sleep(self.ping_interval)
                if state.closing:
                    break
                try:
                    state.outbox.put(("ping", b""))
                except Exception:
                    break
                if time.monotonic() - state.last_seen > self.idle_timeout:
                    state.outbox.put(("close", CLOSE_IDLE))
                    break
        except gevent.GreenletExit:
            pass

    # ------------------------------------------------------------------
    # Message handling
    # ------------------------------------------------------------------
    def _send_text(self, state: _ConnState, text: str) -> None:
        if state.closing or state.closed:
            return
        try:
            state.outbox.put(("text", text))
        except Exception:
            pass

    def _handle_message(self, state: _ConnState, raw: Any) -> bool:
        """Handle one client frame. Returns False when the connection must stop."""
        try:
            msg = decode_frame(raw)
        except ProtocolError as exc:
            self._send_text(state, encode_frame(error_frame(None, f"ProtocolError: {exc}")))
            return True

        op = msg.get("op")
        mid = msg.get("id")
        args = msg.get("args", [])
        if args is None:
            args = []
        if not isinstance(args, (list, tuple)):
            args = [args]
        if not isinstance(op, str) or not op:
            self._send_text(state, encode_frame(error_frame(mid, f"unknown op: {op}")))
            return True

        if op == HELLO_OP:
            return self._handle_hello(state, list(args))

        handler = self.ops.get(op)
        if handler is None:
            self._send_text(state, encode_frame(error_frame(mid, f"unknown op: {op}")))
            return True

        try:
            with self.lock:
                result = handler(state.session, *args)
        except Exception as exc:
            log.exception("op %s failed", op)
            self._send_text(state, encode_frame(error_frame(mid, error_text(exc))))
            return True
        self._send_text(state, encode_frame(reply_frame(mid, result)))
        return True

    def _handle_hello(self, state: _ConnState, args: list[Any]) -> bool:
        token = args[0] if args else None
        if not state.trusted and self.pairing_code is not None and token is not None:
            peer = state.session.peer or ""
            if not self._pair_attempt_allowed(peer) or not secrets.compare_digest(str(token), str(self.pairing_code)):
                self._record_pair_failure(peer)
                state.closing = True
                self._reject_ws(state.ws, CLOSE_UNAUTHORIZED)
                return False
        state.hello_received = True
        self._send_text(state, encode_frame(hello_event(state.session.id, state.session.role)))
        return True

    # ------------------------------------------------------------------
    # Events to clients
    # ------------------------------------------------------------------
    def broadcast(self, event: str, data: Any) -> None:
        """Send an event to every connected session (safe from any thread)."""
        frame = encode_frame(event_frame(event, data))
        with self._sessions_lock:
            sessions = list(self.sessions.values())
        for session in sessions:
            self._put_session(session, frame)

    def push(self, session: Session | str, event: str, data: Any) -> None:
        """Send an event to one session (Session object or session id)."""
        sid = session.id if isinstance(session, Session) else str(session)
        with self._sessions_lock:
            target = self.sessions.get(sid)
        if target is not None:
            self._put_session(target, encode_frame(event_frame(event, data)))

    @staticmethod
    def _put_session(session: Session, frame: str) -> None:
        outbox = session.outbox
        if outbox is not None:
            try:
                outbox.put(("text", frame))
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Start / stop
    # ------------------------------------------------------------------
    @property
    def port(self) -> int:
        return self._port

    @port.setter
    def port(self, value: int) -> None:
        self._port = value

    def _serve(self) -> None:
        http = WSGIServer(
            (self.host, self._port),
            self._app,
            handler_class=WebSocketHandler,
            log=None,
        )
        http.stop_timeout = 1.0
        self._http = http
        http.start()
        self._port = http.address[1]
        self._started.set()
        try:
            http.serve_forever()
        finally:
            self._http = None

    def serve_forever(self) -> None:
        """Run the server in the calling thread until :meth:`stop`."""
        if self._thread is not None:
            raise RuntimeError("server is already running in a background thread")
        self._serve()

    def start_background(self) -> "LocalServer":
        """Run the server in a daemon thread and wait until it is listening."""
        if self._thread is not None:
            return self
        self._thread = threading.Thread(target=self._run_in_thread, name="LocalServer", daemon=True)
        self._thread.start()
        if not self._started.wait(5.0):
            raise RuntimeError("LocalServer did not start within 5s")
        return self

    def _run_in_thread(self) -> None:
        try:
            self._serve()
        finally:
            self._started.set()

    def _close_state(self, state: _ConnState, code: int) -> None:
        state.closing = True
        self._reject_ws(state.ws, code)

    def wait(self, timeout: float | None = None) -> None:
        """Block until a background server thread exits (no-op for serve_forever)."""
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)

    def stop(self) -> None:
        """Stop listening, close every socket and wait for the thread."""
        already = self._stopping.is_set()
        self._stopping.set()
        if not already:
            with self._sessions_lock:
                states = list(self._states.values())
            for state in states:
                self._close_state(state, 1001)
        http = self._http
        if http is not None:
            try:
                http._stop_event.set()
            except Exception:
                pass
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5.0)
