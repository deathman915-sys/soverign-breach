# Change log: tidy-up and playable core loop

Branch `fix/playable-core-loop`. Two commits:

1. **Tidy** (`Tidy: move unused web JS out of web/, fix install instructions`)
2. **Playable core loop** (`Make the core mission loop playable end to end`)

The goal was a game you can play start to finish: make an agent, take a
mission, get into the target server, do the job, cover your tracks, get paid.

## How to verify locally

```
pip install -r requirements.txt
pytest                 # 542+ passed, a few skips (see "Known flaky" below)
ruff check .           # All checks passed
python web_main.py     # opens the game window
```

Then play one mission by hand:

1. Create a new agent on the login screen.
2. Open **Missions**, press **ACCEPT** on a contract. Its target IP now shows on the **Map**.
3. Double-click the target on the Map (or type the IP in **Remote** and press CONNECT).
4. You land on the **password screen**. A wrong password is refused. Press
   **RUN PASSWORD BREAKER** and watch the letters appear; when it finishes you
   are logged in and see the server menu. (Typing the right password and
   pressing LOG IN also works.)
5. Do the job:
   - steal a file: **File Server** > **COPY** on the named file
   - delete data: **File Server** > **DEL** on every file
   - change a record: open the record screen, pick the person, **ALTER** the field
6. **Logs** > **DELETE** your entries.
7. Back in **Missions**, press **COMPLETE** under Active Contracts. The money
   is added to your balance (top bar) and a "Mission Completed" mail arrives in
   **Messages** (click it to read it).

## Commit 1: tidy

| Fix | Files | Before | After |
|---|---|---|---|
| Unused front-end files | `web/js/{main,remote,missions,finance,messages,news,rankings,map_component,map_data}.js` moved to `legacy_web/js/`, new `legacy_web/README.md` | Nine JS files sat in `web/js/` but `index.html` never loaded them; only `os.js` runs. Easy to edit the wrong file. | Moved out of `web/` with a README saying they are reference only. |
| Install steps | `requirements.txt` (new), `pyproject.toml`, `README.md` | No requirements file; pyproject listed PySide6 (only needed by `legacy_qt`) as a core dependency. | `pip install -r requirements.txt` installs eel + pytest. PySide6 moved to the `legacy-qt` extra, ruff/pytest to `dev`; README notes this. |

## Commit 2: playable core loop

### Server login (the big one)

| Fix | Files | Before | After |
|---|---|---|---|
| Password screen was skipped | `web_main.py` (`attempt_connect`), `core/remote_controller.py` (`is_locked`, `get_screen_data`, `navigate_screen`) | Connecting jumped straight to the server menu, so every server was open and cracking passwords was pointless. | A password-protected server you haven't logged into only shows its password screen; menu/other screens are refused until you log in. InterNIC and Uplink Internal Services (shop, BBS) stay open, since you're an Uplink agent. |
| No way to log in | `core/remote_controller.py` (`build_password_html`, `_render_password_screen`, `submit_password`), `web_main.py` (new `submit_password`), `web/js/os.js` (`submitRemotePassword`, `runPasswordBreaker`) | Password screen had no input box or buttons. Its hint looked for the wrong screen type and, if it had worked, would have printed the admin password. | Password box + LOG IN, and RUN PASSWORD BREAKER. While cracking, the found letters show as `ro__`. The password is never shown. When the password is known the screen moves on to the menu by itself. |
| Password fallback checked wrong screen types | `core/connection_manager.py` (`attempt_password`) | Fallback compared against screen types 1 and 20 (message and console screens). | Checks the password and high-security screens. Successful login records the password as known. |
| Tools worked without owning them or logging in | `core/remote_controller.py` (`execute_hack`) | Any tool could be run on any server, owned or not. | Refused with a message if you don't own the tool, or (except password crackers) if you haven't logged in yet. |
| Menu listed itself | `core/remote_controller.py` (`_render_menu_screen`) | Server menu had a "Menu" button. | Menu and Password are left out of the list. |

### Missions

| Fix | Files | Before | After |
|---|---|---|---|
| Steal/delete-file missions couldn't be done | `core/world_generator.py` (`add_server`) | Corporate internal servers and the Academic DB had files but no File Server screen. | They get a File Server screen. |
| Accepted target not on the map | `core/mission_engine.py` (`accept_mission`) | You had to hunt for the target IP. | Accepting adds the target to your known IPs, so it shows on the Map. |
| Missions app had no buttons | `web/js/os.js` (`renderMissions`, `completeMission`) | A read-only list mixing available and active missions. | Active Contracts with COMPLETE, Mission Board with ACCEPT, and a clickable target IP. |
| Free-money missions | `core/mission_engine.py` (`generate_missions`, `_generate_record_mission`, `_generate_file_mission`) | Delete-data missions could target Uplink's own server (no data files, so already "done"); record missions could ask for a value the record already had. | Uplink/InterNIC machines are never targets; delete-data targets always have a data file; record missions only pick people whose record doesn't already match. |
| New game never got new missions | `web_main.py` (`set_player_profile`) | Creating an agent regenerated the world on top of the old state and never scheduled mission generation or fees. | Uses `engine.new_game()` (fresh state, scheduled events), resets the app registry and starts the engine. |
| File Copier / File Deleter missing | `starting_software.json` | Not in the starting kit (free in the shop, but nothing tells you). | Both in the standard and classic starting kits. |

### Logs, files, console

| Fix | Files | Before | After |
|---|---|---|---|
| COPY / DEL buttons did nothing | `web/js/os.js` (`serverCopyFile`, `serverDeleteFile`) | The functions the buttons call didn't exist. | They start File Copier / File Deleter tasks. |
| No way to delete a log | `core/remote_controller.py` (`build_logs_html`), `web/js/os.js` (`deleteRemoteLog`) | Logs had MODIFY only, and deleted logs still showed. | DELETE button runs Log Deleter; deleted entries are hidden (indexes stay correct). |
| MODIFY log broke | `web/js/os.js` (`modifyLogPrompt`) | Server HTML called it with 1 argument, JS expected 2 and sent 4 to a 3-argument Python function. | One argument (the log index), prefilled from the log data, calls `modify_log(ip, index, new_ip)`. |
| Record ALTER/view didn't work | `web/js/os.js` (`refreshRemote`) | Record and log data were set by `<script>` tags inside server HTML, which `innerHTML` never runs. | `refreshRemote` stores the data itself. It also only redraws when the screen changed, so task updates don't wipe what you're typing. |
| Remote console had no input | `core/remote_controller.py` (`build_console_html`) | Just showed the current folder. | Output area and an input line (Enter sends). |

### Other screens

| Fix | Files | Before | After |
|---|---|---|---|
| Hardware app crashed | `web/js/os.js` (`renderHardware`) | Replaced the app's data with `get_hardware_status()` (different shape), then `data.heat.toFixed` threw. | Uses the app's own data; RAM/storage totals use `ram_slots` / `storage_capacity`. |
| Overclock sliders maxed out | `web/js/os.js` (`setCPUOC`, `setRAMOC`) | Sent 100–500 where the engine expects a 0.5–3.0 multiplier, so any move clamped to 3.0×. | Divides by 100. |
| Messages couldn't be read | `web/js/os.js` (`renderMessages`, `openMessage`) | Subject list only. | Newest first, click to open the body, marks it read. |
| Duplicate function | `web/js/os.js` | `defragVFS` defined twice. | One definition. |
| Tutorial text | `web/js/os.js` (`renderTutorial`) | Told you to "click the password field" / "load Log Deleter", which don't exist. | Describes the RUN PASSWORD BREAKER and log DELETE buttons. |
| Money wiped every 200 ticks | `core/finance_engine.py` (`_sync_player_balance`) | With no bank account, the balance was reset to the sum of zero accounts, so the starting 3000c and mission pay vanished at tick 200. | Leaves the balance alone when the player has no bank account. |
| Window wouldn't open off Windows | `web_main.py` (`start_game`) | Always used Edge app mode. | Edge then Chrome on Windows, Chrome elsewhere, then the default browser. |

### Tests changed

- `tests/test_connection.py`: the fallback test used screen type 1 (message
  screen) as the password screen; now uses `SCREEN_PASSWORDSCREEN`.
- `tests/test_screen_html_generation.py`, `tests/test_screen_interaction.py`:
  file-server tests log in first (they were skipped before because no server
  had a file server; now they run).

## Not changed (out of scope, worth a look later)

- **No server has security systems**, so traces never start and the proxy /
  firewall / monitor panel is always "inactive". If one is added, a trace
  reaching 100% is an instant game over ("TRACED") with no arrest step.
- **Every corporate internal server uses the password `rose`.** Once you know
  it you can type it everywhere.
- **Money lives in two places** (`player.balance` and bank accounts). Opening a
  bank account (balance 0) will still reset your balance on the next finance
  tick. Needs one source of truth.
- `finance.exe` isn't in the starting kit (buyable; balance is always in the
  top bar).
- Root folder has many old notes (`QWEN.md`, audits, roadmaps); `justfile` has
  a hard-coded `D:/pyth` path.

## Known flaky tests (already there before)

Some tests depend on random mission generation and skip or, rarely, fail
depending on the roll (`test_missions.py`, `test_gameplay.py`,
`test_audit_fixes.py::test_mission_difficulty_scales_with_server`). Re-run if
one shows up.

## What was and wasn't checked

- `pytest` and `ruff` pass.
- A headless script drove the same functions the window calls (`web_main`)
  through 20 full missions: new agent > accept > connect > locked > crack >
  steal/delete/alter > delete logs > complete > paid. All 20 paid out, none
  could be completed early.
- **Not checked in a real browser window** (no browser available where this
  was built). Worth one look on your PC: password screen, missions buttons,
  hardware panel and messages.
