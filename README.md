# Sovereign Breach (formerly Onlink-Clone)

**Made by a human using AI tools to try and build an idea.**

---

**Sovereign Breach** is a high-fidelity, open-source hacking simulation that bridges the technical legacy of *Uplink* and *Onlink* into a modern Python/Web-hybrid architecture. 

Built on a resilient **Eel/JavaScript** core with a multi-threaded **Python 3.12** simulation engine, it offers a living network simulation where nodes repair themselves, authorities track your trail through forensic backups, and every credit stolen carries a unique cryptographic signature.

---

## 🚀 Key Engineering Milestones (67% Source Parity)

- **Living Network Engine:** Servers feature Log Expiration, Password Rotation, and Security Self-Repair.
- **The "Alive World" Ecosystem:**
    - **NPC Competition:** Rival agents claim missions and trigger procedural news articles.
    - **Digital War:** Stochastic map blips represent invisible rival hacking connections.
    - **Geopolitical Shifts:** Companies merge and borders shift based on background simulation events.
- **High-Fidelity "Elastic" HUD:**
    - **Dynamic Resizability:** All windows are resizable with centered, tactical layouts that scale to 4K displays.
    - **Topographical Singularity:** The World Map defaults to a single, centered infinite-black viewport.
- **Advanced Financial Forensics:**
    - **Hot Credits:** Stolen funds carry high suspicion ratios that pulse in the HUD and escalate alert levels.
    - **Laundering:** Clean "hot" money through **Offshore Accounts** or multi-hop connection bounces.
    - **Ghost Logs:** Transactions leave permanent forensic signatures in bank internal backups.
    - **Asset Repossession:** Banks employ automated scripts to delete your gateway software if loans default.
- **Guided Onboarding:** The Tutorial app walks the first-hack chain and the mission loop (accept → deliver → get paid → upgrade) with verified steps, a first-login auto-open and per-step narration in the Sovereign Shell voice (Piper `en-gb-x-rp`, OGG).
- **Immersion Layer:** The Sovereign Shell narrates live events in the same voice (link, trace, cracked, contract, arrest, warning) with an independent HUD `VOICE` toggle, `playUISound` adds dedicated connect/crack/trace/mission/fail/cash/disconnect synths behind an `SFX` master mute, and contracts carry a three-line brief (plus full news bodies in the feed).
- **Modern Developer Toolkit:** Native integration with `rg`, `ruff`, `uv`, `just`, `btm`, and `jq`.

---

## 🛠 Tech Stack

- **Backend:** Python 3.12 (Multi-threaded Tick Engine, Custom EventEmitter)
- **Frontend:** JSON WebSocket transport (`net/`, LAN pairing for tablet play), JavaScript, Leaflet.js (Map), Chiptune2.js (Tracker Music)
- **Database:** Stateless JSON Profile persistence with AST-based integrity validation.
- **Linter:** Ruff (100% compliance achieved).
- **Test Suite:** 660+ Automated Pytest cases (100% Core Logic Pass Rate).

---

## 🛠 Getting Started

### 1. Requirements
- Python 3.10+
- A modern web browser (Edge/Chrome)
- `uv` (Recommended) or `pip`
- `just` (Command runner)

### 2. Installation
```bash
# Clone the repository
git clone https://github.com/deathman915-sys/soverign-breach.git
cd soverign-breach

# Setup environment (eel for the game, pytest for the test suite)
uv venv
uv pip install -r requirements.txt
```

The old Qt front end in `legacy_qt/` also needs PySide6 (`uv pip install PySide6`); the web game does not.

### 3. Execution
```bash
just run
# or
python web_main.py
```

---

## 📜 Audit Manifest (April 2026)
This project recently completed a **100% Logic Audit**, resolving:
- CRITICAL forensic scanning gaps (Internal Log desync).
- HIGH bank robbery timer leaks.
- UI Scalability (The "Great Migration" of renderers to Python).
- Frontend parity (All Eel bridges verified by AST analysis).

---

## 🧩 Contribution & Future Scope
Currently porting the **Voice Analyser** and **Corporate Sabotage** (Stock Market Manipulation) layers. Contributions to the React-based HUD evolution are welcome.

**"The circuit is closed. The breach is yours."**
