# Uplink Source Code Porting Status

This document tracks what has been ported from the original Uplink C++ source code (D:\pyth\uplink-reference\uplink-source-code-master) into Sovereign Breach, and what remains to be done.

---

## 1. World Generators (`uplink/src/world/generator/`)

| Uplink Source File | Ported? | SB Equivalent | Status Notes |
|---|---|---|---|
| `worldgenerator.cpp` | ✅ | `core/world_generator.py` | Ported — generates computers, companies, people, initial missions, InterNIC, public servers |
| `missiongenerator.cpp` | ✅ | `core/mission_engine.py` | Ported — generates missions with completion_a through completion_e, negotiation, deadlines, verification. **Phase 12 (April 2026):** All 4 record mission types (CHANGEACADEMIC, CHANGECRIMINAL, CHANGESOCIAL, CHANGEMEDICAL) now generate with proper completion criteria and verify correctly against actual record field changes. |
| `newsgenerator.cpp` | ✅ | `core/news_engine.py` | Ported — multi-part templates (headline+body), event-driven articles, ambient news, stock crash detection |
| `plotgenerator.cpp` | ⚠️ | `core/plot_engine.py` | Partially ported — Revelation Acts 1-3 and Faith Acts 1-2 progress automatically; ARC Intro triggers at rating ≥ 20. `PLOT_FAITH_ACT3` and `PLOT_ARC_ACT1..3` are defined and labelled but never assigned, so those arcs stop at their intro; `consequencegenerator.cpp` and `runplotsceneevent.cpp` remain unported |
| `consequencegenerator.cpp` | ⚠️ | — | Partially ported — CaughtHacking stub exists; needs full criminal record and arrest scheduling logic |
| `langenerator.cpp` | ✅ | `core/lan_engine.py` | Ported — LAN topology generation, node probing, spoofing, force locks |
| `namegenerator.cpp` | ✅ | `core/name_generator.py` | Ported — generates person names and company names |
| `recordgenerator.cpp` | ⚠️ | `core/world_generator.py` + `core/number_generator.py` | **Partially ported (Dec 2026)** — record creation existed already; the *formats* are now ported from this file and its call sites: SSN `"%d"` of `10000000 + RandomNumber(99999999)` (line 105), DOB `"D - M - YYYY"` with the 2010 epoch (lines 100-102). Field SETS still differ from the C++ (see `docs/RECORD_FIELD_MAP.md` §3) |
| `numbergenerator.cpp` | ✅ | `core/number_generator.py` | **Ported (Dec 2026)** — the file contains only RNG primitives (`RandomNumber`, `RandomUniformNumber`, `RandomNormalNumber`, `ApplyVariance`); the concrete phone/SSN/DOB/account formats live at their call sites and were ported with citations. 65 tests, seeded `rng` injection, collision guards |
| `demoplotgenerator.cpp` | ❌ | — | Not needed — demo-specific plot |

---

## 2. Event Scheduler (`uplink/src/world/scheduler/`)

| Uplink Source File | Ported? | SB Equivalent | Status Notes |
|---|---|---|---|
| `eventscheduler.cpp` | ✅ | `core/event_scheduler.py` | Ported — schedules future events, processes them on tick |
| `arrestevent.cpp` | ✅ | `core/event_scheduler.py` | Ported — full arrest flow with balance seizure (50%), rating reset, credit rating penalty, neuromancer drift, news generation, jail time, disavowed threshold (3 arrests → profile deletion countdown). **Bail/Buyout System**: Players can pay bail (1000-50000c) to reduce jail time or disavow countdown by 50%. |
| `warningevent.cpp` | ⚠️ | `core/event_scheduler.py` | Partially ported — warnings exist but no escalating warning system |
| `bankrobberyevent.cpp` | ❌ | — | Not ported — NPC bank heists that affect player |
| `attemptmissionevent.cpp` | ✅ | `core/npc_engine.py` | Ported — NPCs attempt and complete missions |
| `runplotsceneevent.cpp` | ❌ | — | Not ported — plot scene execution for story arcs |
| `seizegatewayevent.cpp` | ❌ | — | Not ported — authorities seize player gateway |
| `changegatewayevent.cpp` | ❌ | — | Not ported — NPC gateway changes |
| `installhardwareevent.cpp` | ❌ | — | Not ported — NPC hardware upgrades |
| `notificationevent.cpp` | ⚠️ | `core/game_state.py` | Partially ported — messages/notifications exist |
| `shotbyfedsevent.cpp` | ❌ | — | Not ported — Onlink-specific fed encounter |
| `uplinkevent.cpp` | ✅ | `core/engine.py` | Ported — base event class pattern |

---

## 3. Computer Systems (`uplink/src/world/computer/`)

| Uplink Source File | Ported? | SB Equivalent | Status Notes |
|---|---|---|---|
| `computer.cpp` | ✅ | `core/game_state.py` (Computer) | Ported — computers with screens, files, logs, security, accounts |
| `securitysystem.cpp` | ✅ | `core/game_state.py` (SecuritySystem) | Ported — proxy, firewall, monitor, **encrypter (type 4)** types; **`is_bypassed` flag for session-scoped bypasses** |
| `securitymonitor.cpp` | ✅ | `core/security_engine.py` | Ported — monitor triggers active traces |
| `bankcomputer.cpp` | ⚠️ | `core/finance_engine.py` + `core/bank_forensics.py` | Partially ported — accounts, transfers, loans, stocks work; **forensic hash tracing + ghost logs implemented**; multi-stage bank heist logic pending |
| `bankaccount.cpp` | ✅ | `core/game_state.py` (BankAccount) | Ported — transaction logs with SHA-256 hashes |
| `logbank.cpp` | ✅ | `core/game_state.py` (AccessLog) | **Ported** — `internal_logs` backup feature for deep forensics implemented; Log_Deleter v4+ preserves forensic trail |
| `databank.cpp` | ⚠️ | `core/game_state.py` (Computer.files) + VFS | **Divergent by design** — the C++ DataBank is FILE storage with a memory map; SB models server files as `DataFile` lists and the player's storage as a block-mapped VFS, so there is no record/DataBank analogue to port |
| `recordbank.cpp` | ✅ | `core/record_bank.py` | **Ported (Dec 2026)** — query grammar (`" ; "` separator, `= ! + -` ops, AND semantics, absent field never matches), named accessors, sorted insert, field mutation, system-account skip. Thin adapter over the existing `list[Record]`; wired into mission verification and record alteration |
| `lancomputer.cpp` | ✅ | `core/lan_engine.py` | Ported — LAN topology and operations |
| `lanmonitor.cpp` | ⚠️ | — | Not ported — LAN-specific monitoring |
| `gateway.cpp` | ✅ | `core/game_state.py` (GatewayState) | Ported — player gateway with CPU, RAM, storage |
| `gatewaydef.cpp` | ✅ | `core/store_engine.py` | Ported — **modular hardware definitions (CPU/Modem/Memory catalogs)** for store |

---

## 4. Hacking Tools / Task Manager (`uplink/src/interface/taskmanager/`)

| Uplink Source File | Ported? | SB Equivalent | Status Notes |
|---|---|---|---|
| `passwordbreaker.cpp` | ✅ | `core/task_engine.py` | Ported — character-by-character reveal |
| `dictionaryhacker.cpp` | ✅ | `core/task_engine.py` | Ported — 70% success chance |
| `filecopier.cpp` | ✅ | `core/task_engine.py` | Ported — copies to VFS |
| `filedeleter.cpp` | ✅ | `core/task_engine.py` | Ported — removes from target |
| `logdeleter.cpp` | ✅ | `core/task_engine.py` | Ported — v1-v4 deletion levels |
| `logundeleter.cpp` | ✅ | `core/task_engine.py` | Ported — restores deleted logs |
| `logmodifier.cpp` | ✅ | `core/task_engine.py` + `core/remote_controller.py` | **Ported** — modifies log `from_ip` to frame agents. `internal_logs` backup preserved for forensic recovery. **Dec 2026 additions from the C++:** log TYPE is written (logmodifier.cpp:436), CREATE MODE writes a new entry into an empty slot (LOGMODIFIER_STATUS_CREATING, :467+) instead of silently doing nothing, and Uplink's undetectable internal-log mirror (:448-458) is available behind `C.LOG_MODIFIER_UNDETECTABLE` (default keeps SB's suspicion-raising behaviour). UI has MODIFY button per log entry with `[MODIFIED]` indicator. |
| `firewalldisable.cpp` | ✅ | `core/task_engine.py` | Ported — disables firewall |
| `proxydisable.cpp` | ✅ | `core/task_engine.py` | Ported — disables proxy |
| `securitybypass.cpp` | ✅ | `core/task_engine.py` | Ported — bypass tools for firewall/proxy/monitor |
| `tracetracker.cpp` | ✅ | `core/task_engine.py` | Ported — shows active trace progress |
| `decrypter.cpp` | ✅ | `core/task_engine.py` | Ported |
| `decypher.cpp` | ✅ | `core/task_engine.py` | **Ported** — bypasses Encrypter (type 4) security systems on banks/government servers |
| `defrag.cpp` | ✅ | `core/task_engine.py` | Ported — VFS defragmentation |
| `ipprobe.cpp` | ✅ | `core/task_engine.py` | Ported |
| `iplookup.cpp` | ✅ | `core/task_engine.py` | Ported |
| `voiceanalyser.cpp` | ❌ | — | Not ported — voice recording analysis for LAN auth |
| `lanscan.cpp` | ✅ | `core/lan_engine.py` | Ported |
| `lanprobe.cpp` | ✅ | `core/lan_engine.py` | Ported |
| `lanspoof.cpp` | ✅ | `core/lan_engine.py` | Ported |
| `lanforce.cpp` | ❌ | — | Not ported — force LAN lock |
| `motionsensor.cpp` | ✅ | `core/store_engine.py` | Ported — addon purchase |
| `gatewaynuke.cpp` | ❌ | — | Not ported — destroys target gateway |
| `revelation.cpp` | ❌ | — | Not ported — Revelation virus tool |
| `revelationtracker.cpp` | ❌ | — | Not ported — tracks virus spread |
| `faith.cpp` | ❌ | — | Not ported — Faith storyline tool |
| `tutorial.cpp` | ✅ | `core/apps/tutorial.py` | Ported — interactive step-by-step training system verified by backend logic. |
| `uplinktask.cpp` | ✅ | `core/task_engine.py` | Ported — base task class |
| `uplinkagentlist.cpp` | ✅ | `core/npc_engine.py` | Ported — rankings leaderboard |
| `taskmanager.cpp` | ✅ | `core/task_engine.py` | Ported — task orchestration |

---

## 5. Remote Interface Screens (`uplink/src/interface/remoteinterface/`)

| Uplink Screen | Ported? | SB Equivalent | Status Notes |
|---|---|---|---|
| `bbsscreen` | ✅ | `core/apps/missions.py` | Ported — mission BBS |
| `fileserverscreen` | ✅ | `web/js/os.js` (remote view) | Ported — file listing, COPY (File_Copier) and DEL (File_Deleter). Every generated server carries the screen; `serverCopyFile`/`serverDeleteFile` dispatch to the matching tool. Stolen/deleted files feed MISSION_STEALFILE and MISSION_DELETEDATA end to end. |
| `passwordscreen` | ✅ | `web/js/main.js` (remote view) | Ported — password cracking UI |
| `highsecurityscreen` | ✅ | `web/js/main.js` (remote view) | Ported — security stack visualization |
| `logscreen` | ✅ | `web/js/main.js` (remote view) | Ported — log viewing and deletion |
| `consolescreen` | ✅ | `web_main.py` (console_command) | Ported — cd, ls, delete, shutdown |
| `securityscreen` | ✅ | `web/js/main.js` (remote view) | Ported — security system management |
| `accountscreen` | ✅ | `core/apps/finance.py` | Ported — bank account management |
| `shareslistscreen` | ✅ | `core/apps/finance.py` | Ported — stock market listing |
| `sharesviewscreen` | ✅ | `core/apps/finance.py` | Ported — stock portfolio view |
| `loansscreen` | ✅ | `core/apps/finance.py` | Ported — loan management |
| `messagescreen` | ✅ | `core/apps/messages.py` | Ported — email/message system |
| `newsscreen` | ✅ | `core/apps/news.py` | Ported — news articles |
| `rankingscreen` | ✅ | `core/apps/rankings.py` | Ported — agent leaderboard |
| `linksscreen` | ✅ | `web/js/os.js` (map app) | Ported — server discovery via links |
| `hwsalesscreen` | ✅ | `core/apps/store.py` | Ported — hardware store |
| `swsalesscreen` | ✅ | `core/apps/store.py` | Ported — software store |
| `academicscreen` | ✅ | `core/remote_controller.py` + `web/js/os.js` | Ported — academic record viewing/editing with two-panel layout, ALTER buttons per field, `window._recordData` for JS access. |
| `criminalscreen` | ✅ | `core/remote_controller.py` + `web/js/os.js` | Ported — criminal record viewing/editing with ALTER buttons. |
| `socialsecurityscreen` | ✅ | `core/remote_controller.py` + `web/js/os.js` | Ported — social security record viewing/editing with ALTER buttons. |
| `recordscreen` | ✅ | `core/remote_controller.py` + `web/js/os.js` | Ported — generic record screen infrastructure via `build_record_screen_html()`. |
| `cypherscreen` | ❌ | — | Not ported — cipher/encryption screen |
| `voiceanalysisscreen` | ❌ | — | Not ported — voice analysis UI |
| `voicephonescreen` | ❌ | — | Not ported — voice phone interface |
| `companyinfoscreen` | ❌ | — | Not ported — company information |
| `contactscreen` | ❌ | — | Not ported — contact directory |
| `useridscreen` | ❌ | — | Not ported — user ID management |
| `changegatewayscreen` | ❌ | — | Not ported — change gateway hardware |
| `nearestgatewayscreen` | ❌ | — | Not ported — find nearest gateway |
| `codecardscreen` | ❌ | — | Not ported — code card system |
| `protovisionscreen` | ❌ | — | Not ported — protovision (ARC storyline) |
| `faithscreen` | ❌ | — | Not ported — Faith storyline screen |
| `nuclearwarscreen` | ❌ | — | Not ported — nuclear war (endgame) |
| `radiotransmitterscreen` | ❌ | — | Not ported — radio transmitter |
| `dialogscreen` | ⚠️ | — | Partially ported — basic dialogs exist |
| `disconnectedscreen` | ✅ | `web/index.html` | Ported — disconnected state |
| `menuscreen` | ✅ | `web/js/os.js` (start menu) | Ported — categorized start menu |

---

## 6. World Entities (`uplink/src/world/`)

| Uplink Source File | Ported? | SB Equivalent | Status Notes |
|---|---|---|---|
| `player.cpp` | ✅ | `core/game_state.py` (PlayerState) | Ported — handle, balance, rating, known_ips, passwords |
| `agent.cpp` | ✅ | `core/npc_engine.py` | Ported — NPC agents with ratings, mission completion, arrests |
| `person.cpp` | ✅ | `core/game_state.py` (Person) | Ported — name, employer, digital footprint |
| `company` | ✅ | `core/game_state.py` (Company) | Ported — companies with stock prices |
| `connection.cpp` | ✅ | `core/connection_manager.py` | Ported — bounce chains, connection state |
| `rating.cpp` | ✅ | `core/game_state.py` | Ported — uplink rating system |
| `date.cpp` | ✅ | `core/game_state.py` (Clock) | Ported — game clock |
| `vlocation.cpp` | ✅ | `core/geodata.py` | Ported — geographic coordinates |
| `world.cpp` | ✅ | `core/game_state.py` (WorldState) | Ported — container for all world entities |
| `message.cpp` | ✅ | `core/game_state.py` (Message) | Ported — email/message system |

---

## 7. Core Systems

| Uplink System | Ported? | SB Equivalent | Status Notes |
|---|---|---|---|
| Game Loop | ✅ | `core/engine.py` | Ported — threaded tick loop with error resilience |
| Serialization | ❌ | — | Not ported — binary save/load (not needed for web version) |
| Eclipse UI Framework | ✅ | `web/js/os.js` | Replaced — high-fidelity HTML5/CSS3 VDE with minimize, snap-to-grid, retro CRT effects, hotkeys, and audio engine. |
| OpenGL View | ❌ | HTML5/CSS3 | Replaced — web rendering |
| Network (multi-monitor) | ❌ | — | Not ported — not applicable |
| Script Library | ❌ | — | Not ported — in-game scripting |
| Obituary System | ❌ | — | Not ported — player death/failure screen |
| Options | ⚠️ | — | Partially ported — speed controls, basic settings |

---

## 8. High-Value Features NOT Yet Ported

### 8.1 Plot & Story System
- **`consequencegenerator.cpp`** — Mission chaining, cause-and-effect story logic
- **`runplotsceneevent.cpp`** — Plot scene execution
- **Current SB state:** Partially ported — `core/plot_engine.py` advances Revelation Acts 1-3 and Faith Acts 1-2 automatically and triggers ARC Intro at rating >= 20. `PLOT_FAITH_ACT3` and `PLOT_ARC_ACT1..3` are defined and labelled but no code assigns them, so those arcs stop at their intro. `Revelation` / `Faith` tools and plot milestone emails/news are wired.

### 8.2 Record Systems
- **`databank.cpp`** / **`recordbank.cpp`** — Academic, criminal, medical, social security record storage and manipulation
- **Current SB state:** Mission types exist for record changes but no actual record data structures or editing logic

### 8.3 Log Modifier / Framing
- **`logmodifier.cpp`** — Modify log contents to frame other agents
- **Current SB state:** Not implemented

### 8.4 Advanced Tools
- **`voiceanalyser.cpp`** — **Ported** — `Voice_Analyser` extracts voice prints for LAN authentication bypass; `state.player.recorded_voices` stores prints per company/IP
- **`lanforce.cpp`** — **Ported** — `LAN_Force` (v1-v3) forces LAN Lock nodes to terminal; triggers monitor trace if active
- **`gatewaynuke.cpp`** — **Ported** — `nuke_gateway()` with UI trigger in Hardware app; requires Self Destruct addon
- **`revelation.cpp`** / **`revelationtracker.cpp`** — **Ported** — `Revelation` tool infects targets (disables security, purges files); `Faith` tool cleanses infections; `REVELATION_INFECTED` set tracks spread; plot progression tied to infections

### 8.5 Passive Trace / Forensics (Deep)
- **`bankrobberyevent.cpp`** — NPC bank heists with forensic investigation
- **`seizegatewayevent.cpp`** — Gateway seizure by authorities
- **Current SB state:** `bank_forensics.py` has SHA-256 transaction hashes + **ghost logs** (`is_ghost` flag); **passive trace traversal implemented** in `_tick_passive_traces()` with multi-hop bounce chain support; **Log_Deleter v4+ preserves `internal_logs`** for forensic recovery; **bank robbery timer clears** when public transfer logs wiped; **ghost logs revealed** by `Decypher` / `Log_UnDeleter`; **ghost logs displayed** in logs screen with `[FORENSIC GHOST]` badge

### 8.6 Special Screens
- Academic, Criminal, Medical, Social Security record screens
- Voice analysis interface
- Cipher/encryption screens
- Company info, contact directories
- Code card system
- Protovision/Faith/Nuclear War storyline screens

---

## 9. Features Unique to Sovereign Breach (Not in Uplink)

| Feature | Notes |
|---|---|
| Hardware Thermals & Degradation | CPU overheating, component health, PSU trips |
| CPU Core Scheduling | Multi-core GHz allocation with priority-based scheduling |
| Physical VFS Block Map | Block-based storage with fragmentation and defragmentation |
| Leaflet.js World Map | Real GIS tiles, noWrap, maxBounds, procedural server placement in 6 tech hub regions |
| App Registry System | Modular app architecture (10 apps) |
| Virtual OS with Start Menu | Uplink-style categorized start menu, draggable windows, taskbar |
| PMC Engine | Tactical combat math and interceptions (Squad-based ratings) |
| Logistics Engine | Aircraft, ships, trucks with real-time interpolation, route redirection, and security sabotage |
| Event Ripple System | Hijack → stock crash → news report chain |
| Bank Forensics with SHA-256 | Cryptographic transaction tracing |
| LAN Engine | Topology scanning, probing, spoofing |
| 267 Automated Tests | Comprehensive test suite |

---

## 10. Summary Statistics

| Category | Total Uplink Modules | Fully Ported | Partially Ported | Not Ported |
|---|---|---|---|---|
| World Generators | 10 | 6 | 1 | 3 |
| Event Scheduler | 12 | 4 | 3 | 5 |
| Computer Systems | 14 | **10** | **1** | 3 |
| Hacking Tools | 28 | **24** | 0 | **4** |
| Remote Screens | 34 | **25** | 1 | 8 |
| World Entities | 10 | 10 | 0 | 0 |
| Core Systems | 8 | **5** | 1 | 2 |
| **TOTAL** | **116** | **84 (72%)** | **7 (6%)** | **25 (22%)** |

**Test count: 591 passed, 8 skipped** (up from 562 passed after Stage 3 & 4 TDD fixes)

### Codebase Audit (April 2026)
Comprehensive audit of Phases 11-16 code found and fixed:
- **CRITICAL**: `pay_bail()` returned `bail_paid: 0` instead of actual amount — fixed by capturing value before zeroing
- **CRITICAL**: `on_game_over()` called `eel.trigger_event()` without existence check — added `hasattr` guard
- **CRITICAL**: `_complete_log_undeleter` was undefined in `core/task_engine.py` — added proper logic to restore `is_deleted` flag on logs
- **CRITICAL**: Bare `except: pass` swallowed all errors in `on_game_over()` and other UI modules — replaced with proper exception logging
- **MEDIUM**: Unnecessary `hasattr(comp, 'log_modified')` check removed
- **MEDIUM**: Misleading bail error message clarified
- **MEDIUM**: Fixed unused local variables and bad boolean comparisons (`== True` vs `is True`) across multiple test files.
- **MEDIUM**: Cleaned up the entire project removing all unused imports via `autoflake` to improve maintainability.

### Stage 1 & 2 Fixes (November 2026)
- **P0-1**: Encrypter security type (4) deployed on banks/government; Decypher tool bypasses it
- **P0-2**: Log_Deleter v4+ preserves `internal_logs` for forensic backup
- **P0-3**: Bank robbery timer clears when public transfer logs wiped (ghost logs + public logs)
- **P0-4**: Inverted trace speed formula fixed; admin password must match for 1.0x/1.6x modifiers
- **P1-1**: Modular hardware catalogs (CPU/Modem/Memory) + purchase endpoints + UI tabs
- **P1-2**: Session-scoped security bypass (persists until disconnect, not cleared by recovery)
- **P1-3**: Consolidated server self-maintenance (WorldSimulator + security_engine coordinated)
- **P1-4**: Passive trace multi-hop bounce chain traversal implemented

### Phase 1 Record-System Port (December 2026)

- **`recordbank.cpp` → `core/record_bank.py`** — Uplink's record ACCESS semantics
  (query grammar `field <op> value` with `= ! + -`, `" ; "` AND-joined conditions, absent
  field never matches, named accessors by name / name+password / account number, sorted
  insert, system-account skip). Thin adapter over the existing `list[Record]`; wired into
  mission verification and record alteration. 26 tests.
- **`numbergenerator.cpp` → `core/number_generator.py`** — the file holds only RNG
  primitives; the concrete formats were ported from their call sites (SSN, phone, DOB with
  Uplink's 2010 epoch, per-bank account allocator). 65 tests + a wiring contract.
  `world_generator` and `finance_engine.open_account` now emit those formats — the old
  inline SSN/DOB (hyphenated, 2026 epoch) appear nowhere in the C++.
- **Record screens** — dossier photos are a local deterministic identicon (no CDN), the
  record list reaches the client through the payload's `recordbank` (an injected
  `<script>` never executes under `innerHTML`), and the unreachable second renderer plus a
  caller-less `_render_record_bank` were deleted.
- **Mission briefs match the data** — record missions now QUERY a precondition through
  `RecordBank.get_all` (as `missiongenerator.cpp` does) instead of naming a random record
  with a canned "from" value; the mission-count contract is preserved by feeding the same
  candidate function into the feasibility scan.
- **Identity keys are unique** — person names (27/50 worlds had a duplicate) and company
  names both got uniqueness guards, because records and mission targets are addressed by
  name.
- **`logmodifier.cpp`** — the tool already existed (the old "§8.3 Not implemented" note was
  stale); log TYPE, CREATE MODE and the optional undetectable internal-log mirror were
  added from the C++.
- **Field census** — `docs/RECORD_FIELD_MAP.md` reconciles the record model with
  `databank.cpp`/`recordbank.cpp`; `docs/RECORD_UI_PARITY.md` audits screen behaviour.

### Stage 3 & 4 Fixes (November 2026)
- **P1-5**: Forensic ghost-log exposure — `Decypher`/`Log_UnDeleter` reveal `is_ghost` logs; `[FORENSIC GHOST]` badge in logs screen
- **P2-4**: Gateway Nuke UI trigger — `GATEWAY NUKE` button in Hardware app; double-confirmation; requires Self Destruct addon
- **P2-5**: Plot Engine multi-act progression — Revelation Acts 1-3, Faith Acts 1-2, ARC Intro; `Revelation`/`Faith` tools (100k credits); `REVELATION_INFECTED` tracking
- **P2-6**: HUD Telemetry — Suspicion level, Neuromancer alignment, Bank Robbery countdown, Passive Traces count in top HUD
- **P2-2**: LAN_Force tool (v1-v3) — Forces LAN Lock nodes to terminal; triggers monitor trace if active
- **P2-3**: Voice_Analyser — Extracts voice prints per company/IP for LAN auth bypass
- **P2-6**: Kinetic Ballistics + Logistics UI — `KineticEngine` (gravity drop, wind drift, MOA); `PMCEngine.kinetic`; Logistics app with PMC intercept panel, ballistic calculator, squad selection, range/wind input, MOA elevation/windage, execute intercept
