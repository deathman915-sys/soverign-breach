# Sovereign Breach — Record System Port Brief

**Created:** 2026-12-02 22:15 +13:00 (after Phase 2+3 base-hardening)
**Reference source:** `D:\pyth\uplink-reference\uplink-source-code-master\uplink\src\`
**Target repo:** `D:\pyth\onlink_clone` (branch `prototyping`, base commit `562cb9f`)
**Map of record:** `UPLINK_PORTING_STATUS.md` §8.2 (Record Systems) — the largest fully-unported block.

---

## 0. Why this block first

`UPLINK_PORTING_STATUS.md` lists 25 unported modules. Of those, the record stack is the only
group that is **simultaneously**:

- referenced by already-shipped features (`MISSION_CHANGEACADEMIC/CRIMINAL/SOCIAL/MEDICAL`, 15 tests in
  `tests/test_record_missions.py`, 13 in `tests/test_record_ui.py`), and
- missing its data layer (no `RecordBank` analogue; records live ad hoc in `GameState`).

That means missions can currently be *generated* and *verified* without a real backing store.
Closing this gap makes the record chain honest, and it is the prerequisite for
`recordgenerator.cpp`, `numbergenerator.cpp` and `logmodifier.cpp` (all depend on record shape).

## 1. Reference inventory (verified present on disk)

| Uplink file | Lines | Purpose |
|---|---|---|
| `world/computer/databank.cpp` | 760 | Record storage attached to a computer (people + fields) |
| `world/computer/recordbank.cpp` | 1059 | Bank of `Person`/`Record` objects, field get/set, add/remove |
| `world/generator/recordgenerator.cpp` | 150 | Populates record banks at worldgen |
| `world/generator/numbergenerator.cpp` | 186 | Phone / account / SSN numbers |
| `interface/remoteinterface/recordscreen_interface.cpp` | 561 | Record screen UI (list, select, edit) |
| `interface/taskmanager/logmodifier.cpp` | 346 | Log modifier tool (frames another IP) |

## 2. What Sovereign Breach already has (measured, not assumed)

- `core/game_state.py`: `Person` (line 415), `Record` (imported by `world_generator`), `Company` (617), `WorldState` (639).
- `core/world_generator.py`: `_generate_population`, `_generate_all_records`, `_make_person` (~line 191-280).
- `core/mission_engine.py`: record mission types + verification.
- `core/remote_controller.py`: record screens rendering (`tests/test_record_ui.py`, 13 passing).
- `core/task_engine.py`: no `Log_Modifier` implementation (store lists the tool; verify before acting).

**Discipline:** before adding a `RecordBank` module, run
`rg -n "class Record|def .*record" core/` and confirm nothing already owns the field model.
The Single-Source Port Invariant applies: new authority must not duplicate an existing one.

## 3. Seeded reproducibility (now available)

`generate_world(state, rng=None)` accepts an injectable `random.Random` (added 2026-12-02 for the
company-identity fix). Record work MUST use it so record fixtures are deterministic:

```python
from core.world_generator import generate_world
from core.game_state import GameState
s = GameState(); generate_world(s, rng=random.Random(42))
```

Any new generator must take `rng: random.Random` and must never call module-level `random.*`.

## 4. Work order (each step TDD, each step commits)

1. **Field-model census** — enumerate `Record` fields used by missions/UI; reconcile with
   `databank.cpp` field list. Deliverable: `docs/RECORD_FIELD_MAP.md` + failing test.
2. **RecordBank analogue** — `core/record_bank.py`: get/set field, add/remove person, with tests
   copied in behaviour from `recordbank.cpp` (read it; do not infer).
3. **Number generator** — `core/number_generator.py` from `numbergenerator.cpp` (phones, accounts, SSNs),
   seeded, unique per world (reuse the collision-guard pattern proven in `_unique_company_name`).
4. **Record generator** — port `recordgenerator.cpp` to `core/record_generator.py`; wire into
   `_generate_all_records`.
5. **UI parity pass** — compare `recordscreen_interface.cpp` screens against the current record
   screen tests; log gaps, do not silently redesign.
6. **Log modifier** — only after 1-4 are green; port `logmodifier.cpp` and remove the store's
   unimplemented listing if it is a stub.

## 5. Acceptance gates (per step)

- `python -m pytest -p no:cacheprovider -rA` → 0 failed, 0 skipped (baseline 2026-12-02: **612 passed**).
- `ruff check .` → All checks passed.
- Any new generator proven deterministic under `random.Random(seed)`.
- A negative-control test for each new guard (prove the guard can fail).
- Update `UPLINK_PORTING_STATUS.md` row-by-row in the same commit that ports the module.

## 6. Known base defects to keep in view (found 2026-12-02)

| Defect | Status |
|---|---|
| `web_main.ensure_world_exists` ghost constants (`IP_UPLINK_PUBLIC`) crashed first `get_game_state()` | **FIXED** + 5 tests (`tests/test_web_boot_contract.py`) |
| Duplicate company names (~10%/world) silently rebound servers to the wrong company | **FIXED** (unique-name guard + merger collision guard) + 7 tests |
| Leaflet + CARTO tiles + pravatar avatars fetched from CDNs (`index.html:7-8`, `os.js:674`, `os.js:823`) | **OPEN** — map shows "API KEY REQUIRED" tiles offline |
| Eel `expose` cannot survive module reload (import-once constraint for any `web_main` test) | **NOTED** |
| `test_financial_company_internal_servers_have_encrypter` flake | **RESOLVED** as company collision; 25× hashseeded runs green |

## 7. UI tooling note

Google Labs **Stitch** is installed as a Chrome app and can be used for screen-layout prototyping
(wireframes/HTML mockups for the record screens in step 5, and for the map tile replacement decision in §6).
It is a design aid only — authored output still lands in the test suite before it lands in the game.
