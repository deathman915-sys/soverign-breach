"""Protocol, session, pairing and shutdown tests for net/server.py.

Everything runs headless on 127.0.0.1 with a small raw WebSocket client
(stdlib only); no browser or game window is ever opened.
"""

from __future__ import annotations

import base64
import json
import os
import socket
import struct
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager

import pytest

from net.protocol import CLOSE_IDLE, CLOSE_UNAUTHORIZED, decode_frame, encode_frame, error_text
from net.server import (
    LocalServer,
    generate_pairing_code,
    is_loopback,
    resolve_host,
    write_pairing_code,
)
from net.session import Session

OP_TEXT = 1
OP_CLOSE = 8
OP_PING = 9
OP_PONG = 10


class WsClient:
    """Minimal blocking WebSocket client (RFC 6455) for tests."""

    def __init__(self, port: int, path: str = "/ws", cookie: str | None = None, timeout: float = 3.0):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.buf = b""
        self.closed = False
        key = base64.b64encode(os.urandom(16)).decode()
        headers = [
            f"GET {path} HTTP/1.1",
            f"Host: 127.0.0.1:{port}",
            "Upgrade: websocket",
            "Connection: Upgrade",
            f"Sec-WebSocket-Key: {key}",
            "Sec-WebSocket-Version: 13",
        ]
        if cookie:
            headers.append(f"Cookie: {cookie}")
        request = "\r\n".join(headers) + "\r\n\r\n"
        self.sock.sendall(request.encode())
        raw = b""
        while b"\r\n\r\n" not in raw:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise AssertionError("connection closed during handshake")
            raw += chunk
        head, _, rest = raw.partition(b"\r\n\r\n")
        self.buf = rest
        self.status_line = head.split(b"\r\n", 1)[0].decode()
        assert " 101 " in self.status_line, self.status_line

    # -- framing -------------------------------------------------------
    def _read(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise EOFError("socket closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send_frame(self, opcode: int, payload: bytes = b"") -> None:
        mask = os.urandom(4)
        length = len(payload)
        if length < 126:
            header = bytes([0x80 | opcode, 0x80 | length])
        elif length < 65536:
            header = bytes([0x80 | opcode, 0x80 | 126]) + struct.pack(">H", length)
        else:
            header = bytes([0x80 | opcode, 0x80 | 127]) + struct.pack(">Q", length)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(header + mask + masked)

    def send_json(self, payload: dict) -> None:
        self.send_frame(OP_TEXT, json.dumps(payload).encode("utf-8"))

    def send_op(self, op: str, *args, mid=None) -> None:
        frame = {"op": op, "args": list(args)}
        if mid is not None:
            frame["id"] = mid
        self.send_json(frame)

    def recv_frame(self, timeout: float | None = None):
        old = self.sock.gettimeout()
        if timeout is not None:
            self.sock.settimeout(timeout)
        try:
            while True:
                header = self._read(2)
                fin = header[0] & 0x80
                opcode = header[0] & 0x0F
                masked = header[1] & 0x80
                length = header[1] & 0x7F
                if length == 126:
                    length = struct.unpack(">H", self._read(2))[0]
                elif length == 127:
                    length = struct.unpack(">Q", self._read(8))[0]
                mask = self._read(4) if masked else b""
                payload = self._read(length) if length else b""
                if masked:
                    payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
                assert fin
                return opcode, payload
        finally:
            self.sock.settimeout(old)

    def next_message(self, timeout: float = 3.0) -> dict:
        """Return the next JSON text frame, answering pings on the way."""
        deadline = time.monotonic() + timeout
        while True:
            remaining = max(0.01, deadline - time.monotonic())
            opcode, payload = self.recv_frame(timeout=remaining)
            if opcode == OP_PING:
                self.send_frame(OP_PONG, payload)
                continue
            if opcode == OP_PONG:
                continue
            if opcode == OP_CLOSE:
                self.closed = True
                code = struct.unpack(">H", payload[:2])[0] if len(payload) >= 2 else None
                raise ConnectionClosed(code)
            assert opcode == OP_TEXT, opcode
            return json.loads(payload.decode("utf-8"))

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


class ConnectionClosed(Exception):
    def __init__(self, code: int | None):
        super().__init__(f"closed: {code}")
        self.code = code


def wait_for(predicate, timeout: float = 3.0, interval: float = 0.02) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


@contextmanager
def running_server(ops=None, **kwargs):
    static_dir = kwargs.pop("static_dir", None)
    srv = LocalServer(ops=ops, static_dir=static_dir, host="127.0.0.1", port=0, **kwargs)
    srv.start_background()
    try:
        yield srv
    finally:
        srv.stop()


def http_get(port: int, path: str, headers: dict | None = None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:  # pragma: no cover - not expected
        return exc.code, dict(exc.headers), exc.read()


# ---------------------------------------------------------------------------
# Protocol basics
# ---------------------------------------------------------------------------
def test_hello_op_error_and_event_broadcast():
    seen = {}

    def get_value(session, value):
        seen["session"] = session
        return {"value": value, "session": session.id, "role": session.role}

    def boom(session):
        raise RuntimeError("kaboom")

    ops = {"get_value": get_value, "boom": boom}
    with running_server(ops) as srv:
        client = WsClient(srv.port)
        try:
            client.send_op("__hello__", None)
            hello = client.next_message()
            assert hello["ev"] == "__hello__"
            assert hello["data"]["role"] == "host"
            session_id = hello["data"]["session"]
            assert session_id.startswith("s-")
            assert session_id in srv.sessions

            client.send_op("get_value", 41, mid=7)
            reply = client.next_message()
            assert reply == {"id": 7, "ok": True, "result": {"value": 41, "session": session_id, "role": "host"}}
            assert isinstance(seen["session"], Session)
            assert seen["session"].role == "host"
            assert seen["session"].peer == "127.0.0.1"

            # unknown op
            client.send_op("nope", mid=8)
            reply = client.next_message()
            assert reply == {"id": 8, "ok": False, "error": "unknown op: nope"}

            # handler exception is caught and the socket stays usable
            client.send_op("boom", mid=9)
            reply = client.next_message()
            assert reply["id"] == 9 and reply["ok"] is False
            assert reply["error"] == "RuntimeError: kaboom"

            # invalid JSON does not drop the connection
            client.send_frame(OP_TEXT, b"{not json")
            reply = client.next_message()
            assert reply["ok"] is False and reply["id"] is None
            assert "ProtocolError" in reply["error"]

            # event broadcast from another thread (the tick thread's path)
            srv.broadcast("hud", {"clock": {"tick": 5}})
            event = client.next_message()
            assert event == {"ev": "hud", "data": {"clock": {"tick": 5}}}

            # still alive after all of the above
            client.send_op("get_value", 1, mid=10)
            assert client.next_message()["ok"] is True
        finally:
            client.close()
        assert wait_for(lambda: len(srv.sessions) == 0)


def test_ops_run_under_server_lock():
    lock = threading.Lock()
    observations = []

    def check(session):
        observations.append(lock.locked())
        return "locked" if lock.locked() else "unlocked"

    with running_server({"check": check}, lock=lock) as srv:
        client = WsClient(srv.port)
        try:
            client.send_op("__hello__", None)
            client.next_message()
            client.send_op("check", mid=1)
            reply = client.next_message()
            assert reply["result"] == "locked"
            assert observations == [True]
        finally:
            client.close()


def test_ping_pong_keeps_idle_connection_alive_and_idle_closes():
    with running_server({}, ping_interval=0.05, idle_timeout=0.25) as srv:
        # A client answering pings stays connected past the idle window.
        alive = WsClient(srv.port)
        try:
            alive.send_op("__hello__", None)
            assert alive.next_message()["ev"] == "__hello__"
            pings = 0
            deadline = time.monotonic() + 0.45
            while time.monotonic() < deadline:
                try:
                    opcode, payload = alive.recv_frame(timeout=0.15)
                except socket.timeout:
                    continue
                if opcode == OP_PING:
                    pings += 1
                    alive.send_frame(OP_PONG, payload)
            assert pings >= 2, pings
            assert not alive.closed
            alive.send_op("__hello__", None)
            assert alive.next_message()["ev"] == "__hello__"
        finally:
            alive.close()

        # A client that ignores pings is closed after the idle timeout.
        silent = WsClient(srv.port, timeout=2.0)
        try:
            silent.send_op("__hello__", None)
            assert silent.next_message()["ev"] == "__hello__"
            deadline = time.monotonic() + 1.5
            close_code = None
            while time.monotonic() < deadline and close_code is None:
                try:
                    opcode, payload = silent.recv_frame(timeout=0.3)
                except (socket.timeout, EOFError):
                    continue
                if opcode == OP_CLOSE:
                    close_code = struct.unpack(">H", payload[:2])[0]
            assert close_code == CLOSE_IDLE, close_code
        finally:
            silent.close()


# ---------------------------------------------------------------------------
# Pairing / auth
# ---------------------------------------------------------------------------
def test_lan_gate_rejects_missing_cookie_and_accepts_pair_cookie(tmp_path):
    (tmp_path / "index.html").write_text("<html>shell</html>", encoding="utf-8")
    with running_server({}, static_dir=str(tmp_path), pairing_code="123456", trust_loopback=False) as srv:
        # No cookie -> close 4401 right at the WebSocket handshake.
        anon = WsClient(srv.port)
        try:
            opcode, payload = anon.recv_frame(timeout=2.0)
            assert opcode == OP_CLOSE
            assert struct.unpack(">H", payload[:2])[0] == CLOSE_UNAUTHORIZED
        finally:
            anon.close()

        # GET /?pair=123456 sets the HttpOnly sb_pair cookie.
        status, headers, _ = http_get(srv.port, "/?pair=123456")
        assert status == 200
        set_cookie = headers.get("Set-Cookie", "")
        assert "sb_pair=" in set_cookie and "sb_pair=123456" not in set_cookie  # cookie is a random token, not the code
        assert "HttpOnly" in set_cookie

        # Cookie-authenticated client: hello yields role=client.
        issued = set_cookie.split(";")[0]
        client = WsClient(srv.port, cookie=issued)
        try:
            client.send_op("__hello__", None)
            hello = client.next_message()
            assert hello["ev"] == "__hello__"
            assert hello["data"]["role"] == "client"
        finally:
            client.close()

        # Wrong token in __hello__ closes with 4401.
        bad = WsClient(srv.port, cookie=issued)
        try:
            bad.send_op("__hello__", "000000")
            opcode, payload = bad.recv_frame(timeout=2.0)
            while opcode in (OP_PING, OP_PONG):
                opcode, payload = bad.recv_frame(timeout=2.0)
            assert opcode == OP_CLOSE
            assert struct.unpack(">H", payload[:2])[0] == CLOSE_UNAUTHORIZED
        finally:
            bad.close()

        # Wrong cookie is rejected just like no cookie.
        wrong = WsClient(srv.port, cookie="sb_pair=999999")
        try:
            opcode, payload = wrong.recv_frame(timeout=2.0)
            assert opcode == OP_CLOSE
            assert struct.unpack(">H", payload[:2])[0] == CLOSE_UNAUTHORIZED
        finally:
            wrong.close()


def test_pairing_lockout_after_repeated_failures(tmp_path):
    (tmp_path / "index.html").write_text("<html>shell</html>", encoding="utf-8")
    with running_server({}, static_dir=str(tmp_path), pairing_code="123456", trust_loopback=False) as srv:
        for _ in range(5):
            http_get(srv.port, "/?pair=000000")
        # Locked out: even the correct code gets no cookie now.
        _status, headers, _body = http_get(srv.port, "/?pair=123456")
        assert "sb_pair=" not in headers.get("Set-Cookie", "")


def test_pairing_helpers_and_static_config():
    code = generate_pairing_code()
    assert len(code) == 6 and code.isdigit()

    with running_server({}, pairing_code="654321", trust_loopback=False) as srv:
        status, _, body = http_get(srv.port, "/api/config")
        assert status == 200
        assert json.loads(body) == {"lan": False, "pairing_code": None}

    with running_server({}, lan_mode=True) as srv:
        assert srv.pairing_code and len(srv.pairing_code) == 6
        status, _, body = http_get(srv.port, "/api/config")
        assert status == 200
        assert json.loads(body) == {"lan": True, "pairing_code": srv.pairing_code}

    assert resolve_host(False) == "127.0.0.1"
    assert resolve_host(True) == "0.0.0.0"
    assert is_loopback("127.0.0.1") and is_loopback("::1")
    assert not is_loopback("192.168.1.50")


def test_write_pairing_code(tmp_path):
    target = tmp_path / "pairing_code.txt"
    assert write_pairing_code("042917", target) == str(target)
    assert target.read_text(encoding="utf-8").strip() == "042917"


def test_static_index_is_served(tmp_path):
    (tmp_path / "index.html").write_text("<html>shell</html>", encoding="utf-8")
    with running_server({}, static_dir=str(tmp_path)) as srv:
        status, _, body = http_get(srv.port, "/")
        assert status == 200
        assert b"shell" in body


# ---------------------------------------------------------------------------
# Shutdown semantics
# ---------------------------------------------------------------------------
def test_last_host_disconnect_triggers_callback_after_grace():
    fired = threading.Event()
    with running_server({}, host_grace=0.15, on_last_host_disconnect=fired.set) as srv:
        client = WsClient(srv.port)
        client.send_op("__hello__", None)
        assert client.next_message()["data"]["role"] == "host"
        client.close()
        assert fired.wait(2.0), "callback should fire after the grace period"


def test_host_reconnect_within_grace_cancels_shutdown():
    fired = threading.Event()
    with running_server({}, host_grace=0.25, on_last_host_disconnect=fired.set) as srv:
        first = WsClient(srv.port)
        first.send_op("__hello__", None)
        assert first.next_message()["data"]["role"] == "host"
        first.close()
        time.sleep(0.05)
        second = WsClient(srv.port)
        try:
            second.send_op("__hello__", None)
            assert second.next_message()["data"]["role"] == "host"
            assert not fired.wait(0.45), "a reconnecting host must cancel the grace timer"
        finally:
            second.close()
        assert fired.wait(2.0), "closing the last host starts the grace timer again"


def test_client_disconnect_never_triggers_shutdown(tmp_path):
    (tmp_path / "index.html").write_text("<html>shell</html>", encoding="utf-8")
    fired = threading.Event()
    with running_server(
        {},
        static_dir=str(tmp_path),
        pairing_code="123456",
        trust_loopback=False,
        host_grace=0.1,
        on_last_host_disconnect=fired.set,
    ) as srv:
        _status, headers, _body = http_get(srv.port, "/?pair=123456")
        issued = headers.get("Set-Cookie", "").split(";")[0]
        client = WsClient(srv.port, cookie=issued)
        client.send_op("__hello__", None)
        assert client.next_message()["data"]["role"] == "client"
        client.close()
        assert not fired.wait(0.4), "a tablet dropping must not stop the server"


# ---------------------------------------------------------------------------
# Protocol helpers
# ---------------------------------------------------------------------------
def test_protocol_helpers_roundtrip():
    frame = encode_frame({"id": 1, "ok": True, "result": {"a": 1}})
    assert decode_frame(frame) == {"id": 1, "ok": True, "result": {"a": 1}}
    assert error_text(ValueError("bad")) == "ValueError: bad"
    assert error_text(KeyError()) == "KeyError"
    with pytest.raises(Exception):
        decode_frame("not json")
    with pytest.raises(Exception):
        decode_frame("[1, 2]")
