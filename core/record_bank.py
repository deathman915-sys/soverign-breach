"""RecordBank: Uplink's record access semantics over Sovereign Breach's records.

Ported from ``uplink/src/world/computer/recordbank.cpp`` (query grammar 165-277,
named accessors 125-163, sorted insert 38, field mutation 363-451).

This is an ADAPTER over an existing ``list[Record]``, not a second data model:
``core.game_state.Record`` (name, fields, photo_index) stays the single authority for
record shape (Single-Source Port Invariant). The bank adds the access semantics the
project had lost, and holds the same object references so callers keep mutating the
live records.

Uplink query grammar (copied verbatim from the C++, including its strictness):

    query      := condition ( " ; " condition )*
    condition  := field " " op " " value
    op         := "="  exact          "!"  not exact
                  "+"  contains       "-"  does not contain

Every condition must match (AND). A record that does not carry the queried field
never satisfies that condition — the C++ returns NULL and simply does not count it
(``recordbank.cpp:239``), which is why ``Convictions ! Fraud`` does not match a record
with no ``Convictions`` field at all.

The C++ asserts that the ``;`` and the operator are surrounded by single spaces
(``recordbank.cpp:188-189, 212-213``). A tolerant parser would silently mis-parse
``"A=B;C=D"``, so this port rejects such input with ``ValueError`` instead.
"""

from __future__ import annotations

from typing import Iterator, Optional

from core.game_state import Record

NAME_FIELD = "Name"

# Uplink treats these record names as system accounts that the UI must skip when
# listing user records (recordbank.h:36-38 + FindNextRecordIndexNameNotSystemAccount).
SYSTEM_ACCOUNT_NAMES = frozenset({"admin", "readwrite", "readonly"})

_OP_PRIORITY = ("=", "!", "+", "-")
_CONDITION_SEPARATOR = " ; "


class QueryError(ValueError):
    """Raised when a query does not follow Uplink's grammar."""


def _record_field(record: Record, field: str) -> Optional[str]:
    """Return a field value, mapping the conventional ``Name`` onto ``Record.name``."""
    if field == NAME_FIELD:
        return record.name
    return record.fields.get(field)


class RecordBank:
    """Uplink-compatible view over a list of :class:`core.game_state.Record` objects."""

    def __init__(self, records: Optional[list[Record]] = None) -> None:
        self.records: list[Record] = records if records is not None else []

    # -- container protocol -------------------------------------------------
    def __len__(self) -> int:
        return len(self.records)

    def __iter__(self) -> Iterator[Record]:
        return iter(self.records)

    def __contains__(self, record: object) -> bool:
        return record in self.records

    # -- insertion ----------------------------------------------------------
    def add(self, record: Record) -> Record:
        """Append a record (``RecordBank::AddRecord``)."""
        self.records.append(record)
        return record

    def add_sorted(self, record: Record, sort_field: str = NAME_FIELD) -> Record:
        """Insert keeping the bank ordered by ``sort_field`` (default ``Name``).

        ``RecordBank::AddRecordSorted`` (``recordbank.cpp:38``) keeps a stable order so
        the UI lists records predictably. Records missing the sort field sort last, which
        mirrors the C++ treating an absent field as "no value to compare".
        """
        key = _record_field(record, sort_field)
        index = len(self.records)
        for i, existing in enumerate(self.records):
            other = _record_field(existing, sort_field)
            if other is None and key is not None:
                index = i
                break
            if other is not None and key is not None and key < other:
                index = i
                break
        self.records.insert(index, record)
        return record

    def remove(self, record: Record) -> None:
        self.records.remove(record)

    # -- indexed access -----------------------------------------------------
    def get_at(self, index: int) -> Optional[Record]:
        """``RecordBank::GetRecord(int)`` — None when out of range."""
        if 0 <= index < len(self.records):
            return self.records[index]
        return None

    # -- query --------------------------------------------------------------
    @staticmethod
    def _parse(query: str) -> list[tuple[str, str, str]]:
        if not isinstance(query, str) or not query.strip():
            raise QueryError(f"empty query: {query!r}")

        conditions: list[tuple[str, str, str]] = []
        parts = query.split(_CONDITION_SEPARATOR)
        for part in parts:
            if not part:
                raise QueryError(f"empty condition in query: {query!r}")
            # The C++ searches the operator characters in a fixed priority order
            # (= then ! then + then -) and asserts single spaces around the hit
            # (recordbank.cpp:206-213). Copying the priority matters: a VALUE may
            # legitimately contain an operator character ("Account Number = 1234-5678"),
            # so scanning for "any one op char" would mis-parse it.
            op = next((candidate for candidate in _OP_PRIORITY if f" {candidate} " in part), None)
            if op is None:
                raise QueryError(f"condition needs one of ' = ', ' ! ', ' + ', ' - ': {part!r}")
            field, sep, value = part.partition(f" {op} ")
            if not sep or not field or not value:
                raise QueryError(f"condition must read 'field {op} value': {part!r}")
            if field != field.strip() or value != value.strip():
                raise QueryError(f"condition must not carry padding: {part!r}")
            # A ';' that was not part of the " ; " separator means the query is
            # ambiguous: the C++ asserts spaces around every separator, so a bare ';'
            # inside a field or value is a malformed query, not data.
            if ";" in field or ";" in value:
                raise QueryError(f"';' must be surrounded by spaces when separating conditions: {part!r}")
            conditions.append((field, op, value))
        return conditions

    @staticmethod
    def _matches(record: Record, conditions: list[tuple[str, str, str]]) -> bool:
        for field, op, required in conditions:
            actual = _record_field(record, field)
            if actual is None:
                return False  # absent field never satisfies a condition
            if op == "=":
                ok = actual == required
            elif op == "!":
                ok = actual != required
            elif op == "+":
                ok = required in actual
            elif op == "-":
                ok = required not in actual
            else:  # pragma: no cover - _parse rejects unknown ops
                raise QueryError(f"unrecognised op code: {op!r}")
            if not ok:
                return False
        return True

    def get_all(self, query: str) -> list[Record]:
        """``RecordBank::GetRecords(query)`` — every match in bank order."""
        conditions = self._parse(query)
        return [record for record in self.records if self._matches(record, conditions)]

    def get(self, query: str) -> Optional[Record]:
        """``RecordBank::GetRecord(query)`` — first match, or None."""
        matches = self.get_all(query)
        return matches[0] if matches else None

    def get_random(self, query: str, rng=None) -> Optional[Record]:
        """``RecordBank::GetRandomRecord(query)``."""
        import random

        matches = self.get_all(query)
        if not matches:
            return None
        return (rng or random).choice(matches)

    # -- named accessors ----------------------------------------------------
    def get_by_name(self, name: str) -> Optional[Record]:
        return self.get(f"{NAME_FIELD} = {name}")

    def get_by_name_password(self, name: str, password: str) -> Optional[Record]:
        return self.get(f"{NAME_FIELD} = {name} ; Password = {password}")

    def get_by_account_number(self, account_number: str) -> Optional[Record]:
        return self.get(f"Account Number = {account_number}")

    # -- field mutation -----------------------------------------------------
    def get_field(self, record: Record, field: str) -> Optional[str]:
        return _record_field(record, field)

    def add_field(self, record: Record, field: str, value: str) -> None:
        if field == NAME_FIELD:
            record.name = value
            return
        record.fields[field] = value

    def change_field(self, record: Record, field: str, value: str) -> None:
        if field == NAME_FIELD:
            record.name = value
            return
        if field not in record.fields:
            raise KeyError(f"record {record.name!r} has no field {field!r}")
        record.fields[field] = value

    def delete_field(self, record: Record, field: str) -> None:
        if field == NAME_FIELD:
            record.name = ""
            return
        record.fields.pop(field, None)

    # -- system accounts ----------------------------------------------------
    def find_next_index_name_not_system_account(self, start: int = -1) -> Optional[int]:
        """First index after ``start`` whose record name is not a system account."""
        for index in range(start + 1, len(self.records)):
            if self.records[index].name not in SYSTEM_ACCOUNT_NAMES:
                return index
        return None
