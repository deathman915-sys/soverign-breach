"""JSON WebSocket wire protocol shared by the server and the JS client.

Client -> server::

    {"id": 12, "op": "get_game_state", "args": []}
    {"op": "__hello__", "args": [null]}        # first frame, optional pairing token

Server -> client::

    {"id": 12, "ok": true, "result": ...}
    {"id": 12, "ok": false, "error": "unknown op: foo"}
    {"ev": "hud", "data": ...}
    {"ev": "__hello__", "data": {"session": "s-3", "role": "host"|"client"}}

Only text frames carrying a JSON object are accepted.
"""

from __future__ import annotations

import json
from typing import Any

# WebSocket close codes (application range 4000-4999).
CLOSE_UNAUTHORIZED = 4401
CLOSE_IDLE = 4408

HELLO_OP = "__hello__"


class ProtocolError(ValueError):
    """A frame did not match the wire protocol."""


def encode_frame(payload: dict[str, Any]) -> str:
    """Serialise one server frame. Non-JSON values are coerced, never raised."""
    return json.dumps(payload, default=str, separators=(",", ":"))


def decode_frame(text: str | bytes) -> dict[str, Any]:
    """Parse one client frame into a JSON object or raise ProtocolError."""
    if isinstance(text, (bytes, bytearray)):
        try:
            text = text.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ProtocolError("frame is not valid UTF-8") from exc
    if not isinstance(text, str):
        raise ProtocolError("frame is not text")
    try:
        msg = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise ProtocolError(f"invalid JSON: {exc}") from exc
    if not isinstance(msg, dict):
        raise ProtocolError("frame must be a JSON object")
    return msg


def reply_frame(mid: Any, result: Any) -> dict[str, Any]:
    return {"id": mid, "ok": True, "result": result}


def error_frame(mid: Any, error: str) -> dict[str, Any]:
    return {"id": mid, "ok": False, "error": error}


def event_frame(event: str, data: Any) -> dict[str, Any]:
    return {"ev": event, "data": data}


def hello_event(session_id: str, role: str) -> dict[str, Any]:
    return event_frame(HELLO_OP, {"session": session_id, "role": role})


def error_text(exc: BaseException) -> str:
    """Format a handler exception as ``<ExceptionClass>: <message>``."""
    message = str(exc)
    return f"{type(exc).__name__}: {message}" if message else type(exc).__name__
