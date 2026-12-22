"""Session identity for the client/server transport."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Session:
    """One connected client.

    ``role`` is ``"host"`` for a trusted loopback connection (the desktop
    window) and ``"client"`` for a LAN peer. ``handle`` is free for the
    multiplayer phase (session -> player); phase 1 leaves it ``None`` and every
    session reads the same ``engine.state``.
    """

    id: str
    token: str
    peer: str
    role: str
    handle: str | None = None
    connected_at: float = field(default_factory=time.time)

    # Transport plumbing; never part of the wire payload.
    ws: Any = field(default=None, repr=False, compare=False)
    outbox: Any = field(default=None, repr=False, compare=False)
