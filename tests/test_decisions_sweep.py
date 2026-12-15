"""
Onlink-Clone: Follow-up sweep on the "Decisions for Tarn" list left after the
mission-loop bug sweep.

Three fixes, each with a failing-before test:

1. The password gate was enforced on screen navigation and on tools started
   through execute_hack, but NOT on the three bridge calls that act on a
   server directly: alter_record, modify_log and execute_console_command.
   The UI hides those buttons while locked; the functions themselves did not
   check.
2. log_suspicion.escalate_suspicion() recomputed a log's suspicion level from
   scratch each pass, so the level modify_log() sets ("framing is suspicious")
   was wiped on the next escalation pass. It also looked for "routed" in the
   subject while bounce logs are written as "Connection Bounced", so the
   slower-escalation branch never matched.
3. buy_gateway() accepted a gateway whose storage is smaller than the files
   already in the VFS (a "free" downgrade left the player over capacity).
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from core import constants as C
from core import log_suspicion
from core.game_state import (
    AccessLog,
    Computer,
    ComputerScreen,
    DataFile,
    GameState,
    NodeType,
    Record,
    VFSFile,
)
from core.remote_controller import RemoteController
from core.store_engine import buy_gateway

TARGET = "10.0.0.9"
PASSWORD = "hunter2"


@pytest.fixture
def vault():
    """A password-protected server with a console, a record and a log."""
    s = GameState()
    s.computers[TARGET] = Computer(
        ip=TARGET,
        name="Vault",
        computer_type=NodeType.INTERNAL_SRV,
        screens=[
            ComputerScreen(screen_type=C.SCREEN_MENUSCREEN),
            ComputerScreen(screen_type=C.SCREEN_PASSWORDSCREEN),
            ComputerScreen(screen_type=C.SCREEN_CONSOLESCREEN),
        ],
        files=[DataFile(filename="ledger.dat", size=3, file_type=1)],
        logs=[AccessLog(from_ip="1.1.1.1", subject="Connection Established")],
        recordbank=[Record(name="Jane Doe", fields={"convictions": "None"})],
    )
    return s


def _unlock(s):
    s.player.known_passwords[TARGET] = PASSWORD


class TestLockedServerActions:
    def test_alter_record_refused_while_locked(self, vault):
        rc = RemoteController(vault)
        assert rc.is_locked(vault.computers[TARGET]) is True

        res = rc.alter_record(TARGET, "Jane Doe", "convictions", "Armed robbery")

        assert res["success"] is False
        assert vault.computers[TARGET].recordbank[0].fields["convictions"] == "None"

    def test_modify_log_refused_while_locked(self, vault):
        rc = RemoteController(vault)
        res = rc.modify_log(TARGET, 0, "9.9.9.9")

        assert res["success"] is False
        assert vault.computers[TARGET].logs[0].from_ip == "1.1.1.1"

    def test_console_refused_while_locked(self, vault):
        rc = RemoteController(vault)
        res = rc.execute_console_command(TARGET, "ls")

        assert res["success"] is False
        assert res["output"] == []

    def test_all_three_work_once_unlocked(self, vault):
        _unlock(vault)
        rc = RemoteController(vault)

        assert rc.alter_record(TARGET, "Jane Doe", "convictions", "None at all")["success"] is True
        assert vault.computers[TARGET].recordbank[0].fields["convictions"] == "None at all"

        res = rc.modify_log(TARGET, 0, "9.9.9.9")
        assert res["success"] is True
        assert res["old_from"] == "1.1.1.1"
        assert vault.computers[TARGET].logs[0].from_ip == "9.9.9.9"

        assert rc.execute_console_command(TARGET, "ls")["success"] is True


class TestSuspicionEscalation:
    def test_modify_log_bump_survives_escalation(self, vault):
        _unlock(vault)
        rc = RemoteController(vault)
        comp = vault.computers[TARGET]

        assert rc.modify_log(TARGET, 0, "9.9.9.9")["success"] is True
        assert comp.logs[0].suspicion_level == log_suspicion.SUSPICION_LOW

        # A short escalation pass must not reset the framed entry to "not suspicious".
        log_suspicion.escalate_suspicion(vault, 50)
        assert comp.logs[0].suspicion_level == log_suspicion.SUSPICION_LOW

        # ...and enough elapsed ticks still escalate it further.
        log_suspicion.escalate_suspicion(vault, 800)
        assert comp.logs[0].suspicion_level == log_suspicion.SUSPICION_MEDIUM

    def test_bounced_logs_escalate_slower_than_plain_connections(self, vault):
        comp = vault.computers[TARGET]
        comp.logs.append(AccessLog(from_ip="1.1.1.1", subject="Connection Bounced"))

        log_suspicion.escalate_suspicion(vault, 50)

        plain, bounced = comp.logs[0], comp.logs[1]
        assert plain._suspicious_ticks == pytest.approx(50.0)
        assert bounced._suspicious_ticks == pytest.approx(25.0)

    def test_authentication_logs_still_escalate_faster(self, vault):
        comp = vault.computers[TARGET]
        comp.logs.append(AccessLog(from_ip="1.1.1.1", subject="authentication accepted"))

        log_suspicion.escalate_suspicion(vault, 50)

        assert comp.logs[1]._suspicious_ticks == pytest.approx(100.0)


class TestGatewayStorage:
    def _state(self, used_gq):
        s = GameState()
        s.player.balance = 1_000_000
        assert buy_gateway(s, "Gateway GAMMA")["success"] is True  # 48 GQ
        s.vfs.files = [VFSFile(filename="big.bin", size_gq=used_gq)]
        return s

    def test_smaller_gateway_refused_when_files_would_not_fit(self):
        s = self._state(used_gq=30)
        balance_before = s.player.balance
        old_name = s.gateway.name

        res = buy_gateway(s, "Gateway ALPHA")  # 24 GQ < 30 GQ of files

        assert res["success"] is False
        assert "too small" in res["error"].lower()
        assert s.gateway.name == old_name
        assert s.player.balance == balance_before
        assert s.vfs.total_memory_gq >= s.vfs.used_gq

    def test_smaller_gateway_allowed_when_files_still_fit(self):
        s = self._state(used_gq=10)

        res = buy_gateway(s, "Gateway BETA")  # 32 GQ >= 10 GQ

        assert res["success"] is True
        assert s.gateway.name == "Gateway BETA"
        assert s.vfs.total_memory_gq >= s.vfs.used_gq
