"""Mission generation must honour its own `count` contract.

Measured defect (2026-12-02): ``generate_missions(count=5)`` drew each mission
type uniformly from six types, but three of them (academic / social security /
medical records) return ``None`` when the backing database is absent or has an
empty record bank. In a minimal world the draw could land entirely on
un-generatable types and the call silently returned ZERO missions â€”
measured 11/400 runs (~2.8%), matching the predicted (3/6)**5 = 3.1%.

The same shortfall is reachable in live play whenever a database is missing or
its bank was emptied, so the contract is fixed in the generator (draw only from
feasible types) rather than papered over in the test that caught it.
"""

import os
import random
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from core import constants as C
from core.game_state import Computer, DataFile, GameState, NodeType, Record
from core.mission_engine import RECORD_MISSION_DBS, RECORD_MISSION_FIELDS, generate_missions
from core.world_generator import generate_world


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


class TestBriefMatchesTheData:
    """Uplink query-selects a mission target from a precondition
    (missiongenerator.cpp:1310/1579/1601/1749/1776/1806). SB used to pick a random
    record and print a canned "from" value, so a brief could describe a state the
    record was not in â€” the player would then edit a record that was already edited.
    """

    def test_record_missions_only_target_records_that_hold_the_precondition(self):
        checked = 0
        for seed in range(40):
            state = GameState()
            generate_world(state, rng=random.Random(seed))
            for mission in generate_missions(state, count=8):
                if mission.target_computer_ip not in RECORD_MISSION_DBS.values():
                    continue
                db = state.computers[mission.target_computer_ip]
                record = next((r for r in db.recordbank if r.name == mission.completion_b), None)
                assert record is not None, f"mission names a missing record: {mission.completion_b}"
                field, actual = mission.completion_c, record.fields.get(mission.completion_c)
                preconditions = {f: old for f, old, _new in
                                 RECORD_MISSION_FIELDS[mission.mission_type] if f == field}
                assert actual == preconditions[field], (
                    f"{record.name}.{field} is {actual!r} but the brief assumes {preconditions[field]!r}"
                )
                checked += 1
        assert checked > 20, f"only {checked} record missions inspected â€” dataset too thin to trust"

    def test_type_with_no_matching_record_is_not_offered(self):
        """Negative control: a database whose records all fail the precondition yields
        no mission of that type, and the count contract still holds via other types."""
        state = GameState()
        db = Computer(ip=C.IP_ACADEMICDATABASE, name="Academic", company_name="Uni",
                      computer_type=NodeType.INTERNAL_SRV, hack_difficulty=40)
        # University is NOT 'None' and IQ is NOT '90', Other is NOT 'None':
        # no academic precondition can be satisfied by this record.
        db.recordbank = [Record(name="Locked", fields={"University": "Oxford", "IQ": "150", "Other": "Faculty"})]
        state.computers[db.ip] = db
        hard = Computer(ip="3.3.3.3", name="Hard", company_name="Corp",
                        computer_type=NodeType.INTERNAL_SRV, hack_difficulty=60)
        hard.files.append(DataFile(filename="x.dat", size=1))
        state.computers[hard.ip] = hard

        generated = generate_missions(state, count=10)
        assert len(generated) == 10, "count contract broke when a record type was infeasible"
        record_missions = [
            m for m in generated
            if m.target_computer_ip == db.ip and m.mission_type in RECORD_MISSION_DBS
        ]
        assert record_missions == [], (
            f"an infeasible record type still produced a mission: {record_missions[0].description}"
        )

