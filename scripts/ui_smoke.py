"""Sovereign Breach GUI smoke rig (deliverable per AGENTS.md ÃƒÆ’Ã†â€™ÃƒÂ¢Ã¢â€šÂ¬Ã…Â¡ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â§19 rig rules).

Starts the real Eel app headless, attaches a headless Chrome over CDP, and drives
the ACTUAL UI through the page's own bridge (``window.eel``), exactly as a player
would: login screen -> new profile -> OS desktop -> open every app -> map ->
connect -> remote screen navigation. Evidence lands as JSON + screenshots in
``--out-dir`` (default a fresh ``%TEMP%`` folder); no rig state is written into
the repo tree.

Design rules learned the hard way:
  * Never ``Runtime.evaluate(awaitPromise=True)`` on a page whose ``window.onload``
    chain already holds the eel callback channel ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â¢ÃƒÆ’Ã‚Â¢ÃƒÂ¢Ã¢â€šÂ¬Ã…Â¡Ãƒâ€šÃ‚Â¬ÃƒÆ’Ã‚Â¢ÃƒÂ¢Ã¢â‚¬Å¡Ã‚Â¬Ãƒâ€šÃ‚Â the await deadlocks. Start an
    async job in the page, poll a plain boolean marker instead.
  * Capture console + exceptions via ``Runtime.enable`` so a silent frontend
    crash is evidence, not a lost run.
  * Profiles are redirected to a temp dir BEFORE ``web_main`` imports persistence.

Usage::

    python scripts/ui_smoke.py --port 8765 --cdp-port 9333
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

SCRIPTS = [
    "/js/os.js",
    "/js/main.js",
    "/js/map_component.js",
    "/js/missions.js",
    "/js/news.js",
    "/js/finance.js",
    "/js/rankings.js",
    "/js/messages.js",
    "/js/remote.js",
    "/js/map_data.js",
    "/css/style.css",
    "/countries.geojson",
    "/vendor/leaflet/leaflet.js",
    "/vendor/leaflet/leaflet.css",
    "/assets/music/serenity.s3m",
]


def http_get(url: str, timeout: float = 5.0) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001
        return -1, f"{type(exc).__name__}: {exc}"


class Cdp:
    """Blocking CDP client: evaluates expressions and drains the event stream."""

    def __init__(self, ws_url: str):
        import websocket

        self._id = 0
        self.ws = websocket.create_connection(ws_url, timeout=15)
        self.events: list[dict] = []

    def _drain(self, want_id: int | None):
        while True:
            try:
                msg = json.loads(self.ws.recv())
            except Exception:  # noqa: BLE001 - timeout means "nothing more right now"
                return None
            if msg.get("id") == want_id:
                return msg
            if "method" in msg:
                self.events.append(msg)

    def call(self, method: str, **params):
        self._id += 1
        self.ws.send(json.dumps({"id": self._id, "method": method, "params": params}))
        msg = self._drain(self._id)
        if msg is None:
            return {}
        return msg.get("result", {}) or {"__error__": msg.get("error")}

    def eval(self, expression: str):
        res = self.call("Runtime.evaluate", expression=expression, returnByValue=True, userGesture=True)
        if "exceptionDetails" in res:
            d = res["exceptionDetails"]
            return {"__error__": (d.get("exception") or {}).get("description") or d.get("text")}
        return (res.get("result") or {}).get("value")

    def shot(self, path: str) -> bool:
        res = self.call("Page.captureScreenshot", format="png")
        if "data" not in res:
            return False
        with open(path, "wb") as fh:
            fh.write(base64.b64decode(res["data"]))
        return True

    def poll(self, seconds: float):
        """Drain events (console/exceptions) for a while without issuing commands."""
        end = time.time() + seconds
        while time.time() < end:
            self._drain(None)

    def console_lines(self) -> list[str]:
        out = []
        for ev in self.events:
            m = ev.get("method", "")
            p = ev.get("params", {})
            if m == "Runtime.consoleAPICalled":
                args = p.get("args", [])
                text = " ".join(str(a.get("value", a.get("description", ""))) for a in args)
                out.append(f"[{p.get('type')}] {text}")
            elif m == "Runtime.exceptionThrown":
                d = p.get("exceptionDetails", {})
                desc = (d.get("exception") or {}).get("description") or d.get("text")
                out.append(f"EXCEPTION {d.get('url','')}:{d.get('lineNumber','')} {desc}")
            elif m == "Log.entryAdded":
                e = p.get("entry", {})
                out.append(f"LOG[{e.get('level')}] {e.get('text')} {e.get('url','')}:{e.get('lineNumber','')}")
        return out[-200:]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--cdp-port", type=int, default=9333)
    ap.add_argument("--out-dir", default=os.path.join(tempfile.gettempdir(), "sb_ui_smoke"))
    ap.add_argument("--handle", default="SMOKE")
    ap.add_argument("--use-real-profiles", action="store_true")
    args = ap.parse_args()

    reports: dict = {"repo": REPO, "phases": {}, "errors": []}
    shutil.rmtree(args.out_dir, ignore_errors=True)
    os.makedirs(args.out_dir, exist_ok=True)
    os.chdir(REPO)
    sys.path.insert(0, REPO)

    def phase(name, fn, *a, **kw):
        t0 = time.time()
        try:
            out = fn(*a, **kw)
            reports["phases"][name] = {"ok": True, "secs": round(time.time() - t0, 2), "data": out}
            return out
        except Exception as exc:  # noqa: BLE001
            reports["errors"].append({"phase": name, "error": f"{type(exc).__name__}: {exc}",
                                      "trace": traceback.format_exc()[-1200:]})
            reports["phases"][name] = {"ok": False, "secs": round(time.time() - t0, 2),
                                       "error": f"{type(exc).__name__}: {exc}"}
            return None

    # ---- profile isolation BEFORE web_main imports persistence ----
    profiles_dir = "<real repo profiles>"
    if not args.use_real_profiles:
        from core import persistence

        profiles_dir = os.path.join(args.out_dir, "profiles")
        os.makedirs(profiles_dir, exist_ok=True)
        persistence.PROFILES_DIR = profiles_dir
    reports["profiles_dir"] = profiles_dir

    import eel

    def start_backend():
        import web_main as wm

        wm.engine.start()
        eel.init(os.path.join(REPO, "web"))

        def serve():
            wm.eel.start("index.html", size=(1300, 850), mode=None, port=args.port, block=True)

        threading.Thread(target=serve, daemon=True).start()
        deadline = time.time() + 30
        while time.time() < deadline:
            if http_get(f"http://127.0.0.1:{args.port}/index.html", timeout=1.0)[0] == 200:
                assets = {}
                for s in SCRIPTS:
                    st, body = http_get(f"http://127.0.0.1:{args.port}{s}")
                    assets[s] = {"status": st, "bytes": len(body)}
                return {"port": args.port, "assets": assets}
            time.sleep(0.4)
        raise RuntimeError("eel server never became ready")

    if phase("backend_start", start_backend) is None:
        _dump(args, reports)
        return 1

    chrome = next((p for p in CHROME_CANDIDATES if os.path.exists(p)), None)
    if chrome is None:
        reports["errors"].append({"phase": "chrome", "error": "no browser binary"})
        _dump(args, reports)
        return 1

    proc = subprocess.Popen(
        [chrome, "--headless=new", f"--remote-debugging-port={args.cdp_port}",
         f"--user-data-dir={os.path.join(args.out_dir, 'chrome-udd')}", "--no-first-run",
         "--no-default-browser-check", "--disable-gpu", "--mute-audio", "--window-size=1300,850",
         f"http://127.0.0.1:{args.port}/index.html"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    reports["chrome"] = {"bin": chrome, "pid": proc.pid}

    ws_url, deadline = None, time.time() + 30
    while time.time() < deadline and ws_url is None:
        st, body = http_get(f"http://127.0.0.1:{args.cdp_port}/json/list")
        if st == 200:
            for t in json.loads(body):
                if t.get("type") == "page" and "127.0.0.1" in t.get("url", ""):
                    ws_url = t.get("webSocketDebuggerUrl")
                    break
        time.sleep(0.5)
    if ws_url is None:
        reports["errors"].append({"phase": "cdp", "error": "no page target"})
        proc.terminate()
        _dump(args, reports)
        return 1

    cdp = Cdp(ws_url)
    cdp.call("Runtime.enable")
    cdp.call("Log.enable")
    cdp.call("Page.enable")

    def wait_marker(marker: str, timeout: float = 30.0):
        end = time.time() + timeout
        while time.time() < end:
            val = cdp.eval(f"window.{marker} || null")
            if isinstance(val, dict) and val.get("done"):
                return val
            cdp.poll(0.3)
        return {"done": False, "timeout": timeout}

    phase("wait_bridge", lambda: (cdp.eval("!!(window.eel && window.eel.list_profiles)"), cdp.poll(1.0))[1])
    cdp.shot(os.path.join(args.out_dir, "01_login.png"))

    LOGIN_JS = f"""
    (() => {{
      window.__smoke_login = {{done: false}};
      (async () => {{
        const alerts = [];
        window.alert = (m) => alerts.push(String(m));
        const n = document.getElementById('login-name');
        const c = document.getElementById('login-code');
        n.value = {args.handle!r};
        c.value = 'smoke123';
        document.getElementById('login-proceed').click();
        for (let i = 0; i < 240; i++) {{
          const ls = document.getElementById('login-screen');
          const hidden = ls && getComputedStyle(ls).display === 'none';
          if (hidden) {{
            window.__smoke_login = {{done: true, logged_in: true, alerts,
              hud: (document.getElementById('taskbar')||{{}}).innerText || '',
              desktop_children: document.body.children.length}};
            return;
          }}
          await new Promise(r => setTimeout(r, 250));
        }}
        window.__smoke_login = {{done: true, logged_in: false, alerts,
          login_display: getComputedStyle(document.getElementById('login-screen')).display}};
      }})().catch(e => window.__smoke_login = {{done: true, error: String(e)}});
      return 'started';
    }})()
    """
    phase("login_new_profile", lambda: (cdp.eval(LOGIN_JS), wait_marker("__smoke_login", 70))[1])
    cdp.shot(os.path.join(args.out_dir, "02_desktop.png"))

    phase("desktop_dom", lambda: cdp.eval(
        """({
            taskbar: !!document.getElementById('taskbar'),
            taskbar_text: (document.getElementById('taskbar')||{}).innerText || '',
            windows: document.querySelectorAll('[id^=win-], .window').length,
            icons: document.querySelectorAll('.desktop-icon, .app-icon').length,
            body_text_len: document.body.innerText.length
        })"""))

    APPS_JS = """
    (() => {
      window.__smoke_apps = {done: false, results: [], listed: [], attempts: []};
      (async () => {
        const apps = await eel.list_apps()();
        window.__smoke_apps.listed = apps.map(a => a.app_id || a.id || a);
        for (const a of apps) {
          const id = a.id || a.app_id || a;
          window.__smoke_apps.attempts.push(id);
          let r;
          try { r = await window.openApp(id); } catch (e) { r = {error: String(e)}; }
          const win = document.getElementById('window-' + id);
          window.__smoke_apps.results.push({
            id, name: a.name,
            window_created: !!win,
            window_children: win ? win.children.length : 0,
            content_text_len: win ? (win.innerText || '').length : 0,
            error: r && r.error ? String(r.error) : null
          });
          await new Promise(res => setTimeout(res, 250));
        }
        window.__smoke_apps.done = true;
      })().catch(e => { window.__smoke_apps.error = String(e); window.__smoke_apps.done = true; });
      return 'started';
    })()
    """
    phase("open_all_apps", lambda: (cdp.eval(APPS_JS), wait_marker("__smoke_apps", 60))[1])
    cdp.shot(os.path.join(args.out_dir, "03_apps_open.png"))

    phase("app_windows_dom", lambda: cdp.eval(
        """({
            windows: document.querySelectorAll('.window, [id^=win-], .os-window, .app-window').length,
            titles: Array.from(document.querySelectorAll('.window-title, .win-title, .title-bar'))
                      .map(e => e.innerText.trim()).slice(0, 30),
            leaflet: document.querySelectorAll('.leaflet-container').length,
            body_text_len: document.body.innerText.length
        })"""))

    CHAIN_JS = """
    (() => {
      window.__smoke_chain = {done: false, steps: []};
      (async () => {
        const log = (k, v) => window.__smoke_chain.steps.push([k, v]);
        const nodes = await eel.get_nodes('')();
        log('nodes_raw_type', Array.isArray(nodes) ? 'array' : typeof nodes);
        log('nodes_keys', nodes && typeof nodes === 'object' ? Object.keys(nodes).slice(0, 8) : null);
        const list = Array.isArray(nodes) ? nodes : (nodes.nodes || nodes.list || []);
        const internic = list.find(n => /internic/i.test(n.name || ''));
        log('nodes', list.length);
        log('internic', internic);
        if (!internic) { window.__smoke_chain.done = true; return; }
        const conn = await eel.attempt_connect(internic.ip)();
        log('connect', conn);
        const rs = await eel.get_remote_state(internic.ip)();
        log('remote', {name: rs.server && rs.server.name, error: rs.error,
                        screens: rs.server && rs.server.screens,
                        files: rs.server && rs.server.files});
        for (const st of [2, 3, 6, 7, 8, 20]) {
          try { log('nav_' + st, await eel.navigate_screen(internic.ip, st)()); }
          catch (e) { log('nav_' + st, String(e)); }
        }
        const fs = (rs.server && rs.server.screens || []).filter(s => s.screen_type !== undefined);
        log('screen_types', fs.map(s => s.screen_type));
        // Paint the panel before the DOM phase reads it: the view module reads its
        // own currentRemoteIp, not the backend connection (see the record lane's note).
        currentRemoteIp = internic.ip;
        try { await window.refreshRemote(); } catch (e) { log('refresh_failed', String(e)); }
        await new Promise(r => setTimeout(r, 600));
        window.__smoke_chain.done = true;
      })().catch(e => { window.__smoke_chain.error = String(e); window.__smoke_chain.done = true; });
      return 'started';
    })()
    """
    phase("connect_and_screens", lambda: (cdp.eval(CHAIN_JS), wait_marker("__smoke_chain", 60))[1])
    cdp.shot(os.path.join(args.out_dir, "04_after_connect.png"))

    # NOTE: the live remote panel is `#remote-content` (os.js refreshRemote). An
    # earlier version of this phase measured `#remote-view`, which only exists in
    # web/js/main.js â€” a module index.html never loads â€” so it reported 0 no matter
    # what rendered. A green zero is the worst kind of evidence: measure the panel
    # the game actually paints into.
    phase("remote_view_dom", lambda: cdp.eval(
        """(() => {
            const el = document.getElementById('remote-content');
            const view = document.getElementById('remote-view');
            return {
                content_present: !!el,
                content_children: el ? el.children.length : -1,
                content_text: (el ? el.innerText : '').slice(0, 600),
                legacy_view_present: !!view
            };
        })()"""))

    phase("ui_render_errors", lambda: cdp.eval(
        """(() => {
            const bad = [];
            document.querySelectorAll('*').forEach(el => {
                if (el.children.length === 0 && /undefined|NaN|\\[object Object\\]/.test(el.innerText || '')) {
                    bad.push(el.innerText.trim().slice(0, 80));
                }
            });
            return bad.slice(0, 20);
        })()"""))

    RECORD_JS = """
    (() => {
      window.__smoke_record = {done: false, steps: [], screens: []};
      (async () => {
        const log = (k, v) => window.__smoke_record.steps.push([k, v]);
        const nodes = await eel.get_nodes('')();
        const list = Array.isArray(nodes) ? nodes : nodes.nodes;
        const targets = [
          [/academic database/i, 18, 'academic'],
          [/criminal database/i, 16, 'criminal'],
          [/social security/i, 21, 'social'],
          [/medical database/i, 38, 'medical'],
          [/stock market/i, 23, 'shares'],
        ];
        for (const [re, screen, label] of targets) {
          const node = list.find(n => re.test(n.name || ''));
          if (!node) { window.__smoke_record.screens.push({label, skipped: 'no node'}); continue; }
          try { await eel.disconnect()(); } catch (e) { log('disconnect_failed', String(e)); }
          await eel.attempt_connect(node.ip)();
          const nav = await eel.navigate_screen(node.ip, screen)();
          // Mirror the map's double-click path: the view module keeps the active
          // target in its own module variable, and refreshRemote() reads THAT, not
          // the backend connection. Skipping this measured the wrong screen.
          try { currentRemoteIp = node.ip; } catch (e) { log('set_ip_failed', String(e)); }
          await window.openApp('remote');
          await new Promise(r => setTimeout(r, 400));
          try { await window.refreshRemote(); } catch (e) { log('refresh_failed', String(e)); }
          await new Promise(r => setTimeout(r, 900));
          const items = document.querySelectorAll('.record-entry, .record-item');
          let detail = null;
          if (items.length) {
            items[0].click();
            await new Promise(r => setTimeout(r, 350));
            const img = document.querySelector('#record-detail img');
            const det = document.getElementById('record-detail');
            detail = img ? {
              is_svg_data_uri: String(img.getAttribute('src')).startsWith('data:image/svg'),
              rendered: img.naturalWidth > 0,
              natural: img.naturalWidth + 'x' + img.naturalHeight,
              text_sample: (det.innerText || '').slice(0, 220),
              has_newline: /[\r\n]/.test(det.innerText || '')
            } : null;
          }
          window.__smoke_record.screens.push({
            label, ip: node.ip, nav_ok: !!(nav && nav.success), nav_error: nav && nav.error,
            record_items: items.length, detail
          });
        }
        window.__smoke_record.done = true;
      })().catch(e => { window.__smoke_record.error = String(e); window.__smoke_record.done = true; });
      return 'started';
    })()
    """
    phase("record_screen_visual", lambda: (cdp.eval(RECORD_JS), wait_marker("__smoke_record", 45))[1])
    cdp.shot(os.path.join(args.out_dir, "05_records.png"))

    # Leave the window on a record dossier so the captured frame is evidence,
    # not whatever the last (possibly failed) iteration happened to leave behind.
    FINAL_JS = """
    (() => {
      window.__smoke_final = {done: false};
      (async () => {
        const nodes = await eel.get_nodes('')();
        const list = Array.isArray(nodes) ? nodes : nodes.nodes;
        // Criminal records are the multi-line case: Convictions is seeded as a
        // newline-joined list, so this is where a collapsed dossier would show.
        const crim = list.find(n => /criminal database/i.test(n.name || ''));
        if (!crim) { window.__smoke_final = {done: true, skipped: 'no criminal node'}; return; }
        try { await eel.disconnect()(); } catch (e) {}
        await eel.attempt_connect(crim.ip)();
        await eel.navigate_screen(crim.ip, 16)();
        currentRemoteIp = crim.ip;
        await window.openApp('remote');
        await new Promise(r => setTimeout(r, 400));
        await window.refreshRemote();
        await new Promise(r => setTimeout(r, 600));
        const items = document.querySelectorAll('.record-entry');
        if (items.length) { items[items.length - 1].click(); await new Promise(r => setTimeout(r, 400)); }
        const det = document.getElementById('record-detail');
        const text = det ? (det.innerText || '') : '';
        // Filter check: a query that matches nothing must hide every row, and clearing
        // it must bring them all back (the box filters rows, never renumbers them).
        const filter = document.getElementById('record-filter');
        let rows_after_nomatch = null, rows_after_clear = null;
        if (filter) {
          const fire = (v) => { filter.value = v; filter.dispatchEvent(new Event('input')); };
          fire('zzzz-no-such-name');
          await new Promise(r => setTimeout(r, 150));
          rows_after_nomatch = Array.from(document.querySelectorAll('#remote-content .record-entry'))
            .filter(el => el.style.display !== 'none').length;
          fire('');
          await new Promise(r => setTimeout(r, 150));
          rows_after_clear = Array.from(document.querySelectorAll('#remote-content .record-entry'))
            .filter(el => el.style.display !== 'none').length;
        }
        window.__smoke_final = {done: true, entries: items.length,
          filter_present: !!filter, rows_after_nomatch, rows_after_clear,
          detail_text_len: text.length,
          has_newline: /[\\r\\n]/.test(text),
          text_sample: text.slice(0, 240)};
      })().catch(e => { window.__smoke_final = {done: true, error: String(e)}; });
      return 'started';
    })()
    """
    # Deterministic probe of the dossier renderer's escaping and line handling.
    # No connection or login state involved: build a synthetic record with a newline
    # and an HTML payload, render it, and inspect the resulting DOM.
    ESCAPE_JS = """
    (() => {
      const host = document.createElement('div');
      host.id = 'record-detail';
      host.style.position = 'absolute';
      host.style.left = '-9999px';
      document.body.appendChild(host);
      const previous = window._recordData;
      window._recordData = [{
        name: 'Test <b>Bold</b> Agent',
        fields: {
          'Convictions': 'Petty theft\\nReckless driving\\nFraud',
          'Injected': '<img src=x onerror="window.__xss=1">'
        }
      }];
      let out;
      try {
        viewRecord(0, 'cyan');
        const text = host.innerText || '';
        out = {
          name_rendered_literally: text.includes('TEST <B>BOLD</B> AGENT'),
          newlines_preserved: /[\\r\\n]/.test(text),
          line_count: text.split(/\\r?\\n/).length,
          html_injection_neutralised: host.querySelector('img[onerror]') === null,
          injected_text_visible: text.includes('<img src=x'),
          alert_side_effect: !!window.__xss
        };
      } catch (e) {
        out = {error: String(e)};
      } finally {
        host.remove();
        window._recordData = previous;
      }
      return out;
    })()
    """
    phase("record_render_escaping", lambda: cdp.eval(ESCAPE_JS))

    phase("record_detail_frame", lambda: (cdp.eval(FINAL_JS), wait_marker("__smoke_final", 40))[1])
    cdp.shot(os.path.join(args.out_dir, "06_record_detail.png"))

    cdp.poll(1.0)
    reports["page_console"] = cdp.console_lines()
    reports["screenshots"] = sorted(f for f in os.listdir(args.out_dir) if f.endswith(".png"))

    try:
        cdp.ws.close()
    except Exception:  # noqa: BLE001
        pass
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    _dump(args, reports)
    return 0


def _dump(args, reports: dict) -> None:
    reports["errors_count"] = len(reports["errors"])
    out = os.path.join(args.out_dir, "report.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(reports, fh, indent=2, default=str)
    print("REPORT:", out)


if __name__ == "__main__":
    raise SystemExit(main())




