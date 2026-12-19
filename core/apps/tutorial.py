"""Interactive Tutorial App.

Onboarding for the game loop: the verified first-hack chain
(InterNIC -> LINKS -> bounce hops -> Password Breaker -> wipe logs) followed by
the mission loop (accept -> deliver -> pay -> upgrade).

`STEPS` is the single source of truth for the copy, the narrated audio file and
`verify_step`'s behaviour. Step 0 is the welcome card; every other step maps
1:1 to its index here, which is what the UI polls once a second.
"""

from core import constants as C
from core.apps import BaseApp

# Each step: title, text (trusted HTML), action line, audio file in
# web/assets/audio/tutorial/, optional `informational` (no state to poll:
# verify_step returns True), and `narration` (plain text for the Piper build).
STEPS: list[dict] = [
    {
        "title": "Boot Sequence",
        "text": (
            "Sovereign Shell online. You are an unlicensed operator on a network that "
            "never sleeps and never forgives.<br><br>This run takes you from first "
            "contact to first payday. You can reopen it any time from <b>Tutorial</b> "
            "on the rail."
        ),
        "action": "Click NEXT to begin.",
        "audio": "step_00.ogg",
        "informational": True,
        "narration": (
            "Sovereign Shell online, operator. This run takes you from first contact to "
            "first payday. Reopen it any time from Tutorial on the rail."
        ),
    },
    {
        "title": "The Backbone",
        "text": (
            "Every route starts at <b>InterNIC</b>, the network's public directory. "
            "Open <b>World Map</b> on the rail and find InterNIC ({internic_ip}). "
            "<b>Click a node to add or remove a bounce hop; double-click it to connect.</b> "
            "Or click the node once, then press <b>CONNECT</b> under <b>SELECTED NODE</b>."
        ),
        "action": "Connect to InterNIC.",
        "audio": "step_01.ogg",
        "narration": (
            "Every route starts at InterNIC, the network's public directory. "
            "Open World Map on the rail and find InterNIC. Click a node to add or remove a "
            "bounce hop; double click it to connect. Or click the node once and press connect "
            "under selected node."
        ),
    },
    {
        "title": "The Directory",
        "text": (
            "In <b>Remote</b>, open InterNIC's <b>LINKS</b> screen. Click any link to "
            "pin its IP to your map. Every listed server leaves a signature."
        ),
        "action": "Open the LINKS screen on InterNIC.",
        "audio": "step_02.ogg",
        "narration": (
            "In Remote, open InterNIC's links screen and click a link to pin that server "
            "to your map. Every listed server leaves a signature."
        ),
    },
    {
        "title": "Stealth",
        "text": (
            "Never knock twice from the same address. Back in <b>World Map</b>, click "
            "nodes to add or remove <b>bounce hops</b>; a dotted chain should trail your route. "
            "Keep InterNIC at the front."
        ),
        "action": "Add a hop to your bounce chain.",
        "audio": "step_03.ogg",
        "narration": (
            "Never knock twice from the same address. Back in World Map, click nodes to "
            "add or remove bounce hops. A dotted chain should trail your route. Keep InterNIC at the front."
        ),
    },
    {
        "title": "Breach",
        "text": (
            "Password-protected servers refuse you at the door. Connect from <b>World Map</b>, "
            "then in <b>Remote</b> press <b>RUN PASSWORD BREAKER</b> on the login screen. "
            "The cracked characters appear as it works; when it finishes, the server opens on its own."
        ),
        "action": "Start a Password Breaker task.",
        "audio": "step_04.ogg",
        "narration": (
            "Password protected servers refuse you at the door. Connect, then in Remote press run "
            "password breaker. The cracked characters appear as it works; when it finishes, the "
            "server opens on its own."
        ),
    },
    {
        "title": "Cleanup",
        "text": (
            "Every action leaves a trace, and traces have lawyers. In <b>Remote</b>, open the "
            "server's <b>LOGS</b> screen and press <b>DELETE</b> on every entry that carries an "
            "address from your bounce chain — the first hop is what they record. Matching rows "
            "are tagged <b>[YOURS]</b>."
        ),
        "action": "Start a Log Deleter task.",
        "audio": "step_05.ogg",
        "narration": (
            "Every action leaves a trace, and traces have lawyers. In Remote, open the "
            "server's logs screen, and delete every entry that carries an address from your "
            "bounce chain. The first hop is what they record."
        ),
    },
    {
        "title": "The Board",
        "text": (
            "Skill without a buyer is a hobby. Open <b>Missions</b>, read the board, and "
            "press <b>ACCEPT</b> on a contract. Its target IP is pinned to your map."
        ),
        "action": "Accept a contract in Missions.",
        "audio": "step_06.ogg",
        "narration": (
            "Skill without a buyer is a hobby. Open Missions, read the board, and accept "
            "a contract. The target is pinned to your map."
        ),
    },
    {
        "title": "Delivery",
        "text": (
            "Contracts pay on proof. The target is pinned on your <b>World Map</b> and the brief "
            "is in <b>Missions</b>. Reach the target, get inside, and do exactly what the brief "
            "says: steal the file, wipe the data, alter the record. Then return to "
            "<b>Missions</b> and press <b>COMPLETE</b>."
        ),
        "action": "Complete an accepted contract.",
        "audio": "step_07.ogg",
        "narration": (
            "Contracts pay on proof. The target is pinned on your World Map, and the brief is "
            "in Missions. Reach the target, get inside, and do exactly what the brief says. "
            "Then return to Missions, and press complete."
        ),
    },
    {
        "title": "Payday",
        "text": (
            "Payment clears the moment the contract closes. Watch the credits on the top "
            "bar and the receipt in <b>Messages</b>. The wire is the only loyalty you can audit."
        ),
        "action": "Read the receipt in Messages, then click NEXT.",
        "audio": "step_08.ogg",
        "informational": True,
        "narration": (
            "Payment clears the moment the contract closes. Watch the credits on the top "
            "bar, and the receipt in Messages. The wire is the only loyalty you can audit."
        ),
    },
    {
        "title": "Upgrades",
        "text": (
            "A stock gateway is a liability. Open <b>Upgrades</b> and buy something that "
            "keeps you alive: a faster tool, more memory, a bigger gateway, a cooler PSU. "
            "<b>Hardware</b> shows what you own."
        ),
        "action": "Buy software or hardware in Upgrades.",
        "audio": "step_09.ogg",
        "narration": (
            "A stock gateway is a liability. Open Upgrades, and buy something that keeps you "
            "alive. Faster tools, more memory, more power."
        ),
    },
    {
        "title": "Graduation",
        "text": (
            "You have the loop: find, bounce, break, clean, deliver, get paid, reinvest. "
            "The rest is scale.<br><br>Reopen this tutorial from <b>Tutorial</b> on the "
            "rail any time. When you no longer need the manual, delete <b>tutorial.exe</b> "
            "in <b>Memory Banks</b>: right click, delete.<br><br>Good hunting."
        ),
        "action": "Tutorial complete.",
        "audio": "step_10.ogg",
        "informational": True,
        "narration": (
            "You have the loop. Find, bounce, break, clean, deliver, get paid, reinvest. "
            "Reopen it from the rail any time, or delete tutorial dot E X E from Memory Banks. "
            "Good hunting."
        ),
    },
]

# Steps with no server-side state to poll always verify true.
_INFO_STEPS = {i for i, step in enumerate(STEPS) if step.get("informational")}


class TutorialApp(BaseApp):
    app_id = "tutorial"
    name = "Tutorial"
    category = "tools"
    icon = "?"
    window_size = (540, 470)
    exe_filename = "tutorial.exe"

    def init(self):
        steps = []
        for step in STEPS:
            steps.append({
                "title": step["title"],
                "text": step["text"].replace("{internic_ip}", C.IP_INTERNIC),
                "action": step["action"],
                "audio": step["audio"],
                "informational": bool(step.get("informational", False)),
            })
        return {
            "internic_ip": C.IP_INTERNIC,
            "steps": steps,
            "total": len(STEPS),
            "step": self._resume_step(),
            "seen": self.state.tutorial.seen,
            "done": self.state.tutorial.done,
        }

    def expose_functions(self):
        return {
            "verify_step": self.verify_step,
            "get_state": self.get_state,
            "mark_seen": self.mark_seen,
            "set_step": self.set_step,
            "mark_done": self.mark_done,
        }

    # ------------------------------------------------------------------
    # Onboarding flags (persisted with the profile; web_main saves)
    # ------------------------------------------------------------------
    def _resume_step(self) -> int:
        """Step to open on. A finished tutorial restarts from the welcome card."""
        if self.state.tutorial.done:
            return 0
        step = int(self.state.tutorial.step or 0)
        return max(0, min(step, len(STEPS) - 1))

    def get_state(self) -> dict:
        t = self.state.tutorial
        return {
            "seen": t.seen,
            "done": t.done,
            "step": self._resume_step(),
            "total": len(STEPS),
            "internic_ip": C.IP_INTERNIC,
        }

    def mark_seen(self) -> dict:
        """The tutorial has auto-opened once: never open it by itself again."""
        self.state.tutorial.seen = True
        return {"success": True, "seen": True, "done": self.state.tutorial.done}

    def set_step(self, step) -> dict:
        try:
            step = int(step)
        except (TypeError, ValueError):
            return {"success": False, "error": "Invalid step"}
        self.state.tutorial.step = max(0, min(step, len(STEPS) - 1))
        return {"success": True, "step": self.state.tutorial.step}

    def mark_done(self) -> dict:
        t = self.state.tutorial
        t.seen = True
        t.done = True
        t.step = 0
        return {"success": True, "done": True}

    # ------------------------------------------------------------------
    # Verification (polled by the UI once a second)
    # ------------------------------------------------------------------
    def verify_step(self, step_idx):
        try:
            step_idx = int(step_idx)
        except (TypeError, ValueError):
            return False
        if not 0 <= step_idx < len(STEPS):
            return False

        s = self.state
        if step_idx == 1:  # Connect to InterNIC
            return s.connection.target_ip == C.IP_INTERNIC and s.connection.is_active
        if step_idx == 2:  # Browse Links
            return (s.connection.target_ip == C.IP_INTERNIC and
                    getattr(s.connection, "_current_screen", None) == C.SCREEN_LINKSSCREEN)
        if step_idx == 3:  # Bounce
            return len(s.bounce.hops) > 1
        if step_idx == 4:  # Start Cracking
            return any(t.tool_name == "Password_Breaker" for t in s.tasks if t.is_active)
        if step_idx == 5:  # Wipe Logs
            return any(t.tool_name == "Log_Deleter" for t in s.tasks if t.is_active)
        if step_idx == 6:  # Accept a contract
            return any(m.is_accepted for m in s.missions)
        if step_idx == 7:  # Deliver a contract (complete_mission posts this receipt)
            return any(msg.subject == "Mission Completed" for msg in s.messages)
        if step_idx == 9:  # Use the store (software, gateway or hardware upgrade)
            return s.player.purchases > 0
        # Welcome, payday, graduation: informational, nothing to poll.
        return step_idx in _INFO_STEPS
