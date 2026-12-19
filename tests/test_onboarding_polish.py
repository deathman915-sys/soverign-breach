"""Onboarding polish (docs/PLAN_onboarding_polish.md).

Covers the P0 bugs and P1/P2 tutorial UX fixes:

* BACK control on every server sub-screen (only when the computer has a menu
  screen; never on the password or menu screen, nor on servers without a menu).
* Log rows whose address is in the bounce chain are highlighted/tagged YOURS.
* `get_remote_state` reports the password auto-advance once so the UI can toast.
* Tutorial copy: click semantics on the map, Password Breaker auto-open,
  Cleanup bounce chain wording, Delivery nudge.
* Welcome card replay note when the tutorial is already done.
* JS wiring: Remote refresh after a World Map connect, Tutorial window pin,
  larger marker hit target, password-cracked notification.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from core import constants as C
from core.apps.tutorial import STEPS, TutorialApp
from core.game_state import AccessLog, Computer, ComputerScreen, GameState, NodeType
from core.remote_controller import RemoteController, ScreenHTMLBuilder
from core.world_generator import generate_world

ROOT = Path(__file__).resolve().parent.parent


def _os_js():
    return (ROOT / "web" / "js" / "os.js").read_text(encoding="utf-8")


def _log_screen_comp(menu=True):
    comp = Computer(ip="10.0.0.50", name="Test Server", computer_type=NodeType.INTERNAL_SRV)
    comp.screens.append(ComputerScreen(screen_type=C.SCREEN_PASSWORDSCREEN, data1="rose"))
    if menu:
        comp.screens.append(ComputerScreen(screen_type=C.SCREEN_MENUSCREEN))
    comp.screens.append(ComputerScreen(screen_type=C.SCREEN_LOGSCREEN))
    comp.screens.append(ComputerScreen(screen_type=C.SCREEN_CONSOLESCREEN))
    comp.add_log(AccessLog(log_time="1", from_ip="10.0.0.1", subject="Connection Established"))
    comp.add_log(AccessLog(log_time="2", from_ip="198.51.100.7", subject="File Access"))
    return comp


@pytest.fixture
def world():
    s = GameState()
    generate_world(s)
    return s


@pytest.fixture
def rc(world):
    return RemoteController(world)


@pytest.fixture
def log_state():
    s = GameState()
    comp = _log_screen_comp()
    s.computers[comp.ip] = comp
    s.player.known_passwords[comp.ip] = "rose"  # unlocked, so sub-screens render
    return s


@pytest.fixture
def log_rc(log_state):
    return RemoteController(log_state)


# ======================================================================
# P0-2: BACK control
# ======================================================================
def _back_count(html):
    return html.count("remoteNavigate(3)")


def test_back_control_present_on_log_console_and_empty_log(log_rc):
    comp = log_rc.state.computers["10.0.0.50"]
    log_rc.connect(comp.ip)
    log_rc.navigate_screen(comp.ip, C.SCREEN_LOGSCREEN)
    data = log_rc.get_screen_data(comp.ip)
    assert data["type"] == "logs"
    assert _back_count(data["html"]) == 1
    assert ">BACK<" in data["html"]

    # Console sub-screen too.
    log_rc.navigate_screen(comp.ip, C.SCREEN_CONSOLESCREEN)
    data = log_rc.get_screen_data(comp.ip)
    assert data["type"] == "console"
    assert _back_count(data["html"]) == 1

    # Empty-log dead end still has BACK.
    comp.logs.clear()
    comp.internal_logs.clear()
    log_rc.navigate_screen(comp.ip, C.SCREEN_LOGSCREEN)
    data = log_rc.get_screen_data(comp.ip)
    assert "Log buffer empty" in data["html"]
    assert _back_count(data["html"]) == 1


@pytest.mark.parametrize(
    "ip, screen_type",
    [
        (C.IP_INTERNIC, C.SCREEN_LINKSSCREEN),
        (C.IP_INTERNIC, C.SCREEN_COMPANYINFO),
        (C.IP_ACADEMICDATABASE, C.SCREEN_ACADEMICSCREEN),
        (C.IP_UPLINKINTERNALSERVICES, C.SCREEN_BBSSCREEN),
        (C.IP_UPLINKINTERNALSERVICES, C.SCREEN_SWSALESSCREEN),
        (C.IP_UPLINKINTERNALSERVICES, C.SCREEN_HWSALESSCREEN),
        (C.IP_UPLINKINTERNALSERVICES, C.SCREEN_NEWSSCREEN),
        (C.IP_UPLINKINTERNALSERVICES, C.SCREEN_RANKINGSCREEN),
    ],
)
def test_back_control_on_world_sub_screens(rc, world, ip, screen_type):
    # Unlock any password-protected database so the sub-screen renders.
    if any(s.screen_type == C.SCREEN_PASSWORDSCREEN for s in world.computers[ip].screens):
        world.player.known_passwords[ip] = "test"
    rc.connect(ip)
    rc.navigate_screen(ip, screen_type)
    data = rc.get_screen_data(ip)
    assert data["type"] != "password"
    assert _back_count(data["html"]) == 1, f"{ip} screen {screen_type} lacks BACK"


def test_back_control_on_file_server(rc, world):
    for ip, comp in world.computers.items():
        if comp.files and any(s.screen_type == C.SCREEN_FILESERVERSCREEN for s in comp.screens):
            world.player.known_passwords[ip] = comp.accounts.get("admin", "test")
            rc.connect(ip)
            rc.navigate_screen(ip, C.SCREEN_FILESERVERSCREEN)
            data = rc.get_screen_data(ip)
            assert _back_count(data["html"]) == 1
            break
    else:  # pragma: no cover - generated world always has one
        pytest.skip("no file server in generated world")


def test_back_control_absent_on_password_and_menu(rc, world):
    ip = C.IP_ACADEMICDATABASE
    comp = world.computers[ip]
    assert any(s.screen_type == C.SCREEN_PASSWORDSCREEN for s in comp.screens)

    rc.connect(ip)
    data = rc.get_screen_data(ip)
    assert data["type"] == "password"
    assert _back_count(data["html"]) == 0
    assert ">BACK<" not in data["html"]

    rc.connect(C.IP_INTERNIC)
    rc.navigate_screen(C.IP_INTERNIC, C.SCREEN_MENUSCREEN)
    menu = rc.get_screen_data(C.IP_INTERNIC)
    assert menu["type"] == "menu"
    assert _back_count(menu["html"]) == 0
    assert ">BACK<" not in menu["html"]


def test_build_password_html_never_renders_back():
    html = ScreenHTMLBuilder.build_password_html("X - Password Required", "hint")
    assert "BACK" not in html
    assert "remoteNavigate" not in html


def test_back_control_absent_when_server_has_no_menu_screen(log_rc):
    comp = log_rc.state.computers["10.0.0.50"]
    comp.screens = [s for s in comp.screens if s.screen_type != C.SCREEN_MENUSCREEN]
    comp.screens.insert(0, ComputerScreen(screen_type=C.SCREEN_PASSWORDSCREEN))
    data = log_rc._render_log_screen(comp)
    assert _back_count(data["html"]) == 0
    data = log_rc._render_console_screen(comp)
    assert _back_count(data["html"]) == 0


# ======================================================================
# P1-6: log rows in the bounce chain are marked
# ======================================================================
def test_log_rows_matching_bounce_chain_are_tagged_yours(log_rc):
    state = log_rc.state
    comp = state.computers["10.0.0.50"]
    state.bounce.hops = ["10.0.0.1"]

    data = log_rc._render_log_screen(comp)
    by_ip = {entry["from"]: entry for entry in data["logs"]}
    assert by_ip["10.0.0.1"]["yours"] is True
    assert by_ip["198.51.100.7"]["yours"] is False
    assert data["html"].count("[YOURS]") == 1


def test_log_rows_match_connection_nodes_and_localhost(log_rc):
    state = log_rc.state
    comp = state.computers["10.0.0.50"]
    comp.add_log(AccessLog(log_time="3", from_ip="10.9.9.9", subject="Bounced"))
    comp.add_log(AccessLog(log_time="4", from_ip=state.player.localhost_ip, subject="Local"))
    state.bounce.hops = []
    state.connection.nodes = []
    from core.game_state import ConnectionNode
    state.connection.target_ip = comp.ip
    state.connection.nodes = [
        ConnectionNode(position=0, ip="10.9.9.9"),
        ConnectionNode(position=1, ip=comp.ip),
    ]

    data = log_rc._render_log_screen(comp)
    by_ip = {entry["from"]: entry for entry in data["logs"]}
    assert by_ip["10.9.9.9"]["yours"] is True
    assert by_ip[state.player.localhost_ip]["yours"] is True
    assert by_ip["198.51.100.7"]["yours"] is False


# ======================================================================
# P0-3: Password Breaker auto-advance flag + notification
# ======================================================================
def test_password_unlocked_flag_fires_once_on_auto_advance():
    state = GameState()
    comp = Computer(ip="10.0.0.60", name="Locked Box", computer_type=NodeType.INTERNAL_SRV)
    comp.screens = [
        ComputerScreen(screen_type=C.SCREEN_PASSWORDSCREEN, data1="open-sesame"),
        ComputerScreen(screen_type=C.SCREEN_MENUSCREEN),
        ComputerScreen(screen_type=C.SCREEN_LOGSCREEN),
    ]
    state.computers[comp.ip] = comp
    rc = RemoteController(state)

    rc.connect(comp.ip)
    first = rc.get_remote_state(comp.ip)
    assert first["current_screen"]["type"] == "password"
    assert first["password_unlocked"] is False

    # Simulate _complete_password_breaker storing the password.
    state.player.known_passwords[comp.ip] = "open-sesame"
    unlocked = rc.get_remote_state(comp.ip)
    assert unlocked["current_screen"]["type"] != "password"
    assert unlocked["password_unlocked"] is True

    # The transition is reported once; later reads see the unlocked screen only.
    again = rc.get_remote_state(comp.ip)
    assert again["current_screen"]["type"] != "password"
    assert again["password_unlocked"] is False


def test_password_cracked_notification_wired_in_js():
    js = _os_js()
    assert "data.password_unlocked" in js
    assert "Password cracked — you're in" in js


# ======================================================================
# P0-3 / P1-5 / P1-6 / P1-7: tutorial copy
# ======================================================================
def test_steps_still_eleven_in_order():
    assert len(STEPS) == 11
    assert STEPS[0]["title"] == "Boot Sequence"
    assert STEPS[10]["title"] == "Graduation"


def test_breach_step_copy_no_longer_says_then_log_in():
    step = STEPS[4]
    assert "then log in" not in step["text"].lower()
    assert "then log in" not in step["narration"].lower()
    assert "opens on its own" in step["text"]
    assert "PASSWORD BREAKER" in step["text"]


def test_map_steps_explain_click_semantics_and_connect_button():
    backbone = STEPS[1]["text"]
    assert "Click a node to add or remove a bounce hop; double-click it to connect." in backbone
    assert "SELECTED NODE" in backbone
    assert "CONNECT" in backbone
    assert "add or remove" in STEPS[3]["text"]


def test_cleanup_step_copy_mentions_bounce_chain_not_your_ip():
    text = STEPS[5]["text"]
    assert "bearing your IP" not in text
    assert "bounce chain" in text.lower()
    assert "first hop" in text.lower()
    assert "YOURS" in text


def test_delivery_step_names_world_map_and_missions():
    text = STEPS[7]["text"]
    assert "pinned on your <b>World Map</b>" in text
    assert "brief is in <b>Missions</b>" in text


# ======================================================================
# P2-8: completed tutorial replay state
# ======================================================================
def test_completed_tutorial_starts_at_zero_and_reports_done():
    state = GameState()
    app = TutorialApp(state)
    app.mark_done()
    data = app.init()
    assert data["done"] is True
    assert data["step"] == 0
    assert data["seen"] is True


def test_replay_note_rendered_on_step_zero_when_done():
    js = _os_js()
    assert "const replaying = !!(data && data.done);" in js
    assert "Tutorial complete — replaying from the top." in js
    assert "replaying && currentStep === 0" in js


# ======================================================================
# P0-1: Remote refresh after World Map connect
# ======================================================================
def test_map_connect_refreshes_an_already_open_remote_window():
    js = _os_js()
    assert js.count("await openApp('remote');") == 2
    assert js.count("refreshRemote();") >= 4
    # Both map paths (CONNECT button and marker double-click) refresh after opening.
    map_sel = js.split("async function mapConnectSelected()", 1)[1].split("async function mapClearChain", 1)[0]
    assert "await openApp('remote');" in map_sel
    assert "refreshRemote();" in map_sel
    dbl = js.split("const onDoubleClick = async (e) => {", 1)[1].split("};", 1)[0]
    assert "await openApp('remote');" in dbl
    assert "refreshRemote();" in dbl


# ======================================================================
# P1-5: bigger marker hit target
# ======================================================================
def test_map_markers_have_larger_invisible_hit_target():
    js = _os_js()
    assert "L.circleMarker([n.y, n.x], { radius: 13, stroke: false" in js
    assert "fillOpacity: 0 }" in js
    assert "[marker, hit].forEach" in js
    assert "mapHitMarkers[n.ip] = hit;" in js
    assert "radius:n.type===1?7:5" in js


# ======================================================================
# P1-4: Tutorial window pinned above other apps
# ======================================================================
def test_tutorial_pin_above_app_windows():
    js = _os_js()
    assert "function pinTutorialAbove()" in js
    assert "tw.el.style.zIndex = String(zIndexCounter + 1);" in js
    assert "else pinTutorialAbove();" in js  # focusWindow path
    assert "if (win.id !== 'window-tutorial') pinTutorialAbove();" in js  # startDrag path
    # Default placement clears Remote's top-left controls and the map list panel.
    assert "} else if (appId === 'tutorial') {" in js
    assert "win.style.left = '16px';" in js
    assert "area.height - h - 16" in js


# ======================================================================
# P0-2: JS side of BACK
# ======================================================================
def test_back_button_calls_remote_navigate_menu_screen():
    html = ScreenHTMLBuilder.build_back_html(True)
    assert 'onclick="remoteNavigate(3)"' in html
    assert ">BACK<" in html
    assert ScreenHTMLBuilder.build_back_html(False) == ""
