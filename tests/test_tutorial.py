import json
from pathlib import Path

import pytest

from core import constants as C
from core import persistence
from core.apps.tutorial import STEPS, TutorialApp
from core.game_state import Computer, GameState, Message, Mission, RunningTask, VFSFile
from core.mission_engine import MISSION_STEALFILE, accept_mission, complete_mission
from core.store_engine import buy_cooling, buy_software

ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = ROOT / "web" / "assets" / "audio" / "tutorial"
APP_LABELS = (
    "World Map", "Remote", "Missions", "Messages",
    "Upgrades", "Hardware", "Memory Banks", "Tutorial",
)


@pytest.fixture
def state():
    s = GameState()
    # Mock InterNIC
    s.computers[C.IP_INTERNIC] = Computer(ip=C.IP_INTERNIC, name="InterNIC")
    return s

@pytest.fixture
def app(state):
    return TutorialApp(state)

def test_tutorial_init(app):
    data = app.init()
    assert data["internic_ip"] == C.IP_INTERNIC

def test_verify_step_1_connect_internic(app, state):
    # Before connection
    assert app.verify_step(1) is False

    # Connect to InterNIC
    state.connection.target_ip = C.IP_INTERNIC
    state.connection.is_active = True
    assert app.verify_step(1) is True

def test_verify_step_2_browse_links(app, state):
    state.connection.target_ip = C.IP_INTERNIC
    state.connection.is_active = True

    # Before navigating to links
    assert app.verify_step(2) is False

    # Navigate to links
    state.connection._current_screen = C.SCREEN_LINKSSCREEN
    assert app.verify_step(2) is True

def test_verify_step_3_bounce(app, state):
    # No hops
    assert app.verify_step(3) is False

    # Add a hop
    state.bounce.hops = [state.player.localhost_ip, C.IP_INTERNIC]
    assert app.verify_step(3) is True

def test_verify_step_4_start_cracking(app, state):
    # No tasks
    assert app.verify_step(4) is False

    # Start Password Breaker
    state.tasks.append(RunningTask(task_id=1, tool_name="Password_Breaker", is_active=True))
    assert app.verify_step(4) is True

def test_verify_step_5_wipe_logs(app, state):
    # No tasks
    assert app.verify_step(5) is False

    # Start Log Deleter
    state.tasks.append(RunningTask(task_id=2, tool_name="Log_Deleter", is_active=True))
    assert app.verify_step(5) is True


# ======================================================================
# New onboarding steps: mission loop + store
# ======================================================================
def test_step_count_and_payload(app):
    assert len(STEPS) == 11
    data = app.init()
    assert data["total"] == len(STEPS) == 11
    assert len(data["steps"]) == len(STEPS)
    assert [s["audio"] for s in data["steps"]] == [f"step_{i:02d}.ogg" for i in range(len(STEPS))]
    assert C.IP_INTERNIC in data["steps"][1]["text"]
    assert "narration" not in data["steps"][0]  # build-only field stays out of the UI payload
    for step in data["steps"]:
        assert step["title"] and step["text"] and step["action"] and step["audio"]


def test_every_step_says_where_to_click():
    for step in STEPS:
        assert any(label in step["text"] for label in APP_LABELS), step["title"]


def test_steps_are_labelled_informational_only_where_expected():
    informational = [i for i, s in enumerate(STEPS) if s.get("informational")]
    assert informational == [0, 8, 10]
    app = TutorialApp(GameState())
    for i in informational:
        assert app.verify_step(i) is True


def test_verify_step_out_of_range_is_false(app):
    assert app.verify_step(-1) is False
    assert app.verify_step(len(STEPS)) is False
    assert app.verify_step(99) is False
    assert app.verify_step("nope") is False


def test_verify_step_6_accept_contract(app, state):
    state.missions.append(Mission(id=1, description="Steal the file", payment=900))
    assert app.verify_step(6) is False

    assert accept_mission(state, 1)["success"] is True
    assert app.verify_step(6) is True


def test_verify_step_7_complete_contract(app, state):
    state.missions.append(Mission(
        id=11, mission_type=MISSION_STEALFILE, description="Steal secret_research.dat",
        payment=1200, completion_a=C.IP_INTERNIC, completion_b="secret_research.dat",
        is_accepted=True, accepted_by=state.player.handle,
    ))
    state.vfs.files.append(VFSFile(filename="secret_research.dat", size_gq=2))
    assert app.verify_step(7) is False

    # A failed deadline also sets is_completed and posts a message; it is not a payday.
    state.messages.append(Message(id=1, subject="Mission Failed"))
    assert app.verify_step(7) is False

    result = complete_mission(state, 11)
    assert result["success"] is True
    assert app.verify_step(7) is True


def test_verify_step_9_store_software_purchase(app, state):
    assert app.verify_step(9) is False
    state.player.balance = 10000

    assert buy_software(state, "Decrypter", 1)["success"] is True
    assert app.verify_step(9) is True


def test_verify_step_9_store_hardware_purchase(app, state):
    # A refused purchase must not count.
    state.player.balance = 0
    assert buy_cooling(state, "Dual Fan Array")["success"] is False
    assert app.verify_step(9) is False

    state.player.balance = 1000
    assert buy_cooling(state, "Dual Fan Array")["success"] is True
    assert app.verify_step(9) is True


# ======================================================================
# First-login auto-open + resume + finish flags (persisted with profile)
# ======================================================================
def test_mark_seen_is_the_first_login_auto_open_flag(app, state):
    assert state.tutorial.seen is False
    assert app.get_state()["seen"] is False

    assert app.mark_seen()["seen"] is True
    assert state.tutorial.seen is True
    assert app.get_state()["seen"] is True
    # Opening the tutorial is not finishing it.
    assert state.tutorial.done is False


def test_set_step_resumes_and_clamps(app, state):
    assert app.get_state()["step"] == 0
    assert app.set_step(4)["step"] == 4
    assert TutorialApp(state).get_state()["step"] == 4
    assert app.set_step(999)["step"] == len(STEPS) - 1
    assert app.set_step(-5)["step"] == 0
    assert app.set_step("abc")["success"] is False


def test_mark_done_finishes_and_restarts_from_welcome(app, state):
    app.set_step(7)
    assert app.mark_done()["done"] is True
    assert state.tutorial.done is True
    assert state.tutorial.seen is True
    assert app.get_state()["step"] == 0
    assert app.init()["step"] == 0


def test_tutorial_flags_persist_with_profile(tmp_path, state, app):
    state.player.handle = "TESTER"
    app.mark_seen()
    app.set_step(3)

    path = tmp_path / "TESTER.json"
    assert persistence.save_profile(state, str(path)) is True
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["tutorial"]["seen"] is True
    assert data["tutorial"]["step"] == 3
    assert data["tutorial"]["done"] is False

    loaded = GameState()
    assert persistence.load_profile_from_data(loaded, data) is True
    assert loaded.tutorial.seen is True
    assert loaded.tutorial.step == 3
    assert loaded.tutorial.done is False

    # Older profiles have no tutorial block: defaults mean "first login, auto-open".
    data.pop("tutorial")
    legacy = GameState()
    assert persistence.load_profile_from_data(legacy, data) is True
    assert legacy.tutorial.seen is False
    assert legacy.tutorial.done is False
    assert legacy.tutorial.step == 0


# ======================================================================
# Narration audio: one OGG per step, libopus 48 kHz mono
# ======================================================================
def _opus_head(blob: bytes):
    assert blob[:4] == b"OggS", "not an Ogg stream"
    n_segments = blob[26]
    payload = blob[27 + n_segments:]
    assert payload[:8] == b"OpusHead", "Ogg stream is not Opus"
    channels = payload[9]
    sample_rate = int.from_bytes(payload[12:16], "little")
    return channels, sample_rate


def test_every_step_has_a_valid_opus_audio_file():
    for step in STEPS:
        path = AUDIO_DIR / step["audio"]
        assert path.is_file(), f"missing narration {step['audio']}"
        blob = path.read_bytes()
        assert len(blob) > 1000, f"{path.name} is empty or truncated"
        channels, sample_rate = _opus_head(blob)
        assert channels == 1, f"{path.name} must be mono"
        assert sample_rate == 48000, f"{path.name} must be 48 kHz"


# ======================================================================
# Wiring: auto-open, mute, replay, skip in the UI; bridge in web_main
# ======================================================================
def test_os_js_tutorial_wiring():
    js = (ROOT / "web" / "js" / "os.js").read_text(encoding="utf-8")
    # Steps come from the backend now, not a hardcoded list in JS.
    assert "Welcome, Agent" not in js
    assert "eel.tutorial_get_state()" in js
    assert "eel.tutorial_mark_seen()" in js
    assert "eel.tutorial_mark_done()" in js
    assert "eel.tutorial_set_step(" in js
    # First login auto-open, remembered mute, replay, skip, progress, audio stop.
    assert "maybeOpenTutorial" in js
    assert "sb.tutorialMuted" in js
    assert "tutorial-mute" in js and "tutorial-replay" in js
    assert "SKIP STEP" in js
    assert "STEP ${currentStep + 1} OF ${steps.length}" in js
    assert "assets/audio/tutorial/" in js
    assert "if (appId === 'tutorial') stopTutorialAudio();" in js


def test_web_main_exposes_tutorial_bridge():
    src = (ROOT / "web_main.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    for fn in ("tutorial_get_state", "tutorial_mark_seen", "tutorial_set_step", "tutorial_mark_done"):
        assert f"@eel.expose\ndef {fn}(" in src, fn
    assert "persistence.save_profile(engine.state)" in src
