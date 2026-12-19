"""
Onlink-Clone: Remote Interface Controller (API Layer)

Bridges the high-fidelity UI to the core simulation engines.
Implements the API/Controller pattern for remote server interactions.
Generates HTML from the backend so the frontend is a thin renderer.
"""

from __future__ import annotations

import json
import logging
from html import escape

from core import constants as C
from core import task_engine, trace_engine
from core.game_state import GameState, NodeType, SoftwareType

log = logging.getLogger(__name__)


class ScreenHTMLBuilder:
    """Generates HTML for server screens. Keeps UI logic in Python."""

    @staticmethod
    def build_back_html(show_back: bool) -> str:
        """Shared BACK control for server sub-screens.

        Returns to the server menu (``remoteNavigate(SCREEN_MENUSCREEN)``).
        Only rendered when the computer actually has a menu screen to go back
        to; the password screen, menu screen and servers without a menu never
        show it.
        """
        if not show_back:
            return ""
        return (
            '<div style="padding:12px 20px 0; display:flex; justify-content:center;">'
            '<div style="width:100%; max-width:800px; display:flex;">'
            f'<button class="menu-btn" style="font-size:9px; padding:4px 12px; letter-spacing:1px;" '
            f'onclick="remoteNavigate({C.SCREEN_MENUSCREEN})">BACK</button>'
            '</div></div>'
        )

    @staticmethod
    def build_menu_html(title: str, options: list[dict]) -> str:
        items = "".join(
            f'<button class="menu-btn" style="text-align:left; padding:10px 15px; font-size:11px; letter-spacing:1px;" '
            f'onclick="remoteNavigate({opt["screen_type"]})">{escape(opt["name"].upper())}</button>'
            for opt in options
        )
        return (
            f'<div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">'
            f'<div style="width:100%; max-width:600px; display:flex; flex-direction:column; gap:8px;">'
            f'{items}</div></div>'
        )

    @staticmethod
    def build_password_html(title: str, hint: str, revealed: str = "", length: int = 0, cracking: bool = False) -> str:
        """Password prompt with a manual entry box and a Password Breaker button.

        While a Password Breaker task runs against this server, the characters it
        has found so far are shown (unknown characters as underscores).
        """
        if cracking:
            shown = escape(revealed) + "_" * max(0, length - len(revealed))
            crack = (
                f'<div style="color:var(--orange); font-family:monospace; font-size:16px; letter-spacing:6px; margin:15px 0;">{shown}</div>'
                f'<div style="color:var(--text-dim); font-size:9px;">PASSWORD BREAKER RUNNING...</div>'
            )
        else:
            crack = ''
        return (
            f'<div style="padding:60px 20px; display:flex; flex-direction:column; align-items:center;">'
            f'<div style="text-align:center; width:280px;">'
            f'<div style="color:var(--red); font-weight:bold; font-size:14px; letter-spacing:2px; margin-bottom:10px;">PASSWORD REQUIRED</div>'
            f'<div style="color:var(--text-dim); font-size:9px; margin-bottom:15px;">{escape(hint) if hint else "ENCRYPTION KEY MISMATCH"}</div>'
            f'<div style="color:var(--cyan); font-size:9px; text-align:left; margin-bottom:3px;">USER: ADMIN</div>'
            f'<input id="remote-password-input" type="password" placeholder="password" '
            f'onkeydown="if(event.key===\'Enter\')submitRemotePassword()" '
            f'style="width:100%; box-sizing:border-box; background:#000; border:1px solid var(--b-blue); color:#fff; padding:6px; font-family:monospace; outline:none;" />'
            f'<div style="display:grid; grid-template-columns:1fr 1fr; gap:6px; margin-top:8px;">'
            f'<button class="menu-btn" onclick="submitRemotePassword()">LOG IN</button>'
            f'<button class="menu-btn" onclick="runPasswordBreaker()">RUN PASSWORD BREAKER</button>'
            f'</div>'
            f'{crack}'
            f'</div></div>'
        )

    @staticmethod
    def build_file_server_html(files: list[dict], show_back: bool = False) -> str:
        back = ScreenHTMLBuilder.build_back_html(show_back)
        if not files:
            return (
                f'{back}<div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">'
                '<div style="width:100%; max-width:800px; color:var(--text-dim); text-align:center;">'
                'No files available</div></div>'
            )
        items = "".join(
            f'<div style="border:1px solid #222; padding:10px; margin-bottom:6px; background:rgba(0,0,0,0.3); '
            f'display:flex; justify-content:space-between; align-items:center;">'
            f'<div><span style="color:#fff; font-size:11px;">{escape(f["name"])}</span> '
            f'<span style="color:var(--text-dim); font-size:9px;">({f["size"]}GQ)</span></div>'
            f'<div style="display:flex; gap:8px;">'
            f'<button class="menu-btn" style="font-size:9px; padding:4px 10px;" '
            f'onclick="serverCopyFile(\'{escape(f["name"])}\')">COPY</button>'
            f'<button class="menu-btn" style="font-size:9px; background:#300; padding:4px 10px; '
            f'color:#a55;" onclick="serverDeleteFile(\'{escape(f["name"])}\')">DEL</button>'
            f'</div></div>'
            for f in files
        )
        return (
            f'{back}<div style="padding:20px; display:flex; flex-direction:column; align-items:center;">'
            f'<div style="width:100%; max-width:800px;">'
            f'<div style="color:var(--cyan); font-weight:bold; margin-bottom:15px; font-size:10px; letter-spacing:1px; border-bottom:1px solid #222; padding-bottom:5px;">FILE SERVER</div>'
            f'{items}</div></div>'
        )

    @staticmethod
    def build_logs_html(logs: list[dict], show_back: bool = False) -> str:
        back = ScreenHTMLBuilder.build_back_html(show_back)
        if not logs:
            return (
                f'{back}<div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">'
                '<div style="width:100%; max-width:800px; color:var(--text-dim); text-align:center;">'
                'Log buffer empty</div></div>'
            )
        rows = []
        for log_entry in logs:
            yours = bool(log_entry.get("yours"))
            row_style = "background:rgba(255,170,0,0.10);" if yours else ""
            yours_tag = ' <span style="color:var(--orange); font-size:8px; font-weight:bold;">[YOURS]</span>' if yours else ''
            mod_tag = '' if not log_entry.get("modified") else ' <span style="color:var(--orange); font-size:8px;">[MODIFIED]</span>'
            rows.append(
                f'<div style="display:flex; justify-content:space-between; align-items:center; {row_style}'
                f'font-family:monospace; font-size:9px; border-bottom:1px solid #111; padding:6px 0;">'
                f'<span style="color:var(--red);">{escape(log_entry["subject"])}{mod_tag}{yours_tag}</span>'
                f'<span style="color:var(--cyan); cursor:pointer;" '
                f'onclick="interactWithIP(\'{escape(log_entry["from"])}\')">{escape(log_entry["from"])}</span>'
                f'<span style="color:var(--text-dim);">{escape(log_entry["time"])}</span>'
                f'<span style="display:flex; gap:4px;">'
                f'<button class="menu-btn" style="font-size:7px; padding:2px 6px;" '
                f'onclick="modifyLogPrompt({log_entry["index"]})">MODIFY</button>'
                f'<button class="menu-btn" style="font-size:7px; padding:2px 6px; background:#300; color:#a55;" '
                f'onclick="deleteRemoteLog({log_entry["index"]})">DELETE</button>'
                f'</span>'
                f'</div>'
            )
        items = "".join(rows)
        logs_json = json.dumps(logs)
        return (
            f'{back}<div style="padding:20px; display:flex; flex-direction:column; align-items:center;">'
            f'<div style="width:100%; max-width:800px;">'
            f'<div style="color:var(--yellow); font-weight:bold; margin-bottom:15px; font-size:10px; letter-spacing:1px; border-bottom:1px solid #222; padding-bottom:5px;">ACCESS LOGS</div>'
            f'{items}</div>'
            f'<script>window._logData = {logs_json};</script></div>'
        )

    @staticmethod
    def build_bbs_html(missions: list[dict], show_back: bool = False) -> str:
        back = ScreenHTMLBuilder.build_back_html(show_back)
        if not missions:
            return (
                f'{back}<div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">'
                '<div style="width:100%; max-width:800px; color:var(--text-dim); text-align:center;">'
                'No public contracts available</div></div>'
            )
        items = "".join(
            f'<div style="border:1px solid #222; padding:15px; margin-bottom:8px; background:rgba(0,0,0,0.3); '
            f'display:flex; justify-content:space-between; align-items:center;">'
            f'<div><div style="color:#fff; font-size:11px; font-weight:bold; margin-bottom:4px;">{escape(m.get("employer", m.get("type", "")))}</div>'
            f'<div style="color:var(--text-dim); font-size:9px; line-height:1.2;">{escape(m.get("description", ""))}</div>'
            f'<div style="color:var(--green); font-size:10px; margin-top:8px; font-family:monospace;">{m.get("payment", 0):,}c</div></div>'
            f'<div style="display:flex; flex-direction:column; gap:6px;">'
            f'<button class="menu-btn" style="font-size:9px; padding:6px 12px;" '
            f'onclick="serverAcceptMission({m["id"]})">ACCEPT</button>'
            f'<button class="menu-btn" style="font-size:9px; background:#222; padding:6px 12px;" '
            f'onclick="serverNegotiateMission({m["id"]})">NEGOTIATE</button>'
            f'</div></div>'
            for m in missions
        )
        return (
            f'{back}<div style="padding:20px; display:flex; flex-direction:column; align-items:center;">'
            f'<div style="width:100%; max-width:800px;">'
            f'<div style="color:var(--cyan); font-weight:bold; margin-bottom:15px; font-size:10px; letter-spacing:1px; border-bottom:1px solid #222; padding-bottom:5px;">PUBLIC MISSION BBS</div>'
            f'{items}</div></div>'
        )

    @staticmethod
    def build_links_html(links: list[str | dict], show_back: bool = False) -> str:
        back = ScreenHTMLBuilder.build_back_html(show_back)
        if not links:
            return (
                f'{back}<div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">'
                '<div style="width:100%; max-width:800px; color:var(--text-dim); text-align:center;">'
                'No outbound links identified</div></div>'
            )
        items = "".join(
            f'<div class="user-name" style="color:var(--cyan); cursor:pointer; margin-bottom:6px; font-size:11px; padding:4px 8px; border-bottom:1px solid #111;" '
            f'onclick="interactWithIP(\'{escape(link if isinstance(link, str) else link.get("ip", ""))}\')">'
            f'{escape(link if isinstance(link, str) else link.get("ip", link.get("name", "")))}</div>'
            for link in links
        )
        return (
            f'{back}<div style="padding:20px; display:flex; flex-direction:column; align-items:center;">'
            f'<div style="width:100%; max-width:600px;">'
            f'<div style="color:var(--cyan); font-weight:bold; margin-bottom:15px; font-size:10px; letter-spacing:1px; border-bottom:1px solid #222; padding-bottom:5px;">NETWORK LINKS</div>'
            f'{items}</div></div>'
        )

    @staticmethod
    def build_console_html(cwd: str, show_back: bool = False) -> str:
        back = ScreenHTMLBuilder.build_back_html(show_back)
        return (
            f'{back}<div style="padding:15px; background:#000; height:100%; box-sizing:border-box; display:flex; flex-direction:column; font-family:monospace; color:var(--green);">'
            f'<div id="console-output" style="flex:1; overflow-y:auto; font-size:10px; color:#aaa;">'
            f'<div>Remote console. Type <span style="color:var(--green);">help</span> for commands.</div></div>'
            f'<div style="display:flex; gap:6px; margin-top:6px;">'
            f'<span>{escape(cwd or "~")}&gt;</span>'
            f'<input id="console-input" onkeydown="if(event.key===\'Enter\')sendConsoleCmd()" '
            f'style="flex:1; background:transparent; border:none; color:#fff; outline:none; font-family:monospace;" />'
            f'</div></div>'
        )

    @staticmethod
    def build_software_sales_html(items: list[dict], show_back: bool = False) -> str:
        back = ScreenHTMLBuilder.build_back_html(show_back)
        if not items:
            return (
                f'{back}<div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">'
                '<div style="width:100%; max-width:800px; color:var(--text-dim); text-align:center;">'
                'No software available</div></div>'
            )
        cards = "".join(
            f'<div style="border:1px solid #222; padding:12px; margin-bottom:6px; background:rgba(0,0,0,0.3); '
            f'display:flex; justify-content:space-between; align-items:center;">'
            f'<div><div style="color:#fff; font-size:11px; font-weight:bold;">{escape(item["name"])} v{item.get("version", 1)}</div>'
            f'<div style="color:var(--text-dim); font-size:9px;">Size: {item.get("size", "?")}GQ</div></div>'
            f'<div style="display:flex; gap:12px; align-items:center;">'
            f'<span style="color:var(--green); font-size:11px; font-family:monospace;">{item["price"]}c</span>'
            f'<button class="menu-btn" style="font-size:9px; padding:5px 12px;" '
            f'onclick="serverBuySoftware(\'{escape(item["name"])}\',{item.get("version", 1)})">BUY</button>'
            f'</div></div>'
            for item in items
        )
        return (
            f'{back}<div style="padding:20px; display:flex; flex-direction:column; align-items:center;">'
            f'<div style="width:100%; max-width:800px;">'
            f'<div style="color:var(--cyan); font-weight:bold; margin-bottom:15px; font-size:10px; letter-spacing:1px; border-bottom:1px solid #222; padding-bottom:5px;">SOFTWARE UPGRADES</div>'
            f'{cards}</div></div>'
        )

    @staticmethod
    def build_hardware_sales_html(gateways: list[dict], cooling: list[dict], psu: list[dict], addons: list[dict], show_back: bool = False) -> str:
        back = ScreenHTMLBuilder.build_back_html(show_back)
        sections = []

        if gateways:
            items = "".join(
                f'<div style="border:1px solid #222; padding:10px; margin-bottom:6px; background:rgba(86,200,230,0.05); '
                f'display:flex; justify-content:space-between; align-items:center;">'
                f'<div style="color:#fff; font-size:11px; font-weight:bold;">{escape(g["name"])}</div>'
                f'<div style="display:flex; gap:12px; align-items:center;">'
                f'<span style="color:var(--green); font-size:11px; font-family:monospace;">{g["price"]}c</span>'
                f'<button class="menu-btn" style="font-size:9px; padding:5px 12px;" '
                f'onclick="serverBuyGateway(\'{escape(g["name"])}\')">BUY</button>'
                f'</div></div>'
                for g in gateways
            )
            sections.append(f'<div style="color:var(--yellow); font-size:10px; font-weight:bold; margin-bottom:10px; letter-spacing:1px;">GATEWAYS</div>{items}')

        if cooling:
            items = "".join(
                f'<div style="border:1px solid #222; padding:10px; margin-bottom:6px; background:rgba(0,0,0,0.3); '
                f'display:flex; justify-content:space-between; align-items:center;">'
                f'<div style="color:#fff; font-size:11px;">{escape(c["name"])}</div>'
                f'<div style="display:flex; gap:12px; align-items:center;">'
                f'<span style="color:var(--green); font-size:11px;">{c["price"]}c</span>'
                f'<button class="menu-btn" style="font-size:9px; padding:5px 12px;" '
                f'onclick="serverBuyCooling(\'{escape(c["name"])}\')">BUY</button>'
                f'</div></div>'
                for c in cooling
            )
            sections.append(f'<div style="color:var(--yellow); font-size:10px; font-weight:bold; margin:15px 0 10px; letter-spacing:1px;">COOLING SYSTEMS</div>{items}')

        if psu:
            items = "".join(
                f'<div style="border:1px solid #222; padding:10px; margin-bottom:6px; background:rgba(0,0,0,0.3); '
                f'display:flex; justify-content:space-between; align-items:center;">'
                f'<div style="color:#fff; font-size:11px;">{escape(p["name"])}</div>'
                f'<div style="display:flex; gap:12px; align-items:center;">'
                f'<span style="color:var(--green); font-size:11px;">{p["price"]}c</span>'
                f'<button class="menu-btn" style="font-size:9px; padding:5px 12px;" '
                f'onclick="serverBuyPSU(\'{escape(p["name"])}\')">BUY</button>'
                f'</div></div>'
                for p in psu
            )
            sections.append(f'<div style="color:var(--yellow); font-size:10px; font-weight:bold; margin:15px 0 10px; letter-spacing:1px;">POWER SUPPLIES</div>{items}')

        if addons:
            items = "".join(
                f'<div style="border:1px solid #222; padding:10px; margin-bottom:6px; background:rgba(255,170,0,0.05); '
                f'display:flex; justify-content:space-between; align-items:center;">'
                f'<div style="color:#fff; font-size:11px;">{escape(a["name"])}</div>'
                f'<div style="display:flex; gap:12px; align-items:center;">'
                f'<span style="color:var(--green); font-size:11px;">{a["price"]}c</span>'
                f'<button class="menu-btn" style="font-size:9px; padding:5px 12px;" '
                f'onclick="serverBuyAddon(\'{escape(a["name"])}\')">BUY</button>'
                f'</div></div>'
                for a in addons
            )
            sections.append(f'<div style="color:var(--yellow); font-size:10px; font-weight:bold; margin:15px 0 10px; letter-spacing:1px;">ADDONS</div>{items}')

        if not sections:
            return (
                f'{back}<div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">'
                '<div style="width:100%; max-width:800px; color:var(--text-dim); text-align:center;">'
                'No hardware available</div></div>'
            )

        content = "".join(sections)
        return (
            f'{back}<div style="padding:20px; display:flex; flex-direction:column; align-items:center;">'
            f'<div style="width:100%; max-width:800px;">'
            f'<div style="color:var(--cyan); font-weight:bold; margin-bottom:15px; font-size:10px; letter-spacing:1px; border-bottom:1px solid #222; padding-bottom:5px;">HARDWARE UPGRADES</div>'
            f'{content}</div></div>'
        )

    @staticmethod
    def build_news_html(articles: list[dict], show_back: bool = False) -> str:
        back = ScreenHTMLBuilder.build_back_html(show_back)
        if not articles:
            return (
                f'{back}<div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">'
                '<div style="width:100%; max-width:800px; color:var(--text-dim); text-align:center;">'
                'No news articles archived</div></div>'
            )
        items = "".join(
            f'<div style="border:1px solid #222; padding:12px; margin-bottom:8px; background:rgba(0,0,0,0.3);">'
            f'<div style="color:#fff; font-size:11px; font-weight:bold; margin-bottom:4px; letter-spacing:0.5px;">{escape(a["headline"])}</div>'
            f'<div style="color:var(--text-dim); font-size:9px; margin-bottom:8px; border-bottom:1px solid #111; padding-bottom:4px;">'
            f'Category: {escape(a.get("category", "General")).upper()} | Timestamp: {a.get("tick", "?")}</div>'
            f'<div style="color:#aaa; font-size:10px; line-height:1.4;">'
            f'{escape(a.get("body", ""))}</div>'
            f'</div>'
            for a in articles
        )
        return (
            f'{back}<div style="padding:20px; display:flex; flex-direction:column; align-items:center;">'
            f'<div style="width:100%; max-width:800px;">'
            f'<div style="color:var(--cyan); font-weight:bold; margin-bottom:15px; font-size:10px; letter-spacing:1px; border-bottom:1px solid #222; padding-bottom:5px;">GLOBAL NEWS ARCHIVE</div>'
            f'{items}</div></div>'
        )

    @staticmethod
    def build_rankings_html(rankings: list[dict], show_back: bool = False) -> str:
        back = ScreenHTMLBuilder.build_back_html(show_back)
        if not rankings:
            return (
                f'{back}<div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">'
                '<div style="width:100%; max-width:800px; color:var(--text-dim); text-align:center;">'
                'Ranking database unavailable</div></div>'
            )
        items = "".join(
            f'<div style="border:1px solid #222; padding:10px; margin-bottom:4px; display:flex; '
            f'justify-content:space-between; align-items:center; background:rgba(86,200,230,0.03);">'
            f'<div style="display:flex; align-items:center; gap:15px;">'
            f'<span style="color:var(--yellow); font-weight:bold; font-family:monospace; min-width:30px;">#{i+1}</span>'
            f'<span style="color:#fff; font-size:11px;">{escape(r.get("name", r.get("handle", "?")).upper())}</span>'
            f'</div>'
            f'<div style="color:var(--green); font-size:10px; font-family:monospace;">RATING: {r.get("rating", 0)}</div>'
            f'</div>'
            for i, r in enumerate(rankings)
        )
        return (
            f'{back}<div style="padding:20px; display:flex; flex-direction:column; align-items:center;">'
            f'<div style="width:100%; max-width:800px;">'
            f'<div style="color:var(--cyan); font-weight:bold; margin-bottom:15px; font-size:10px; letter-spacing:1px; border-bottom:1px solid #222; padding-bottom:5px;">AGENT RANKINGS</div>'
            f'<div style="display:flex; flex-direction:column; gap:4px;">{items}</div></div></div>'
        )

    @staticmethod
    def build_finance_html(state: GameState) -> str:
        """Generates the main financial summary screen."""
        player_accs = [a for a in state.bank_accounts if a.is_player]

        if not player_accs:
            return (
                '<div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">'
                '<div style="width:100%; max-width:800px; color:var(--text-dim); text-align:center;">'
                'No accounts linked to authorized agent profile</div></div>'
            )

        items = "".join(
            f'<div style="border:1px solid var(--p-blue); padding:15px; margin-bottom:10px; '
            f'display:flex; justify-content:space-between; align-items:center; background:rgba(0,0,30,0.4);">'
            f'<div>'
            f'<div style="color:#fff; font-size:12px; font-weight:bold; letter-spacing:1px;">#{a.account_number}</div>'
            f'<div style="color:var(--text-dim); font-size:9px; margin-top:2px;">{a.bank_ip}</div>'
            f'{f"<div style=\\\"color:var(--orange); font-size:8px; margin-top:4px;\\\">HOT RATIO: {(a.hot_ratio*100):.0f}%</div>" if a.hot_ratio > 0.05 else ""}'
            f'</div>'
            f'<div style="text-align:right;">'
            f'<div style="color:var(--green); font-size:16px; font-family:monospace; font-weight:bold;">{a.balance:,}c</div>'
            f'{f"<div style=\\\"color:var(--red); font-size:9px;\\\">LOAN: {a.loan_amount:,}c</div>" if a.loan_amount > 0 else ""}'
            f'</div>'
            f'</div>'
            for a in player_accs
        )

        return (
            f'<div style="padding:20px; display:flex; flex-direction:column; align-items:center; overflow-y:auto; height:100%;">'
            f'<div style="width:100%; max-width:800px;">'
            f'<div style="color:var(--cyan); font-weight:bold; margin-bottom:15px; font-size:10px; letter-spacing:1px; border-bottom:1px solid #222; padding-bottom:5px;">FINANCIAL SUMMARY</div>'
            f'{items}</div></div>'
        )

    @staticmethod
    def build_company_info_html(data: dict, show_back: bool = False) -> str:
        vehicles = data.get("vehicles", [])
        back = ScreenHTMLBuilder.build_back_html(show_back)
        return (
            f'{back}<div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">'
            f'<div style="width:100%; max-width:600px; border:1px solid #222; background:rgba(0,10,20,0.4); padding:25px;">'
            f'<div style="color:var(--cyan); font-weight:bold; font-size:16px; margin-bottom:5px; letter-spacing:1px;">'
            f'{escape(data.get("title", data.get("name", "COMPANY INFO")).upper())}</div>'
            f'<div style="font-size:10px; color:var(--text-dim); margin-bottom:20px; border-bottom:1px solid #111; padding-bottom:8px;">'
            f'TYPE: {escape(data.get("company_type", "Unknown")).upper()} | STOCK: <span style="color:var(--green);">{data.get("stock_price", "N/A")}c</span></div>'
            f'<div style="display:flex; flex-direction:column; gap:10px;">'
            f'{f"<div style=\\\"display:flex; justify-content:space-between;\\\"><span style=\\\"color:var(--text-dim); font-size:10px;\\\">OWNER</span><span style=\\\"color:#fff; font-size:10px;\\\">{escape(data.get("owner", ""))}</span></div>" if data.get("owner") else ""}'
            f'{f"<div style=\\\"display:flex; justify-content:space-between;\\\"><span style=\\\"color:var(--text-dim); font-size:10px;\\\">EMPLOYEES</span><span style=\\\"color:#fff; font-size:10px;\\\">{data.get("size", 0):,}</span></div>" if data.get("size") else ""}'
            f'{f"<div style=\\\"display:flex; justify-content:space-between;\\\"><span style=\\\"color:var(--text-dim); font-size:10px;\\\">FLEET STATUS</span><span style=\\\"color:var(--green); font-size:10px;\\\">{len(vehicles)} ACTIVE ASSETS</span></div>" if vehicles else "<div style=\\\"display:flex; justify-content:space-between;\\\"><span style=\\\"color:var(--text-dim); font-size:10px;\\\">FLEET STATUS</span><span style=\\\"color:var(--text-dim); font-size:10px;\\\">NO ACTIVE ASSETS</span></div>"}'
            f'</div></div></div>'
        )

    @staticmethod
    def build_record_screen_html(title: str, records: list[dict], theme: str, show_back: bool = False) -> str:
        """Builds a two-panel record viewing screen (list + detail)."""
        back = ScreenHTMLBuilder.build_back_html(show_back)
        if not records:
            return (
                f'{back}<div style="padding:15px;">'
                f'<div style="color:var(--cyan); font-weight:bold; margin-bottom:10px;">'
                f'{escape(title)}</div>'
                f'<div style="color:#444; text-align:center;">No records found</div></div>'
            )

        # Left panel: clickable record list
        list_items = "".join(
            f'<div class="user-name record-entry" style="padding:4px 8px; border-bottom:1px solid #111; '
            f'cursor:pointer;" onclick="viewRecord({i}, \'{theme}\')">{escape(r["name"])}</div>'
            for i, r in enumerate(records)
        )

        # Right panel: detail placeholder
        detail_placeholder = (
            '<div id="record-detail" style="padding:10px; color:#444;">SELECT A RECORD</div>'
        )

        # Serialize records for JS access
        records_json = json.dumps(records)

        return (
            f'{back}<div style="padding:15px; height:100%; display:flex; flex-direction:column;">'
            f'<div style="color:var(--cyan); font-weight:bold; font-size:14px; margin-bottom:15px;">'
            f'{escape(title)}</div>'
            f'<div style="flex:1; display:grid; grid-template-columns: 200px 1fr; gap:15px; min-height:0;">'
            f'<div style="border-right:1px solid #111; overflow-y:auto; background:rgba(0,0,0,0.2);">'
            f'{list_items}</div>'
            f'<div style="overflow-y:auto;">{detail_placeholder}</div>'
            f'</div></div>'
            f'<script>window._recordData = {records_json};</script>'
        )

    @staticmethod
    def build_logistics_control_html(data: dict, show_back: bool = False) -> str:
        manifest = data.get("manifest")
        back = ScreenHTMLBuilder.build_back_html(show_back)
        if not manifest:
            return f'{back}<div style="padding:15px; color:#444;">No manifest data found.</div>'

        return (
            f'{back}<div style="padding:20px; height:100%; display:flex; flex-direction:column;">'
            f'<div style="color:var(--yellow); font-weight:bold; font-size:14px; margin-bottom:10px;">LOGISTICS CONTROL SYSTEM</div>'
            f'<div style="border:1px solid #222; padding:15px; background:rgba(0,0,0,0.4); flex:1;">'
            f'<div style="color:#fff; margin-bottom:10px;">Shipment ID: <span style="color:var(--cyan);">{escape(manifest.id)}</span></div>'
            f'<div style="color:#888; font-size:10px; margin-bottom:5px;">CARGO: {escape(manifest.cargo)}</div>'
            f'<div style="color:#888; font-size:10px; margin-bottom:5px;">ORIGIN: {escape(manifest.origin)}</div>'
            f'<div style="color:#fff; font-size:11px; margin-bottom:15px;">DESTINATION: <span id="dest-val" style="color:var(--orange);">{escape(manifest.hacked_destination or manifest.destination)}</span></div>'
            f'<div style="display:flex; flex-direction:column; gap:10px;">'
            f'<button class="menu-btn" onclick="redirectTransportPrompt(\'{escape(manifest.id)}\')">REDIRECT SHIPMENT</button>'
            f'<button class="menu-btn" onclick="sabotageTransportSecurity(\'{escape(manifest.id)}\')"'
            f'{ " disabled style=\\\"opacity:0.5;\\\"" if manifest.is_security_sabotaged else ""}>'
            f'{ "SECURITY SABOTAGED" if manifest.is_security_sabotaged else "SABOTAGE EXTERNAL SECURITY" }</button>'
            f'</div>'
            f'</div>'
            f'</div>'
        )


class RemoteController:
    def __init__(self, state: GameState):
        self.state = state
        self._active_tools: dict[str, bool] = {}

    def connect(self, ip: str) -> dict:
        """Connect to a server and show its first screen."""
        from core.connection_manager import connect as cm_connect

        result = cm_connect(self.state, ip)
        if result["success"]:
            comp = self.state.computers.get(ip)
            if comp and comp.screens:
                first_screen = comp.screens[0]
                self.state.connection._current_screen = first_screen.screen_type
        return result

    def is_locked(self, comp) -> bool:
        """True while a password-protected server has not been logged into.

        A server is locked when it has a password screen and the player does not
        yet know its password. Your own gateway and public servers are never locked.
        """
        if comp.ip == self.state.player.localhost_ip:
            return False
        # The player is an Uplink agent: InterNIC and Uplink's own services
        # (shop, mission BBS, rankings) are open to them without cracking.
        if comp.ip in (C.IP_INTERNIC, C.IP_UPLINKINTERNALSERVICES):
            return False
        if not any(s.screen_type == C.SCREEN_PASSWORDSCREEN for s in comp.screens):
            return False
        return comp.ip not in self.state.player.known_passwords

    def submit_password(self, ip: str, password: str) -> dict:
        """Try a password typed by the player on the server's password screen."""
        from core.connection_manager import attempt_password

        comp = self.state.computers.get(ip)
        if not comp:
            return {"success": False, "error": "Computer not found"}
        result = attempt_password(self.state, "admin", password)
        if result.get("success"):
            self._goto_first_unlocked_screen(comp)
        return result

    def _goto_first_unlocked_screen(self, comp) -> None:
        nxt = next(
            (s.screen_type for s in comp.screens if s.screen_type != C.SCREEN_PASSWORDSCREEN),
            None,
        )
        if nxt is not None:
            self.state.connection._current_screen = nxt

    def navigate_screen(self, ip: str, screen_type: int) -> dict:
        """Navigate to a specific screen on the connected server."""
        comp = self.state.computers.get(ip)
        if not comp:
            return {"success": False, "error": "Computer not found"}

        if self.is_locked(comp) and screen_type != C.SCREEN_PASSWORDSCREEN:
            return {"success": False, "error": "Password required"}

        has_screen = any(s.screen_type == screen_type for s in comp.screens)
        if not has_screen:
            return {"success": False, "error": "Screen not available"}

        self.state.connection._current_screen = screen_type
        return {"success": True, "screen_type": screen_type}

    def get_screen_data(self, ip: str) -> dict:
        """Get data for the current screen on a connected server."""
        comp = self.state.computers.get(ip)
        if not comp:
            return {"error": "Computer not found"}

        screen_type = getattr(self.state.connection, "_current_screen", None)
        if screen_type is None:
            return {"error": "No screen active"}

        # Locked servers only ever show their password screen. Once the password
        # is known (typed in or cracked), move past the password screen.
        if self.is_locked(comp):
            screen_type = C.SCREEN_PASSWORDSCREEN
            self.state.connection._current_screen = screen_type
        elif screen_type == C.SCREEN_PASSWORDSCREEN and comp.ip in self.state.player.known_passwords:
            self._goto_first_unlocked_screen(comp)
            screen_type = self.state.connection._current_screen

        if screen_type == C.SCREEN_MENUSCREEN:
            return self._render_menu_screen(comp)
        elif screen_type == C.SCREEN_PASSWORDSCREEN:
            return self._render_password_screen(comp)
        elif screen_type == C.SCREEN_FILESERVERSCREEN:
            return self._render_file_server(comp)
        elif screen_type == C.SCREEN_LOGSCREEN:
            return self._render_log_screen(comp)
        elif screen_type == C.SCREEN_BBSSCREEN:
            return self._render_bbs_screen(ip)
        elif screen_type == C.SCREEN_LINKSSCREEN:
            return self._render_links_screen(comp)
        elif screen_type == C.SCREEN_CONSOLESCREEN:
            return self._render_console_screen(comp)
        elif screen_type == C.SCREEN_SWSALESSCREEN:
            return self._render_sw_sales_screen(comp)
        elif screen_type == C.SCREEN_HWSALESSCREEN:
            return self._render_hw_sales_screen(comp)
        elif screen_type == C.SCREEN_NEWSSCREEN:
            return self._render_news_screen(comp)
        elif screen_type == C.SCREEN_RANKINGSCREEN:
            return self._render_ranking_screen(comp)
        elif screen_type == C.SCREEN_ACADEMICSCREEN:
            return self._render_academic_screen(comp)
        elif screen_type == C.SCREEN_CRIMINALSCREEN:
            return self._render_criminal_screen(comp)
        elif screen_type == C.SCREEN_SOCIALSECURITYSCREEN:
            return self._render_social_security_screen(comp)
        elif screen_type == C.SCREEN_CENTRALMEDICALSCREEN:
            return self._render_medical_screen(comp)
        elif screen_type == C.SCREEN_LOGISTICS_CONTROL:
            return self._render_logistics_control(comp)
        else:
            return self._render_company_info(comp)

    def _has_menu_screen(self, comp) -> bool:
        """True when the computer has a menu screen that BACK can return to."""
        return any(s.screen_type == C.SCREEN_MENUSCREEN for s in comp.screens)

    def _bounce_chain_ips(self) -> set[str]:
        """Every address that counts as the player's route.

        Includes the configured bounce hops, the player's own gateway and the
        hops of the active connection (the first/last hop is what servers log).
        """
        bounce = getattr(self.state, "bounce", None)
        ips = {ip for ip in (getattr(bounce, "hops", []) or []) if ip}
        local = getattr(self.state.player, "localhost_ip", None)
        if local:
            ips.add(local)
        conn = getattr(self.state, "connection", None)
        target = getattr(conn, "target_ip", None)
        for node in getattr(conn, "nodes", []) or []:
            ip = getattr(node, "ip", None)
            if ip and ip != target:
                ips.add(ip)
        return ips

    def _render_record_bank(self, comp, bank_type: str) -> dict:
        return {
            "type": bank_type,
            "title": comp.name,
            "recordbank": [
                {"name": r.name, "fields": r.fields, "photo_index": r.photo_index}
                for r in comp.recordbank
            ],
        }

    def _render_academic_screen(self, comp) -> dict:
        records = [
            {"name": r.name, "fields": r.fields, "photo_index": r.photo_index}
            for r in comp.recordbank
        ]
        html = ScreenHTMLBuilder.build_record_screen_html(
            "Academic Records", records, "cyan", show_back=self._has_menu_screen(comp))
        return {"type": "academic", "title": comp.name, "recordbank": records, "html": html}

    def _render_criminal_screen(self, comp) -> dict:
        records = [
            {"name": r.name, "fields": r.fields, "photo_index": r.photo_index}
            for r in comp.recordbank
        ]
        html = ScreenHTMLBuilder.build_record_screen_html(
            "Criminal Records", records, "red", show_back=self._has_menu_screen(comp))
        return {"type": "criminal", "title": comp.name, "recordbank": records, "html": html}

    def _render_social_security_screen(self, comp) -> dict:
        records = [
            {"name": r.name, "fields": r.fields, "photo_index": r.photo_index}
            for r in comp.recordbank
        ]
        html = ScreenHTMLBuilder.build_record_screen_html(
            "Social Security Records", records, "green", show_back=self._has_menu_screen(comp))
        return {"type": "social_security", "title": comp.name, "recordbank": records, "html": html}

    def _render_medical_screen(self, comp) -> dict:
        records = [
            {"name": r.name, "fields": r.fields, "photo_index": r.photo_index}
            for r in comp.recordbank
        ]
        html = ScreenHTMLBuilder.build_record_screen_html(
            "Medical Records", records, "orange", show_back=self._has_menu_screen(comp))
        return {"type": "medical", "title": comp.name, "recordbank": records, "html": html}

    def _render_logistics_control(self, comp) -> dict:
        # Find manifest associated with this vehicle
        manifest = next((m for m in self.state.world.manifests if m.vehicle_ip == comp.ip), None)
        if not manifest:
            return {"error": "Manifest not found for this vehicle"}

        html = ScreenHTMLBuilder.build_logistics_control_html(
            {"manifest": manifest}, show_back=self._has_menu_screen(comp))
        return {
            "type": "logistics_control",
            "title": f"Logistics Control - {manifest.id}",
            "manifest": {
                "id": manifest.id,
                "cargo": manifest.cargo,
                "origin": manifest.origin,
                "destination": manifest.destination,
                "hacked_destination": manifest.hacked_destination,
                "is_security_sabotaged": manifest.is_security_sabotaged
            },
            "html": html
        }

    def redirect_transport(self, ip: str, manifest_id: str, new_destination: str) -> dict:
        manifest = next((m for m in self.state.world.manifests if m.id == manifest_id), None)
        if not manifest:
            return {"success": False, "error": "Manifest not found"}

        manifest.hacked_destination = new_destination
        log.info(f"TRANSPORT REDIRECTED: {manifest_id} now heading to {new_destination}")
        return {"success": True}

    def sabotage_transport_security(self, ip: str, manifest_id: str) -> dict:
        manifest = next((m for m in self.state.world.manifests if m.id == manifest_id), None)
        if not manifest:
            return {"success": False, "error": "Manifest not found"}

        manifest.is_security_sabotaged = True
        log.info(f"TRANSPORT SECURITY SABOTAGED: {manifest_id}")
        return {"success": True}

    def alter_record(self, ip: str, name: str, field: str, new_value: str) -> dict:
        """Modifies a specific record on a remote server."""
        comp = self.state.computers.get(ip)
        if not comp:
            return {"success": False, "error": "Computer not found"}
        if self.is_locked(comp):
            return {"success": False, "error": "Password required"}

        record = next((r for r in comp.recordbank if r.name == name), None)
        if not record:
            return {"success": False, "error": "Record not found"}

        record.fields[field] = new_value
        log.info(f"RECORD ALTERED on {ip}: {name} -> {field} set to {new_value}")

        return {"success": True}

    def modify_log(self, ip: str, log_index: int, new_from_ip: str) -> dict:
        """Modify a log entry's from_ip to frame another agent.
        The internal backup log remains untouched for forensic recovery.
        """
        comp = self.state.computers.get(ip)
        if not comp:
            return {"success": False, "error": "Computer not found"}
        if self.is_locked(comp):
            return {"success": False, "error": "Password required"}
        if log_index < 0 or log_index >= len(comp.logs):
            return {"success": False, "error": "Log index out of range"}

        old_ip = comp.logs[log_index].from_ip
        comp.logs[log_index].from_ip = new_from_ip
        # Increase suspicion — framing is suspicious behavior
        comp.logs[log_index].suspicion_level = max(comp.logs[log_index].suspicion_level, 1)
        log.info(f"LOG MODIFIED on {ip}: entry #{log_index} from_ip changed from {old_ip} to {new_from_ip}")

        return {"success": True, "old_from": old_ip, "new_from": new_from_ip}

    def _render_menu_screen(self, comp) -> dict:
        screen_names = {
            C.SCREEN_MENUSCREEN: "Menu",
            C.SCREEN_PASSWORDSCREEN: "Password",
            C.SCREEN_FILESERVERSCREEN: "File Server",
            C.SCREEN_LOGSCREEN: "Logs",
            C.SCREEN_BBSSCREEN: "Mission BBS",
            C.SCREEN_LINKSSCREEN: "Links",
            C.SCREEN_CONSOLESCREEN: "Console",
            C.SCREEN_SWSALESSCREEN: "Software Upgrades",
            C.SCREEN_HWSALESSCREEN: "Hardware Upgrades",
            C.SCREEN_NEWSSCREEN: "News",
            C.SCREEN_RANKINGSCREEN: "Rankings",
            C.SCREEN_COMPANYINFO: "Company Info",
            C.SCREEN_ACCOUNTSCREEN: "Accounts",
            C.SCREEN_LOANSSCREEN: "Loans",
            C.SCREEN_SHARESLISTSCREEN: "Shares",
            C.SCREEN_CRIMINALSCREEN: "Criminal Records",
            C.SCREEN_ACADEMICSCREEN: "Academic Records",
            C.SCREEN_SOCIALSECURITYSCREEN: "Social Security",
            C.SCREEN_SECURITYSCREEN: "Security",
            C.SCREEN_CENTRALMEDICALSCREEN: "Medical Records",
        }
        options = []
        for s in comp.screens:
            if s.screen_type in (C.SCREEN_PASSWORDSCREEN, C.SCREEN_MENUSCREEN):
                continue
            name = screen_names.get(s.screen_type, f"Screen {s.screen_type}")
            options.append({"screen_type": s.screen_type, "name": name})
        html = ScreenHTMLBuilder.build_menu_html(comp.name, options)
        return {"type": "menu", "title": comp.name, "options": options, "html": html}

    def _render_password_screen(self, comp) -> dict:
        # Never reveal the password itself. If a Password Breaker is running
        # against this server, show the characters it has found so far.
        hint = "Enter the admin password, or run Password Breaker to crack it."
        revealed, length, cracking = "", 0, False
        for task in self.state.tasks:
            if task.tool_name == "Password_Breaker" and task.target_ip == comp.ip:
                try:
                    td = json.loads(task.target_data) if isinstance(task.target_data, str) else dict(task.target_data or {})
                except (ValueError, TypeError):
                    td = {}
                revealed = td.get("revealed", "")
                length = len(td.get("password", ""))
                cracking = True
                break
        html = ScreenHTMLBuilder.build_password_html(
            f"{comp.name} - Password Required", hint,
            revealed=revealed, length=length, cracking=cracking,
        )
        return {
            "type": "password",
            "title": f"{comp.name} - Password Required",
            "hint": hint,
            "cracking": cracking,
            "html": html,
        }

    def _render_file_server(self, comp) -> dict:
        files = [{"name": f.filename, "size": f.size, "type": f.file_type} for f in comp.files]
        html = ScreenHTMLBuilder.build_file_server_html(files, show_back=self._has_menu_screen(comp))
        return {
            "type": "file_server",
            "title": f"{comp.name} - File Server",
            "files": files,
            "html": html,
        }

    def _render_log_screen(self, comp) -> dict:
        chain_ips = self._bounce_chain_ips()
        logs = []
        for i, log_entry in enumerate(comp.logs):
            if log_entry.is_deleted:
                continue  # deleted logs are gone from the player's view; indexes stay real
            is_mod = comp.log_modified(i)
            logs.append({
                "index": i,
                "subject": log_entry.subject,
                "from": log_entry.from_ip,
                "time": log_entry.log_time,
                "modified": is_mod,
                "yours": log_entry.from_ip in chain_ips,
            })
        html = ScreenHTMLBuilder.build_logs_html(logs, show_back=self._has_menu_screen(comp))
        return {
            "type": "logs",
            "title": f"{comp.name} - Logs",
            "logs": logs,
            "html": html,
        }

    def _render_bbs_screen(self, ip: str) -> dict:
        from core.mission_engine import get_available_missions
        comp = self.state.computers.get(ip)
        missions = get_available_missions(self.state)
        html = ScreenHTMLBuilder.build_bbs_html(
            missions, show_back=bool(comp and self._has_menu_screen(comp)))
        return {"type": "bbs", "title": "Mission BBS", "missions": missions, "html": html}

    def _listed_links(self, comp) -> list:
        """InterNIC lists every public server; other machines use their own links."""
        if comp.computer_type == NodeType.INTERNIC or comp.name == "InterNIC":
            return [
                {"name": c.name, "ip": c.ip}
                for c in self.state.computers.values()
                if getattr(c, "listed", False) and c.ip != self.state.player.localhost_ip
            ]
        return list(comp.links)

    def _render_links_screen(self, comp) -> dict:
        links = self._listed_links(comp)
        html = ScreenHTMLBuilder.build_links_html(links, show_back=self._has_menu_screen(comp))
        return {"type": "links", "title": f"{comp.name} - Links", "links": links, "html": html}

    def _render_console_screen(self, comp) -> dict:
        html = ScreenHTMLBuilder.build_console_html(comp.console_cwd, show_back=self._has_menu_screen(comp))
        return {"type": "console", "title": f"{comp.name} - Console", "cwd": comp.console_cwd, "html": html}

    def _render_sw_sales_screen(self, comp=None) -> dict:
        from core.store_engine import get_software_catalog
        items = get_software_catalog()
        html = ScreenHTMLBuilder.build_software_sales_html(
            items, show_back=bool(comp and self._has_menu_screen(comp)))
        return {"type": "sw_sales", "title": "Software Upgrades", "items": items, "html": html}

    def _render_hw_sales_screen(self, comp=None) -> dict:
        from core.store_engine import get_addon_catalog, get_cooling_catalog, get_hardware_catalog, get_psu_catalog
        gateways = get_hardware_catalog()
        cooling = get_cooling_catalog()
        psu = get_psu_catalog()
        addons = get_addon_catalog()
        html = ScreenHTMLBuilder.build_hardware_sales_html(
            gateways, cooling, psu, addons, show_back=bool(comp and self._has_menu_screen(comp)))
        return {
            "type": "hw_sales",
            "title": "Hardware Upgrades",
            "gateways": gateways,
            "cooling": cooling,
            "psu": psu,
            "addons": addons,
            "html": html,
        }

    def _render_news_screen(self, comp=None) -> dict:
        from core.news_engine import get_recent_news
        articles = get_recent_news(self.state)
        html = ScreenHTMLBuilder.build_news_html(
            articles, show_back=bool(comp and self._has_menu_screen(comp)))
        return {"type": "news", "title": "News", "articles": articles, "html": html}

    def _render_ranking_screen(self, comp=None) -> dict:
        from core.npc_engine import get_rankings
        rankings = get_rankings(self.state)
        html = ScreenHTMLBuilder.build_rankings_html(
            rankings, show_back=bool(comp and self._has_menu_screen(comp)))
        return {"type": "rankings", "title": "Agent Rankings", "rankings": rankings, "html": html}

    def _render_company_info(self, comp) -> dict:
        # Look up the company by name to get type, size, stock_price
        company = next(
            (c for c in self.state.world.companies if c.name == comp.company_name),
            None,
        )
        data = {
            "type": "company_info",
            "title": comp.company_name or comp.name,
            "name": comp.name,
            "company_type": company.company_type.name if company else "Unknown",
            "size": company.size if company else 0,
            "stock_price": company.stock_price if company else 0.0,
            "owner": "Player" if (company and company.owner_id == "PLAYER") else "NPC",
        }
        html = ScreenHTMLBuilder.build_company_info_html(data, show_back=self._has_menu_screen(comp))
        return {**data, "html": html}

    def get_remote_state(self, ip: str) -> dict:
        comp = self.state.computers.get(ip)
        if not comp:
            return {"error": "Computer not found"}

        security = {
            "proxy": {"level": 0, "active": False, "bypassed": False},
            "firewall": {"level": 0, "active": False, "bypassed": False},
            "monitor": {"level": 0, "active": False, "bypassed": False},
            "encrypter": {"level": 0, "active": False, "bypassed": False}
        }
        for sec_sys in comp.security_systems:
            # Map type to string key
            s_map = {1: "proxy", 2: "firewall", 3: "monitor", 4: "encrypter"}
            key = s_map.get(sec_sys.security_type)
            if key:
                # 'active' in UI context means 'currently providing protection'
                security[key] = {
                    "level": sec_sys.level,
                    "active": sec_sys.is_active and not sec_sys.is_bypassed,
                    "bypassed": sec_sys.is_bypassed
                }

        is_unlocked = (
            comp.ip == self.state.player.localhost_ip or
            comp.computer_type == 0 or
            ip in self.state.player.known_passwords
        ) and not self.is_locked(comp)
        links = []
        if comp.computer_type == NodeType.INTERNIC or comp.name == "InterNIC":
            links = [
                {"name": c.name, "ip": c.ip}
                for c in self.state.computers.values()
                if getattr(c, "listed", False) and c.ip != self.state.player.localhost_ip
            ]

        has_console = any(s.screen_type == C.SCREEN_CONSOLESCREEN for s in comp.screens)
        server_data = {
            "name": comp.name,
            "ip": comp.ip,
            "is_unlocked": is_unlocked,
            "security": security,
            "links": links,
            "has_console": has_console,
            "files": [
                {"id": file_obj.filename, "name": file_obj.filename, "size": file_obj.size, "type": "data"}
                for file_obj in comp.files
            ],
            "logs": [
                {"time": log_entry.log_time, "from": log_entry.from_ip, "action": log_entry.subject, "type": "hack"}
                for log_entry in comp.logs if not log_entry.is_deleted
            ],
        }

        local_ram = []
        for idx, file_obj in enumerate(self.state.vfs.files):
            if file_obj.software_type != SoftwareType.NONE or file_obj.file_type == 2:
                is_active = self._active_tools.get(f"vfs_{idx}", True)
                local_ram.append({
                    "id": f"vfs_{idx}",
                    "name": file_obj.filename.split(".")[0],
                    "type": "utility",
                    "active": is_active
                })

        active_tasks = []
        for task in self.state.tasks:
            if task.target_ip == ip:
                active_tasks.append({
                    "id": str(task.task_id),
                    "name": task.tool_name,
                    "target_type": task.extra.get("target_type", "unknown"),
                    "target_id": task.extra.get("target_id", ""),
                    "progress": task.progress
                })

        conn = self.state.connection
        # RAM names come from filenames: "trace_tracker" (starting kit) or
        # "Trace Tracker v1" (bought), never "Trace_Tracker".
        show_trace = any(
            t["name"].lower().replace("_", " ").startswith("trace tracker") for t in local_ram
        )
        prior_screen = getattr(conn, "_current_screen", None)
        screen_data = self.get_screen_data(ip)
        # get_screen_data auto-advances away from the password screen once the
        # password is known (e.g. a Password Breaker task just finished). Flag
        # that transition once so the UI can say so.
        password_unlocked = (
            prior_screen == C.SCREEN_PASSWORDSCREEN
            and isinstance(screen_data, dict)
            and screen_data.get("type") not in (None, "password")
            and comp.ip in self.state.player.known_passwords
        )
        current_screen = (
            screen_data
            if isinstance(screen_data, dict) and "type" in screen_data
            else None
        )

        return {
            "server": server_data,
            "local_ram": local_ram,
            "tasks": active_tasks,
            "trace_active": conn.trace_active,
            "trace_progress": conn.trace_progress * 100 if show_trace else 0,
            "show_trace_warning": show_trace and conn.trace_active,
            "game_over": False,
            "game_over_reason": "",
            "manifests": [],
            "companies": {},
            "current_screen": current_screen,
            "screen_data": current_screen,
            "password_unlocked": password_unlocked,
            "screen_options": (
                current_screen.get("options", [])
                if current_screen and current_screen.get("type") == "menu"
                else []
            ),
        }

    def _best_owned_version(self, base_name: str) -> int:
        """Highest version of a tool in the player's memory banks (1 if none found).

        Matches "log_deleter.exe" (starting kit) and "Log Deleter v3.0" (shop) alike.
        """
        wanted = base_name.replace("_", " ").lower()
        versions = [
            f.version for f in self.state.vfs.files
            if wanted in f.filename.replace("_", " ").lower()
        ]
        return max(versions, default=1)

    def execute_hack(self, ip: str, tool_name: str, target_type: str, target_id: str) -> dict:
        base_name = tool_name.split(" v")[0].replace(" ", "_")
        # Server-screen buttons (os.js runServerTool) send the bare tool name, e.g.
        # "Log Deleter". Run the best version the player owns, not always v1.
        version = self._best_owned_version(base_name)
        if " v" in tool_name:
            try:
                version = int(tool_name.split(" v")[1].split(".")[0])
            except ValueError:
                pass

        comp = self.state.computers.get(ip)
        if not task_engine._player_has_software(self.state, base_name.replace("_", " ")) and \
                not task_engine._player_has_software(self.state, base_name):
            return {"success": False, "msg": f"You don't own {base_name.replace('_', ' ')}. Buy it from a software shop first."}
        if comp and self.is_locked(comp) and base_name not in ("Password_Breaker", "Dictionary_Hacker"):
            return {"success": False, "msg": "Log in to this server first."}
        # Trace starts ONLY if a monitor is active AND NOT bypassed
        monitor_active = (
            any(sec.security_type == 3 and sec.is_active and not sec.is_bypassed for sec in comp.security_systems)
            if comp else False
        )
        if monitor_active and not self.state.connection.trace_active:
            trace_engine.start_trace(self.state)

        target_data = {"target_type": target_type, "target_id": target_id}
        if target_type == "log":
            try:
                target_data["log_index"] = int(target_id)
            except ValueError:
                pass
        elif target_type == "file":
            target_data["filename"] = target_id

        try:
            res = task_engine.start_task(
                self.state, base_name, tool_version=version,
                target_ip=ip, target_data=target_data
            )
            return {"success": True, "task_id": res["task_id"]}
        except Exception as e:
            return {"success": False, "msg": str(e)}

    def toggle_tool(self, tool_id: str) -> dict:
        idx = int(tool_id.replace("vfs_", "")) if tool_id.startswith("vfs_") else -1
        if idx < 0 or idx >= len(self.state.vfs.files):
            return {"success": False, "error": "Tool not found"}

        tool = self.state.vfs.files[idx]
        tool.is_active = not tool.is_active
        return {"success": True, "active": tool.is_active}

    def toggle_remote_security(self, ip: str, sec_type: int) -> dict:
        comp = self.state.computers.get(ip)
        if not comp:
            return {"success": False, "error": "Computer not found"}
        for sec in comp.security_systems:
            if sec.security_type == sec_type:
                sec.is_active = not sec.is_active
                return {"success": True, "is_active": sec.is_active}
        return {"success": False, "error": "Security system not found"}

    def execute_console_command(self, ip: str, command: str) -> dict:
        comp = self.state.computers.get(ip)
        if not comp or not comp.is_running:
            return {"success": False, "error": "Computer unavailable", "output": []}
        if self.is_locked(comp):
            return {"success": False, "error": "Password required", "output": []}
        if not any(s.screen_type == C.SCREEN_CONSOLESCREEN for s in comp.screens):
            return {"success": False, "error": "No console", "output": []}

        parts = command.strip().split()
        if not parts:
            return {"success": True, "output": [], "cwd": comp.console_cwd}

        cmd, args, output = parts[0].lower(), parts[1:], []
        if cmd == "pwd":
            output.append(comp.console_cwd)
        elif cmd == "cd":
            if not args:
                output.append("Usage: cd <dir>")
            else:
                target = args[0]
                if target in ("/", "usr", "/usr", "sys", "/sys", "data", "/data"):
                    comp.console_cwd = target if target.startswith("/") else f"/{target}"
                elif target == "..":
                    comp.console_cwd = "/"
                else:
                    return {
                        "success": False, "error": "Not found",
                        "output": [], "cwd": comp.console_cwd
                    }
        elif cmd == "ls":
            files = [
                f.filename for f in comp.files
                if (comp.console_cwd == "/" and f.file_type == 1) or
                (comp.console_cwd == "/usr" and f.file_type == 1) or
                (comp.console_cwd == "/sys" and f.file_type == 2)
            ]
            output.extend(files if files else ["No files."])
        elif cmd == "delete":
            to_del = [
                f.filename for f in comp.files
                if (not args or f.filename == args[0]) and
                ((comp.console_cwd == "/" and f.file_type == 1) or
                 (comp.console_cwd == "/usr" and f.file_type == 1) or
                 (comp.console_cwd == "/sys" and f.file_type == 2))
            ]
            if args and not to_del:
                return {
                    "success": False, "error": "Not found",
                    "output": [], "cwd": comp.console_cwd
                }
            comp.files = [f for f in comp.files if f.filename not in to_del]
            output.append(
                f"Deleted {len(to_del)} files." if not args else f"Deleted {args[0]}."
            )
        elif cmd == "shutdown":
            comp.is_running = False
            output = ["Shutting down..."]
        elif cmd == "help":
            output.append("pwd, cd, ls, delete, shutdown, help")
        else:
            return {
                "success": False, "error": "Unknown",
                "output": [], "cwd": comp.console_cwd
            }
        return {"success": True, "output": output, "cwd": comp.console_cwd}

    def get_bounce_chain(self) -> dict:
        return {
            "success": True,
            "chain": list(self.state.bounce.hops),
            "count": len(self.state.bounce.hops)
        }

    def add_bounce_node(self, ip: str) -> dict:
        if ip not in self.state.computers or ip in self.state.bounce.hops:
            return {"success": False, "error": "Invalid IP"}
        self.state.bounce.hops.append(ip)
        return {"success": True, "chain": list(self.state.bounce.hops)}

    def remove_bounce_node(self, ip: str) -> dict:
        if (
            ip not in self.state.bounce.hops or
            (ip == self.state.player.localhost_ip and len(self.state.bounce.hops) == 1)
        ):
            return {"success": False, "error": "Invalid remove"}
        self.state.bounce.hops.remove(ip)
        return {"success": True, "chain": list(self.state.bounce.hops)}

    def reorder_bounce_chain(self, new_order: list[str]) -> dict:
        if set(new_order) != set(self.state.bounce.hops):
            return {"success": False, "error": "Invalid reorder"}
        self.state.bounce.hops = list(new_order)
        return {"success": True, "chain": list(self.state.bounce.hops)}

    def build_finance_html(self) -> str:
        """Helper to call the static builder with current state."""
        return ScreenHTMLBuilder.build_finance_html(self.state)
