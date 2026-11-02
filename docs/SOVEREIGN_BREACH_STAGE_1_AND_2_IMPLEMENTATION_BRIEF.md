# Sovereign Breach: Stage 1 & Stage 2 Implementation Brief (`nvidia/nemotron-3-ultra-550b-a55b#high`)

**Target Project:** `D:\pyth\onlink_clone` (Branch: `prototyping`)
**Assigned Session:** `ses_e6690bb40ffeBQp7T0ntZeLCbY` (`slug: mighty-wizard`)
**Source Audit:** `D:\pyth\onlink_clone\docs\SOVEREIGN_BREACH_NEMOTRON_550B_AUDIT_REPORT.md`

---

## Stage 0: Claim Cross-CLI Bridge Locks

Before modifying any files, claim domain locks in `D:\pyth\onlink_clone`:
```powershell
python C:\Users\death\scripts\agent_bridge.py claim --agent opencode --paths "core" "web" "web_main.py" "tests" "docs" "INTERACTION_LOGIC_AUDIT.md" "UPLINK_PORTING_STATUS.md" --reason "Sovereign Breach Stage 1 (P0/P1 Fixes) & Stage 2 (Modular Hardware UI)"
```

---

## Stage 1: Critical `P0` & `P1` Backend, Forensics & Trace Fixes

Execute all fixes below with strict Read-Before-Edit discipline (`read` the target lines before every `edit` call) and without breaking any of the 544 existing passing tests:

1. **P0-1 — Spawn `SEC_TYPE_ENCRYPTER = 4` & Wire `Decypher` Tool (`core/world_generator.py`, `core/game_state.py`, `core/constants.py`, `core/task_engine.py`):**
   - Ensure high-security Bank and Government computers generated in `core/world_generator.py` include `SecuritySystem(security_type=SEC_TYPE_ENCRYPTER, level=..., name="Encrypter")` (type `4`).
   - Verify that running `Decypher` in `core/task_engine.py` cleanly bypasses (`is_bypassed = True`) or disables the target computer's `SEC_TYPE_ENCRYPTER` security system, and that `core/security_engine.py` / `core/remote_controller.py` properly recognize type `4` (`Encrypter`).

2. **P0-2 — Preserve Forensic `internal_logs` on `Log_Deleter v4+` (`core/task_engine.py:536-543`):**
   - In `_complete_log_deleter`, v4+ log deletion must only delete/hide the public `computer.logs` entry (`target_log.is_deleted = True`, `target_log.is_visible = False`) and **MUST NOT** mark `computer.internal_logs` as deleted or invisible.
   - Verify that `computer.log_modified()`, `computer.recover_log()`, and passive trace forensics continue to work after v4+ deletion of public logs (check existing `tests/` first to see if any legacy test expects a specific flag on `internal_logs` and align cleanly so forensic recovery and existing tests both pass).

3. **P0-3 — Fix Bank Robbery Timer Clearance (`core/bank_robbery.py:89-99`, `core/finance_engine.py`, `core/bank_forensics.py`):**
   - In `core/bank_robbery.py` (`clear_robbery_logs()`), fix the mismatch where `finance_engine.py` creates transfer logs as `is_visible=False` ghost logs or where public transfer logs use specific subjects/actions.
   - Ensure that when the player wipes the relevant transfer/statement logs on the source/destination bank (or clears them via `Log_Deleter`), `clear_robbery_logs()` detects that the public trail has been wiped and clears the active robbery timer so the player is not hit with an unavoidable false-positive Game Over.

4. **P0-4 — Fix Inverted Trace Speed Multiplier Formula (`core/trace_engine.py:42-75`, `core/constants.py:92-96`):**
   - Check `calculate_trace_speed()` and `tick_traces()` in `core/trace_engine.py` (and check existing `tests/test_trace_speed.py` and `tests/test_trace_engine.py` first!).
   - Fix the formula so that higher access-level modifiers (`PUBLICBANKSERVERADMIN = 1.6`, `CENTRALMAINFRAME = 1.3`, `ADMINACCESS = 1.0`) trace **faster** than low modifiers (`HASACCOUNT = 0.7`, `NOACCOUNT = 0.1`), and wire `TRACESPEED_MODIFIER_CENTRALMAINFRAME` for central mainframe targets. Ensure all existing trace tests in `tests/test_trace_speed.py` and `tests/test_trace_engine.py` pass!

5. **P1-2 & P1-3 — Session-Scoped Security Bypass & Consolidated Server Self-Maintenance (`core/security_engine.py`, `core/world_sim.py`, `core/connection_manager.py`, `core/game_state.py`):**
   - In `core/security_engine.py` (`recover_compromised_systems()`), do **NOT** clear `sec.is_bypassed = False` on the computer the player is currently connected to (`state.player.current_ip` / active connection); `is_bypassed` must remain active for the duration of the player's session and clear only on `disconnect()`.
   - Coordinate `WorldSimulator._tick_computers()` (`core/world_sim.py`) and `recover_compromised_systems()` (`core/security_engine.py`) so disabled security restoration and password rotation do not race or reset a server while the player is actively connected to it, and ensure `tick_created` is always populated on `AccessLog` creation.
   - Remove the duplicate `_tick_world_events` definition in `core/world_sim.py` (`P3-4`) and deduplicate `Decrypter v1` / `Firewall Bypass v1` in `core/store_engine.py` (`P3-1`, `P3-2`).

6. **P1-4 — Multi-Hop Bounce Chain Traversal in `_tick_passive_traces()` (`core/engine.py:341-385`):**
   - Read `core/engine.py:341-385` and `tests/test_log_suspicion.py` / `tests/test_audit_fixes.py`.
   - Ensure `_tick_passive_traces()` can step backward hop-by-hop along the bounce chain (`current_comp` $\rightarrow$ `log.from_ip` computer) across ticks until it reaches `player.localhost_ip` (triggering arrest/consequence), or breaks the trail if a hop's log was deleted or modified (`from_ip` framed to a third party/NPC).

---

## Stage 2: `P1-1` Modular Hardware Store & Overclock UI (`4-Layer Completeness`)

1. **Backend & Remote Controller (`core/store_engine.py`, `core/remote_controller.py`, `web_main.py`):**
   - Inspect `core/store_engine.py` (`CPU_CATALOG`, `MODEM_CATALOG`, `MEMORY_CATALOG`, `buy_cpu`, `buy_modem`, `buy_memory`), `core/remote_controller.py` (`_render_hw_sales_screen`), and `web_main.py` (`buy_cpu`, `buy_modem`, `buy_memory`, `set_cpu_overclock`, `set_ram_overclock`, `set_storage_overclock`).
   - Update `RemoteController._render_hw_sales_screen()` (and `web_main.py` / `store_engine.py` as needed) so players can view and purchase **modular individual components** (`CPU Cores`, `RAM / Memory GQ`, `Modem Mbps`, alongside `Gateway Chassis`, `Cooling`, `PSU`, and `Addons`).
2. **Frontend VDE Store & Hardware App (`web/js/os.js`):**
   - Wire the modular component purchase buttons (`eel.buy_cpu`, `eel.buy_modem`, `eel.buy_memory`) and per-component overclock sliders (`eel.set_cpu_overclock`, `eel.set_ram_overclock`, `eel.set_storage_overclock`) into `web/js/os.js` (`renderStore` / `renderHardware` / remote hardware sales handlers) so all 4 layers (`store_engine.py` $\rightarrow$ `web_main.py` $\rightarrow$ `remote_controller.py` $\rightarrow$ `web/js/os.js`) are connected end-to-end.

---

## Stage 3: Verification, Documentation, Commit & Bridge Handoff

1. **Write New TDD Test Suite (`tests/test_stage1_and_2_nemotron_fixes.py`):**
   - Test `P0-1`: Bank/gov computers have `SEC_TYPE_ENCRYPTER`, and `Decypher` bypasses it.
   - Test `P0-2`: `Log_Deleter` v4+ deletes public log while preserving `internal_logs` for forensic detection.
   - Test `P0-3`: `clear_robbery_logs()` clears the active bank robbery timer when transfer logs are wiped.
   - Test `P0-4`: `trace_engine` progresses faster for Bank Admin (`1.6x`) than No Account (`0.1x`).
   - Test `P1-1`: Modular CPU, Modem, and Memory purchases work via `store_engine`, `web_main`, and appear in `_render_hw_sales_screen()`.
   - Test `P1-2` & `P1-3`: Active session `is_bypassed` is not cleared mid-connection by `recover_compromised_systems()`.
   - Test `P1-4`: `_tick_passive_traces()` walks a multi-hop bounce chain back to `localhost_ip` when logs are intact, and stops when a hop log is deleted.
2. **Run Full Pytest Suite:**
   - Run `pytest` across the entire `D:\pyth\onlink_clone` test suite and ensure **100% pass rate (0 failures)**.
3. **Update Documentation:**
   - Update `INTERACTION_LOGIC_AUDIT.md` and `UPLINK_PORTING_STATUS.md` to reflect the completed Stage 1 & Stage 2 fixes.
4. **Git Commit, Lock Release & Bridge Handoff:**
   - Commit all changes on branch `prototyping` with a descriptive commit message (`feat(stage1-2): resolve P0/P1 forensic, trace, encrypter & modular hardware store divergences`).
   - Release Cross-CLI Bridge locks:
     `python C:\Users\death\scripts\agent_bridge.py release --agent opencode`
   - Log AAAK summary to MemPalace (`mempalace_diary_write` with `agent_name: "victorique-opencode"`).
   - Send `HANDOFF` dispatch to `gemini`:
     `python C:\Users\death\scripts\agent_bridge.py send --from opencode --to gemini --topic "Sovereign Breach Stage 1 & 2 Complete" --body "..." --type HANDOFF --priority high`
