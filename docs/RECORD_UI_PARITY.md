# Record Screen UI Parity — Uplink `recordscreen_interface` vs Sovereign Breach

**Lane:** D (read-only parity audit), shared task `task-3`
**Created:** 2026-12-02 (+13:00)
**Reference:** `D:\pyth\uplink-reference\uplink-source-code-master\uplink\src\` (C++), plus
`...\lib\tosser\btree.cpp` for the field container and `...\lib\eclipse\eclipse.{h,cpp}` for the
button/edit semantics.
**Target:** `D:\pyth\onlink_clone`
**Write scope:** this file only. No production code, no git, no `profiles/` touched.

**Method.** Every row below was read in the source (no inference from names). Reference line counts
were measured: `recordscreen_interface.cpp` 315, `recordbank.cpp` 545, `recordgenerator.cpp` 620,
`databank.cpp` 533. Note: `docs/SB_RECORD_SYSTEM_PORT_BRIEF.md` §1 lists 561/1059/150/760 for these
files — those figures do not match the files on disk (provenance note, not a blocker).

**Status vocabulary**

- `present` — SB has an equivalent behaviour the player can reach.
- `partial` — exists, but differs in a way the player can notice.
- `missing` — no equivalent path in SB.
- `UNVERIFIED` — could not be established from source. Never guessed.

`databank.cpp` was read as instructed: it implements `DataBank`/`Data` (file and memory-block
storage, `databank.h:21-135`), **not** record fields. All record-screen field semantics live in
`recordbank.{h,cpp}` / `recordgenerator.cpp`; `databank.cpp` contributes nothing to this screen.

---

## 1. The C++ has two different screens; SB has one

This distinction drives most of the table, so it is stated once.

| C++ screen | What it is | Where |
|---|---|---|
| `RecordScreenInterface` (`SCREEN_RECORDSCREEN`) | Generic **record browser** used by every DB's "Records" page: one record at a time, every field as a label/value pair, Prev/Next, Commit, Close. No photo, no search. | `recordscreen_interface.cpp:24-315`; instantiated for the four DBs at `worldgenerator.cpp:1670-1675` (criminal), `1809-1814` (social security), `1932-1937` (medical), `2025-2030` (academic) |
| `CriminalScreenInterface`, `AcademicScreenInterface`, `SocialSecurityScreenInterface` | Per-DB **person lookup** screens: type a name, jump to that person, see the photo, edit the DB-appropriate fields, Commit. Edit widgets gated by `security_level <= 2`. | `criminalscreen_interface.cpp:236-442`; `academicscreen_interface.cpp:99-219`; `socialsecurityscreen_interface.cpp:100-153` |
| *(none)* | The **Central Medical Database has no lookup screen at all** — only the generic records page. `rg` over `interface/` finds no medical screen class. | absence; its only screen is `worldgenerator.cpp:1932-1937` |

SB collapses these into one shape: `SCREEN_CRIMINALSCREEN` / `SCREEN_ACADEMICSCREEN` /
`SCREEN_SOCIALSECURITYSCREEN` / `SCREEN_CENTRALMEDICALSCREEN` each render the **whole record bank**
as a list (`remote_controller.py:536-543`, `559-589`). There is no separate generic records page and
no person-lookup screen. Consequently the lookup-screen behaviours (photo, name search, admin-gated
edit buttons) have no SB home, and that is visible in §2 rows 14-16, 18-20.

---

## 2. Feature parity table

| # | Behaviour | C++ evidence (file:line) | SB status | SB evidence (file:line) | Note |
|---|---|---|---|---|---|
| 1 | Reaching a records screen requires clearance | `menuscreen_interface.cpp:92` (`security_level <= GetComputerScreen()->GetSecurity(i)`); Guest starts at 10 `remoteinterface.cpp:115`; Admin=1 `passwordscreen_interface.cpp:153` | missing | `remote_controller.py:665-695` lists every screen except the password screen; `491-502` `navigate_screen` checks existence only; `901-906` renders the screen regardless of `is_unlocked` (`846-850`) | SB draws a proxy/firewall/monitor/encrypter stack (`os.js:726`) but no record path reads it. The whole record DB is open the moment you are connected. |
| 2 | Opening the record screen writes an access log | `recordscreen_interface.cpp:157-163` (`AccessLog` "Accessed logs" added in `Create`) | missing | `remote_controller.py:504-589` and `connection_manager.py:135-155` write no log; logs are written on connect only (`connection_manager.py:73-101`) | In C++ browsing a DB leaves a trace on that server; in SB only the connection does. |
| 3 | Screen titles come from the computer's screen definition | `recordscreen_interface.cpp:130-133`; per-DB maintitle/subtitle `worldgenerator.cpp:1672-1673`, `1811-1812`, `1934-1935`, `2027-2028` | partial | `remote_controller.py:564`, `572`, `580`, `588` pass fixed strings ("Academic Records", …); the server name appears only in the window header (`os.js:725`) | C++ shows "International Academic Database" / "Academic Records" inside the screen; SB shows the constant subtitle and relies on the header for the DB name. |
| 4 | Record list ordering | `recordbank.cpp:38-66` `AddRecordSorted` (default sort field "Name", `recordbank.h:56`; comparison at `:55`; append if not inserted `:64`); social-security bank sorted by "Social Security" `recordgenerator.cpp:137` | missing | records are appended during worldgen: `world_generator.py:225`, `246`, `264`, `281`; player record created first (`world_generator.py:197-198`); no sort exists in any production path (`rg` finds only the unused `record_bank.py:78 add_sorted`) | C++ lists alphabetically by name (SSN for the social DB). SB lists in generation order, player always first, NPCs in name-generation order. |
| 5 | Record navigation model | `recordscreen_interface.cpp:102-118` + `141-145`: one record per view, Prev clamps at index 0 (`:105`), Next only if `GetRecord(index+1)` exists (`:114-116`) | present (different shape) | `remote_controller.py:422-426` renders every record as a row; `os.js:816` `onclick="viewRecord(i, theme)"`; detail panel `os.js:850-883` | SB's list+detail is a superset of Prev/Next, not a regression. It does mean row 4 and row 16 are the only way to find someone. |
| 6 | Paging of large banks | none — one record at a time; only scroll buttons `recordscreen_interface.cpp:141-145` | present (scroll) | list scrolls, `remote_controller.py:443` (`overflow-y:auto`) and `os.js:809-810` | Neither side pages. Not a gap. |
| 7 | Empty record bank | no field rows are drawn when `GetRecord(0)` is null (`recordscreen_interface.cpp:206`); Prev/Commit/Close still drawn (`:141-155`); Commit then asserts on a null record (`:63-64`) | present (better) | `remote_controller.py:413-419` renders "No records found" | SB is strictly safer here. |
| 8 | Machine/system records hidden from the list | `recordbank.cpp:453-480` `FindNextRecordIndexNameNotSystemAccount`; names `admin`/`readwrite`/`readonly` `recordbank.h:36-38` | present (vacuous) | `record_bank.py:39` + `214-219`; no caller; worldgen never seeds such records (`world_generator.py:205-281`) | Predicate ported, nothing to skip, no UI consumer. |
| 9 | Per-field layout | `recordscreen_interface.cpp:211-259`: single column; label 120 px at x=20 (`:232`), value 300 px at x=140 (`:252`); row step = height + 5 (`:257`) | partial | `os.js:873-881` two-column card grid; value `word-break:break-all` (`:880`) | Same information, different density. Not a defect on its own. |
| 10 | Field display order | `recordscreen_interface.cpp:208-213` uses `ConvertIndexToDArray` + `ConvertToDArray`; `btree.cpp:383-395` returns pre-order (node, left, right) of a BST keyed by field name (`btree.cpp:85-114`, compare at `:98`/`:107`) | partial | Python dict insertion order = generator order: `world_generator.py:217-221` (social), `:242` (criminal), `:255-259` (academic), `:273-277` (medical) | Neither is alphabetical. C++ order depends on the record's key-tree shape; SB is deterministic and matches the generator. |
| 11 | Multi-line field values | `recordscreen_interface.cpp:224-230` counts `\n` and sets button height `15 * numnewlines` (`:230`, `:232`) | missing | convictions are newline-joined `world_generator.py:242`; rendered at `os.js:880` in a div with no `white-space:pre-wrap`, so newlines collapse | A criminal record with 3 convictions reads as one run-on line. C++ grows the box per conviction. |
| 12 | "Name" displayed as a field row | name is a normal field `recordgenerator.cpp:52,128,252,415`; drawn like any field `recordscreen_interface.cpp:232-252` | partial | `game_state.py:94-99` keeps `name` outside `fields`; dossier header shows it `os.js:865`; field grid `os.js:874` excludes it | Same information, different placement. Test fixtures additionally seed a duplicate `"Name"` inside `fields` (`tests/test_record_ui.py:31`), which would render a duplicate row. |
| 13 | Bank-account name substitution | `recordscreen_interface.cpp:234-252`: if the record has `Name` + `Account Number`, display `BankAccount::GetAccount(...)->name` (`:242-244`) | missing | not applicable: SB models bank accounts as a separate dataclass (`docs/RECORD_FIELD_MAP.md` §2); no such path | Affects only bank servers' records page. |
| 14 | Photo of the person | per-DB lookup screens only: `academicscreen_interface.cpp:116-117` + `216-217`; `criminalscreen_interface.cpp:251-252` + `361-374`; `socialsecurityscreen_interface.cpp:117-118` + `225-238`; path `photos/image<photoindex>.tif`, fallback `photos/image0.tif`. The generic record browser has **no** photo. | partial | `os.js:834-848` `recordIdenticon(name)` deterministic SVG; `os.js:862` uses the identicon and **ignores** `photo_index`, which the payload forwards (`remote_controller.py:561`) | Photo assets are not in the reference tree at all (no `photos/` dir; only TIFF library sources under `contrib/`), so a literal asset port is UNVERIFIED as available. `photo_index` is dead end-to-end — also flagged in `docs/RECORD_FIELD_MAP.md` §5. |
| 15 | Search/filter in the record browser | none — `recordscreen_interface.cpp` registers no text input and no query UI | present (both absent) | `remote_controller.py:411-447` builds no input element; no filter handler in `os.js:721-888` | The generic browser is unfiltered in both. SB's problem is that it also has no lookup screen (row 16). |
| 16 | Per-DB name lookup screen | `criminalscreen_interface.cpp:325-335` (`SetSearchName`) + `380-442` (case-insensitive compare, advances via `FindNextRecordIndexNameNotSystemAccount` `:431`); same pattern `academicscreen_interface.cpp:181-196` + `292`, and `socialsecurityscreen_interface.cpp:195-206` + `311` | missing | `remote_controller.py:536-543` maps those screen types straight to the full record list; no input box in `411-447` | In C++ you type the mission target's name and the screen jumps to them. In SB you scroll a 100+ row list. |
| 17 | Uplink query grammar available to callers | `recordbank.cpp:165-277` (`=` exact, `!` not, `+` contains, `-` not-contains, conditions ANDed; missing field never matches `:239`) | partial (ported, unwired) | `record_bank.py:108-177` (`_parse`/`get_all`/`get`/`get_random`), covered by `tests/test_record_bank.py`; **no production import** (`rg -n "record_bank"` across the repo finds only tests) | The semantics exist but neither the UI nor `mission_engine` uses them — the Single-Source Port Invariant is satisfied on shape and broken on wiring. |
| 18 | Modify-record affordance | Generic browser: Commit button `recordscreen_interface.cpp:149-150`; `CommitClick` rewrites every title/value pair (`recordscreen_interface.cpp:68-87`). **But no value button on this screen is registered editable** — `EclMakeButtonEditable` is absent from `recordscreen_interface.cpp` (grep across `uplink/src` shows only person screens and unrelated tools, e.g. `academicscreen_interface.cpp:148-150`, `socialsecurityscreen_interface.cpp:142-145`, `criminalscreen_interface.cpp:292`); value buttons only get `button_click`/`button_highlight` (`:255`), and `button_click` merely sets the clicked flag (`app/opengl_interface.cpp:886-897`). Real editing is the per-DB screen Commit: `academicscreen_interface.cpp:72-74`, `socialsecurityscreen_interface.cpp:64-67` | present (stronger) | `os.js:878` per-field ALTER button; `os.js:885-888` `alterField` prompts and calls `eel.alter_record`; exposed at `web_main.py:352-353`; applied at `remote_controller.py:630-643` | Source-level: the C++ generic browser's Commit writes back unchanged captions (a vestigial control), while SB's per-field ALTER genuinely edits. SB's affordance is a superset in capability and weaker in ceremony. |
| 19 | Edit requires admin-level access | `academicscreen_interface.cpp:138-143`, `socialsecurityscreen_interface.cpp:149-153`, `criminalscreen_interface.cpp:271-287` — Commit/Add/Clear/Arrest buttons only exist when `security_level <= 2` | missing | `remote_controller.py:630-643` has no access check; `web_main.py:352` exposes it directly; no access tier exists on the connection (`game_state.py:391-399`) | Any caller can rewrite any record of any reachable server without a password or tool. |
| 20 | Proxy denies the write | `recordscreen_interface.cpp:58-61`; `academicscreen_interface.cpp:64-67`; `socialsecurityscreen_interface.cpp:56-59`; `criminalscreen_interface.cpp:97-100`, `144-147`, `170-173` | missing | `alter_record` never inspects `comp.security_systems`; the stack is only rendered (`remote_controller.py:828-844`) | C++ refuses with "Denied access by Proxy Server"; SB edits straight through a live proxy. |
| 21 | Cost of modifying a record | no monetary cost anywhere in the record paths; the cost is access + trace time | present | `alter_record` is free, instant and untimed (`remote_controller.py:630-643`) | Same absence of money cost; SB additionally drops the trace/audit cost (rows 2, 22). |
| 22 | Audit entry for the change | `recordscreen_interface.cpp:91-98` (`AccessLog` "Changed Record #%d", `SetData1`, `logbank.AddLog`) | missing | `remote_controller.py:641` writes to the Python log only; `comp.logs` untouched | SB's own logs screen (the forensic surface the game exposes) never records that a record was edited. |
| 23 | Changing a field that does not exist | `recordbank.cpp:382-402` warns and **creates** the field | present | `record.fields[field] = new_value` creates the key (`remote_controller.py:640`) | Identical semantics. |
| 24 | Post-change feedback | `create_msgbox("Success", "Academic record updated")` `academicscreen_interface.cpp:76`; `socialsecurityscreen_interface.cpp:69` | present | `os.js:887` `showNotification("Updated", "info")` | Equivalent. |
| 25 | Rename a record / person | not offered by any record screen: academic Commit writes only College/University/Other (`academicscreen_interface.cpp:72-74`), SS writes only num/dob/marital/personal (`socialsecurityscreen_interface.cpp:64-67`), criminal only Convictions (`criminalscreen_interface.cpp:118`, `151`) | present (both absent) | `os.js:874` iterates `r.fields` only; `name` is not addressable | `record_bank.change_field` supports `Name` (`record_bank.py:199-205`) but nothing calls it. |
| 26 | Field value rendered safely | plain-text buttons; C++ has no markup path | missing | `os.js:880` interpolates `${v}` unescaped into `innerHTML`; `os.js:865` interpolates `r.name` unescaped | Any value containing `<`/`&` mangles the dossier, and since values are player-editable (row 18) arbitrary markup becomes live UI. List rows *are* escaped (`remote_controller.py:424` uses `escape`). |
| 27 | Record mission field targets | academic: "University" / "Other" `missiongenerator.cpp:1350-1352`, `1374-1376`, `1399-1401`, `1441-1443`; social: "Personal Status" `:1592-1594`, `1615-1617`; criminal: "Convictions" `:1765-1767`, `1795-1797`, `1823-1825`; **no medical mission** (`rg -i medical` over `missiongenerator.cpp` returns nothing) | partial | `mission_engine.py:100-105`: University/IQ/Other, Convictions, Personal Status/Marital Status, Health Status/Allergies | SB adds a medical record mission C++ does not have, and an IQ target with no C++ counterpart. Field names otherwise match. |
| 28 | Mission target chosen by record preconditions | `GetRandomRecord("University = None")` `missiongenerator.cpp:1310`; `"Personal Status ! Deceased"` `:1579`; `"Personal Status = Deceased"` `:1601`; `"Convictions = None"` `:1749`, `:1776`; `"Convictions ! None"` `:1806` | missing | `mission_engine.py:112` `rng.choice(db.recordbank)`; the description's "from" value is a constant from `:100-105`, formatted at `:117-126` | SB can tell the player "change University from 'None'" for a record that already has a degree, or "add Robbery" when Robbery is already listed. |
| 29 | Completion verified against the edited record | no consumer of `completionC`/`D`/`E` against a record field exists in the reference tree (grep over all `.cpp`: only trace-user checks at `world/computer/computer.cpp:257`, `world/scheduler/notificationevent.cpp:473`, `bbsscreen_interface.cpp:239,291`) | UNVERIFIED (C++) | `mission_engine.py:244-268` case-insensitive substring of `completion_d`/`completion_e` in the target field | SB's rule is explicit and testable; vanilla parity cannot be asserted from this snapshot. See §5. |
| 30 | Client renderer reachability | n/a | present (dead) | `os.js:728` injects `s.html` whenever present; all four renderers always set `html` (`remote_controller.py:565`, `573`, `581`, `589`), so `renderRecordScreen` (`os.js:803-828`) and its "N ENTRIES" / "SECURE ACCESS REQUIRED" chrome are unreachable; `_render_record_bank` (`remote_controller.py:549-557`) has no caller | Not player-visible. It is a maintenance and documentation hazard (three dead paths). |
| 31 | Tests covering the record screen | n/a | partial | `tests/test_record_ui.py:60-123` (html, payload, empty), `143-190` (alter + mission verify) | No test for ordering (row 4), gating (19), proxy (20), audit (22), multi-line (11), escaping (26), photo (14), or lookup (16). Gaps 1-5 below are all unguarded. |

---

## 3. Top 5 gaps, ranked by player-visible impact

**G1 — Record screens and record edits have no access-level or proxy gate.**
The records of the Global Criminal / Academic / Social Security / Medical databases are readable and
writable from the menu the moment a connection exists: the menu lists every screen
(`remote_controller.py:665-695`), navigation checks presence only (`:491-502`), and `alter_record`
performs no check at all (`:630-643`), even though the UI displays a live proxy/firewall stack
(`os.js:726`, fed by `remote_controller.py:828-844`). In C++, menu options are gated per option
(`menuscreen_interface.cpp:92`) and edit controls appear only at `security_level <= 2`
(`academicscreen_interface.cpp:138`, `socialsecurityscreen_interface.cpp:149`,
`criminalscreen_interface.cpp:271`), with a proxy refusal in every write handler.
*Smallest change:* add an access tier to `Connection` (`game_state.py:391-399`), set it in
`connection_manager.attempt_password` (admin → 1, else 10), then reject `alter_record` when the tier
is above 2 or any active non-bypassed proxy exists (`remote_controller.py:630-643`), and filter
`_render_menu_screen` by the tier (`:689-694`).

**G2 — Viewing or editing a record leaves no in-game trace.**
C++ writes an access log on screen open ("Accessed logs", `recordscreen_interface.cpp:157-163`) and
another on commit ("Changed Record #N", `:91-98`). SB writes nothing to `comp.logs` — only a Python
`log.info` (`remote_controller.py:641`) — so the logs screen, which is a core forensic mechanic,
never shows a record intrusion.
*Smallest change:* append an `AccessLog` in `alter_record` (`remote_controller.py:640`) and, in
`get_screen_data`, when the active screen is one of the four record types (`:536-543`), mirroring the
two C++ log captions.

**G3 — There is no way to find a record: unsorted list, no search, no lookup screen.**
SB lists records in worldgen order with the player first (`world_generator.py:197-198`, `225`, `246`,
`264`, `281`) and draws no filter input (`remote_controller.py:411-447`). C++ sorts each bank by name
(SSN for the social DB) via `AddRecordSorted` (`recordbank.cpp:38-66`, `recordgenerator.cpp:137`) and
gives each DB a name-lookup screen that jumps to the person
(`criminalscreen_interface.cpp:325-335`, `380-442`; `academicscreen_interface.cpp:181-196`).
With ~100 people per DB, a mission naming one person currently means manual scrolling.
*Smallest change:* sort the payload by name in the four renderers (or in one shared helper called by
`remote_controller.py:560-584`), and add a client-side filter `<input>` over the `.record-entry` rows
in `build_record_screen_html` (`:422-426`).

**G4 — Dossier fields lose multi-line data and interpolate raw HTML.**
Convictions are newline-joined (`world_generator.py:242`) but rendered in a normal div
(`os.js:880`), so the list collapses into one line; C++ sizes the value box by newline count
(`recordscreen_interface.cpp:224-232`). The same line interpolates `${v}` unescaped, and values are
player-editable (row 18), so markup in a value becomes live UI.
*Smallest change:* in `viewRecord`, render the value through `escape(v)` with
`white-space:pre-wrap` (`os.js:880`) and escape `r.name` (`os.js:865`).

**G5 — Record missions pick a random target and publish a canned "from" value.**
`mission_engine.py:112` draws any record, then `:117-126` states a constant old value, so the brief
can contradict the record ("from 'None'" on a record that is not None; "add Robbery" when Robbery is
already listed). C++ selects the target *by* the precondition with the record query
(`missiongenerator.cpp:1310`, `1579`, `1601`, `1749`, `1776`, `1806`).
*Smallest change:* in `_generate_record_mission`, filter candidates through the already-ported
query — e.g. `RecordBank(db.recordbank).get_all(f"{field_name} = {old_val}")`
(`core/record_bank.py:160-177`) — and return `None` when the filter is empty
(`mission_engine.py:107-117`). This also ends the dead-adapter situation of row 17.

---

## 4. Accepted divergences (deliberate, not gaps)

These differ from C++ but should **not** be "fixed" without a design decision:

1. **List + detail panel instead of Prev/Next single-record view** (`os.js:850-883` vs
   `recordscreen_interface.cpp:102-118`). Superset of the C++ capability.
2. **Per-field ALTER instead of a per-record Commit** (`os.js:878` vs
   `academicscreen_interface.cpp:140-141`). Finer-grained and directly callable.
3. **"No records found" for an empty bank** (`remote_controller.py:413-419`) vs a blank screen whose
   Commit asserts (`recordscreen_interface.cpp:206`, `:63-64`). SB is safer.
4. **Identicon portraits** (`os.js:834-848`) instead of `photos/imageN.tif`. The reference tree ships
   no photo assets (§2 row 14), so a literal port is UNVERIFIED as available; the identicon is a
   deliberate offline substitute (see `docs/SB_RECORD_SYSTEM_PORT_BRIEF.md` §6).
5. **Medical records are a full record bank with a mission type** in SB; C++ exposes only the generic
   browser for the medical DB and has no medical mission (§2 row 27).
6. **Bank-account name substitution** (`recordscreen_interface.cpp:234-252`) has no SB analogue
   because SB models bank accounts separately (row 13) — a documented model divergence, not a
   missing feature.

---

## 5. UNVERIFIED

1. **C++ record-mission completion rule.** No code in the reference snapshot compares
   `completionC/D/E` against a record field (two independent greps over all `.cpp`). SB's
   case-insensitive substring rule (`mission_engine.py:244-268`) therefore cannot be shown to match
   vanilla; it is only shown to exist and to be testable.
2. **Whether a retail Uplink build makes the generic browser's value buttons editable outside this
   source snapshot.** Source-level answer is verified: no `EclMakeButtonEditable` registration for
   `recordscreen_value …` exists anywhere in `uplink/src`, and the buttons' `button_click` handler
   only toggles the clicked flag (`app/opengl_interface.cpp:886-897`). A binary-behaviour claim would
   need the shipped game.
3. **Availability of Uplink's photographic assets** (`photos/image*.tif`): no such files or `photos/`
   directory exist in the reference tree (only TIFF library sources under `contrib/`). Whether they
   could be obtained for a future portrait implementation is unverified.
4. **Exact ordering parity for the social-security bank.** C++ sorts it by the "Social Security"
   field (`recordgenerator.cpp:137`); SB has the field (`world_generator.py:218`) but no ordering to
   compare because it does not sort at all. The *direction* of the difference is verified; a
   byte-for-byte ordering comparison is not applicable.

---

## 6. Field inventory per database (semantics check for row 10/27)

| DB | C++ fields (generator) | SB fields (generator) | Delta |
|---|---|---|---|
| Social Security | `Name`, `Social Security`, `D.O.B`, `Marital Status`, `Personal Status` — `recordgenerator.cpp:127-137` (values `:99-125`, incl. `Deceased` at `:124`) | `D.O.B`, `Social Security`, `Marital Status`, `Personal Status` (+ `name` attr) — `world_generator.py:217-221`; values `:209-212` | SB never seeds `Personal Status = Deceased`; C++ does. SB also has no `Seperated` typo variant. |
| Criminal | `Name`, `Convictions` — `recordgenerator.cpp:251-258`; multi-line conviction list `:167-187`, `None` when empty `:190` | `Convictions` — `world_generator.py:240-244`; `\n`.join or `None` `:242` | Field parity present; C++ has 12 crime strings incl. non-agent variants, SB has 3 per agent class (`:230-237`). |
| Academic | `Name`, `IQ`, `College`, `University`, `Other` — `recordgenerator.cpp:414-424` (values `:285-411`) | `IQ`, `College`, `University`, `Other` — `world_generator.py:253-259` | Field parity present. C++ `College` is newline-delimited per subject (`:323`); SB joins with commas (`:250`). |
| Medical | `Name`, `Known alergies`, `History` — `recordgenerator.cpp:265-278` (and the generator call is commented out in `GenerateRecords`, `:40`, so NPC medical records are only created via the player path / other callers) | `Blood Type`, `Allergies`, `Health Status` — `world_generator.py:271-277` | **Field names and semantics diverge**; SB's `Health Status` is the mission target (`mission_engine.py:104`) and has no C++ counterpart. |

**Doc correction for the record stack's provenance:** `docs/RECORD_FIELD_MAP.md` §3 lists the social
security fields as `Social Security`, `Marital Status`, `Personal Status` and omits `D.O.B`; the
generator does seed `D.O.B` (`world_generator.py:217`). The map's §5 dead-`photo_index` finding is
confirmed by this audit (row 14).

---

## 7. Test coverage observations

`tests/test_record_ui.py` asserts: HTML contains record names and the section title (`:60-89`),
`viewRecord` onclicks exist (`:91-96`), the payload-not-script contract (`:98-116`), empty-bank text
(`:118-123`), and `alter_record` success/failure/mission-verification (`:143-190`). It does **not**
assert ordering, access gating, proxy refusal, audit logging, multi-line preservation, value
escaping, photo source, or name lookup — i.e. every one of G1-G5 is currently unguarded by a test.
The fixture also seeds a `"Name"` key inside `fields` (`tests/test_record_ui.py:31`), which production
data never does (`world_generator.py`), so a duplicate-name row in the dossier would not be caught.
