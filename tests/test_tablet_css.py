"""Tablet UI checks: responsive/touch CSS, rotate overlay, PWA manifest, pointer events."""

from __future__ import annotations

import json
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"


def _css() -> str:
    return (WEB / "css" / "style.css").read_text(encoding="utf-8")


def _html() -> str:
    return (WEB / "index.html").read_text(encoding="utf-8")


def _os_js() -> str:
    return (WEB / "js" / "os.js").read_text(encoding="utf-8")


def _media_block(css: str, query: str) -> str:
    """Return the body of the first @media block whose condition starts with query."""
    for match in re.finditer(r"@media\s+([^{]+)\{", css):
        condition = match.group(1).strip()
        if not condition.startswith(query):
            continue
        depth = 0
        start = match.end()
        for i in range(match.end(), len(css)):
            if css[i] == "{":
                depth += 1
            elif css[i] == "}":
                if depth == 0:
                    return css[start:i]
                depth -= 1
        raise AssertionError(f"unterminated @media block for {query}")
    raise AssertionError(f"no @media block starting with {query!r}")


def test_tablet_media_block_exists_with_touch_rules():
    css = _css()
    block = _media_block(css, "(max-width: 1100px), (pointer: coarse)")
    assert "min-height: 44px" in block or "height: 44px" in block
    assert "touch-action: manipulation" in block
    assert "-webkit-tap-highlight-color: transparent" in block
    assert "user-select: none" in block
    assert ".hud-caption { display: none; }" in block  # labels dropped, clock kept
    assert "font-size: 16px" in block  # login inputs do not zoom on focus
    # :active twins for the :hover-only affordances
    assert block.count(":active") >= 15
    for selector in (".rail-btn:active", ".taskbar-btn:active", ".win-btn:active", ".login-btn:active"):
        assert selector in block, selector


def test_rotate_overlay_is_css_only_and_portrait_only():
    html = _html()
    assert 'id="rotate-overlay"' in html
    css = _css()
    portrait = _media_block(css, "(orientation: portrait)")
    assert "#rotate-overlay" in portrait
    assert "display: flex" in portrait


def test_pwa_manifest_parses_and_icons_exist():
    manifest_path = WEB / "manifest.webmanifest"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["display"] == "standalone"
    assert manifest["orientation"] == "landscape"
    assert manifest["theme_color"].startswith("#")
    assert manifest["name"]
    sizes = {icon["sizes"] for icon in manifest["icons"]}
    assert {"192x192", "512x512"} <= sizes
    for icon in manifest["icons"]:
        icon_path = WEB / icon["src"]
        assert icon_path.exists(), icon_path
        assert icon_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", icon_path


def test_index_wires_manifest_theme_and_tablet_meta():
    html = _html()
    assert '<link rel="manifest" href="manifest.webmanifest">' in html
    assert '<meta name="theme-color"' in html
    assert 'src="js/netclient.js"' in html
    assert 'id="pairing-code"' in html
    # Login inputs: no autocapitalize, no zoom on focus (16px via CSS).
    login_name = re.search(r'<input[^>]*id="login-name"[^>]*>', html)
    login_code = re.search(r'<input[^>]*id="login-code"[^>]*>', html)
    assert login_name and 'autocapitalize="off"' in login_name.group(0)
    assert login_code and 'autocapitalize="off"' in login_code.group(0)


def test_os_js_uses_pointer_events_for_drag_and_resize():
    js = _os_js()
    for token in ("pointerdown", "pointermove", "pointerup", "pointercancel", "setPointerCapture"):
        assert token in js, token
    assert 'onpointerdown="startDrag(' in js
    assert 'onpointerdown="startResize(' in js
    # Rail starts collapsed on coarse/narrow viewports unless a preference is saved.
    assert "(pointer: coarse)" in js
    assert "(max-width: 1100px)" in js
