# Change log: end-to-end test for the core mission loop, and a bug sweep

Branch `test/mission-loop-e2e`, off `main` at `e2533da` (the merge of PR #11).
Two commits:

1. **Test** (`Add end-to-end test for the core mission loop`): only `tests/test_missions.py` and this file.
2. **Bug sweep** (`Bug sweep: fix 17 bugs found while testing the mission loop`): every production fix, with regression tests, in one commit. Tarn asked for the Log Deleter and button fixes after the test PR went up, then asked for one sweep commit instead of a commit per bug. The two earlier fix commits were folded into this one and the branch was force-pushed.

## What was added

| Item | File | What it does |
|---|---|---|
| `seeded_world` fixture | `tests/test_missions.py` | Same as `fresh_world`, but deterministic. `generate_world` and `generate_missions` both call `random.Random()` with no seed, so the fixture swaps the `random` name inside `core.world_generator` and `core.mission_engine` for a small shim (`_SeededRandomModule`) that hands out `Random` objects seeded from `E2E_SEED = 1337`. It also seeds the global `random` and restores its state afterwards. Undone by `monkeypatch` after each test. |
| `_run_tasks_to_completion` helper | `tests/test_missions.py` | Advances running tasks the way `GameEngine._tick_hardware_and_tasks` does (clock +1, `HardwareEngine.process_tick`, drop finished tasks) until none are left. No sleeps, bounded at 10,000 ticks. |
| `_player_visible_logs` helper | `tests/test_missions.py` | Visible, undeleted log entries on the connected server whose `from_ip` is the player's gateway. |
| `TestMissionLoopEndToEnd::test_mission_from_fresh_state_to_payment` | `tests/test_missions.py` | One test, run twice (`steal_file`, `delete_data`). Drives a single mission from a fresh world to payment through the calls the web bridge makes. |

## The steps the test drives

1. `generate_missions`, pick the first mission of the type, `accept_mission`: mission accepted, target IP added to `player.known_ips` (the Map), shows in `get_active_missions`.
2. `connection_manager.connect(..., bounce_ips=[])` (as `web_main.attempt_connect`): server is locked (`RemoteController.is_locked`), File Server screen refused, non-cracker tools refused. `attempt_password` with a wrong password fails and leaves you locked. `RemoteController.execute_hack(ip, "Password Breaker", "password", "admin")` (as `os.js runPasswordBreaker`), ticked to completion: password known, unlocked, File Server opens, and the cracked password also works in `attempt_password`.
3. Objective via `execute_hack` "File Copier" (steal) or "File Deleter" on every data file (delete): `verify_mission_completion` goes from False to True.
4. "Log Deleter" via `execute_hack` on each of the player's log entries: none left visible.
5. `complete_mission`: payment added to `player.balance`; `finance_engine._sync_player_balance` and `process_offshore_fees` (the every-200-ticks path) leave it alone; exactly one "Mission Completed" message that names the payment.

## How to verify locally

```
pytest tests/test_missions.py -k EndToEnd -v
pytest
ruff check .
```

The test was checked against deliberate breakages (each reverted): removing the balance-wipe guard, the known-IP add on accept, the password gate, the Password Breaker's password record, and the Log Deleter. Each one makes the test fail.

## Commit 2: bug sweep

Each fix has at least one test that fails on the code before the sweep. Check them all with:

```
pytest tests/test_internal_logs.py tests/test_bug_sweep.py -v
```

| # | Fix | Files | Before | After |
|---|---|---|---|---|
| 1 | Log Deleter v1 deleted the wrong entry | `core/task_engine.py` (`_complete_log_deleter`) | The Logs screen's DELETE button sends the row's index, but v1 ignored it and deleted the oldest visible log, so DELETE on your own entry could delete someone else's and leave yours. | With an index, v1 deletes exactly that entry (out of range deletes nothing). With no index it still deletes the oldest visible log. v2 to v4 unchanged. |
| 2 | Server-screen buttons always ran v1 of a tool | `core/remote_controller.py` (`execute_hack`, new `_best_owned_version`) | `os.js runServerTool` sends bare names such as `"Log Deleter"`, and `execute_hack` only read a version from the name, so bought v2 to v4 never ran from a button. | With no version in the name it runs the highest version you own (matches `log_deleter.exe` and `Log Deleter v3.0`). An explicit `"... v1.0"` still runs that version. |
| 3 | Upgrading a program left the starting-kit copy behind | `core/store_engine.py` (`buy_software`) | Old versions were removed by matching `"password breaker"` against the filename, which misses the underscore in `password_breaker.exe`, so the old file stayed and kept taking space. | Names are compared with underscores read as spaces, and only program files (not data files) are removed. |
| 4 | Decrypter v1 and Firewall Bypass v1 were listed twice in the shop | `core/store_engine.py` (`SOFTWARE_CATALOG`) | Two identical rows each. | One row each. |
| 5 | Buying a gateway reset a bought PSU and cooler | `core/store_engine.py` (`buy_gateway`) | PSU and cooling were overwritten with the case's catalog values (BETA 150 W, GAMMA 200 W against a 500 W default), so an upgrade could trip the breaker on one task and threw away parts you paid for. | The better of the current and catalog value is kept. |
| 6 | Gateway upgrade didn't update the storage the Hardware app shows | `core/store_engine.py` (`buy_gateway`) | Only `vfs.total_memory_gq` changed; `gateway.storage_capacity` (Hardware app, block map) kept the old size. | Both are set. |
| 7 | Buying memory did nothing | `core/store_engine.py` (`buy_memory`) | It set `gateway.memory_gq`, which nothing reads, and charged the player. | It adds the module's size to storage (`VirtualFileSystem.upgrade_memory`). |
| 8 | Negative or zero stock trades and loans were accepted | `core/finance_engine.py` (`buy_stock`, `sell_stock`, `take_loan`) | `buy_stock(..., -5)` paid the player; a negative loan took money out and cut the recorded debt. | Amounts of zero or less are refused. |
| 9 | Your own gateway could become a bounce hop | `core/connection_manager.py` (`connect`) | `web_main.toggle_bounce` moves InterNIC to the front of the chain, which pushed localhost to index 1; `connect` only dropped localhost at index 0, so it stayed in the chain. | Localhost is dropped wherever it appears. |
| 10 | InterNIC's Links screen was always empty | `core/remote_controller.py` (`_render_links_screen`, new `_listed_links`) | It used `comp.links`, which InterNIC never has; the server list was only built in `get_remote_state`. | The Links screen uses the same listed-server list. |
| 11 | Deleted logs still started forensic investigations | `core/npc_engine.py` (`_scan_for_crimes`) | Deleted entries were scanned like any other, so deleting your logs didn't stop NPC investigators. | Deleted entries are skipped. |
| 12 | A bypassed security monitor still started traces | `core/security_engine.py` (`check_security_breaches`) | Only `is_active` was checked; `execute_hack` already respected `is_bypassed`, this periodic check did not. | Bypassed systems are skipped. |
| 13 | Trace Tracker never showed the trace bar on a server screen | `core/remote_controller.py` (`get_remote_state`) | It looked for a RAM entry named exactly `Trace_Tracker`, but entries are `trace_tracker` (starting kit) or `Trace Tracker v1` (bought). | Any name that reads as "trace tracker" counts. |
| 14 | Starting with an empty world crashed | `web_main.py` (`ensure_world_exists`) | Used `C.IP_UPLINK_PUBLIC` and `C.IP_UPLINK_INTERNAL`, which don't exist (AttributeError). | Uses `C.IP_UPLINKPUBLICACCESSSERVER` and `C.IP_UPLINKINTERNALSERVICES`. |
| 15 | `delete_transaction_log` bridge raised ImportError | `web_main.py` | Imported a function that `core.finance_engine` doesn't have. Only `legacy_web/js/finance.js` calls it. | Returns a clean refusal; bank ghost logs are meant to be undeletable. |
| 16 | Hardware app showed every task's target as LOCAL | `web/js/os.js` (`renderHardware`) | Read `t.target_ip`; `core/apps/hardware.py` sends `target`. | Reads `t.target`, falling back to `t.target_ip`. |
| 17 | Overclock sliders went past the engine's cap | `web/js/os.js` (`renderHardware`) | CPU slider went to 500%, RAM to 400%, but `HardwareEngine` clamps both to 300%, so the slider and the real value disagreed. | Both stop at 300%. |

Tests added: `tests/test_internal_logs.py` (8 tests for fixes 1 and 2) and `tests/test_bug_sweep.py` (21 tests for fixes 3 to 17; `web_main.py` and `os.js` are checked as text because eel can't be imported in tests). No existing test was changed, skipped or removed.

## Decisions for Tarn (found, not changed)

These are balance or design questions, or would contradict an existing test, so they were left alone.

- **Overheating ends the game quickly.** A stock gateway reaches meltdown after about 76 ticks of one task, and any meltdown is game over. Existing tests pin instant meltdown at max heat, so this is a balance call.
- **Buying the same program twice gives two copies and charges twice.** `tests/test_store.py::test_buy_same_software_twice` asserts this, so no owned-check was added.
- **Money lives in two places.** With a bank account, `_sync_player_balance` resets `player.balance` from the account every 200 ticks, and with several accounts `buy_stock`/`sell_stock` copy the total into the first one.
- **Trace speed factors look inverted** (`trace_engine.py` lines 49 and 70) and the trace advances twice per tick (`engine.py` line 244). Changing either changes trace pacing.
- **Console `shutdown` permanently breaks that server's console.**
- **The MODIFY suspicion bump is overwritten** by `escalate_suspicion`, and the "routed" check never matches.
- **Downgrading a gateway is free and can leave storage over capacity.**
- **The CPU shop button always buys for slot 0** (`os.js` calls `buy_cpu(0, ...)`).
- **Disconnecting resets bypassed security**, and tools keep running after you disconnect.
- **The console, ALTER and MODIFY have no server-side login check** (the UI hides them instead).
- **Skip count varies between runs.** Older tests in `tests/test_missions.py` and `tests/test_gameplay.py` skip when the unseeded generator doesn't produce a mission type. The new tests are seeded and never skip.
