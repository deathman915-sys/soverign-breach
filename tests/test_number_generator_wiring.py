"""Wiring contract for core.number_generator.

The ported generators are only worth their tests if the game actually uses them. This
contract pins the call sites so a future refactor cannot quietly revert to the inline
formats that existed before (hyphenated 4-4 SSN, 2026-epoch DOB, random 8-digit account
numbers) — none of which appear anywhere in the Uplink C++.
"""

import os
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import random

from core import constants as C
from core.finance_engine import open_account
from core.game_state import GameState
from core.world_generator import generate_world

SSN_RE = re.compile(r"^\d{8,9}$")
DOB_RE = re.compile(r"^\d{1,2} - \d{1,2} - \d{4}$")


def _world(seed: int = 5) -> GameState:
    s = GameState()
    generate_world(s, rng=random.Random(seed))
    return s


class TestSSNWiring:
    def test_world_ssns_use_the_ported_format(self):
        s = _world()
        bank = s.computers[C.IP_SOCIALSECURITYDATABASE].recordbank
        assert bank, "social security database has no records"
        for rec in bank:
            ssn = rec.fields["Social Security"]
            assert SSN_RE.match(ssn), f"SSN not in Uplink format: {ssn!r}"
        # The old inline format was hyphenated; its presence would mean the wiring regressed.
        assert not any("-" in rec.fields["Social Security"] for rec in bank)


class TestDOBWiring:
    def test_world_dobs_use_the_ported_format_and_2010_epoch(self):
        s = _world()
        bank = s.computers[C.IP_SOCIALSECURITYDATABASE].recordbank
        for rec in bank:
            dob = rec.fields["D.O.B"]
            assert DOB_RE.match(dob), f"DOB not in 'D - M - YYYY' format: {dob!r}"
            year = int(dob.rsplit(" - ", 1)[1])
            assert year <= 2010, f"DOB year {year} is past Uplink's 2010 epoch (SB's world clock is 2010)"


class TestAccountNumberWiring:
    def test_open_account_issues_an_uplink_style_number(self):
        s = GameState()
        res = open_account(s, "10.0.1.1")
        assert res["success"] is True
        number = res["account_number"]
        assert isinstance(number, str)
        assert number.isdigit(), f"account number is not an unpadded integer: {number!r}"
        # Uplink seeds the allocator with RandomNumber(999999) and adds more, so the
        # number is strictly positive and well under 2^31.
        assert 0 < int(number) < 2**31

    def test_account_numbers_do_not_collide_across_many_opens(self):
        s = GameState()
        numbers = {open_account(s, "10.0.1.1")["account_number"] for _ in range(50)}
        assert len(numbers) == 50, "account numbers repeated within one session"
