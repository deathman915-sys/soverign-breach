# Change log: end-to-end test for the core mission loop

Branch `test/mission-loop-e2e`, off `main` at `e2533da` (the merge of PR #11).
One commit. **No production code changed**: only `tests/test_missions.py` and this file.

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

## Found, not fixed

- **Log Deleter v1 ignores which log you pressed DELETE on.** The Logs screen's DELETE button calls `execute_hack(ip, "Log Deleter", "log", index)`, but with the starting v1 tool `_complete_log_deleter` deletes the oldest visible log instead of that index. On a server where someone else logged in before you, pressing DELETE on your own entry deletes theirs. Not hit in a fresh world (target servers start with no logs), so the loop isn't blocked; left alone because it's a design call (fix v1 to honour the index, or change what the button offers).
- **Skip count varies between runs.** Several older tests in `tests/test_missions.py` and `tests/test_gameplay.py` skip when the unseeded generator happens not to produce a given mission type, so the full suite shows 2 to 5 skips from run to run. The new test is seeded and never skips.
