"""End-to-end coverage for the file-server chain.

Guards the path that previously had no test at all: a generated server exposes a
File Server screen, the screen renders COPY/DEL handlers, and running the
File_Copier / File_Deleter tools against a listed file actually moves or removes
it. Together these make MISSION_STEALFILE and MISSION_DELETEDATA reachable by
legitimate play rather than only by hand-injecting files into the VFS.
"""

from pathlib import Path

from mission_helpers import require_mission_of_type

from core import constants as C
from core.game_state import CPUCore, DataFile, GameState, NodeType
from core.hardware_engine import HardwareEngine
from core.mission_engine import (
    MISSION_DELETEDATA,
    MISSION_STEALFILE,
    accept_mission,
    complete_mission,
    verify_mission_completion,
)
from core.remote_controller import RemoteController
from core.store_engine import buy_software
from core.task_engine import start_task
from core.world_generator import generate_world


def _world() -> GameState:
    s = GameState()
    generate_world(s)
    s.player.uplink_rating = 16
    # Fast, stable gateway so task completion is deterministic.
    s.gateway.cpus = [CPUCore(id=1, base_speed=10, speed=10)]
    s.gateway.storage_overclock = 1.0
    return s


def _run_tool(state: GameState, tool: str, ip: str, filename: str) -> None:
    """Start a file tool and drive it straight to completion."""
    start_task(state, tool, 1, ip, {"filename": filename})
    task = state.tasks[-1]
    task.ticks_remaining = 0.1
    HardwareEngine.process_tasks(state, 1.0)
    assert task.ticks_remaining <= 0, f"{tool} did not complete"


def test_every_generated_server_has_a_file_server_screen():
    state = _world()
    servers = [c for c in state.computers.values() if c.computer_type != NodeType.GATEWAY]
    assert servers, "world generated no servers"
    missing = [
        f"{c.name} ({c.ip})"
        for c in servers
        if not any(s.screen_type == C.SCREEN_FILESERVERSCREEN for s in c.screens)
    ]
    assert not missing, f"servers without a file server screen: {missing}"


def test_file_server_screen_is_reachable_from_the_menu():
    state = _world()
    server_ip, server = next(
        (addr, machine) for addr, machine in state.computers.items() if machine.listed
    )
    rc = RemoteController(state)

    assert rc.connect(server_ip)["success"]
    assert state.connection._current_screen == C.SCREEN_MENUSCREEN

    options = rc._render_menu_screen(server)["options"]
    assert any(o["screen_type"] == C.SCREEN_FILESERVERSCREEN for o in options), options

    assert rc.navigate_screen(server_ip, C.SCREEN_FILESERVERSCREEN)["success"]
    screen = rc.get_remote_state(server_ip)["current_screen"]
    assert screen["type"] == "file_server"
    assert "files" in screen


def test_file_server_html_wires_copy_and_delete_handlers():
    """The buttons must name handlers that exist in web/js/os.js."""
    state = _world()
    server = next(c for c in state.computers.values() if c.files)
    html = RemoteController(state)._render_file_server(server)["html"]
    assert "serverCopyFile(" in html
    assert "serverDeleteFile(" in html

    os_js = (Path(__file__).resolve().parents[1] / "web" / "js" / "os.js").read_text(
        encoding="utf-8"
    )
    assert "function serverCopyFile(" in os_js, "COPY button has no JS handler"
    assert "function serverDeleteFile(" in os_js, "DEL button has no JS handler"


def test_file_copier_moves_a_server_file_into_the_gateway_vfs():
    state = _world()
    source = next(c for c in state.computers.values() if c.files)
    filename = source.files[0].filename
    before = {f.filename for f in state.vfs.files}

    _run_tool(state, "File_Copier", source.ip, filename)

    names = {f.filename for f in state.vfs.files}
    assert filename in names, f"{filename} was not copied into the VFS"
    assert names - before >= {filename}


def test_steal_file_mission_completes_through_the_file_copier():
    state = _world()
    mission = require_mission_of_type(state, MISSION_STEALFILE)
    accept_mission(state, mission.id)

    assert not verify_mission_completion(state, mission), "should not verify before the copy"

    _run_tool(state, "File_Copier", mission.target_computer_ip, mission.completion_b)

    assert verify_mission_completion(state, mission), "copy did not satisfy the mission"
    result = complete_mission(state, mission.id)
    assert result["success"] is True, result
    assert result["payment"] > 0


def test_delete_data_mission_completes_through_the_file_deleter():
    state = _world()
    mission = require_mission_of_type(state, MISSION_DELETEDATA)
    accept_mission(state, mission.id)

    target = state.computers[mission.target_computer_ip]
    data_files = [f.filename for f in target.files if f.file_type == 1]
    if not data_files:
        target.files.append(DataFile(filename="payload.dat", size=1, file_type=1))
        data_files = ["payload.dat"]

    for name in data_files:
        _run_tool(state, "File_Deleter", mission.target_computer_ip, name)

    assert [f for f in target.files if f.file_type == 1] == []
    assert verify_mission_completion(state, mission) is True
    assert complete_mission(state, mission.id)["success"] is True


def test_purchased_copier_accepts_the_humanized_store_name():
    """The store advertises 'File Copier' but the tool is 'File_Copier'.

    The file-server COPY button resolves the RAM entry ("File Copier v1") back to
    the internal name, so execute_hack must tolerate the humanized form.
    """
    state = _world()
    state.player.balance = 5000
    purchase = buy_software(state, "File Copier", 1)
    assert purchase["success"] is True, purchase

    stored = [f.filename for f in state.vfs.files if "Copier" in f.filename]
    assert stored == ["File Copier v1.0"], stored

    source_ip, source = next(
        (ip, comp) for ip, comp in state.computers.items() if comp.files
    )
    filename = source.files[0].filename

    result = RemoteController(state).execute_hack(
        source_ip, "File Copier v1.0", "file", filename
    )
    assert result["success"] is True, result

    task = state.tasks[-1]
    task.ticks_remaining = 0.1
    HardwareEngine.process_tasks(state, 1.0)
    assert any(f.filename == filename for f in state.vfs.files)
