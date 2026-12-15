
from core.connection_manager import connect, get_log_list
from core.game_state import AccessLog, Computer, GameState, VFSFile
from core.hardware_engine import HardwareEngine
from core.remote_controller import RemoteController
from core.store_engine import buy_software
from core.task_engine import start_task, tick_task


def test_internal_logs_created_on_connection():
    state = GameState()
    state.computers["1.1.1.1"] = Computer(ip="1.1.1.1", name="Target")

    # Connect should create logs
    connect(state, "1.1.1.1")

    target = state.computers["1.1.1.1"]
    assert len(target.logs) > 0, "Public logs should be created"
    assert hasattr(target, "internal_logs"), "Computer should have internal_logs attribute"
    assert len(target.internal_logs) == len(target.logs), "Internal logs should mirror public logs on creation"
    assert target.internal_logs[0].subject == target.logs[0].subject

def test_log_deleter_does_not_affect_internal_logs():
    state = GameState()
    target = Computer(ip="1.1.1.1", name="Target")
    target.logs = [AccessLog(subject="Connection", from_ip="127.0.0.1")]
    # Manual setup of internal logs for this test
    target.internal_logs = [AccessLog(subject="Connection", from_ip="127.0.0.1")]
    state.computers["1.1.1.1"] = target

    # Start Log_Deleter v3 (Standard Delete All)
    start_task(state, "Log_Deleter", 3, "1.1.1.1", {"log_index": 0})
    task = state.tasks[0]
    task.ticks_remaining = 1.0

    # Tick to completion
    tick_task(state, task, 1.0)

    assert all(log_entry.is_deleted for log_entry in target.logs), "Public logs should be deleted"
    assert all(not log_entry.is_deleted for log_entry in target.internal_logs), "Internal logs should REMAIN untouched by v3"
    assert len(target.internal_logs) == 1, "Internal log count should be preserved"

def test_log_deleter_v4_purges_internal_logs():
    state = GameState()
    target = Computer(ip="1.1.1.1", name="Target")
    target.add_log(AccessLog(subject="Connection", from_ip="127.0.0.1"))
    state.computers["1.1.1.1"] = target

    # Start Log_Deleter v4 (Purge)
    start_task(state, "Log_Deleter", 4, "1.1.1.1", {})
    task = state.tasks[0]
    task.ticks_remaining = 1.0

    tick_task(state, task, 1.0)

    assert all(log_entry.is_deleted for log_entry in target.logs), "Public logs should be deleted"
    assert all(log_entry.is_deleted for log_entry in target.internal_logs), "Internal logs should be PURGED by v4"


def _target_with_two_logs() -> tuple[GameState, Computer]:
    """A server where someone else logged in first (index 0), then the player (index 1)."""
    state = GameState()
    target = Computer(ip="1.1.1.1", name="Target")
    target.add_log(AccessLog(subject="Connection Established", from_ip="99.99.99.99"))
    target.add_log(AccessLog(subject="Connection Established", from_ip="127.0.0.1"))
    state.computers["1.1.1.1"] = target
    return state, target


def _finish_task(state: GameState) -> None:
    task = state.tasks[0]
    task.ticks_remaining = 1.0
    tick_task(state, task, 1.0)


def test_log_deleter_v1_deletes_the_named_entry():
    state, target = _target_with_two_logs()

    start_task(state, "Log_Deleter", 1, "1.1.1.1", {"log_index": 1})
    _finish_task(state)

    assert target.logs[1].is_deleted, "The entry DELETE was pressed on should be deleted"
    assert not target.logs[0].is_deleted, "Someone else's older entry should be left alone"


def test_log_deleter_v1_out_of_range_index_deletes_nothing():
    state, target = _target_with_two_logs()

    start_task(state, "Log_Deleter", 1, "1.1.1.1", {"log_index": 5})
    _finish_task(state)

    assert not any(log_entry.is_deleted for log_entry in target.logs)


def test_log_deleter_v1_without_index_deletes_oldest_visible():
    state, target = _target_with_two_logs()

    start_task(state, "Log_Deleter", 1, "1.1.1.1", {})
    _finish_task(state)

    assert target.logs[0].is_deleted
    assert not target.logs[1].is_deleted


def test_logs_screen_delete_button_removes_the_players_own_entry():
    """Same path as the Logs screen's DELETE button (os.js deleteRemoteLog -> execute_hack)."""
    state, target = _target_with_two_logs()
    state.vfs.files = [VFSFile(filename="log_deleter.exe")]
    state.player.known_ips.append("1.1.1.1")  # already on the map, so connect writes no profile
    connect(state, "1.1.1.1", bounce_ips=[])  # adds a third entry from the player
    rc = RemoteController(state)

    own = [e for e in get_log_list(state) if e["from_ip"] == "127.0.0.1"]
    assert len(own) == 2
    for entry in own:
        res = rc.execute_hack("1.1.1.1", "Log Deleter", "log", str(entry["index"]))
        assert res["success"] is True, res
        for _ in range(1_000):
            HardwareEngine.process_tick(state, 1.0)
            state.tasks = [t for t in state.tasks if t.is_active]
            if not state.tasks:
                break
        assert not state.tasks

    remaining = get_log_list(state)
    assert [e["from_ip"] for e in remaining] == ["99.99.99.99"]


def _logs_screen_with_kit(*bought_versions: int) -> tuple[GameState, Computer, RemoteController]:
    """Two-log target, the starting log_deleter.exe, plus any Log Deleter versions bought in the shop."""
    state, target = _target_with_two_logs()
    state.vfs.files = [VFSFile(filename="log_deleter.exe", version=1)]
    state.player.balance = 100_000
    for version in bought_versions:
        assert buy_software(state, "Log Deleter", version)["success"] is True
    state.player.known_ips.append("1.1.1.1")
    connect(state, "1.1.1.1", bounce_ips=[])
    return state, target, RemoteController(state)


def _press_delete(state: GameState, rc: RemoteController, tool_name: str, index: int):
    res = rc.execute_hack("1.1.1.1", tool_name, "log", str(index))
    assert res["success"] is True, res
    task = next(t for t in state.tasks if t.task_id == res["task_id"])
    _finish_task(state)
    return task


def test_logs_screen_delete_uses_bought_log_deleter_v3():
    """os.js deleteRemoteLog sends the bare name "Log Deleter"; a bought v3 should run, not v1."""
    state, target, rc = _logs_screen_with_kit(3)

    task = _press_delete(state, rc, "Log Deleter", 1)

    assert task.tool_version == 3
    assert get_log_list(state) == [], "v3 deletes every visible log"


def test_logs_screen_delete_uses_bought_log_deleter_v4():
    state, target, rc = _logs_screen_with_kit(4)

    task = _press_delete(state, rc, "Log Deleter", 1)

    assert task.tool_version == 4
    assert all(log_entry.is_deleted for log_entry in target.internal_logs), "v4 also purges internal logs"


def test_logs_screen_delete_with_starting_kit_still_uses_v1():
    state, target, rc = _logs_screen_with_kit()

    task = _press_delete(state, rc, "Log Deleter", 1)

    assert task.tool_version == 1
    assert target.logs[1].is_deleted
    assert not target.logs[0].is_deleted


def test_explicit_version_in_tool_name_is_honoured():
    state, target, rc = _logs_screen_with_kit(3)

    task = _press_delete(state, rc, "Log Deleter v1.0", 1)

    assert task.tool_version == 1
    assert target.logs[1].is_deleted
    assert not target.logs[0].is_deleted
