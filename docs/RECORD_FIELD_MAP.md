# Sovereign Breach — Record Field Map (Phase 1, step 1)

**Created:** 2026-12-02 23:40 +13:00
**Purpose:** reconcile the in-game record model with Uplink's `recordbank`/`databank`, so the
RecordBank analogue (step 2) is ported against measured field semantics instead of guessed ones.

Reference: `D:\pyth\uplink-reference\uplink-source-code-master\uplink\src\world\computer\recordbank.{h,cpp}`,
`databank.{h,cpp}`. Target: `D:\pyth\onlink_clone`.

---

## 1. The two data models

| Aspect | Uplink (C++) | Sovereign Breach (Python) |
|---|---|---|
| Record identity | `BTree<char*> fields` — a field bag with no fixed schema; "Name" is only a convention | `Record(name, fields: dict[str,str], photo_index)` — `core/game_state.py:94-99` |
| Bank | `RecordBank` wraps `LList<Record*>` with query accessors + sorted insert | plain `list[Record]` on `Computer.recordbank` — `core/game_state.py:185` |
| Query language | string query: `field <op> value [ ; field <op> value ]…`, ops `=` exact, `!` not-equal, `+` contains, `-` not-contains, all conditions ANDed (`recordbank.cpp:165-277`). Multi-condition separator is `" ; "` **with spaces** (`recordbank.cpp:186-192`) | **none** — callers scan by hand, e.g. name equality in `core/mission_engine.py:237` and `core/remote_controller.py:635` |
| Named accessors | `GetRecordFromName` (`=Name`), `GetRecordFromNamePassword` (`=Name ; =Password`), `GetRecordFromAccountNumber` (`=Account Number`) — `recordbank.cpp:125-163` | none |
| Sorted insert | `AddRecordSorted(record, sortfield = "Name")` — `recordbank.cpp:38` | none (append order) |
| System-account skip | `FindNextRecordIndexNameNotSystemAccount` — `recordbank.cpp:453` | none |
| Field mutation | `AddField` / `ChangeField` / `DeleteField` (`recordbank.cpp:363-451`) | direct dict mutation by callers |

**Verdict:** the SB side has the data shape but none of the access semantics. That is exactly what
step 2 must port — and the query language is the part callers cannot reimplement cheaply.

## 2. Well-known field names (Uplink constants)

`recordbank.h:33-39`: `Name`, `Password`, `Account Number`, `Security`; and the `Security` values
`admin`, `readwrite`, `readonly`.

SB today uses **none** of `Password`, `Account Number`, or `Security`: bank accounts are modelled as
the `BankAccount` dataclass (`core/game_state.py:503-513`) rather than as records, and no record
carries a security level. This is a deliberate divergence — do not "fix" it in step 2; note it.

## 3. Fields SB actually seeds, per database

`_create_person_records` (`core/world_generator.py:206-281`) writes one record per person into each
of the four databases:

| Database | Screen | Fields written | Evidence |
|---|---|---|---|
| Social Security (`10.0.3.1`) | 21 | `D.O.B`, `Social Security`, `Marital Status`, `Personal Status` | `world_generator.py:214-221` |
| Global Criminal (`10.0.2.1`) | 16 | `Convictions` (newline-joined list, else `"None"`) | `world_generator.py:240-243` |
| Academic (`10.0.1.1`) | 18 | `IQ`, `College`, `University`, `Other` | `world_generator.py:253-260` |
| Central Medical (`10.0.4.1`) | 38 | `Blood Type`, `Allergies`, `Health Status` | `world_generator.py:271-277` |

*(Correction 2026-12-02: the first revision of this table omitted `D.O.B` and `Blood Type`;
caught by the independent UI parity audit, `docs/RECORD_UI_PARITY.md` §5.)*

Note every record is stored under a `Record.name` (the person's name) — SB's equivalent of Uplink's
`Name` field — so any query port must treat `name` as the `Name` field rather than duplicating it
into `fields`.

## 4. Fields the mission engine edits

`core/mission_engine.py:101-104` — these are the only field names the game mutates, and each must be
present in the corresponding database's seeded records or the mission cannot verify:

| Mission type | Field | From → To |
|---|---|---|
| `MISSION_CHANGEACADEMIC` | `University` / `IQ` / `Other` | e.g. `None → MIT` |
| `MISSION_CHANGECRIMINAL` | `Convictions` | `None → Robbery` / `Fraud` |
| `MISSION_CHANGESOCIAL` | `Personal Status` / `Marital Status` | `Employed → Deceased`, `Single → Married` |
| `MISSION_CHANGEMEDICAL` | `Health Status` / `Allergies` | `Healthy → Critical`, `None → Penicillin` |

**Cross-check that matters for step 2:** the seeded defaults are `Employed` / `Single` for social
(`world_generator.py:219-220` region) and `None` for `Convictions` / `Allergies`, while
`University` defaults to `None` and `IQ` to a random 90-155. A query-typed accessor must therefore
handle a **missing** field as "no match" rather than raising — Uplink returns `NULL` and simply does
not count the condition (`recordbank.cpp:239`).

## 5. Dead data found while mapping (report, do not silently fix)

| Item | Status |
|---|---|
| `Record.photo_index` | **END-TO-END DEAD.** Seeded at `world_generator.py:179,190,222,243,261,278`, forwarded to the client at `remote_controller.py:554-585`, and then ignored: `viewRecord` keys the dossier image on `recordIdenticon(r.name)` (`web/js/os.js`). Either wire it to a real photo set or drop it — a decision for the UI lane, not the data port. |
| `RecordBank` semantics (`Password`, `Account Number`, `Security`) | **ABSENT BY DESIGN** — see §2. |
| Multi-condition query support | **ABSENT** — nothing in SB today can express `"Name = X ; Password = Y"`. |

## 6. What step 2 must implement (from the map above)

`core/record_bank.py`, a thin adapter over `list[Record]` (NOT a replacement data model — the
Single-Source Port Invariant forbids a second authority):

1. `add(record)`, `add_sorted(record, sort_field="Name")` — sorted insert by a field, `Name` default.
2. `get_at(index)`, `get_all(query)` → list, `get(query)` → first match or `None`.
3. `get_by_name`, `get_by_name_password`, `get_by_account_number` — the three named accessors.
4. Query parser matching Uplink's grammar exactly: `" ; "` separator, `" <op> "` around the op, ops
   `= ! + -`, AND across conditions, missing field = no match.
5. Field mutation helpers `add_field` / `change_field` / `delete_field` operating on `Record.fields`
   (with `Name` mapped to `Record.name`).
6. `find_next_index_name_not_system_account(start=-1)` — with SB's system-account definition written
   down explicitly (Uplink treats `admin`/`readwrite`/`readonly` names specially; SB has no such
   names yet, so the predicate must be stated, not invented).

Acceptance: full test coverage of the grammar (including malformed queries → ValueError, not a
crash), the missing-field rule, and a negative-control proving `contains` differs from `equals`.
