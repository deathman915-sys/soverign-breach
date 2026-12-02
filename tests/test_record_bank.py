"""RecordBank analogue — ported access semantics from Uplink's recordbank.cpp.

Source of truth: D:\\pyth\\uplink-reference\\uplink-source-code-master\\uplink\\src\\
world\\computer\\recordbank.cpp (query grammar at lines 165-277, named accessors at
125-163, field mutation at 363-451, sorted insert at 38).

Design constraint (Single-Source Port Invariant): ``core.record_bank.RecordBank`` is a
THIN ADAPTER over an existing ``list[Record]`` — the data model stays
``core.game_state.Record`` (name, fields, photo_index). This module adds the access
semantics SB lacked, not a second record type.

Uplink grammar, measured from the source:
  * conditions are joined by " ; " (semicolon SURROUNDED BY SPACES, asserted in C++)
  * each condition is  "field <op> value"  with single spaces around the op
  * ops:  '=' equal, '!' not equal, '+' contains, '-' does not contain
  * every condition must match (AND)
  * a record missing the queried field never matches that condition (C++ returns NULL
    and simply does not count the condition, recordbank.cpp:239)
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from core.game_state import Record
from core.record_bank import RecordBank


def _record(name, **fields):
    return Record(name=name, fields={k.replace("_", " "): v for k, v in fields.items()})


@pytest.fixture
def bank():
    return RecordBank([
        _record("Alice Smith", Password="rose", Security="admin", Convictions="None"),
        _record("Bob Jones", Password="daisy", Security="readonly", Convictions="Fraud"),
        _record("Carol White", Password="rose", Security="readwrite", Convictions="Robbery"),
        _record("Dave Brown", Password="tulip", Security="admin", IQ="147"),
    ])


class TestEqualityQuery:
    def test_equals_matches_exactly(self, bank):
        hits = bank.get_all("Password = rose")
        assert sorted(r.name for r in hits) == ["Alice Smith", "Carol White"]

    def test_equals_is_case_sensitive(self, bank):
        assert bank.get_all("Password = Rose") == []

    def test_not_equals(self, bank):
        hits = bank.get_all("Password ! rose")
        assert sorted(r.name for r in hits) == ["Bob Jones", "Dave Brown"]

    def test_get_returns_first_match_or_none(self, bank):
        assert bank.get("Password = daisy").name == "Bob Jones"
        assert bank.get("Password = nonexistent") is None


class TestContainsQuery:
    def test_contains_is_substring_not_equality(self, bank):
        """Negative control: '-' (contains) must not behave like '=' (equals)."""
        contains = bank.get_all("Convictions + Fra")
        equals = bank.get_all("Convictions = Fra")
        assert [r.name for r in contains] == ["Bob Jones"]
        assert equals == [], "contains degenerated into equality — the two ops must differ"

    def test_not_contains(self, bank):
        hits = bank.get_all("Security - admin")
        assert sorted(r.name for r in hits) == ["Bob Jones", "Carol White"]


class TestMultiCondition:
    def test_conditions_are_anded(self, bank):
        hits = bank.get_all("Password = rose ; Security = admin")
        assert [r.name for r in hits] == ["Alice Smith"]

    def test_three_conditions(self, bank):
        hits = bank.get_all("Password = rose ; Security = readwrite ; Convictions + Rob")
        assert [r.name for r in hits] == ["Carol White"]

    def test_missing_field_never_matches(self, bank):
        """Dave has no Convictions field: he must not satisfy 'Convictions ! Fraud'."""
        hits = bank.get_all("Convictions ! Fraud")
        names = [r.name for r in hits]
        assert "Dave Brown" not in names
        assert "Alice Smith" in names

    def test_malformed_query_raises_value_error(self, bank):
        for bad in ["Password", "Password rose", "Password == rose", "Password ~ rose"]:
            with pytest.raises(ValueError):
                bank.get_all(bad)

    def test_semicolon_without_surrounding_spaces_is_rejected(self, bank):
        """C++ asserts the spaces; accepting ';' without them would silently mis-parse."""
        with pytest.raises(ValueError):
            bank.get_all("Password = rose;Security = admin")


class TestNamedAccessors:
    def test_get_by_name(self, bank):
        assert bank.get_by_name("Bob Jones").name == "Bob Jones"
        assert bank.get_by_name("Nobody") is None

    def test_get_by_name_password(self, bank):
        assert bank.get_by_name_password("Alice Smith", "rose").name == "Alice Smith"
        assert bank.get_by_name_password("Alice Smith", "daisy") is None

    def test_get_by_account_number(self, bank):
        bank.add(_record("Eve Green", **{"Account Number": "1234-5678"}))
        assert bank.get_by_account_number("1234-5678").name == "Eve Green"
        assert bank.get_by_account_number("0000") is None


class TestSortedInsert:
    def test_add_sorted_by_name(self):
        b = RecordBank()
        for n in ["Carol", "Alice", "Dave", "Bob"]:
            b.add_sorted(_record(n))
        assert [r.name for r in b] == ["Alice", "Bob", "Carol", "Dave"]

    def test_add_sorted_by_other_field(self):
        b = RecordBank()
        b.add_sorted(_record("Zed", IQ="100"), sort_field="IQ")
        b.add_sorted(_record("Abe", IQ="050"), sort_field="IQ")
        assert [r.name for r in b] == ["Abe", "Zed"]

    def test_plain_add_appends(self):
        b = RecordBank()
        b.add(_record("Zed"))
        b.add(_record("Abe"))
        assert [r.name for r in b] == ["Zed", "Abe"]


class TestFieldMutation:
    def test_add_field(self, bank):
        rec = bank.get_by_name("Dave Brown")
        bank.add_field(rec, "Convictions", "None")
        assert rec.fields["Convictions"] == "None"

    def test_change_field(self, bank):
        rec = bank.get_by_name("Bob Jones")
        bank.change_field(rec, "Convictions", "Murder")
        assert rec.fields["Convictions"] == "Murder"

    def test_change_missing_field_raises_key_error(self, bank):
        rec = bank.get_by_name("Dave Brown")
        with pytest.raises(KeyError):
            bank.change_field(rec, "Convictions", "Fraud")

    def test_delete_field(self, bank):
        rec = bank.get_by_name("Bob Jones")
        bank.delete_field(rec, "Convictions")
        assert "Convictions" not in rec.fields

    def test_name_field_maps_to_record_name(self, bank):
        rec = bank.get_by_name("Bob Jones")
        assert bank.get_field(rec, "Name") == "Bob Jones"
        bank.change_field(rec, "Name", "Robert Jones")
        assert rec.name == "Robert Jones"


class TestSystemAccountSkip:
    def test_skips_the_declared_system_names(self):
        b = RecordBank()
        b.add(_record("admin"))
        b.add(_record("readwrite"))
        b.add(_record("readonly"))
        b.add(_record("Real Person"))
        assert b.find_next_index_name_not_system_account() == 3
        assert b.find_next_index_name_not_system_account(3) is None

    def test_returns_none_when_only_system_accounts(self):
        b = RecordBank([_record("admin"), _record("readwrite")])
        assert b.find_next_index_name_not_system_account() is None


class TestAdapterRatherThanCopy:
    def test_wraps_the_same_record_objects(self):
        """The bank must not clone records: callers mutate the live objects."""
        recs = [_record("Solo", IQ="100")]
        bank = RecordBank(recs)
        recs[0].name = "Renamed"
        assert bank.get_by_name("Renamed") is not None
        assert bank.get_by_name("Solo") is None

    def test_accepts_and_exposes_a_plain_list(self):
        recs = [_record("A")]
        bank = RecordBank(recs)
        assert bank.records is recs
        assert len(bank) == 1
