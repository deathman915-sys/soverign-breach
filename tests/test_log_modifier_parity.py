"""Log Modifier parity with Uplink's logmodifier.cpp.

Source of truth: D:\\pyth\\uplink-reference\\uplink-source-code-master\\uplink\\src\\
interface\\taskmanager\\logmodifier.cpp.

SB already shipped a Log_Modifier tool (core/task_engine.py::_complete_log_modifier,
core/remote_controller.py::modify_log) and `UPLINK_PORTING_STATUS.md` §8.3 claims the
feature is "Not implemented" — that claim is wrong and this file pins the parts that
are genuinely missing:

1. LOG TYPE. The C++ sets the log's TYPE (`log->SetTYPE(logtype)`, logmodifier.cpp:436)
   and cycles it from the tool UI (NextTypeClick:117 / ChangeLogType:136). SB's
   AccessLog has `log_type` but the tool never writes it.
2. INTERNAL-LOG SYNC. The C++ copies the modified log into `internallogs` so the edit
   is UNDETECTABLE (logmodifier.cpp:448-458). SB instead raises `suspicion_level`
   ("Framing is suspicious", task_engine.py:744-745) — the opposite of Uplink.
   Because flipping that changes gameplay balance and interacts with SB's forensic
   ghost-log system, it is behind `C.LOG_MODIFIER_UNDETECTABLE`, defaulting to SB's
   current behaviour. Both branches are covered below so the flag is not dead config.
3. CREATE MODE. The C++ can write a NEW log into an empty slot
   (LOGMODIFIER_STATUS_CREATING, logmodifier.cpp:467+). SB can only edit an existing
   row and silently does nothing when the index is out of range.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from core import constants as C
from core import task_engine
from core.game_state import AccessLog, Computer, GameState, NodeType
from core.task_engine import RunningTask, _complete_log_modifier


@pytest.fixture
def server():
    comp = Computer(ip="10.0.0.50", name="Test Server", computer_type=NodeType.INTERNAL_SRV, hack_difficulty=50)
    comp.add_log(AccessLog(log_time="14:30:00", from_ip="192.168.1.100", subject="ConnectionOpened", log_type=1))
    comp.add_log(AccessLog(log_time="14:31:00", from_ip="192.168.1.100", subject="PasswordSuccess", log_type=1))
    state = GameState()
    state.computers[comp.ip] = comp
    return state, comp


def _task(comp, **td):
    return RunningTask(task_id=1, tool_name="Log_Modifier", target_ip=comp.ip, ticks_remaining=0.0, extra=td)


class TestLogTypeChange:
    def test_log_type_is_applied(self, server):
        state, comp = server
        _complete_log_modifier(state, _task(comp, log_index=0, new_log_type=3), {"log_index": 0, "new_log_type": 3})
        assert comp.logs[0].log_type == 3

    def test_absent_log_type_leaves_it_alone(self, server):
        state, comp = server
        before = comp.logs[0].log_type
        _complete_log_modifier(state, _task(comp, log_index=0, new_from_ip="1.2.3.4"),
                               {"log_index": 0, "new_from_ip": "1.2.3.4"})
        assert comp.logs[0].log_type == before


class TestDetectabilityFlag:
    def test_default_matches_sb_behaviour_and_is_suspicious(self, server):
        """The shipped behaviour: a framed log is suspicious (SB design choice)."""
        state, comp = server
        assert C.LOG_MODIFIER_UNDETECTABLE is False, "default behaviour changed without a gameplay decision"
        _complete_log_modifier(state, _task(comp, log_index=0, new_from_ip="1.2.3.4"),
                               {"log_index": 0, "new_from_ip": "1.2.3.4"})
        assert comp.logs[0].suspicion_level >= 1

    def test_undetectable_mode_syncs_internal_log(self, server, monkeypatch):
        """Uplink parity: the edit is mirrored into internal_logs and leaves no suspicion."""
        state, comp = server
        monkeypatch.setattr(C, "LOG_MODIFIER_UNDETECTABLE", True)
        monkeypatch.setattr(task_engine.C, "LOG_MODIFIER_UNDETECTABLE", True, raising=False)
        _complete_log_modifier(state, _task(comp, log_index=1, new_from_ip="6.6.6.6"),
                               {"log_index": 1, "new_from_ip": "6.6.6.6"})
        assert comp.logs[1].from_ip == "6.6.6.6"
        assert comp.logs[1].suspicion_level == 0
        internal = getattr(comp, "internal_logs", [])
        assert any(entry.from_ip == "6.6.6.6" for entry in internal), (
            "undetectable mode must mirror the framed log into internal_logs"
        )


class TestCreateMode:
    def test_out_of_range_index_creates_a_new_log(self, server):
        """Uplink's CREATING status: write a new entry rather than silently doing nothing."""
        state, comp = server
        before = len(comp.logs)
        _complete_log_modifier(
            state,
            _task(comp, new_from_ip="5.5.5.5", new_subject="Malicious transfer", new_log_type=2),
            {"new_from_ip": "5.5.5.5", "new_subject": "Malicious transfer", "new_log_type": 2},
        )
        assert len(comp.logs) == before + 1
        created = comp.logs[-1]
        assert created.from_ip == "5.5.5.5"
        assert created.subject == "Malicious transfer"
        assert created.log_type == 2

    def test_create_requires_a_from_ip(self, server):
        state, comp = server
        before = len(comp.logs)
        _complete_log_modifier(state, _task(comp, new_subject="Nothing"), {"new_subject": "Nothing"})
        assert len(comp.logs) == before, "an entry without a source IP must not be fabricated"

    def test_in_range_index_still_edits_rather_than_creates(self, server):
        state, comp = server
        before = len(comp.logs)
        assert before == 2, "fixture contract changed"
        _complete_log_modifier(state, _task(comp, log_index=1, new_from_ip="7.7.7.7"),
                               {"log_index": 1, "new_from_ip": "7.7.7.7"})
        assert len(comp.logs) == before
        assert comp.logs[1].from_ip == "7.7.7.7"


class TestStatusDocCorrectness:
    def test_porting_status_claim_is_stale(self):
        """Guard the doc: §8.3 says Log Modifier is not implemented, but it is."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "core", "task_engine.py"), encoding="utf-8") as fh:
            body = fh.read()
        assert "def _complete_log_modifier" in body
