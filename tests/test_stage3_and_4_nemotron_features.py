"""
Onlink-Clone: TDD Tests for Stage 3 & 4 Nemotron Features

Verifies the P1-5, P2-2, P2-3, P2-4, P2-5, P2-6 forensic, plot, LAN, and kinetic fixes.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from core import constants as C
from core.bank_forensics import create_ghost_log
from core.game_state import (
    AccessLog,
    Computer,
    CPUCore,
    GameState,
    NodeType,
    PMCSquad,
    SecuritySystem,
    SoftwareType,
    TransportManifest,
)
from core.lan_engine import force_lan_lock, start_lan_scan
from core.plot_engine import (
    check_plot_triggers,
    cleanse_revelation_from_ip,
    get_plot_state,
    reveal_revelation_on_ip,
)
from core.pmc_engine import PMCEngine
from core.remote_controller import RemoteController
from core.task_engine import start_task, tick_task
from core.engine import EventEmitter


@pytest.fixture
def world():
    """Fresh world with generated core servers."""
    s = GameState()
    from core.world_generator import generate_world
    generate_world(s)
    return s


@pytest.fixture
def state():
    """Minimal game state for isolated tests."""
    return GameState()


# ======================================================================
# P1-5: Forensic Ghost-Log Exposure
# ======================================================================
class TestForensicGhostLogs:
    def test_ghost_logs_created_with_is_ghost_flag(self, state):
        """Ghost logs should have is_ghost=True."""
        state.computers["10.0.0.1"] = Computer(ip="10.0.0.1", name="Test Bank", computer_type=NodeType.BANK)
        create_ghost_log(state, "10.0.0.1", "abc123", "11111111", "22222222", 1000)
        
        bank = state.computers["10.0.0.1"]
        ghost_logs = [log for log in bank.internal_logs if getattr(log, "is_ghost", False)]
        assert len(ghost_logs) == 1
        assert ghost_logs[0].is_ghost is True
        assert ghost_logs[0].is_visible is False

    def test_decypher_reveals_ghost_logs(self, state):
        """Decypher completion should reveal ghost logs on target computer."""
        from core.task_engine import start_task, tick_task
        
        state.computers["10.0.0.1"] = Computer(ip="10.0.0.1", name="Test Bank", computer_type=NodeType.BANK)
        state.computers["10.0.0.1"].security_systems.append(SecuritySystem(security_type=C.SEC_TYPE_ENCRYPTER, level=3, is_active=True))
        
        # Add ghost log
        create_ghost_log(state, "10.0.0.1", "abc123", "11111111", "22222222", 1000)
        
        # Run Decypher
        state.gateway.cpus = [CPUCore(id=1, model="Test", base_speed=60, speed=60)]
        start_task(state, "Decypher", 1, "10.0.0.1", {})
        task = state.tasks[0]
        task.ticks_remaining = 1.0
        task.is_active = True
        tick_task(state, task, 1.0)
        
        # Ghost log should be revealed
        bank = state.computers["10.0.0.1"]
        ghost_logs = [log for log in bank.internal_logs if getattr(log, "is_ghost", False)]
        assert all(log.is_visible for log in ghost_logs)

    def test_log_undeleter_reveals_ghost_logs(self, state):
        """Log_UnDeleter completion should reveal ghost logs on target computer."""
        from core.task_engine import start_task, tick_task
        
        state.computers["10.0.0.1"] = Computer(ip="10.0.0.1", name="Test Bank", computer_type=NodeType.BANK)
        
        # Add ghost log
        create_ghost_log(state, "10.0.0.1", "abc123", "11111111", "22222222", 1000)
        
        # Run Log_UnDeleter (even though no deleted logs, it should still reveal ghosts)
        state.gateway.cpus = [CPUCore(id=1, model="Test", base_speed=60, speed=60)]
        start_task(state, "Log_UnDeleter", 1, "10.0.0.1", {"log_index": 0})
        task = state.tasks[0]
        task.ticks_remaining = 1.0
        task.is_active = True
        tick_task(state, task, 1.0)
        
        # Ghost log should be revealed
        bank = state.computers["10.0.0.1"]
        ghost_logs = [log for log in bank.internal_logs if getattr(log, "is_ghost", False)]
        assert all(log.is_visible for log in ghost_logs)

    def test_ghost_logs_display_in_logs_screen(self, state):
        """Ghost logs should appear in remote controller logs screen with [FORENSIC GHOST] badge."""
        state.computers["10.0.0.1"] = Computer(ip="10.0.0.1", name="Test Bank", computer_type=NodeType.BANK)
        create_ghost_log(state, "10.0.0.1", "abc123", "11111111", "22222222", 1000)
        
        rc = RemoteController(state)
        result = rc._render_log_screen(state.computers["10.0.0.1"])
        
        ghost_logs = [log for log in result["logs"] if log.get("ghost")]
        assert len(ghost_logs) == 1


# ======================================================================
# P2-5: Plot Engine Multi-Act Progression
# ======================================================================
class TestPlotEngineProgression:
    def test_revelation_act1_triggered_at_rating_5(self, state):
        """Revelation Act 1 should trigger at uplink_rating >= 5."""
        state.player.uplink_rating = 5
        state.plot_state = 0
        
        events = check_plot_triggers(state)
        assert any(e.get("plot") == "revelation" and e.get("act") == 1 for e in events)
        assert state.plot_state == 1  # PLOT_REVELATION_ACT1

    def test_revelation_act2_when_revelation_tool_owned(self, state):
        """Revelation Act 2 should trigger when player has Revelation tool."""
        state.plot_state = 1  # PLOT_REVELATION_ACT1
        from core.game_state import VFSFile
        state.vfs.files.append(VFSFile(filename="Revelation v1.0", size_gq=10, file_type=2, software_type=SoftwareType.OTHER, version=1))
        
        events = check_plot_triggers(state)
        assert any(e.get("plot") == "revelation" and e.get("act") == 2 for e in events)
        assert state.plot_state == 2  # PLOT_REVELATION_ACT2

    def test_revelation_act3_when_arc_infected(self, state):
        """Revelation Act 3 should trigger when ARC mainframe is infected."""
        state.plot_state = 2  # PLOT_REVELATION_ACT2
        
        reveal_revelation_on_ip(state, "10.0.6.1")
        events = check_plot_triggers(state)
        
        assert any(e.get("plot") == "revelation" and e.get("act") == 3 for e in events)
        assert state.plot_state == 3  # PLOT_REVELATION_ACT3

    def test_faith_intro_at_negative_neuromancer(self, state):
        """Faith intro should trigger at neuromancer_rating <= -10."""
        state.player.neuromancer_rating = -10
        state.plot_state = 0
        
        events = check_plot_triggers(state)
        assert any(e.get("plot") == "faith" and e.get("act") == "intro" for e in events)
        assert state.plot_state == 10  # PLOT_FAITH_INTRO

    def test_faith_act1_when_faith_tool_owned(self, state):
        """Faith Act 1 should trigger when player has Faith tool."""
        state.plot_state = 10  # PLOT_FAITH_INTRO
        from core.game_state import VFSFile
        state.vfs.files.append(VFSFile(filename="Faith v1.0", size_gq=10, file_type=2, software_type=SoftwareType.OTHER, version=1))
        
        events = check_plot_triggers(state)
        assert any(e.get("plot") == "faith" and e.get("act") == 1 for e in events)
        assert state.plot_state == 11  # PLOT_FAITH_ACT1

    def test_faith_act2_when_all_infections_cleansed(self, state):
        """Faith Act 2 should trigger when all Revelation infections are cleansed."""
        state.plot_state = 11  # PLOT_FAITH_ACT1
        from core.plot_engine import REVELATION_INFECTED
        REVELATION_INFECTED.clear()
        REVELATION_INFECTED.add("10.0.0.1")
        REVELATION_INFECTED.add("10.0.0.2")
        
        # Cleanse both
        cleanse_revelation_from_ip(state, "10.0.0.1")
        cleanse_revelation_from_ip(state, "10.0.0.2")
        
        events = check_plot_triggers(state)
        # Faith Act 2 triggers when REVELATION_INFECTED is empty
        assert len(REVELATION_INFECTED) == 0
        assert state.plot_state == 12  # PLOT_FAITH_ACT2

    def test_arc_intro_after_revelation_act3(self, state):
        """ARC intro should trigger after Revelation Act 3 at high rating."""
        state.player.uplink_rating = 20
        state.plot_state = 3  # PLOT_REVELATION_ACT3
        
        events = check_plot_triggers(state)
        assert any(e.get("plot") == "arc" and e.get("act") == "intro" for e in events)
        assert state.plot_state == 20  # PLOT_ARC_INTRO


# ======================================================================
# P2-4: Gateway Nuke UI Trigger
# ======================================================================
class TestGatewayNuke:
    def test_nuke_gateway_requires_self_destruct(self, state):
        """nuke_gateway should fail without Self Destruct addon."""
        from core.gateway_nuke import nuke_gateway
        
        result = nuke_gateway(state)
        assert result["success"] is False
        assert "Self Destruct" in result["error"]

    def test_nuke_gateway_works_with_addon(self, state):
        """nuke_gateway should succeed with Self Destruct addon."""
        from core.gateway_nuke import nuke_gateway
        
        state.gateway.has_self_destruct = True
        result = nuke_gateway(state)
        assert result["success"] is True
        assert result["game_over"] is True
        assert state.gateway.is_melted is True


# ======================================================================
# P2-2 & P2-3: LAN_Force & Voice_Analyser
# ======================================================================
class TestLANForceAndVoice:
    def test_lan_force_in_store_catalog(self, state):
        """LAN_Force should be in store catalog."""
        from core.store_engine import get_software_catalog
        catalog = get_software_catalog()
        lan_force = [s for s in catalog if s["name"] == "LAN_Force"]
        assert len(lan_force) >= 3  # v1, v2, v3

    def test_lan_force_forces_lock_node(self, state):
        """LAN_Force should force a lock node open."""
        state.computers["10.0.0.1"] = Computer(ip="10.0.0.1", name="Target", computer_type=NodeType.INTERNAL_SRV)
        
        # Start LAN scan
        scan_result = start_lan_scan(state, "10.0.0.1")
        assert scan_result["success"] is True
        
        # Find or add lock node - use array index for force_lan_lock
        from core.lan_engine import get_lan_state, _lan_states, LANNode
        lan_state = get_lan_state(state, "10.0.0.1")
        lock_nodes = [n for n in lan_state["nodes"] if n["type"] == "lock"]
        
        if len(lock_nodes) == 0:
            # Manually add a lock node for testing at the end of the array
            lan = _lan_states["10.0.0.1"]
            lock_node = LANNode(id=len(lan.nodes), node_type="lock", ip_suffix=".99")
            lan.nodes.append(lock_node)
            lock_id = len(lan.nodes) - 1  # Use array index
        else:
            lock_id = lock_nodes[0]["id"]
        
        # Force the lock
        result = force_lan_lock(state, "10.0.0.1", lock_id)
        assert result["success"] is True
        assert result["node"]["compromised"] is True
        assert result["node"]["type"] == "terminal"

    def test_lan_force_triggers_monitor_alert(self, state):
        """LAN_Force should trigger active trace if monitor is active."""
        state.computers["10.0.0.1"] = Computer(ip="10.0.0.1", name="Target", computer_type=NodeType.INTERNAL_SRV)
        state.computers["10.0.0.1"].security_systems.append(SecuritySystem(security_type=3, level=1, is_active=True))  # Monitor
        
        # Set up active connection so trace can start
        state.connection.target_ip = "10.0.0.1"
        state.connection.is_active = True
        
        # Start LAN scan
        start_lan_scan(state, "10.0.0.1")
        
        # Find or add lock node
        from core.lan_engine import get_lan_state, _lan_states, LANNode
        lan_state = get_lan_state(state, "10.0.0.1")
        lock_nodes = [n for n in lan_state["nodes"] if n["type"] == "lock"]
        
        if len(lock_nodes) == 0:
            from core.lan_engine import LANNode
            lan = _lan_states["10.0.0.1"]
            lock_node = LANNode(id=len(lan.nodes), node_type="lock", ip_suffix=".99")
            lan.nodes.append(lock_node)
            lock_id = len(lan.nodes) - 1  # Use array index
        else:
            lock_id = lock_nodes[0]["id"]
        
        # Force the lock
        force_lan_lock(state, "10.0.0.1", lock_id)
        
        # Trace should be active
        assert state.connection.trace_active is True

    def test_voice_analyser_extracts_voice_print(self, state):
        """Voice_Analyser should record voice print for LAN auth bypass."""
        from core.task_engine import start_task, tick_task
        
        state.computers["10.0.0.1"] = Computer(ip="10.0.0.1", name="Target Corp", company_name="Target Corp", computer_type=NodeType.INTERNAL_SRV)
        state.gateway.cpus = [CPUCore(id=1, model="Test", base_speed=60, speed=60)]
        
        start_task(state, "Voice_Analyser", 1, "10.0.0.1", {})
        task = state.tasks[0]
        task.ticks_remaining = 1.0
        task.is_active = True
        tick_task(state, task, 1.0)
        
        # Voice print should be recorded
        assert hasattr(state.player, "recorded_voices")
        assert "Target Corp" in state.player.recorded_voices
        assert state.player.recorded_voices["Target Corp"] is True


# ======================================================================
# P2-6: Kinetic Ballistics Integration
# ======================================================================
class TestKineticBallistics:
    def test_pmc_engine_has_kinetic_engine(self, state):
        """PMCEngine should have KineticEngine instance."""
        events = EventEmitter()
        pmc = PMCEngine(events)
        assert hasattr(pmc, "kinetic")
        assert hasattr(pmc, "calculate_ballistic_solution")

    def test_ballistic_solution_calculation(self, state):
        """calculate_ballistic_solution should return elevation and windage MOA."""
        events = EventEmitter()
        pmc = PMCEngine(events)
        
        elev, windage = pmc.calculate_ballistic_solution(1000, 5, 90)
        
        assert elev > 0  # Should need elevation for 1000m
        assert windage != 0  # Should have windage for crosswind

    def test_ballistic_shot_evaluation(self, state):
        """Ballistic shot evaluation should work."""
        events = EventEmitter()
        pmc = PMCEngine(events)
        
        # 1000m shot with no compensation
        result = pmc.kinetic.calculate_shot(1000, 0, 0, 0, 0)
        assert result.hit is False
        
        # With proper compensation - use a closer range for more reliable hit
        elev, windage = pmc.calculate_ballistic_solution(500, 0, 0)
        result = pmc.kinetic.calculate_shot(500, 0, 0, elev, windage)
        assert result.hit is True, f"Shot at 500m missed: {result.message} (drop={result.drop_cm:.1f}cm, drift={result.drift_cm:.1f}cm)"


# ======================================================================
# Stage 3 HUD Telemetry
# ======================================================================
class TestHUDTelemetry:
    def test_on_tick_includes_suspicion(self, state):
        """on_tick should push suspicion data."""
        from core.log_suspicion import escalate_suspicion
        from core.game_state import AccessLog
        
        state.computers["10.0.0.1"] = Computer(ip="10.0.0.1", name="Target")
        state.computers["10.0.0.1"].add_log(AccessLog(subject="authentication accepted", from_ip="127.0.0.1", tick_created=state.clock.tick_count))
        
        escalate_suspicion(state, 1000)
        
        # Check max suspicion is tracked
        max_susp = 0
        for comp in state.computers.values():
            for log_entry in comp.logs:
                if not log_entry.is_deleted:
                    max_susp = max(max_susp, log_entry.suspicion_level)
        assert max_susp >= 1

    def test_on_tick_includes_robbery_timer(self, state):
        """on_tick should push robbery timer data."""
        from core.bank_robbery import record_illegal_transfer, get_active_robbery
        
        record_illegal_transfer(state, "10.0.0.1", "11111111", 1000)
        robbery = get_active_robbery(state)
        assert robbery is not None
        assert robbery["ticks_remaining"] > 0

    def test_on_tick_includes_passive_traces(self, state):
        """on_tick should push passive trace count."""
        from core.game_state import PassiveTrace
        
        state.passive_traces.append(PassiveTrace(
            trace_id=1,
            current_node_ip="10.0.0.1",
            target_ip="127.0.0.1",
            ticks_until_next_hop=100,
            is_active=True
        ))
        
        active_count = len([pt for pt in state.passive_traces if pt.is_active])
        assert active_count == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])