"""Look at the game's screens in a real browser and save screenshots.

Starts the game without its own window (SB_HEADLESS=1), opens it in Chromium
through Playwright, logs in with a throwaway identity, opens every program and
a few remote screens, and saves a screenshot of each plus any browser console
errors. Nothing here is needed to play the game.

Setup, once (dev tools only, not added to requirements.txt):
    pip install playwright
    python -m playwright install chromium

Run from the repo root:
    python tools/probe_ui.py               # headless, writes probe-output/
    SB_PROBE_HEADED=1 python tools/probe_ui.py   # watch it in a visible window
    (Windows PowerShell: $env:SB_PROBE_HEADED=1; python tools/probe_ui.py)

Output in probe-output/: NN-name.png screenshots and report.txt, which lists
console errors and uncaught page errors. Exit code 1 when there were any.
The throwaway identity (UIPROBE) is deleted at the end.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "probe-output"
PORT = int(os.environ.get("SB_PORT", "8765"))
URL = f"http://localhost:{PORT}/index.html"
HANDLE = "UIPROBE"


def wait_for_server(timeout: float = 30.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(URL, timeout=2):
                return
        except OSError:
            time.sleep(0.5)
    raise SystemExit(f"The game server did not answer on {URL} within {timeout:.0f}s")


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed. Run: pip install playwright && python -m playwright install chromium")
        return 2

    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()

    env = dict(os.environ, SB_HEADLESS="1", SB_PORT=str(PORT))
    server = subprocess.Popen([sys.executable, str(ROOT / "web_main.py")], cwd=ROOT, env=env)
    problems: list[str] = []
    shots: list[str] = []
    try:
        wait_for_server()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=os.environ.get("SB_PROBE_HEADED") != "1")
            page = browser.new_page(viewport={"width": 1300, "height": 850})
            page.on("console", lambda m: m.type == "error" and problems.append(f"console: {m.text}"))
            page.on("pageerror", lambda e: problems.append(f"page error: {e}"))

            def shot(name: str, wait_ms: int = 600) -> None:
                page.wait_for_timeout(wait_ms)
                path = OUT / f"{len(shots) + 1:02d}-{name}.png"
                page.screenshot(path=str(path))
                shots.append(path.name)

            # Login screen, after the start-up lines have printed
            page.goto(URL)
            page.wait_for_selector("#login-proceed")
            shot("login", 2500)

            # Log in with a fresh throwaway identity
            page.evaluate(f"eel.delete_player_profile('{HANDLE}')()")
            page.fill("#login-name", HANDLE)
            page.fill("#login-code", "probe")
            page.click("#login-proceed")
            page.wait_for_selector("#login-screen", state="hidden", timeout=20000)
            page.wait_for_selector("#launcher-rail .rail-btn", timeout=20000)
            shot("desktop", 1500)

            # Launcher menu, plain and filtered
            page.click("#start-btn")
            shot("launcher-menu")
            page.fill("#start-filter", "map")
            shot("launcher-filtered", 300)
            page.keyboard.press("Escape")

            # Right-click menu on the empty desktop
            page.mouse.click(700, 420, button="right")
            shot("desktop-menu", 300)
            page.keyboard.press("Escape")
            page.evaluate("closeDesktopMenu()")

            # Every installed program, one at a time
            apps = page.evaluate("eel.list_apps()()")
            for app in apps:
                app_id = app["app_id"]
                page.evaluate(f"openApp('{app_id}')")
                page.wait_for_selector(f"#window-{app_id}", timeout=10000)
                shot(f"app-{app_id}", 3000 if app_id == "map" else 900)
                page.evaluate(f"closeApp('{app_id}')")

            # Several windows at once, to see stacking and the dock
            for app_id in ("tasks", "memory_banks", "missions"):
                page.evaluate(f"openApp('{app_id}')")
                page.wait_for_timeout(300)
            shot("several-windows")
            page.evaluate("closeAllWindows()")

            # Remote screens: the public directory and the agency's own server
            for ip, name in (("10.0.0.1", "remote-directory"), ("128.185.0.1", "remote-agency")):
                page.evaluate(f"eel.attempt_connect('{ip}')()")
                page.evaluate("openApp('remote')")
                page.wait_for_selector("#window-remote", timeout=10000)
                shot(name, 1200)
                page.evaluate("closeApp('remote')")
            page.evaluate("eel.attempt_connect('127.0.0.1')()")

            # Pause the game first so no autosave brings the identity back
            page.evaluate("setSpeed(0)")
            page.evaluate(f"eel.delete_player_profile('{HANDLE}')()")
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()

    lines = [f"screenshots: {len(shots)} in {OUT}"] + [f"  {s}" for s in shots]
    lines.append(f"errors: {len(problems)}")
    lines += [f"  {p}" for p in problems]
    report = "\n".join(lines)
    (OUT / "report.txt").write_text(report + "\n", encoding="utf-8")
    print(report)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
