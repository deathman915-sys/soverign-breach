# Interaction Logic Audit: Sovereign Breach vs. Uplink

This document audits how the player interacts with servers and buys upgrades in Sovereign Breach compared to the original Uplink C++ source code. 

---

## ✅ RESOLVED PROTOCOL GAPS

The following issues identified in previous audits have been successfully addressed and verified in the current codebase.

### 1.1 Manual Bouncing & World Map
- **STATUS: FIXED.** The player can now manually build bounce routes on the World Map by clicking servers in sequence. 
- **Verification:** `os.js` handles `toggle_bounce` on click; `WorldMap` renders the chain with orange dashed lines.

### 1.2 Access-Level Trace Modifiers
- **STATUS: FIXED.** Trace speed is no longer uniform. 
- **Verification:** `core/trace_engine.py:calculate_trace_speed` implements Uplink-spec multipliers:
  - No Account: `0.1x`
  - Known Password (user): `0.7x`
  - Admin Access (correct admin password): `1.0x`
  - Bank Admin (correct admin password on bank): `1.6x`
- **Fixed in Stage 1:** Inverted trace speed formula corrected in `core/trace_engine.py:tick_traces`; `calculate_trace_speed` now properly validates admin password match.

### 1.3 Trace Consequences & Forensics
- **STATUS: FIXED.** Trace completion now has terminal consequences, and investigations continue after disconnect.
- **Verification:** `engine.py` triggers `game_over` on 100% trace. `_tick_passive_traces()` and `npc_engine.process_npc_investigations()` handle the forensic "Passive Trace" layer.
- **Fixed in Stage 1:** Multi-hop bounce chain traversal implemented in `_tick_passive_traces()`; forensic logs preserved in `internal_logs` (Log_Deleter v4+ no longer purges them).

### 1.4 Hardware Bundle Trap (Modular Hardware)
- **STATUS: FIXED.** Modular hardware components now available for individual purchase.
- **Fixed in Stage 2:** Added `get_cpu_catalog()`, `get_modem_catalog()`, `get_memory_catalog()` in `store_engine.py`; exposed `buy_cpu`, `buy_modem`, `buy_memory` endpoints in `web_main.py`; updated `RemoteController._render_hw_sales_screen()` to show modular components; UI updated in `os.js` with category tabs.

### 1.5 Security Systems (Bypass vs. Disable + Encrypter)
- **STATUS: FIXED.** Security bypass is now session-scoped; Encrypter (type 4) security systems added.
- **Fixed in Stage 1:** 
  - `SecuritySystem.is_bypassed` flag added and properly managed
  - `disconnect()` clears all bypasses globally
  - `recover_compromised_systems()` preserves bypasses on active connection, clears on inactive
  - `SEC_TYPE_ENCRYPTER = 4` added to constants; Encrypter systems deployed on banks/government servers; `Decypher` tool bypasses them
  - Duplicate Decrypter/Firewall Bypass entries removed from `SOFTWARE_CATALOG`

### 1.6 Computer Self-Maintenance (Living World)
- **STATUS: FIXED.** Servers now self-maintain with coordinated logic.
- **Fixed in Stage 1:** 
  - `_tick_computers()` in `WorldSimulator` handles log expiration (using `tick_created`), security repair (respecting session-scoped bypasses), and password rotation (not on active connection)
  - `recover_compromised_systems()` coordinated with WorldSimulator - both check `active_conn_ip`
  - `tick_created` now populated on all `AccessLog` creation
  - Duplicate `_tick_world_events` method removed from `world_sim.py`

---

## ⚠️ REMAINING PROTOCOL DIVERGENCES (Post Stage 1-2)

### 2. LAN Voice Auth & Advanced Crypto
- **Severity: MEDIUM**
- **Issue:** Voice Analyser tool exists but LAN voice authentication bypass not implemented. Advanced crypto (Elliptic Curve) not present.
- **Uplink Spec:** Voice recording analysis required for high-level LAN locks.

### 3. Plot Engine Completion
- **Severity: MEDIUM**
- **Issue:** Only Revelation Act 1 trigger implemented. Faith and ARC storylines are stubs.
- **Uplink Spec:** Three-act story arcs (Revelation, Faith, ARC) with scene progression.

### 4. Record Systems
- **Severity: MEDIUM**
- **Issue:** Record data structures exist but `recordgenerator.cpp` not ported. No procedural academic/criminal/medical/social records.
- **Uplink Spec:** Record banks for mission objectives.

---

## 🛠️ RECOMMENDED ROADMAP (Next Phases)

1. **LAN Voice Auth & Crypto:** Implement `Voice_Analyser` completion + LAN voice auth bypass.
2. **Plot Engine Completion:** Port full `plotgenerator.cpp` with all three arcs.
3. **Record Systems:** Port `recordgenerator.cpp` and `numbergenerator.cpp` for procedural identities.
4. **Mission Chaining:** Implement `consequencegenerator.cpp` for cause-and-effect story logic.
5. **Endgame Screens:** Protovision, Faith, Nuclear War screens.
