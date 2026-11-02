# Sovereign Breach: Adversarial Codebase Audit & Evolution Plan Brief (`nvidia/nemotron-3-ultra-550b-a55b#high`)

**Target Project:** `D:\pyth\onlink_clone` (Branch: `prototyping`)
**Assigned Engine:** OpenCode CLI (`nvidia/nemotron-3-ultra-550b-a55b#high`)
**Execution Mode:** **READ-ONLY AUDIT + ARCHITECTURAL IMPROVEMENT PLAN (HOLD FOR REVIEW)**
**Output Artifact:** `D:\pyth\onlink_clone\docs\SOVEREIGN_BREACH_NEMOTRON_550B_AUDIT_REPORT.md`

---

## 1. Mission Objective & Hold-for-Review Constraint

You are running on **`nvidia/nemotron-3-ultra-550b-a55b#high`** (`550B` parameters, `65k` output cap) as an independent Adversarial Principal Systems Auditor for **Sovereign Breach** (`D:\pyth\onlink_clone`), a Python + HTML5/JS Virtual Desktop Environment (VDE) cyber-espionage simulation inspired by *Uplink* and *Onlink*.

- **CRITICAL RULE (HOLD FOR REVIEW):** Do **NOT** edit, refactor, or commit any application or test files (`core/`, `web/`, `tests/`, `prototypes/`) during this phase.
- Your sole deliverable is a deep, line-referenced, mathematically and architecturally rigorous audit report written to:
  `D:\pyth\onlink_clone\docs\SOVEREIGN_BREACH_NEMOTRON_550B_AUDIT_REPORT.md`
- After writing the report, send a `PROPOSAL` dispatch to `gemini` via `C:\Users\death\scripts\agent_bridge.py` and **HOLD FOR ARCHITECT REVIEW**.

---

## 2. Mandatory Context & Baseline Inspection

1. **Read Project Architecture & Audit History:**
   - `D:\pyth\onlink_clone\SOVEREIGN_BREACH_AI_ROADMAP.md`
   - `D:\pyth\onlink_clone\SOVEREIGN_BREACH_COMPARISON.md`
   - `D:\pyth\onlink_clone\INTERACTION_LOGIC_AUDIT.md`
   - `D:\pyth\onlink_clone\UPLINK_PORTING_STATUS.md`
   - `D:\pyth\onlink_clone\ARCHITECTURE_AND_FUTURE_SCOPE.md`
2. **Run Read-Only Test Baseline:**
   - Run `pytest` inside `D:\pyth\onlink_clone` to record the exact passing/failing test baseline.

---

## 3. Five Mandatory Adversarial Audit Vectors

### Vector 1: The 3 Open Protocol Divergences & Core Engine Math (`core/*.py`)
Inspect `core/engine.py`, `core/game_state.py`, `core/hardware_engine.py`, `core/store_engine.py`, `core/security_engine.py`, `core/connection_manager.py`, `core/trace_engine.py`, and `core/world_sim.py`:
- **Hardware Bundle Trap vs. Modular Component Slots:** How do `store_engine.py`, `hardware_engine.py`, and `GatewayState` in `game_state.py` currently interact? Are multi-core CPU GHz scheduling, RAM slot limits, thermal throttling, and VFS bus speeds actually enforced during live `task_engine.py` execution, or are parts of `hardware_engine.py` bypassed?
- **Security System Bypass vs. Disable + Missing Cypher/Encrypter:** Trace `SecuritySystem` in `game_state.py`, `security_engine.py`, `task_engine.py`, and `connection_manager.py`. Does `SecurityBypass` permanently mutate `is_active` instead of setting a session-scoped `is_bypassed` flag cleared on `disconnect()`?
- **Static Hacked World vs. Autonomous Server Self-Maintenance (`world_sim.py`):** Trace what happens to a breached server after the player disconnects. Do admin passwords rotate, do disabled security systems come back online, and do old access logs expire, or do hacked nodes remain permanently compromised?

### Vector 2: Python Backend $\leftrightarrow$ Eel / JS Virtual Desktop Bridge (`web_main.py` $\leftrightarrow$ `web/js/*.js`)
Inspect `web_main.py`, `core/remote_controller.py`, `core/apps/*.py`, and `web/js/` (`os.js`, `main.js`, `remote.js`, `map_component.js`, `finance.js`, `missions.js`, `messages.js`, `news.js`, `rankings.js`):
- **4-Layer Wiring Audit:** Identify any backend engine methods, app controllers, or `@eel.expose` endpoints that have no live caller in `web/js/*.js` (or vice versa: JS UI buttons/handlers calling missing or stubbed backend routes).
- **State Desync & Tick Race Conditions:** Check how `engine.py` tick loops push or poll state to the Eel web frontend (`os.js` / `main.js`), and identify any UI stale-state bugs, race conditions during time acceleration, or unhandled exceptions.

### Vector 3: Forensics, Banking, LAN & Plot Subsystems
Inspect `core/bank_robbery.py`, `core/bank_forensics.py`, `core/finance_engine.py`, `core/log_suspicion.py`, `core/lan_engine.py`, `core/gateway_nuke.py`, `core/neuromancer.py`, `core/npc_engine.py`, and `core/plot_engine.py`:
- Audit the mathematical and state-machine soundness of SHA-256 bank transaction tracing, multi-hop passive log investigations (`_tick_passive_traces`), LAN subnet traversal/spoofing/force-locks, NPC rival agency, and the Revelation/Faith plot act progression.
- Prove any logic bugs (e.g., trace timers that can go negative/NaN, forensic chains that break on modified logs, exploits in stock/loan/bail calculations, or dead plot triggers) with concrete trace walkthroughs and `file:line` citations.

### Vector 4: Stranded R&D Prototypes (`prototypes/*` $\rightarrow$ `core/` + `web/`)
Inspect `prototypes/hardware_prototype.py` (`.html`), `prototypes/kinetic_bridge_prototype.py` (`.html`), `prototypes/kinetic_engine_prototype.py`, `prototypes/world_sim_prototype.py`, `prototypes/tactical_sniper_prototype.html`, `prototypes/detailed_vfs_prototype.html`, `prototypes/map_prototype.py`, `prototypes/remote_prototype.py`, and `prototypes/store_prototype.py`:
- Catalogue which high-value mechanics in `prototypes/` are already ported into `core/` + `web/` versus which remain stranded in `prototypes/` with zero production integration.

### Vector 5: Test Suite Blind Spots (`tests/*.py`)
- Identify where existing tests in `tests/` use mocks or shallow assertions that miss real integration failures between `core/` and `web/`.

---

## 4. Required Structure of `docs/SOVEREIGN_BREACH_NEMOTRON_550B_AUDIT_REPORT.md`

1. **Executive Summary & Current Test Baseline**
2. **Prioritized Defect & Architecture Gap Ledger (`P0` Critical Bugs, `P1` High-Severity Protocol Divergences, `P2` Unwired/Stranded Systems, `P3` Polish/Edge Cases)** — each with **Cause $\rightarrow$ Impact $\rightarrow$ Action**, exact `file:line` references, and step-by-step state/math proofs.
3. **4-Layer Wiring & Stranded Prototype Matrix (`prototypes/` $\rightarrow$ `core/` $\rightarrow$ `web_main.py` $\rightarrow$ `web/js/`)**
4. **Phased Implementation Roadmap (Ready for Next-Turn Execution)** — broken into self-contained, TDD-verifiable stages (`Stage 1`, `Stage 2`, `Stage 3`) with exact file lists and `pytest` verification gates.

When finished writing `D:\pyth\onlink_clone\docs\SOVEREIGN_BREACH_NEMOTRON_550B_AUDIT_REPORT.md`, run:
```powershell
python C:\Users\death\scripts\agent_bridge.py send --from opencode --to gemini --topic "Sovereign Breach Nemotron 550B Audit Report Ready (Hold for Review)" --body "Completed read-only adversarial audit of D:\pyth\onlink_clone. Full report at docs/SOVEREIGN_BREACH_NEMOTRON_550B_AUDIT_REPORT.md. Holding for Architect review." --type PROPOSAL --priority high --artifacts "D:\pyth\onlink_clone\docs\SOVEREIGN_BREACH_NEMOTRON_550B_AUDIT_REPORT.md"
```
