# Sovereign Breach: Stage 3 & Stage 4 Implementation Brief (`nvidia/nemotron-3-ultra-550b-a55b#high`)

**Target Project:** `D:\pyth\onlink_clone` (Branch: `prototyping`)
**Assigned Session:** `ses_e6690bb40ffeBQp7T0ntZeLCbY` (`slug: mighty-wizard`)
**Source Audit:** `D:\pyth\onlink_clone\docs\SOVEREIGN_BREACH_NEMOTRON_550B_AUDIT_REPORT.md` (§6 Stage 3 & Stage 4)

---

## Stage 0: Claim Cross-CLI Bridge Locks & Sync `git`

Note: Commit `f886c69` (`fix(ui): wire serverBuyCpu, serverBuyModem & serverBuyMemory in web/js/os.js`) was added right after `ef88911`, so always `read` files fresh before editing.
Claim domain locks first:
```powershell
python C:\Users\death\scripts\agent_bridge.py claim --agent opencode --paths "core" "web" "web_main.py" "tests" "docs" "INTERACTION_LOGIC_AUDIT.md" "UPLINK_PORTING_STATUS.md" --reason "Sovereign Breach Stage 3 (Forensics/Plot/HUD) & Stage 4 (LAN Voice/Force + Kinetic PMC Ballistics)"
```

---

## Stage 3: Forensics UI, Plot Engine Act Progression & HUD Telemetry (`P1-5`, `P2-4`, `P2-5`)

Execute with strict Read-Before-Edit discipline (`read` target lines before every `edit` call) and full 4-layer wiring (`core/` $\rightarrow$ `web_main.py` $\rightarrow$ `remote_controller.py` $\rightarrow$ `web/js/os.js`):

1. **Forensic Ghost-Log Exposure (`P1-5` — `core/bank_forensics.py`, `core/remote_controller.py`, `core/task_engine.py`, `web/js/os.js`):**
   - Currently `create_ghost_log()` sets `is_visible=False` so ghost logs in `internal_logs` are completely invisible to the player.
   - Make forensic ghost logs (`is_visible=False` or `action == "GHOST_LOG"` in `internal_logs`) discoverable/revealable when the player runs **`Decypher`** or **`Log_UnDeleter`** on the logs screen (setting `is_visible=True` on revealed ghost logs and displaying a `[FORENSIC GHOST]` badge in `RemoteController.build_logs_html()` / `_render_logs_screen()`), so skilled players can uncover and wipe/modify forensic ghost logs!

2. **Plot Engine Multi-Act Progression (`P2-5` — `core/plot_engine.py`, `core/mission_engine.py`, `core/constants.py`, `core/store_engine.py`, `core/task_engine.py`):**
   - Read `core/plot_engine.py` first. Expand `PlotEngine` beyond the Act 1 stub to support **Act 1 $\rightarrow$ Act 2 $\rightarrow$ Act 3 progression** for the **Revelation (ARC)** and **Faith (Arunmor)** storylines:
     - Add `Revelation` and `Faith` virus/counter-virus software tools (`SoftwareType` / `constants.py` / `task_engine.py`).
     - When `PlotEngine` triggers Act 1/2/3 milestones (based on tick count / rating / storyline mission completion), send storyline emails, generate special ARC/Arunmor plot missions, and allow running `Revelation` (infects target computer, shuts down security/files, increments ARC plot score) or `Faith` (purges Revelation infection from target computer, increments Arunmor plot score).
     - Track `revelation_infected_ips` / plot act state on `GameState.plot` (or `PlotEngine`) and generate news headlines when Revelation spreads or Faith counters it.

3. **Gateway Nuke UI Trigger & Self-Destruct (`P2-4` — `core/gateway_nuke.py`, `web_main.py`, `web/js/os.js`, `web/index.html`):**
   - `nuke_gateway()` in `core/gateway_nuke.py` and `@eel.expose def nuke_gateway()` in `web_main.py:365` already exist, and the player can buy the `Self Destruct` addon (`has_self_destruct`), **but** there is no UI button in the HUD/Hardware app to trigger `eel.nuke_gateway()()`.
   - Wire a **GATEWAY NUKE (EMERGENCY SELF-DESTRUCT)** button in `web/js/os.js` (`renderHardware` and/or HUD bar when `has_self_destruct` is active or during an active trace) calling `eel.nuke_gateway()()`.

4. **Live Suspicion, Neuromancer & Bank Robbery Timer HUD Readouts (`web_main.py`, `web/js/os.js`, `web/js/main.js`):**
   - In `web_main.py` (`on_tick()` / `get_hud_state()`) and `web/js/os.js` (`update_hud()`), include:
     - `neuromancer_rating` / alignment badge
     - `suspicion_level` (`get_suspicion`)
     - `active_robbery_timers` (`get_robbery_timer` countdown if active)
     - `passive_traces_count` (`get_passive_traces` warning indicator if authorities are passively tracing a bounce chain)
   - Render these cleanly in the HUD status area in `web/js/os.js` so those backend systems are visibly surfaced to the player (`4-Layer Completeness`).

---

## Stage 4: LAN Voice Auth, `LAN_Force` & Kinetic Ballistics Integration (`P2-2`, `P2-3`, `P2-6`)

1. **`Voice_Analyser` & LAN Voice Lock Authentication (`P2-3`, `P2-6` — `core/lan_engine.py`, `core/task_engine.py`, `core/remote_controller.py`, `web_main.py`, `web/js/os.js`):**
   - Implement `_complete_voice_analyser` in `core/task_engine.py`: when `Voice_Analyser` finishes running against a computer (or Public Server / Admin Phone screen), it records the administrator's voice print (`state.player.recorded_voices[comp.company_name or comp.ip] = True` or stores a `VFSFile` voice sample).
   - In `core/lan_engine.py` and `core/task_engine.py`, allow `Voice_Analyser` (or a recorded voice print) to unlock `VOICE_LOCK` / `LOCK` LAN nodes or voice-auth screens.

2. **`LAN_Force` Tool Implementation (`P2-2` — `core/store_engine.py`, `core/task_engine.py`, `core/lan_engine.py`):**
   - Add `LAN_Force` (`v1–v3`) to `SOFTWARE_CATALOG` in `core/store_engine.py`.
   - Implement `LAN_Force` handling in `core/task_engine.py` (`_start_lan_tool` / `_complete_lan_tool`) and `core/lan_engine.py` (`force_lan_lock(state, target_ip, node_id)`): forces open a LAN Lock node immediately upon task completion, but triggers a LAN monitor alert / active trace if a monitor is active!

3. **Integrate `KineticEngine` Ballistics into `PMCEngine` (`core/pmc_engine.py`, `prototypes/kinetic_engine_prototype.py`, `web_main.py`, `web/js/os.js`):**
   - Read `prototypes/kinetic_engine_prototype.py` and `core/pmc_engine.py`.
   - Port the ballistic solver (`calculate_ballistic_solution` / `evaluate_shot` with distance, wind drift, gravity drop, and MOA adjustment) from `prototypes/kinetic_engine_prototype.py` into `core/pmc_engine.py` (or `core/kinetic_engine.py` imported by `core/pmc_engine.py`), and expose an `@eel.expose` endpoint in `web_main.py` (`execute_tactical_interception` / `get_ballistic_telemetry`) wired into the `logistics` app in `web/js/os.js` (`renderLogistics`, replacing the `"Coming Soon"` stub with a real Logistics Manifest & Tactical PMC Interception console!).

---

## Stage 5: TDD Test Suite, Documentation, Commit & Bridge Handoff

1. **Write Comprehensive TDD Suite (`tests/test_stage3_and_4_nemotron_features.py`):**
   - Test `P1-5`: Forensic ghost logs are revealed by `Decypher` / `Log_UnDeleter` and appear in `_render_logs_screen()`.
   - Test `P2-5`: `PlotEngine` progresses across Acts 1–3; `Revelation` infects target computers and `Faith` disinfects them.
   - Test `P2-4`: `nuke_gateway` works and is wired in `os.js`.
   - Test `P2-2` & `P2-3`: `LAN_Force` is in `SOFTWARE_CATALOG` and forces open LAN locks; `Voice_Analyser` extracts a voice print and unlocks voice-protected locks.
   - Test `Stage 4 Kinetic/Logistics`: Ballistic solver (`gravity drop`, `wind drift`, `MOA` hit detection) works inside `pmc_engine.py`, and `renderLogistics` in `web/js/os.js` renders manifests, hijack controls, and tactical ballistic interception (no `"Coming Soon"` stub).
2. **Run Full `pytest` Suite:**
   - Run `python -m pytest -v` across the entire repository and verify **100% pass rate (`0` failures)**.
3. **Update Documentation:**
   - Update `UPLINK_PORTING_STATUS.md` and `INTERACTION_LOGIC_AUDIT.md` with all newly ported Stage 3 & Stage 4 tools and modules.
4. **Commit, Release Locks, Log to MemPalace & Send Bridge Handoff:**
   - Commit on branch `prototyping` (`feat(stage3-4): plot engine acts, forensic ghost-log reveal, LAN_Force/Voice_Analyser & kinetic logistics UI`).
   - Release locks: `python C:\Users\death\scripts\agent_bridge.py release --agent opencode`
   - Write AAAK entry via `mempalace_diary_write` (`agent_name: "victorique-opencode"`).
   - Send `HANDOFF` dispatch to `gemini`.
