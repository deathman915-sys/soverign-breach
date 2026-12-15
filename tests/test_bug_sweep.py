"""Regression tests for the bug sweep on the test/mission-loop-e2e branch.

Each test here failed on the code before the sweep. See
CHANGES_MISSION_LOOP_TEST.md for the list of fixes.
"""

import ast
import importlib
import re
from collections import Counter
from pathlib import Path

import pytest

from core import connection_manager, finance_engine, npc_engine, security_engine
from core.game_state import (
    AccessLog,
    BankAccount,
    Company,
    Computer,
    GameState,
    NodeType,
    SecuritySystem,
    SoftwareType,
    VFSFile,
)
from core.remote_controller import RemoteController
from core.store_engine import (
    SOFTWARE_CATALOG,
    buy_gateway,
    buy_memory,
    buy_software,
)

REPO = Path(__file__).resolve().parent.parent
TARGET_IP = "10.0.0.1"


def _state_with_target(**computer_kwargs) -> GameState:
    s = GameState()
    s.computers[TARGET_IP] = Computer(ip=TARGET_IP, name="Target", **computer_kwargs)
    # Already known, so connect() doesn't write a player profile to disk.
    s.player.known_ips.append(TARGET_IP)
    return s


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------
class TestStore:
    def test_upgrade_replaces_underscore_named_starting_kit_copy(self):
        s = GameState()
        s.player.balance = 100_000
        s.vfs.files.append(
            VFSFile(
                filename="password_breaker.exe",
                size_gq=2,
                software_type=SoftwareType.CRACKERS,
                version=1,
            )
        )

        assert buy_software(s, "Password Breaker", 2)["success"] is True

        breakers = [f for f in s.vfs.files if "password" in f.filename.lower()]
        assert [f.version for f in breakers] == [2]

    def test_catalog_lists_each_program_version_once(self):
        counts = Counter(
            (item["name"], item.get("version", 1))
            for item in SOFTWARE_CATALOG
            if not item.get("is_hardware_addon")
        )
        assert [key for key, n in counts.items() if n > 1] == []

    def test_gateway_upgrade_keeps_better_bought_psu_and_cooling(self):
        s = GameState()
        s.player.balance = 1_000_000
        s.gateway.psu_capacity = 800.0
        s.gateway.cooling_power = 3.0

        assert buy_gateway(s, "Gateway BETA")["success"] is True

        assert s.gateway.psu_capacity == 800.0
        assert s.gateway.cooling_power == 3.0

    def test_gateway_upgrade_sets_storage_capacity(self):
        s = GameState()
        s.player.balance = 1_000_000

        assert buy_gateway(s, "Gateway BETA")["success"] is True

        assert s.vfs.total_memory_gq == 32
        assert s.gateway.storage_capacity == 32

    def test_buying_memory_adds_storage(self):
        s = GameState()
        s.player.balance = 100_000
        before = s.vfs.total_memory_gq

        assert buy_memory(s, "Memory ( 8 Gq )")["success"] is True

        assert s.vfs.total_memory_gq == before + 8
        assert s.gateway.storage_capacity == before + 8


# ---------------------------------------------------------------------------
# Finance
# ---------------------------------------------------------------------------
@pytest.fixture
def finance_state():
    s = GameState()
    s.player.balance = 1000
    s.world.companies.append(Company(name="TechCorp", stock_price=100.0))
    s.bank_accounts.append(
        BankAccount(id=1, owner_name="AGENT", balance=1000, is_player=True, account_number="1")
    )
    return s


class TestFinanceRejectsNonPositiveAmounts:
    @pytest.mark.parametrize("shares", [0, -5])
    def test_buy_stock(self, finance_state, shares):
        result = finance_engine.buy_stock(finance_state, "TechCorp", shares)
        assert result["success"] is False
        assert finance_state.player.balance == 1000
        assert finance_state.stock_holdings == []

    @pytest.mark.parametrize("shares", [0, -5])
    def test_sell_stock(self, finance_state, shares):
        assert finance_engine.buy_stock(finance_state, "TechCorp", 5)["success"] is True
        finance_state.player.balance = 1000
        result = finance_engine.sell_stock(finance_state, "TechCorp", shares)
        assert result["success"] is False
        assert finance_state.player.balance == 1000

    @pytest.mark.parametrize("amount", [0, -500])
    def test_take_loan(self, finance_state, amount):
        result = finance_engine.take_loan(finance_state, 1, amount)
        assert result["success"] is False
        assert finance_state.bank_accounts[0].balance == 1000
        assert finance_state.loans == []


# ---------------------------------------------------------------------------
# Connections, security and trace
# ---------------------------------------------------------------------------
def test_connect_drops_localhost_from_anywhere_in_the_bounce_chain():
    s = _state_with_target()
    s.computers["5.5.5.5"] = Computer(ip="5.5.5.5", name="InterNIC")
    s.computers[s.player.localhost_ip] = Computer(ip=s.player.localhost_ip, name="Gateway")

    # What toggle_bounce produces: InterNIC moved in front of localhost.
    result = connection_manager.connect(
        s, TARGET_IP, bounce_ips=["5.5.5.5", s.player.localhost_ip]
    )

    assert result.get("success", True) is not False
    assert [n.ip for n in s.connection.nodes] == ["5.5.5.5", TARGET_IP]


def test_bypassed_monitor_does_not_start_a_trace():
    s = _state_with_target(
        security_systems=[SecuritySystem(security_type=3, is_active=True, is_bypassed=True)]
    )
    connection_manager.connect(s, TARGET_IP, bounce_ips=[])

    events = security_engine.check_security_breaches(s)

    assert events == []
    assert s.connection.trace_active is False


def test_deleted_logs_do_not_start_investigations(monkeypatch):
    s = GameState()
    comp = Computer(ip=TARGET_IP, name="Target")
    comp.logs.append(
        AccessLog(from_ip="1.2.3.4", subject="File copied", suspicion_level=3, is_deleted=True)
    )
    monkeypatch.setattr(npc_engine.random, "random", lambda: 0.0)

    npc_engine._scan_for_crimes(s, comp)

    assert s.passive_traces == []


@pytest.mark.parametrize("filename", ["trace_tracker.exe", "Trace Tracker v1.0"])
def test_owned_trace_tracker_shows_trace_progress(filename):
    s = _state_with_target()
    s.vfs.files = [
        VFSFile(filename=filename, software_type=SoftwareType.LOG_TOOLS, version=1)
    ]
    connection_manager.connect(s, TARGET_IP, bounce_ips=[])
    s.connection.trace_active = True
    s.connection.trace_progress = 0.5

    remote = RemoteController(s).get_remote_state(TARGET_IP)

    assert remote["trace_progress"] == pytest.approx(50)
    assert remote["show_trace_warning"] is True


def test_internic_links_screen_lists_the_public_servers():
    s = GameState()
    internic = Computer(ip="5.5.5.5", name="InterNIC", computer_type=NodeType.INTERNIC)
    s.computers[internic.ip] = internic
    s.computers["7.7.7.7"] = Computer(ip="7.7.7.7", name="Listed Corp", listed=True)
    s.computers["8.8.8.8"] = Computer(ip="8.8.8.8", name="Hidden Corp", listed=False)

    screen = RemoteController(s)._render_links_screen(internic)

    ips = {link["ip"] for link in screen["links"]}
    assert "7.7.7.7" in ips
    assert "8.8.8.8" not in ips
    assert "No outbound links" not in screen["html"]


# ---------------------------------------------------------------------------
# web_main.py and os.js (checked as text: eel isn't importable in tests)
# ---------------------------------------------------------------------------
def _web_main_tree() -> ast.Module:
    return ast.parse((REPO / "web_main.py").read_text(encoding="utf-8"))


def test_web_main_uses_only_constants_that_exist():
    from core import constants

    used = {
        node.attr
        for node in ast.walk(_web_main_tree())
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "C"
    }
    missing = sorted(name for name in used if not hasattr(constants, name))
    assert missing == []


def test_web_main_imports_only_names_that_exist_in_core():
    missing = []
    for node in ast.walk(_web_main_tree()):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("core"):
            module = importlib.import_module(node.module)
            for alias in node.names:
                if alias.name == "*" or hasattr(module, alias.name):
                    continue
                try:  # "from core import persistence" names a submodule
                    importlib.import_module(f"{node.module}.{alias.name}")
                except ImportError:
                    missing.append(f"{node.module}.{alias.name}")
    assert missing == []


def _os_js() -> str:
    return (REPO / "web" / "js" / "os.js").read_text(encoding="utf-8")


def test_hardware_app_reads_the_task_target_key_it_is_sent():
    # core/apps/hardware.py sends each task's target as "target".
    js = _os_js()
    process_list = js[js.index("ACTIVE PROCESSES"):]
    assert "TARGET: ${t.target ||" in process_list.split("</div>`).join('')")[0]


def test_overclock_sliders_stop_at_the_engine_cap():
    # HardwareEngine clamps CPU and RAM overclock to 3.0 (300%).
    js = _os_js()
    for handler in ("setCPUOC", "setRAMOC"):
        slider = re.search(r'<input type="range"[^>]*max="(\d+)"[^>]*' + handler, js)
        assert slider is not None, handler
        assert int(slider.group(1)) <= 300, handler
