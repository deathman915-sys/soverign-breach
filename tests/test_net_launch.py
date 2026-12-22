"""Transport wiring tests: LAN opt-in, default loopback bind, window URL.

No window, browser or server is started here; these are pure helpers plus an
AST guard that web_main.py no longer calls eel.start(...).
"""

from __future__ import annotations

import ast
from pathlib import Path

import web_main

REPO = Path(__file__).resolve().parent.parent


def test_default_bind_is_loopback_and_lan_is_opt_in():
    assert web_main.lan_requested(argv=["web_main.py"], env={}) is False
    assert web_main.lan_requested(argv=["web_main.py"], env={"SB_LAN": "0"}) is False
    assert web_main.lan_requested(argv=["web_main.py"], env={"SB_LAN": "1"}) is True
    assert web_main.lan_requested(argv=["web_main.py", "--lan"], env={}) is True
    assert web_main.resolve_host(False) == "127.0.0.1"
    assert web_main.resolve_host(True) == "0.0.0.0"


def test_build_window_url_is_loopback_and_carries_host_token():
    assert web_main.build_window_url(8765) == "http://127.0.0.1:8765/index.html"
    assert web_main.build_window_url(54321, "tok") == "http://127.0.0.1:54321/index.html?token=tok"


def test_web_main_never_calls_eel_start():
    tree = ast.parse((REPO / "web_main.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "start":
                if isinstance(func.value, ast.Name) and func.value.id == "eel":
                    raise AssertionError("web_main.py still calls eel.start()")
    assert "eel.start(" not in (REPO / "web_main.py").read_text(encoding="utf-8")


def test_start_game_uses_local_server_and_shutdown_hooks():
    src = (REPO / "web_main.py").read_text(encoding="utf-8")
    assert "LocalServer(" in src
    assert "srv.on_last_host_disconnect = srv.stop" in src
    assert "build_window_url(srv.port, srv.host_token)" in src
    assert "pairing_code.txt" in src
