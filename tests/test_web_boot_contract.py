"""Bridge-contract tests for web_main boot paths (regression: ghost attribute crash).

Measured defect (2026-12-02, headless UI smoke): ``ensure_world_exists()`` read
``C.IP_UPLINK_PUBLIC`` / ``C.IP_UPLINK_INTERNAL`` — names that do not exist in
``core.constants`` (the real names are ``IP_UPLINKPUBLICACCESSSERVER`` and
``IP_UPLINKINTERNALSERVICES``). The very first ``get_game_state()`` from the
frontend therefore raised ``AttributeError`` in the eel worker, so the login
screen could never transition to the desktop. A unit test asserting the
constants exist is not enough; the boot path itself must be CALLED.

Note: ``web_main`` exposes ~74 eel functions at import time, and eel refuses to
expose the same name twice, so the module is imported exactly once per process.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

pytest.importorskip("eel")

from core import constants as C  # noqa: E402
from core.game_state import GameState  # noqa: E402
from core.world_generator import generate_world  # noqa: E402


class _Engine:
    def __init__(self, state):
        self.state = state


@pytest.fixture(scope="module")
def web_main(tmp_path_factory, request):
    """Import web_main once, with profiles redirected away from the real save folder."""
    from core import persistence

    profiles = tmp_path_factory.mktemp("profiles")
    original = persistence.PROFILES_DIR
    persistence.PROFILES_DIR = str(profiles)
    import web_main as mod

    importlib_cache = mod  # noqa: F841 - keep reference for clarity
    request.addfinalizer(lambda: setattr(persistence, "PROFILES_DIR", original))
    return mod


@pytest.fixture(autouse=True)
def _fresh_engine(web_main):
    web_main.engine = _Engine(GameState())
    yield
    web_main.engine = _Engine(GameState())


class TestBootPath:
    def test_ghost_constants_do_not_exist(self):
        """Guard the names the old code assumed: they were never real constants."""
        assert not hasattr(C, "IP_UPLINK_PUBLIC")
        assert not hasattr(C, "IP_UPLINK_INTERNAL")
        assert hasattr(C, "IP_UPLINKPUBLICACCESSSERVER")
        assert hasattr(C, "IP_UPLINKINTERNALSERVICES")

    def test_ensure_world_exists_generates_world_without_raising(self, web_main):
        web_main.ensure_world_exists()
        state = web_main.engine.state
        assert state.computers, "world was not generated"
        assert C.IP_INTERNIC in state.player.known_ips
        assert C.IP_UPLINKPUBLICACCESSSERVER in state.player.known_ips

    def test_get_game_state_returns_view_model_on_empty_world(self, web_main):
        payload = web_main.get_game_state()
        assert set(payload) >= {"clock", "player", "vfs", "connected_ip"}
        assert web_main.engine.state.computers, "get_game_state must materialise the world it reports on"

    def test_known_ips_are_all_real_computers(self, web_main):
        state = GameState()
        generate_world(state)
        web_main.engine = _Engine(state)
        web_main.ensure_world_exists()
        missing = [ip for ip in state.player.known_ips if ip not in state.computers]
        assert not missing, f"known_ips reference unknown nodes: {missing}"

    def test_set_player_profile_generates_a_playable_world(self, web_main):
        res = web_main.set_player_profile("Boot Test", "BOOTTEST", "pw")
        assert res["success"] is True
        state = web_main.engine.state
        assert len(state.computers) > 10
        assert any(c.computer_type == 0 for c in state.computers.values()), "no public servers in a new world"
