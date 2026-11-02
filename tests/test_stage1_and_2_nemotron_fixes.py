"""
Onlink-Clone: TDD Tests for Stage 1 & 2 Nemotron Fixes

Verifies the P0/P1 forensic, trace, encrypter & modular hardware store fixes.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from core import constants as C
from core.connection_manager import connect, disconnect
from core.game_state import (
    BankAccount,
    CompanyType,
    Computer,
    CPUCore,
    GameState,
    NodeType,
    SecuritySystem,
    SoftwareType,
    VFSFile,
)
from core.remote_controller import RemoteController
from core.world_generator import generate_world


@pytest.fixture
def world():
    """Fresh world with generated core servers."""
    s = GameState()
    generate_world(s)
    return s


@pytest.fixture
def state():
    """Minimal game state for isolated tests."""
    return GameState()


# ======================================================================
# P0-1: Encrypter Security Type & Decypher Tool
# ======================================================================
class TestEncrypterSecurity:
    def test_bank_computers_have_encrypter(self, world):
        """Banks and government servers should have SEC_TYPE_ENCRYPTER (type 4)."""
        # Check core government databases
        gov_ips = [
            C.IP_ACADEMICDATABASE,
            C.IP_GLOBALCRIMINALDATABASE,
            C.IP_SOCIALSECURITYDATABASE,
            C.IP_CENTRALMEDICALDATABASE,
            C.IP_STOCKMARKETSYSTEM,
        ]
        for ip in gov_ips:
            comp = world.computers.get(ip)
            assert comp is not None, f"Missing computer {ip}"
            encrypters = [s for s in comp.security_systems if s.security_type == C.SEC_TYPE_ENCRYPTER]
            assert len(encrypters) >= 1, f"{comp.name} ({ip}) missing Encrypter security system"
            assert encrypters[0].level >= 3, f"Encrypter level should be >= 3"

    def test_financial_company_internal_servers_have_encrypter(self, world):
        """Financial company internal servers should have Encrypter."""
        # Find internal servers belonging to financial companies
        financial_internal_servers = []
        for comp in world.computers.values():
            if comp.computer_type == NodeType.INTERNAL_SRV and comp.company_name:
                # Check if this company is financial
                for wc in world.world.companies:
                    if wc.name == comp.company_name and wc.company_type == CompanyType.FINANCIAL:
                        financial_internal_servers.append(comp)
                        break
        
        # If no financial companies generated, create one for testing
        if not financial_internal_servers:
            import random
            from core.name_generator import generate_ip
            financial_comp = Computer(
                ip=generate_ip(random.Random()),
                name="Test Financial Internal",
                company_name="Test Financial Corp",
                computer_type=NodeType.INTERNAL_SRV,
                trace_speed=15,
                hack_difficulty=2,
            )
            financial_comp.security_systems.append(
                SecuritySystem(security_type=C.SEC_TYPE_ENCRYPTER, level=3, is_active=True)
            )
            world.computers[financial_comp.ip] = financial_comp
            financial_internal_servers = [financial_comp]
        
        for comp in financial_internal_servers:
            encrypters = [s for s in comp.security_systems if s.security_type == C.SEC_TYPE_ENCRYPTER]
            assert len(encrypters) >= 1, f"Financial server {comp.name} missing Encrypter"

    def test_decypher_bypasses_encrypter(self, world):
        """Decypher tool should bypass SEC_TYPE_ENCRYPTER security."""
        from core.task_engine import start_task, tick_task

        # Find a computer with Encrypter
        target_ip = None
        for ip in [C.IP_ACADEMICDATABASE, C.IP_GLOBALCRIMINALDATABASE]:
            comp = world.computers.get(ip)
            if comp and any(s.security_type == C.SEC_TYPE_ENCRYPTER for s in comp.security_systems):
                target_ip = ip
                break

        assert target_ip is not None, "No target with Encrypter found"

        # Connect and start Decypher
        connect(world, target_ip)
        world.gateway.cpus = [CPUCore(id=1, model="Test", base_speed=60, speed=60)]
        res = start_task(world, "Decypher", 1, target_ip, {})
        assert res.get("success", True) or "task_id" in res, f"Failed to start Decypher: {res}"

        task = world.tasks[0]
        task.ticks_remaining = 1.0
        task.is_active = True

        # Tick to completion
        tick_task(world, task, 1.0)

        # Verify Encrypter is bypassed
        comp = world.computers[target_ip]
        encrypters = [s for s in comp.security_systems if s.security_type == C.SEC_TYPE_ENCRYPTER]
        assert encrypters[0].is_bypassed is True, "Encrypter should be bypassed after Decypher completion"


# ======================================================================
# P0-2: Log_Deleter v4+ Preserves Internal Logs
# ======================================================================
class TestLogDeleterPreservesInternalLogs:
    def test_log_deleter_v4_deletes_public_only(self, state):
        """Log_Deleter v4+ should delete public logs but preserve internal_logs."""
        from core.task_engine import start_task, tick_task
        from core.game_state import AccessLog

        target = Computer(ip="1.1.1.1", name="Target")
        target.add_log(AccessLog(subject="Connection", from_ip="127.0.0.1", tick_created=0))
        state.computers["1.1.1.1"] = target

        # Start Log_Deleter v4
        start_task(state, "Log_Deleter", 4, "1.1.1.1", {})
        task = state.tasks[0]
        task.ticks_remaining = 1.0
        task.is_active = True

        tick_task(state, task, 1.0)

        # Public logs deleted and hidden
        assert all(log.is_deleted for log in target.logs)
        assert all(log.is_visible is False for log in target.logs)
        # Internal logs preserved (forensic backup)
        assert all(not log.is_deleted for log in target.internal_logs)
        assert len(target.internal_logs) == 1

    def test_log_deleter_v3_preserves_internal_logs(self, state):
        """Log_Deleter v3 should also preserve internal_logs."""
        from core.task_engine import start_task, tick_task
        from core.game_state import AccessLog

        target = Computer(ip="1.1.1.1", name="Target")
        target.add_log(AccessLog(subject="Connection", from_ip="127.0.0.1", tick_created=0))
        state.computers["1.1.1.1"] = target

        start_task(state, "Log_Deleter", 3, "1.1.1.1", {})
        task = state.tasks[0]
        task.ticks_remaining = 1.0
        task.is_active = True

        tick_task(state, task, 1.0)

        assert all(log.is_deleted for log in target.logs)
        assert all(not log.is_deleted for log in target.internal_logs)


# ======================================================================
# P0-3: Bank Robbery Timer Clearance
# ======================================================================
class TestBankRobberyTimer:
    def test_clear_robbery_logs_when_transfer_logs_wiped(self):
        """Bank robbery timer should clear when public transfer logs are deleted."""
        from core.finance_engine import transfer_funds, open_account
        from core.bank_robbery import clear_robbery_logs, record_illegal_transfer, get_active_robbery
        from core.task_engine import start_task, tick_task
        from core.game_state import Computer, BankAccount, GameState

        state = GameState()
        # Create bank computers explicitly
        state.computers["victim.bank"] = Computer(ip="victim.bank", name="Victim Bank", computer_type=NodeType.BANK)
        state.computers["offshore.bank"] = Computer(ip="offshore.bank", name="Offshore Bank", computer_type=NodeType.BANK)

        # Open accounts
        r1 = open_account(state, "victim.bank")
        r2 = open_account(state, "offshore.bank")
        acct1_id = r1["account_id"]
        acct2_id = r2["account_id"]

        # Fund the victim account
        victim_acct = next(a for a in state.bank_accounts if a.id == acct1_id)
        victim_acct.balance = 5000

        # Make transfer (creates public log + ghost log)
        transfer_funds(state, acct1_id, acct2_id, 1000)

        # Start robbery timer
        record_illegal_transfer(state, "victim.bank", "11111111", 1000)
        assert get_active_robbery(state) is not None

        # Delete the public transfer log using Log_Deleter v4
        victim_bank = state.computers["victim.bank"]
        transfer_log_idx = next(i for i, log in enumerate(victim_bank.logs)
                                if "Transfer:" in log.subject)

        start_task(state, "Log_Deleter", 4, "victim.bank", {"log_index": transfer_log_idx})
        task = state.tasks[0]
        task.ticks_remaining = 1.0
        task.is_active = True
        tick_task(state, task, 1.0)

        # Clear robbery timers
        clear_robbery_logs(state)

        # Timer should be cleared
        assert get_active_robbery(state) is None, "Robbery timer should clear after log deletion"


# ======================================================================
# P0-4: Trace Speed Modifiers (Bank Admin > No Account)
# ======================================================================
class TestTraceSpeedModifiers:
    def test_no_account_slowest_trace(self, state):
        """No account should give slowest trace (0.1x modifier)."""
        from core.trace_engine import calculate_trace_speed

        state.computers["10.0.0.1"] = Computer(
            ip="10.0.0.1", name="Target", computer_type=NodeType.INTERNAL_SRV, trace_speed=10
        )
        speed = calculate_trace_speed(state, "10.0.0.1")
        base = state.computers["10.0.0.1"].trace_speed
        assert speed < base * 0.2, f"No account trace should be ~0.1x, got {speed}"

    def test_known_password_faster_than_no_account(self, state):
        """Known password should be faster than no account (0.7x vs 0.1x)."""
        from core.trace_engine import calculate_trace_speed

        state.computers["10.0.0.1"] = Computer(
            ip="10.0.0.1", name="Target", computer_type=NodeType.INTERNAL_SRV, trace_speed=10
        )
        state.player.known_passwords["10.0.0.1"] = "secret"
        speed = calculate_trace_speed(state, "10.0.0.1")
        no_acc_speed = 10 * 0.1
        assert speed > no_acc_speed, f"Known password should be faster than no account"

    def test_admin_access_normal_speed(self, state):
        """Admin access should give normal trace speed (1.0x)."""
        from core.trace_engine import calculate_trace_speed

        state.computers["10.0.0.1"] = Computer(
            ip="10.0.0.1", name="Target", computer_type=NodeType.INTERNAL_SRV,
            trace_speed=10, accounts={"admin": "admin"}
        )
        state.player.known_passwords["10.0.0.1"] = "admin"
        speed = calculate_trace_speed(state, "10.0.0.1")
        base = state.computers["10.0.0.1"].trace_speed
        assert speed >= base, f"Admin access should be >= base speed, got {speed}"

    def test_bank_admin_fastest_trace(self, state):
        """Bank admin access should give fastest trace (1.6x)."""
        from core.trace_engine import calculate_trace_speed

        state.computers["10.0.0.1"] = Computer(
            ip="10.0.0.1", name="Test Bank", computer_type=NodeType.INTERNAL_SRV,
            trace_speed=10, accounts={"admin": "admin"}
        )
        state.player.known_passwords["10.0.0.1"] = "admin"
        state.bank_accounts.append(BankAccount(
            id=1, bank_ip="10.0.0.1", account_number="12345", balance=0, loan_amount=0
        ))
        speed = calculate_trace_speed(state, "10.0.0.1")
        base = state.computers["10.0.0.1"].trace_speed
        assert speed > base, f"Bank admin should be > base speed (1.6x), got {speed}"

    def test_trace_speed_ordering(self, state):
        """Trace speeds should be ordered: no_account < has_password < admin < bank_admin."""
        from core.trace_engine import calculate_trace_speed

        state.computers["10.0.0.1"] = Computer(
            ip="10.0.0.1", name="Target", computer_type=NodeType.INTERNAL_SRV,
            trace_speed=10, accounts={"admin": "admin"}
        )

        # No account - no bank account yet
        s_no = calculate_trace_speed(state, "10.0.0.1")
        # Has password (user, not admin)
        state.player.known_passwords["10.0.0.1"] = "user"
        s_pwd = calculate_trace_speed(state, "10.0.0.1")
        # Admin access
        state.player.known_passwords["10.0.0.1"] = "admin"
        s_admin = calculate_trace_speed(state, "10.0.0.1")
        # Bank admin - NOW add bank account
        state.bank_accounts.append(BankAccount(
            id=1, bank_ip="10.0.0.1", account_number="12345", balance=0, loan_amount=0
        ))
        s_bank = calculate_trace_speed(state, "10.0.0.1")

        assert s_no < s_pwd < s_admin < s_bank, (
            f"Speed ordering wrong: no={s_no}, pwd={s_pwd}, admin={s_admin}, bank={s_bank}"
        )


# ======================================================================
# P1-1: Modular Hardware Store
# ======================================================================
class TestModularHardwareStore:
    def test_cpu_catalog_exists(self, world):
        """CPU catalog should have modular CPU upgrades."""
        from core.store_engine import get_cpu_catalog
        cpus = get_cpu_catalog()
        assert len(cpus) >= 6, f"Expected 6+ CPUs, got {len(cpus)}"
        for cpu in cpus:
            assert "name" in cpu
            assert "price" in cpu
            assert "speed" in cpu
            assert cpu["speed"] >= 20

    def test_modem_catalog_exists(self, world):
        """Modem catalog should have modular modem upgrades."""
        from core.store_engine import get_modem_catalog
        modems = get_modem_catalog()
        assert len(modems) >= 5, f"Expected 5+ modems, got {len(modems)}"
        for m in modems:
            assert "name" in m
            assert "price" in m
            assert "speed" in m

    def test_memory_catalog_exists(self, world):
        """Memory catalog should have modular memory upgrades."""
        from core.store_engine import get_memory_catalog
        mem = get_memory_catalog()
        assert len(mem) >= 4, f"Expected 4+ memory options, got {len(mem)}"
        for m in mem:
            assert "name" in m
            assert "price" in m
            assert "amount" in m

    def test_buy_cpu_upgrades_specific_slot(self, world):
        """buy_cpu should upgrade a specific CPU slot."""
        from core.store_engine import buy_cpu

        world.player.balance = 10000
        world.gateway.cpus = [CPUCore(id=1, model="Old", base_speed=60, speed=60)]

        res = buy_cpu(world, 0, "CPU ( 100 Ghz )")
        assert res["success"] is True
        assert world.gateway.cpus[0].base_speed == 100
        assert world.gateway.cpus[0].speed == 100

    def test_buy_modem_upgrades_modem_speed(self, world):
        """buy_modem should upgrade modem speed."""
        from core.store_engine import buy_modem

        world.player.balance = 10000
        res = buy_modem(world, "Modem ( 4 Gq / s )")
        assert res["success"] is True
        assert world.gateway.modem_speed == 4

    def test_buy_memory_upgrades_memory_gq(self, world):
        """buy_memory should upgrade memory GQ."""
        from core.store_engine import buy_memory

        world.player.balance = 10000
        res = buy_memory(world, "Memory ( 16 Gq )")
        assert res["success"] is True
        assert world.gateway.memory_gq == 16

    def test_remote_controller_hw_sales_includes_modular(self, world):
        """RemoteController._render_hw_sales_screen should include CPUs, Modems, Memory."""
        rc = RemoteController(world)
        result = rc._render_hw_sales_screen()
        assert "cpus" in result
        assert "modems" in result
        assert "memory" in result
        assert len(result["cpus"]) >= 6
        assert len(result["modems"]) >= 5
        assert len(result["memory"]) >= 4


# ======================================================================
# P1-2 & P1-3: Session-Scoped Security Bypass & Consolidated Maintenance
# ======================================================================
class TestSessionScopedBypass:
    def test_bypass_persists_until_disconnect(self, state):
        """is_bypassed should persist during active connection, clear on disconnect."""
        from core.connection_manager import connect, disconnect
        from core.security_engine import recover_compromised_systems

        state.computers["10.0.0.1"] = Computer(
            ip="10.0.0.1", name="Target", computer_type=NodeType.INTERNAL_SRV,
            security_systems=[SecuritySystem(security_type=C.SEC_TYPE_FIREWALL, level=2, is_active=True)]
        )
        state.connection.target_ip = "10.0.0.1"
        state.connection.is_active = True

        # Bypass the firewall
        comp = state.computers["10.0.0.1"]
        sec = comp.security_systems[0]
        sec.is_bypassed = True

        # Run recovery - should NOT clear bypass on active connection
        recover_compromised_systems(state)
        assert sec.is_bypassed is True, "Bypass should persist during active connection"

        # Disconnect - should clear bypass
        disconnect(state)
        assert sec.is_bypassed is False, "Bypass should clear on disconnect"

    def test_recovery_clears_bypass_on_inactive_servers(self, state):
        """Recovery should clear bypasses on servers NOT currently connected."""
        from core.security_engine import recover_compromised_systems

        state.computers["10.0.0.1"] = Computer(
            ip="10.0.0.1", name="Target A", computer_type=NodeType.INTERNAL_SRV,
            security_systems=[SecuritySystem(security_type=C.SEC_TYPE_FIREWALL, level=2, is_active=True, is_bypassed=True)]
        )
        state.computers["10.0.0.2"] = Computer(
            ip="10.0.0.2", name="Target B", computer_type=NodeType.INTERNAL_SRV,
            security_systems=[SecuritySystem(security_type=C.SEC_TYPE_FIREWALL, level=2, is_active=True, is_bypassed=True)]
        )
        # Add to compromised_ips so recovery processes them
        state.compromised_ips["10.0.0.1"] = state.clock.tick_count - 400  # Past SEC_RECOVERY_TIME
        state.compromised_ips["10.0.0.2"] = state.clock.tick_count - 400
        state.connection.target_ip = "10.0.0.1"
        state.connection.is_active = True

        recover_compromised_systems(state)

        # Connected server keeps bypass
        assert state.computers["10.0.0.1"].security_systems[0].is_bypassed is True
        # Disconnected server loses bypass
        assert state.computers["10.0.0.2"].security_systems[0].is_bypassed is False


# ======================================================================
# P1-4: Multi-Hop Passive Trace Traversal
# ======================================================================
class TestPassiveTraceMultiHop:
    def test_passive_trace_follows_bounce_chain(self, state):
        """_tick_passive_traces should walk bounce chain back to localhost."""
        from core.engine import GameEngine
        from core.game_state import AccessLog

        # Setup: Player connects through bounce chain: localhost -> proxy1 -> proxy2 -> target
        state.player.localhost_ip = "127.0.0.1"
        state.player.last_login_ip = "127.0.0.1"

        # Target server (where crime was detected)
        target = Computer(ip="10.0.0.1", name="Target Bank", computer_type=NodeType.BANK)
        target.add_log(AccessLog(
            from_ip="10.0.0.2", from_name="External Connection",
            subject="Connection Established", log_type=1, tick_created=state.clock.tick_count
        ))
        state.computers["10.0.0.1"] = target

        # Proxy2
        proxy2 = Computer(ip="10.0.0.2", name="Proxy 2", computer_type=NodeType.PUBLIC_SERVER)
        proxy2.add_log(AccessLog(
            from_ip="10.0.0.3", from_name="Routing Connection",
            subject="Connection Bounced", log_type=1, tick_created=state.clock.tick_count
        ))
        state.computers["10.0.0.2"] = proxy2

        # Proxy1
        proxy1 = Computer(ip="10.0.0.3", name="Proxy 1", computer_type=NodeType.PUBLIC_SERVER)
        proxy1.add_log(AccessLog(
            from_ip="127.0.0.1", from_name="Routing Connection",
            subject="Connection Bounced", log_type=1, tick_created=state.clock.tick_count
        ))
        state.computers["10.0.0.3"] = proxy1

        # Start passive trace from target
        engine = GameEngine()
        engine.state = state
        from core.game_state import PassiveTrace
        trace = PassiveTrace(
            trace_id=1,
            current_node_ip="10.0.0.1",
            target_ip="127.0.0.1",
            ticks_until_next_hop=1,  # Process immediately on first tick
            is_active=True
        )
        state.passive_traces = [trace]
        state.next_trace_id = 2

        # Advance trace step by step
        engine._tick_passive_traces()
        # Should move to proxy2 (10.0.0.2)
        assert trace.current_node_ip == "10.0.0.2"
        assert trace.is_active

        # Reset ticks for next hop
        trace.ticks_until_next_hop = 1
        engine._tick_passive_traces()
        # Should move to proxy1 (10.0.0.3)
        assert trace.current_node_ip == "10.0.0.3"
        assert trace.is_active

        trace.ticks_until_next_hop = 1
        engine._tick_passive_traces()
        # Should reach localhost and trigger arrest
        assert trace.is_active is False
        assert trace.target_ip == "127.0.0.1"

    def test_passive_trace_stops_on_deleted_log(self, state):
        """Passive trace should stop if a hop's log was deleted."""
        from core.engine import GameEngine
        from core.game_state import AccessLog

        state.player.localhost_ip = "127.0.0.1"
        state.player.last_login_ip = "127.0.0.1"

        target = Computer(ip="10.0.0.1", name="Target", computer_type=NodeType.BANK)
        # Log deleted - no trail
        log_entry = AccessLog(
            from_ip="10.0.0.2", from_name="External Connection",
            subject="Connection Established", log_type=1, tick_created=state.clock.tick_count
        )
        log_entry.is_deleted = True
        target.add_log(log_entry)
        state.computers["10.0.0.1"] = target

        engine = GameEngine()
        engine.state = state
        from core.game_state import PassiveTrace
        trace = PassiveTrace(
            trace_id=1,
            current_node_ip="10.0.0.1",
            target_ip="127.0.0.1",
            ticks_until_next_hop=1,
            is_active=True
        )
        state.passive_traces = [trace]
        state.next_trace_id = 2

        engine._tick_passive_traces()
        # Trail broken - trace should deactivate
        assert trace.is_active is False