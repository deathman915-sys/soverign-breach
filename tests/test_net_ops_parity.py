"""Parity between the @eel.expose functions in web_main.py and the WebSocket OPS."""

from __future__ import annotations

import ast
import threading
from pathlib import Path

import web_main

REPO = Path(__file__).resolve().parent.parent


def _exposed_names_from_source() -> set[str]:
    tree = ast.parse((REPO / "web_main.py").read_text(encoding="utf-8"))
    exposed = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Attribute) and decorator.attr == "expose":
                if isinstance(decorator.value, ast.Name) and decorator.value.id == "eel":
                    exposed.add(node.name)
            elif isinstance(decorator, ast.Call):
                func = decorator.func
                if isinstance(func, ast.Attribute) and func.attr == "expose":
                    exposed.add(node.name)
    return exposed


def test_every_exposed_function_is_in_ops():
    exposed = _exposed_names_from_source()
    assert len(exposed) >= 70  # the shell bridge is large; guard against regressions
    assert exposed == set(web_main.OPS), sorted(exposed ^ set(web_main.OPS))


def test_ops_and_handlers_match_and_are_callable():
    assert set(web_main.HANDLERS) == set(web_main.OPS)
    for name, fn in web_main.OPS.items():
        assert callable(fn), name
        assert callable(web_main.HANDLERS[name]), name
    # Spot-check that the handler names are 1:1 with the exposed names.
    exposed = _exposed_names_from_source()
    assert len(web_main.OPS) == len(exposed)


def test_handlers_receive_session_and_run_under_lock():
    lock = threading.Lock()
    seen = {}

    def fake_op(a, b):
        seen["locked"] = lock.locked()
        seen["args"] = (a, b)
        return a + b

    handler = web_main._make_handler("fake_op", fake_op, lock=lock)
    session = object()
    assert handler(session, 2, 3) == 5
    assert seen == {"locked": True, "args": (2, 3)}


def test_load_player_profile_is_exempt_from_dispatcher_lock():
    # It stops/restarts the tick thread; holding the lock across the join would
    # stall the tick thread.
    assert "load_player_profile" in web_main.UNLOCKED_OPS
    lock = threading.Lock()
    seen = {}

    def fake_profile():
        seen["locked"] = lock.locked()
        return {"success": True}

    handler = web_main._make_handler("load_player_profile", fake_profile, lock=lock)
    assert handler(object()) == {"success": True}
    assert seen == {"locked": False}


def test_engine_lock_is_reentrant():
    import web_main as wm

    # The tick thread and op handlers share engine.lock; ops that call engine
    # helpers must not deadlock on re-entry.
    with wm.engine.lock:
        with wm.engine.lock:
            pass
