"""Mission generation must honour its own `count` contract.

Measured defect (2026-12-02): ``generate_missions(count=5)`` drew each mission
type uniformly from six types, but three of them (academic / social security /
medical records) return ``None`` when the backing database is absent or has an
empty record bank. In a minimal world the draw could land entirely on
un-generatable types and the call silently returned ZERO missions —
measured 11/400 runs (~2.8%), matching the predicted (3/6)**5 = 3.1%.

The same shortfall is reachable in live play whenever a database is missing or
its bank was emptied, so the contract is fixed in the generator (draw only from
feasible types) rather than papered over in the test that caught it.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from core import constants as C
from core.game_state import Computer, DataFile, GameState, NodeType, Record
from core.mission_engine import generate_missions


def _minimal_state() -> GameState:
    """A world with ONE record database (criminal) and one file-bearing server."""
    state = GameState()
    db = Computer(
        ip=C.IP_GLOBALCRIMINALDATABASE,
        name="Criminal DB",
        company_name="FIB",
        computer_type=NodeType.INTERNAL_SRV,
        hack_difficulty=60,
    )
    db.recordbank = [Record(name="TestPerson", fields={"Convictions": "None"})]
    state.computers[C.IP_GLOBALCRIMINALDATABASE] = db

    hard = Computer(
        ip="2.2.2.2",
        name="Hard Server",
        company_name="EvilCorp",
        computer_type=NodeType.INTERNAL_SRV,
        hack_difficulty=80,
    )
    hard.files.append(DataFile(filename="secret.dat", size=5))
    state.computers["2.2.2.2"] = hard
    return state


class TestMissionCountContract:
    def test_never_returns_fewer_than_requested(self):
        """300 independent pulls must each yield the full count."""
        shortfalls = []
        for _ in range(300):
            state = _minimal_state()
            got = generate_missions(state, count=5)
            if len(got) != 5:
                shortfalls.append(len(got))
        assert shortfalls == [], f"{len(shortfalls)}/300 calls undershot count: {shortfalls[:10]}"

    def test_negative_control_empty_world_still_yields_nothing(self):
        """With no feasible mission type at all, the generator returns [] (no crash)."""
        state = GameState()
        assert generate_missions(state, count=5) == []

    def test_record_missions_only_target_databases_that_exist(self):
        state = _minimal_state()
        for mission in generate_missions(state, count=30):
            assert mission.target_computer_ip in state.computers

    def test_every_generated_mission_targets_a_real_computer(self):
        state = _minimal_state()
        missions = generate_missions(state, count=20)
        assert missions, "no missions generated"
        for m in missions:
            assert m.target_computer_ip in state.computers
            assert m.payment > 0
            assert m.difficulty >= 1


class TestFeasibleTypeDraw:
    def test_academic_mission_never_drawn_when_academic_db_absent(self):
        """30 consecutive generations must never reference a non-existent DB."""
        seen_ips = set()
        for _ in range(30):
            state = _minimal_state()
            for m in generate_missions(state, count=10):
                seen_ips.add(m.target_computer_ip)
        assert C.IP_ACADEMICDATABASE not in seen_ips
        assert C.IP_SOCIALSECURITYDATABASE not in seen_ips
        assert C.IP_CENTRALMEDICALDATABASE not in seen_ips

    @pytest.mark.parametrize("db_ip", [
        C.IP_ACADEMICDATABASE,
        C.IP_GLOBALCRIMINALDATABASE,
        C.IP_SOCIALSECURITYDATABASE,
        C.IP_CENTRALMEDICALDATABASE,
    ])
    def test_each_database_can_back_record_missions(self, db_ip):
        state = GameState()
        db = Computer(
            ip=db_ip,
            name="DB",
            company_name="Holder",
            computer_type=NodeType.INTERNAL_SRV,
            hack_difficulty=40,
        )
        db.recordbank = [Record(name="Someone", fields={"Convictions": "None", "IQ": "90"})]
        state.computers[db_ip] = db
        generated = generate_missions(state, count=20)
        assert any(m.target_computer_ip == db_ip for m in generated), (
            f"{db_ip} never backed a mission across 20 draws"
        )
