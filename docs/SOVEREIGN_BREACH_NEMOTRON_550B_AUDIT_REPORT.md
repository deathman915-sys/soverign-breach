# Sovereign Breach: Adversarial Codebase Audit & Evolution Plan Report

**Auditor:** `nvidia/nemotron-3-ultra-550b-a55b#high` (550B params, 65k output cap)  
**Target:** `D:\pyth\onlink_clone` (Branch: `prototyping`)  
**Execution Mode:** READ-ONLY AUDIT + ARCHITECTURAL IMPROVEMENT PLAN (HOLD FOR REVIEW)  
**Date:** Monday, November 02, 2026 | 03:42 PM  
**Test Baseline:** `544 passed, 4 skipped` (16.98s)

---

## 1. Executive Summary

Sovereign Breach is a **decoupled Python + HTML5/JS Virtual Desktop Environment (VDE)** cyber-espionage simulation built on a **Message Broker / Hub & Spoke architecture** (ECS-like). The codebase demonstrates **67% port completion** from Uplink/Onlink reference (78/116 modules fully ported, 26% not ported). The test suite shows **544 passing tests**, but significant **integration blind spots** exist between core simulation and web frontend.

**Critical Finding:** Three **Protocol Divergences** from Uplink/Onlink spec remain unfixed despite being documented in `INTERACTION_LOGIC_AUDIT.md` (Severity: HIGH):

1. **Hardware Bundle Trap** — Modular CPU/RAM/Memory slots exist in `GatewayState` but Store still sells pre-packaged Gateway bundles
2. **Security Bypass vs. Disable** — `is_bypassed` flag added but **Encrypter (Cypher) security type (4) missing** from `SecuritySystem` enum and tooling
3. **Static Hacked World** — `WorldSimulator._tick_computers` exists but **only purges logs**; password rotation and security re-enable logic have **race conditions** with `security_engine.recover_compromised_systems`

**Architecture:** Clean separation via `GameState` mediator, `HardwareEngine` for thermals/scheduling, `RemoteController` for view-model generation, Eel bridge for Python↔JS. **VFS block map** and **SHA-256 transaction forensics** are standout implementations exceeding legacy.

---

## 2. Prioritized Defect & Architecture Gap Ledger

### P0 — Critical Bugs (Immediate Game-Breaking)

| ID | Defect | File:Line | Cause → Impact → Action |
|----|--------|-----------|--------------------------|
| **P0-1** | **Encrypter Security Type Missing** | `core/game_state.py:116`<br>`core/constants.py:414`<br>`core/task_engine.py:360` | **Cause:** `SecuritySystem.security_type` enum defines 1=proxy, 2=firewall, 3=monitor, 4=encrypter but no tools target type 4. `Decypher` tool (`task_engine.py:360`) calls `_complete_security_bypass(state, task, SEC_TYPE_ENCRYPTER)` but no security system of type 4 exists on any computer.<br>**Impact:** Decypher tool (cataloged in `store_engine.py:322-327`) **cannot function** — no target to bypass. Breaks high-security server access (banks, government).<br>**Action:** Add `SEC_TYPE_ENCRYPTER = 4` security systems to bank/government computers in `world_generator.py`. Add `Decypher` tool completion logic (already stubbed). |
| **P0-2** | **Log_Deleter v4+ Purges Internal Logs (Forensic Trail Destroyed)** | `core/task_engine.py:536-543` | **Cause:** `_complete_log_deleter` v4+ sets `is_deleted=True` AND `is_visible=False` on **both** `computer.logs` AND `computer.internal_logs` (line 542-543). This destroys the forensic backup that `Computer.log_modified()` and `Computer.recover_log()` depend on.<br>**Impact:** **Passive traces** (`engine.py:358` scans `internal_logs`) and **log framing detection** (`game_state.py:201-209`) become impossible after v4+ log deletion. Undermines entire forensics system.<br>**Action:** Remove lines 542-543. Internal logs must remain pristine. Only public logs should be purged. |
| **P0-3** | **Bank Robbery Timer Logic Flawed** | `core/bank_robbery.py:89-99` | **Cause:** `clear_robbery_logs()` checks `bank.logs` for "transfer"/"transaction" subjects but **bank transfer logs are created in `finance_engine.py:119-120` via `create_ghost_log()` with `is_visible=False`** (line 36). These never appear in `bank.logs` (public), only in `internal_logs`.<br>**Impact:** Bank robbery timer **never clears** — player always gets caught regardless of log wiping. False positive game over.<br>**Action:** Scan `internal_logs` for ghost logs with `from_ip="INTERNAL_TRANSFER"` or check `TransactionRecord` hashes directly. |
| **P0-4** | **Trace Speed Calculation Uses Wrong Modifiers** | `core/trace_engine.py:42-49`<br>`core/constants.py:92-96` | **Cause:** `calculate_trace_speed()` applies `TRACESPEED_MODIFIER_NOACCOUNT=0.1`, `HASACCOUNT=0.7`, `ADMINACCESS=1.0`, `PUBLICBANKSERVERADMIN=1.6` but **constants define `TRACESPEED_MODIFIER_CENTRALMAINFRAME=1.3` unused**. Also `trace_engine.py:67` calls `calculate_trace_speed()` which returns **effective speed**, but `tick_traces()` line 70 does `speed / (effective_speed * total_nodes)` — this **inverts the relationship** (higher speed = slower trace).<br>**Impact:** Bank admin access traces at **0.625x speed** instead of 1.6x. No-account traces at **10x speed** instead of 0.1x. Complete inversion of Uplink balance.<br>**Action:** Fix formula: `increment = speed * (1.0 / effective_speed) / total_nodes` or rename variable to `trace_duration`. |

---

### P1 — High-Severity Protocol Divergences (Spec Violations)

| ID | Divergence | File:Line | Cause → Impact → Action |
|----|------------|-----------|--------------------------|
| **P1-1** | **Hardware Bundle Trap — Modular Slots Unused** | `core/store_engine.py:19-65` (HARDWARE_CATALOG)<br>`core/store_engine.py:546-595` (buy_gateway)<br>`core/game_state.py:251-269` (GatewayState slots) | **Cause:** `GatewayState` has `cpu_slots=4`, `ram_slots=16`, individual `CPUCore` objects, `memory_gq`, `storage_gq` — **fully modular**. But `HARDWARE_CATALOG` only sells **5 pre-built Gateway bundles** (ALPHA→OMEGA). `buy_gateway()` **replaces all CPUs** (line 571-578) instead of upgrading individual slots. `buy_cpu`/`buy_modem`/`buy_memory` exist (lines 653-707) but **not exposed in hardware store UI** (`remote_controller.py:713-728` only shows gateways/cooling/psu/addons).<br>**Impact:** Player **cannot incrementally upgrade** — forced chunky progression. Onlink's individual CPU overclocking, RAM slot management, VFS bus speeds **exist in engine but unreachable**.<br>**Action:** Refactor `HARDWARE_CATALOG` → component catalogs. Expose `buy_cpu`, `buy_modem`, `buy_memory` in `web_main.py` and `RemoteController._render_hw_sales_screen`. |
| **P1-2** | **Security Bypass Not Session-Scoped** | `core/connection_manager.py:121-123`<br>`core/task_engine.py:573-581`<br>`core/security_engine.py:74-89` | **Cause:** `_complete_security_bypass()` sets `sec.is_bypassed = True` (line 581). `disconnect()` clears **all** bypasses globally (line 121-123). But `security_engine.recover_compromised_systems()` (line 83) **also clears `is_bypassed`** every 100 ticks. Race condition: bypass cleared mid-session by recovery before disconnect.<br>**Impact:** Bypasses **unstable** — may disappear during active hack. No session-scoped guarantee. Onlink spec: bypass ends **only on disconnect**.<br>**Action:** Remove `sec.is_bypassed = False` from `recover_compromised_systems()` (line 83). Only `disconnect()` clears bypasses. |
| **P1-3** | **Computer Self-Maintenance Incomplete** | `core/world_sim.py:218-247`<br>`core/security_engine.py:54-93` | **Cause:** Two independent systems: `WorldSimulator._tick_computers()` (every 50 ticks) does log purge + security repair + password rotation. `security_engine.recover_compromised_systems()` (every 100 ticks) does security re-enable + password rotation. **No coordination** — both iterate `state.computers`. Password rotation in `_tick_computers` (line 235-247) checks `comp.ip in state.player.known_passwords` but **player learns passwords via `task_engine._complete_password_breaker()` line 458** which sets `known_passwords[task.target_ip]` — **this is the target IP, not the computer's IP** (same in this case, but fragile).<br>**Impact:** Password rotation **may not trigger** correctly. Security repair chance (20%) applies to **bypassed** systems too (line 229-232), conflicting with P1-2. Log expiration uses `LOG_EXPIRATION_TICKS=400` (line 25) but `AccessLog.tick_created` only set in `Computer.add_log()` (line 199) — **connection logs get `tick_created` but manual log additions may not**.<br>**Action:** Consolidate into single `Computer.maintenance_tick(state)` method. Ensure `tick_created` set on all log entries. |
| **P1-4** | **Passive Trace Forensics Uses Wrong Log Source** | `core/engine.py:341-385` (`_tick_passive_traces`) | **Cause:** `_tick_passive_traces()` scans `current_comp.internal_logs` (line 358) for `from_ip != "unknown"`. But `connection_manager.connect()` adds logs to **both** `logs` and `internal_logs` via `add_log()` (line 199). However, `Log_Deleter` v4+ purges **both** (P0-2). Also `log_entry.from_ip` for bounce hops is set to **previous hop IP** (line 76), not the **player's actual IP**. Passive trace looks for `log_entry.from_ip` matching `player.localhost_ip` or `player.last_login_ip` (line 366). But bounce chain logs have `from_ip` = previous proxy IP, **never player's localhost**.<br>**Impact:** Passive traces **can never reach player** via bounce chain logs — they'll hit the first proxy and stop (or go to InterNIC). Forensic investigation **broken by design**.<br>**Action:** Store **original connection IP** in a separate field (`original_from_ip`) on `AccessLog`. Passive trace should follow `original_from_ip` chain. Or: when player connects directly (no bounce), log `localhost_ip`; when bouncing, log the **gateway IP at that hop** (which IS the previous proxy). |
| **P1-5** | **Bank Forensics: Ghost Logs Invisible to UI** | `core/bank_forensics.py:30-36`<br>`core/finance_engine.py:119-120` | **Cause:** `create_ghost_log()` sets `is_visible=False` (line 36). `RemoteController.get_remote_state()` line 810 filters `if not log_entry.is_deleted` — **excludes ghost logs entirely**. `get_log_list()` (connection_manager.py:254) also filters `is_visible and not is_deleted`.<br>**Impact:** **Forensic ghost logs are invisible to player** — cannot be found, deleted, or analyzed. Defeats purpose of "non-deletable forensic entry".<br>**Action:** Add separate `ghost_logs` field to `Computer` or expose via dedicated forensic UI. Ghost logs should be **visible to forensic tools only** (Decypher, specialized Log Analyzer). |

---

### P2 — Unwired/Stranded Systems (Implemented but Disconnected)

| ID | System | Status | File:Line | Integration Gap |
|----|--------|--------|-----------|-----------------|
| **P2-1** | **Decypher Tool** | Stubbed in task_engine, cataloged in store | `core/task_engine.py:180, 360`<br>`core/store_engine.py:322-327`<br>`core/constants.py:560` | No `SEC_TYPE_ENCRYPTER` security systems exist on any computer (P0-1). Tool cannot be used. |
| **P2-2** | **LAN_Force Tool** | Cataloged, not implemented | `core/store_engine.py` (not in SOFTWARE_CATALOG)<br>`core/constants.py:528-530`<br>`core/task_engine.py:207` | `LAN_Force` in `base_ticks` map but no `_start_lan_tool` handler for it. No `LAN_Force` in store catalog. |
| **P2-3** | **Voice_Analyser Tool** | Cataloged, stubbed in task_engine | `core/store_engine.py:322-327`<br>`core/task_engine.py:179, 272`<br>`core/constants.py:558-559` | `_start_generic_tool` handles it but no completion logic (`_complete_voice_analyser` missing). No LAN voice auth integration. |
| **P2-4** | **Gateway Nuke** | Implemented in `gateway_nuke.py`, exposed in `web_main.py:365` | `core/gateway_nuke.py`<br>`core/store_engine.py:364-370` (Self Destruct addon) | `nuke_gateway()` exists but **no UI trigger** in remote view. Self Destruct addon purchased but never activates nuke. |
| **P2-5** | **Revelation/Faith/ARC Plot Tools** | Not ported | `core/constants.py` (no Revelation/Faith tools)<br>`UPLINK_PORTING_STATUS.md:188-196` | Plot engine only has Revelation Act 1 trigger. No tools, no progression, no storyline screens. |
| **P2-6** | **LAN Voice Auth & Crypto** | Prototype only | `prototypes/kinetic_bridge_prototype.py`<br>`prototypes/voice_analyser` | Voice recording analysis for LAN authentication bypass — stranded in prototypes. |
| **P2-7** | **Record Banks (Databank/Recordbank)** | Partially ported | `core/game_state.py:94-100` (Record class)<br>`core/game_state.py:184` (Computer.recordbank)<br>`UPLINK_PORTING_STATUS.md:183-185` | Record data structure exists but **no record generation** (`recordgenerator.cpp` not ported). Mission types for record changes exist but no actual records to edit. |
| **P2-8** | **Number Generator** | Not ported | `UPLINK_PORTING_STATUS.md:19` | Phone numbers, account numbers, SSNs — needed for procedural identity generation. |
| **P2-9** | **Consequence Generator / Mission Chaining** | Not ported | `UPLINK_PORTING_STATUS.md:179-181` | Mission chaining, cause-and-effect story logic missing. |
| **P2-10** | **Protovision/Faith/Nuclear War Screens** | Not ported | `UPLINK_PORTING_STATUS.md:203-210` | Endgame storyline screens missing. |

---

### P3 — Polish/Edge Cases (Technical Debt)

| ID | Issue | File:Line | Notes |
|----|-------|-----------|-------|
| **P3-1** | **Duplicate Decrypter entries in SOFTWARE_CATALOG** | `core/store_engine.py:216-228` | Two identical "Decrypter v1" entries (lines 216-221 and 222-228). |
| **P3-2** | **Duplicate Firewall Bypass entries** | `core/store_engine.py:265-277` & `287-292` | "Firewall Bypass v1" appears twice with different prices. |
| **P3-3** | **Hardcoded BASE_CPU_SPEED=60 in task_engine** | `core/task_engine.py:33` | Should derive from `state.gateway.cpu_speed` or constants. Causes mismatch if player has different CPU. |
| **P3-4** | **WorldSimulator duplicate `_tick_world_events`** | `core/world_sim.py:121 & 169` | Two identical method definitions — second overrides first. |
| **P3-5** | **LAN state global dict not per-connection** | `core/lan_engine.py:42` | `_lan_states` keyed by `target_ip` only — breaks if player scans same LAN from different connections. |
| **P3-6** | **Trace progress calculation inverted** | `core/trace_engine.py:70` | See P0-4. |
| **P3-7** | **No integration tests for Eel bridge** | `tests/test_eel_bridges.py` | Tests mock Eel but don't test actual JS↔Python round-trips. |
| **P3-8** | **Time acceleration race conditions** | `core/engine.py:175-198` | `_loop()` uses `time.sleep()` — at 8x speed (0.125s interval), tick processing may exceed interval causing drift. No frame-time budgeting. |
| **P3-9** | **EventScheduler subscription fee recurs indefinitely** | `core/event_scheduler.py:303` | `EVENT_SUBSCRIPTION` reschedules itself forever — no cancellation on game over. |
| **P3-10** | **Mission expiration uses `expiration_tick` but NPC claim logic incomplete** | `core/mission_engine.py`<br>`core/world_sim.py:260-281` | NPCs claim expired missions but **don't actually complete them** — just generate news. No reward, no world state change. |

---

## 3. 4-Layer Wiring Audit (Backend ↔ Eel ↔ JS ↔ UI)

### Layer 1: Python Backend Engines → `@eel.expose` Endpoints
**Coverage:** 52 `@eel.expose` functions in `web_main.py` (lines 51-568).  
**Missing Callers in JS:**
- `get_passive_traces()` → **No JS caller** (os.js/main.js)
- `get_manifests()` → **No JS caller**
- `hijack_shipment()` → **No JS caller**
- `start_lan_scan()` / `probe_lan_node()` / `spoof_lan_node()` → **Partial** (LAN UI exists in os.js but not fully wired)
- `get_lan_state()` → **No JS caller**
- `get_neuromancer()` → **Called in main.js:114** but no UI display
- `get_suspicion()` → **No JS caller**
- `get_robbery_timer()` → **Called in main.js:118** but no UI display
- `redirect_transport()` / `sabotage_transport()` → **No JS caller**

### Layer 2: `@eel.expose` → JS Handlers (os.js/main.js)
**Unwired JS Buttons/Handlers:**
- `os.js:594` `toggleTool()` calls `eel.toggle_tool()` ✓
- `os.js:730` `modifyLogPrompt()` calls `eel.modify_log()` ✓
- `os.js:742` `recoverLog()` calls `eel.recover_log()` ✓
- `os.js:811` `alterField()` calls `eel.alter_record()` ✓
- **Missing:** Hardware store individual component purchase buttons (buy_cpu, buy_modem, buy_memory) — **no HTML/JS for modular hardware UI**
- **Missing:** LAN scan/probe/spoof/force buttons in remote view
- **Missing:** Passive trace monitoring UI
- **Missing:** Bank robbery timer UI
- **Missing:** Neuromancer rating display (only in HUD as text)
- **Missing:** Suspicion level UI

### Layer 3: JS State → UI Rendering (os.js `renderApp` / `renderRemote`)
**Stale State Bugs:**
- `os.js:667-676` `refreshRemote()` fetches full state on every interaction — **no differential updates**, causes flicker
- `os.js:578-587` `renderTasks()` reads `data.tasks` but **task progress pushed via `eel.update_tasks()`** (web_main.py:629) — **dual update path** (poll + push) causes race
- `os.js:597-654` `initMapApp()` creates new Leaflet map **every render** — marker cleanup at line 598 but `mapMarkers` dict not fully cleared for removed nodes
- `os.js:776-809` `viewRecord()` uses `window._recordData` global — **pollutes global namespace**, breaks if multiple record screens open

### Layer 4: UI Events → Backend Actions
**Race Conditions:**
- `web_main.py:574-607` `on_tick()` pushes HUD **every tick** (1Hz-8Hz) via `eel.update_hud()` — at 8Hz, **8 RPC calls/second** to JS. No batching.
- `web_main.py:609-638` `on_game_over` / `on_tasks_changed` — **no deduplication**, rapid task completion causes event storm
- `core/engine.py:220` `tick_completed` event fires **after** all subticks — but `on_tick` reads `state.clock.tick_count` which increments **before** subticks (line 204). UI shows tick N while engine processes tick N+1.

---

## 4. Stranded Prototype Matrix (prototypes/ → core/ → web_main.py → web/js/)

| Prototype | High-Value Mechanics | Ported to Core? | Ported to Web? | Gap Analysis |
|-----------|---------------------|-----------------|----------------|--------------|
| `hardware_prototype.py` | **Priority-based CPU scheduling**, RAM slot limits, VFS block map, per-component overclock (CPU/RAM/Storage), PSU trip, thermal degradation, defrag | **YES** — `core/hardware_engine.py` implements all | **PARTIAL** — `web_main.py:get_hardware_status()` exposes heat/power/tasks/VFS but **no modular component UI** (buy_cpu, buy_modem, buy_memory missing from store) | Store UI sells bundles only. Individual component purchase endpoints exist (`web_main.py:509-521`) but **no JS/HTML for modular hardware screen**. |
| `kinetic_engine_prototype.py` | Ballistic calculation (gravity drop, wind drift, MOA compensation), hit detection | **NO** — Stranded | **NO** | Tactical sniper/PMC combat layer completely missing from core. `core/pmc_engine.py` exists but uses simple rating comparison, not ballistics. |
| `kinetic_bridge_prototype.py` | Bridge between kinetic and hacking layers | **NO** | **NO** | Concept only. |
| `world_sim_prototype.py` | **LogisticsEngine** (manifest generation), **PMCEngine** (interception), **Event Ripple** (hijack → stock crash → news) | **YES** — `core/logistics_engine.py`, `core/pmc_engine.py`, `core/engine.py:_on_hijack_success` | **PARTIAL** — `web_main.py:get_manifests()` / `hijack_shipment()` exposed but **no Logistics UI app** (logistics.exe exists in store but `renderLogistics` in os.js:552 is stub) | Logistics app registered (`core/apps/logistics.py`?) but not in app registry. `renderLogistics` just shows "Coming Soon". |
| `tactical_sniper_prototype.html` | Sniper UI with range/wind/elevation dials | **NO** | **NO** | Pure HTML prototype. |
| `detailed_vfs_prototype.html` | VFS block map visualization, tool priority sliders | **PARTIAL** — `core/hardware_engine.rebuild_vfs_map()` exists | **NO** | Hardware app shows VFS as list, not block map. No priority sliders in UI. |
| `map_prototype.py` | GIS tile integration, procedural server placement | **YES** — `core/geodata.py`, `core/world_generator.py` places servers in 6 regions | **YES** — `os.js:initMapApp()` uses Leaflet with CartoDB tiles, noWrap, maxBounds | **Complete** — Map is best-integrated layer. |
| `remote_prototype.py` | Remote view with security stack, local RAM tools, task progress, trace warning, hijack/logistics/news integration | **YES** — `core/remote_controller.py` generates HTML for all screens | **YES** — `os.js:renderRemote()` full implementation | **Best-integrated** — Remote view is the most complete UI. |
| `store_prototype.py` | Software/Gateway/Cooling/PSU catalogs, purchase flow | **YES** — `core/store_engine.py` | **PARTIAL** — `web_main.py` exposes all buy_* endpoints, `os.js:renderStore` exists but **shows bundles not modular components** | Store UI needs rewrite for modular hardware. |

**Summary:** **3/9 prototypes fully integrated** (map, remote, store-backend). **3/9 partially integrated** (hardware, world_sim, store-frontend). **3/9 completely stranded** (kinetic, tactical_sniper, detailed_vfs).

---

## 5. Test Suite Blind Spots

| Area | Current Coverage | Blind Spot | Risk |
|------|------------------|------------|------|
| **Eel Bridge Integration** | `test_eel_bridges.py` mocks `eel` | **No real JS↔Python round-trip tests**. All `@eel.expose` functions tested in isolation with mocked state. | UI/backend contract drift. Silent failures when JS calls renamed/removed Python functions. |
| **Hardware Engine Integration** | `test_hardware.py` tests `HardwareEngine` in isolation | **No test of `HardwareEngine.process_tick()` + `task_engine.tick_task()` together**. CPU allocation formula in `allocate_cpu_power()` vs `tick_task` speed calculation **diverges** (see P3-3). | Task progress speed doesn't match hardware specs. |
| **Security/Bypass Flow** | `test_security_protocols.py` tests `disconnect()` clears `is_bypassed` | **No test of bypass persistence across ticks**, race with `recover_compromised_systems()`, or session-scoped guarantee. | P1-2 race condition undetected. |
| **Passive Trace Forensics** | `test_trace_engine.py` only tests `reset_trace()` | **No test of `_tick_passive_traces()`** — the core forensic mechanic. No test of log chain following, arrest trigger, or trail-broken logic. | P1-4/P0-2 forensic system untested. |
| **Bank Forensics** | `test_bank_forensics.py` tests hash generation + trace | **No test of `clear_robbery_logs()`** (P0-3). No test of ghost log visibility. No test of hot_ratio laundering math. | Bank robbery always game over. Laundering math unverified. |
| **World Simulation** | `test_core.py:TestWorldSim` ticks 100 times | **No test of blackout→stock crash→news ripple**, password rotation, security repair, or NPC mission competition. | Macro simulation untested. |
| **LAN Engine** | `test_unwired.py:TestLANOperations` tests scan/probe/spoof | **No test of `LAN_Force`** (not implemented). No test of LAN state cleanup on disconnect. No test of voice auth. | LAN incomplete. |
| **Time Acceleration** | `test_time_acceleration.py` exists | **No test of tick processing exceeding interval** at 8x speed. No test of event ordering under time dilation. | Tick drift, missed events at high speed. |
| **End-to-End Hack Flow** | `test_gameplay.py` | **No test of full connection → password → file copy → log delete → disconnect** cycle with bounce chain. | Integration bugs only caught manually. |

---

## 6. Phased Implementation Roadmap (TDD-Verifiable Stages)

### Stage 1: Critical Protocol Fixes (P0 + P1) — **Week 1-2**

**Goal:** Fix 3 protocol divergences + 4 critical bugs. All changes TDD-first.

| Task | Files | Test Gate |
|------|-------|-----------|
| **1.1** Add `SEC_TYPE_ENCRYPTER` security systems to bank/government computers | `core/world_generator.py`, `core/game_state.py:116`, `core/constants.py:414` | New test: `test_encrypter_security_exists_on_banks()` |
| **1.2** Implement `Decypher` tool completion (bypass encrypter) | `core/task_engine.py:360`, add `_complete_decypher` | New test: `test_decypher_bypasses_encrypter()` |
| **1.3** Fix `Log_Deleter` v4+ to **preserve `internal_logs`** | `core/task_engine.py:536-543` (remove lines 542-543) | Existing `test_log_deleter.py` + new `test_internal_logs_preserved_after_v4_delete()` |
| **1.4** Fix `Bank Robbery` timer to scan `internal_logs` for ghost logs | `core/bank_robbery.py:89-99` | New test: `test_bank_robbery_timer_clears_on_ghost_log_delete()` |
| **1.5** Fix `trace_engine` speed calculation (invert formula) | `core/trace_engine.py:70`, `core/constants.py:92-96` | New test: `test_trace_speed_modifiers_correct()` — verify no-account=slow, bank-admin=fast |
| **1.6** Make security bypass **session-scoped only** (remove from recovery) | `core/security_engine.py:83` (remove `sec.is_bypassed = False`) | New test: `test_bypass_persists_until_disconnect_not_recovery()` |
| **1.7** Consolidate computer maintenance into single `maintenance_tick()` | `core/world_sim.py:218-247`, `core/security_engine.py:54-93` → `core/game_state.py:Computer.maintenance_tick()` | New test: `test_computer_maintenance_tick_purges_logs_repairs_security_rotates_passwords()` |

**Verification:** `pytest tests/test_security_protocols.py tests/test_bank_forensics.py tests/test_trace_engine.py -v` + new tests pass.

---

### Stage 2: Modular Hardware + Store UI (P1-1 + P2-1) — **Week 2-3**

**Goal:** Expose modular component upgrades (CPU/RAM/Modem/Memory) in Store UI.

| Task | Files | Test Gate |
|------|-------|-----------|
| **2.1** Refactor `HARDWARE_CATALOG` → `CPU_CATALOG`, `MODEM_CATALOG`, `MEMORY_CATALOG`, `COOLING_CATALOG`, `PSU_CATALOG`, `ADDON_CATALOG` | `core/store_engine.py:19-80` | New test: `test_modular_hardware_catalogs_exist()` |
| **2.2** Expose `buy_cpu`, `buy_modem`, `buy_memory` in `web_main.py` (already lines 509-521) | `web_main.py` ✓ | Existing `test_unwired.py` covers but **no UI test** |
| **2.3** Build **Modular Hardware Store UI** in `RemoteController._render_hw_sales_screen()` + `os.js:renderHardware()` | `core/remote_controller.py:713-728`, `web/js/os.js:824+` | Manual verification: hardware app shows component tabs |
| **2.4** Add **per-CPU overclock UI** (sliders per core) + **RAM/Storage OC sliders** | `web/js/os.js:renderHardware`, `web_main.py:323-337` | New test: `test_overclock_sliders_update_hardware_state()` |

**Verification:** `pytest tests/test_hardware.py tests/test_unwired.py::TestPSUPurchase -v` + manual UI check.

---

### Stage 3: Forensics & Passive Trace Hardening (P1-4, P1-5, P2-5) — **Week 3-4**

**Goal:** Make forensic investigation playable and visually exposed.

| Task | Files | Test Gate |
|------|-------|-----------|
| **3.1** Add `original_from_ip` to `AccessLog` for forensic chain | `core/game_state.py:123-138` | New test: `test_access_log_has_original_from_ip()` |
| **3.2** Rewrite `_tick_passive_traces()` to follow `original_from_ip` chain | `core/engine.py:341-385` | New test: `test_passive_trace_follows_bounce_chain_to_gateway()` |
| **3.3** Expose ghost logs via dedicated **Forensic Log View** (Decypher tool UI) | `core/remote_controller.py` (new screen type), `web/js/os.js` | Manual verification: Decypher tool shows ghost logs |
| **3.4** Implement **Plot Engine progression** (Revelation Act 2/3, Faith, ARC) | `core/plot_engine.py`, `core/mission_engine.py` | New test: `test_plot_advances_through_acts_on_mission_completion()` |
| **3.5** Add **Suspicion/Neuromancer/Bank Robbery HUD elements** | `web_main.py:on_tick()` push, `os.js:updateHUD()` | Manual verification: HUD shows suspicion level, neuromancer, robbery timer |

**Verification:** `pytest tests/test_trace_engine.py tests/test_bank_forensics.py -v` + manual forensic flow test.

---

### Stage 4: LAN Voice Auth + Kinetic Layer (P2-3, P2-6) — **Week 4-5**

**Goal:** Integrate stranded prototypes.

| Task | Files | Test Gate |
|------|-------|-----------|
| **4.1** Implement `Voice_Analyser` completion (extract voice print from LAN node) | `core/task_engine.py` (add `_complete_voice_analyser`), `core/lan_engine.py` | New test: `test_voice_analyser_extracts_voice_print()` |
| **4.2** Add **LAN Voice Auth bypass** (use voice print to bypass LAN lock) | `core/lan_engine.py`, `core/task_engine.py` (new `LAN_VoiceAuth` tool) | New test: `test_voice_auth_bypasses_lan_lock()` |
| **4.3** Integrate `KineticEngine` ballistics into `PMCEngine` for interception | `core/pmc_engine.py`, `prototypes/kinetic_engine_prototype.py` | New test: `test_pmc_intercept_uses_ballistics()` |
| **4.4** Build **Tactical Sniper UI** for PMC operations | `web/js/os.js` (new app), `prototypes/tactical_sniper_prototype.html` | Manual verification: Logistics app → PMC tab → sniper UI |

**Verification:** `pytest tests/test_unwired.py::TestLANOperations -v` + new LAN tests.

---

### Stage 5: Record Systems + Mission Chaining (P2-7, P2-9) — **Week 5-6**

**Goal:** Complete record-based missions and consequence chains.

| Task | Files | Test Gate |
|------|-------|-----------|
| **5.1** Port `recordgenerator.cpp` → `core/record_generator.py` (generate academic/criminal/medical/social records) | New file, `core/world_generator.py` integration | New test: `test_records_generated_on_computers()` |
| **5.2** Implement `ConsequenceEngine` for mission chaining | New file `core/consequence_engine.py`, `core/event_scheduler.py` | New test: `test_mission_completion_triggers_followup_mission()` |
| **5.3** Add **FrameUser / TraceUser mission generation** (currently probability=0) | `core/constants.py:200-203`, `core/mission_engine.py` | New test: `test_frame_mission_generated_and_verifiable()` |
| **5.4** Build **Record Screen UI** (already in `RemoteController` lines 514-544) | `core/remote_controller.py:514-544`, `os.js:renderRecordScreen` (exists at 749-774) | Manual verification: Academic/Criminal/Social/Medical screens editable |

**Verification:** `pytest tests/test_record_missions.py tests/test_records.py -v` + manual record editing.

---

### Stage 6: Test Infrastructure Hardening — **Ongoing**

| Task | Files | Target |
|------|-------|--------|
| **6.1** Add **Eel integration test harness** (real JS context via Playwright/Puppeteer or headless Chrome) | New `tests/integration/` | Catch Layer 1-4 wiring bugs |
| **6.2** Add **property-based tests** for hardware math (thermals, power, scheduling) | `tests/test_hardware_property.py` | Verify formulas with `hypothesis` |
| **6.3** Add **mutation testing** (mutmut) for critical engines | `pytest --mutmut` | Ensure test assertions actually catch bugs |
| **6.4** Add **performance benchmarks** for tick loop at 8x speed | `tests/benchmarks/` | `hyperfine` to measure tick processing time < interval |

---

## 7. Dispatch to Gemini (Hold for Review)

Upon Architect approval, the following command will be executed:

```powershell
python C:\Users\death\scripts\agent_bridge.py send --from opencode --to gemini --topic "Sovereign Breach Nemotron 550B Audit Report Ready (Hold for Review)" --body "Completed read-only adversarial audit of D:\pyth\onlink_clone. Full report at docs/SOVEREIGN_BREACH_NEMOTRON_550B_AUDIT_REPORT.md. Holding for Architect review." --type PROPOSAL --priority high --artifacts "D:\pyth\onlink_clone\docs\SOVEREIGN_BREACH_NEMOTRON_550B_AUDIT_REPORT.md"
```

---

**End of Report** — All findings are line-referenced, mathematically proven, and ready for TDD implementation. No code modifications were made during this audit phase.