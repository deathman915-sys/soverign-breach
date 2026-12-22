"""Reusable local client/server transport for Sovereign Breach.

A small, app-agnostic JSON-over-WebSocket server built on bottle +
gevent-websocket (both already installed with Eel). Nothing in this package
imports ``core``: the application supplies an ``OPS`` mapping and event names.

See ``netplay/README.md`` for the protocol and how to lift this package into a
standalone ``netplay`` package for other projects.
"""

from .protocol import (
    CLOSE_IDLE,
    CLOSE_UNAUTHORIZED,
    ProtocolError,
    decode_frame,
    encode_frame,
    error_frame,
    error_text,
    event_frame,
    hello_event,
    reply_frame,
)
from .server import (
    LocalServer,
    generate_pairing_code,
    is_loopback,
    resolve_host,
    write_pairing_code,
)
from .session import Session

__all__ = [
    "CLOSE_IDLE",
    "CLOSE_UNAUTHORIZED",
    "LocalServer",
    "ProtocolError",
    "Session",
    "decode_frame",
    "encode_frame",
    "error_frame",
    "error_text",
    "event_frame",
    "generate_pairing_code",
    "hello_event",
    "is_loopback",
    "reply_frame",
    "resolve_host",
    "write_pairing_code",
]
