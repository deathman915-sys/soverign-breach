"""
Onlink-Clone: UI follow-ups after the Sovereign Shell pass.

1. Launcher rail icons must be unique — the rail is a column of glyphs and the
   app registry used to hand out M twice (Missions, Memory Banks) and T twice
   (Task Manager, Tutorial).
2. The map basemap must be a keyless tile source — the old CARTO dark_all URL
   now answers 200 with an "API KEY REQUIRED" placeholder tile.
3. Keyboard focus and landmarks: glyph-only buttons need a name, role=button
   divs need to be reachable from the keyboard, and :focus-visible must be
   styled (inputs were the only things that showed focus).
"""

import os
import sys
from collections import Counter

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.apps import get_registry
from core.game_state import GameState

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _os_js():
    with open(os.path.join(ROOT, "web", "js", "os.js"), encoding="utf-8") as f:
        return f.read()


def test_registered_app_icons_are_unique():
    state = GameState()
    icons = [cls.icon for cls in get_registry(state).apps.values()]
    dupes = {icon: n for icon, n in Counter(icons).items() if n > 1}
    assert dupes == {}, f"apps share a launcher glyph: {dupes}"


def test_launcher_rail_gives_every_button_a_readable_name():
    js = _os_js()
    assert "btn.title = app.name" in js
    assert "btn.setAttribute('aria-label', app.name)" in js


def test_map_does_not_use_the_keyless_carto_placeholder():
    js = _os_js()
    assert "basemaps.cartocdn.com" not in js


def test_map_uses_the_keyless_esri_basemap_with_attribution():
    js = _os_js()
    assert "World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}" in js
    assert "attribution: mapAttribution" in js
    assert "attributionControl:true" in js


def _index_html():
    with open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8") as f:
        return f.read()


def _style_css():
    with open(os.path.join(ROOT, "web", "css", "style.css"), encoding="utf-8") as f:
        return f.read()


def test_glyph_only_controls_have_accessible_names():
    html = _index_html()
    assert html.count('class="speed-btn"') == 4
    for label in ('aria-label="Pause"', 'aria-label="Normal speed"',
                  'aria-label="Fast"', 'aria-label="Fastest"'):
        assert label in html, label


def test_live_regions_and_landmarks_exist():
    html = _index_html()
    assert 'id="notif-stack" role="status" aria-live="polite"' in html
    assert 'id="trace-indicator" class="hidden" role="alert"' in html
    assert 'aria-haspopup="true"' in html and 'aria-expanded="false"' in html
    assert 'role="dialog"' in html


def test_clickable_hud_cells_are_keyboard_reachable():
    html = _index_html()
    assert html.count('role="button" tabindex="0"') >= 2, "finance/news HUD cells need role=button tabindex=0"


def test_keyboard_focus_is_visible_in_css():
    css = _style_css()
    assert ":focus-visible" in css
    assert ":focus:not(:focus-visible)" in css


def test_os_js_activates_role_buttons_from_the_keyboard():
    js = _os_js()
    assert '[role="button"], [role="menuitem"]' in js
    assert "item.setAttribute('role', 'menuitem')" in js
    assert "win.setAttribute('role', 'dialog')" in js
    assert "btn.setAttribute('aria-expanded'" in js


def test_tab_is_not_hijacked_for_window_cycling():
    js = _os_js()
    assert "e.key === 'Tab' && e.ctrlKey" in js
    assert "if (e.key === 'Tab') { e.preventDefault()" not in js


def test_space_does_not_steal_from_focused_controls():
    js = _os_js()
    assert "e.code === 'Space' && !onControl" in js
    assert "closest('button, a, select, [role=\"button\"], [role=\"menuitem\"]')" in js


def test_desktop_is_inert_behind_the_login_screen():
    html = _index_html()
    assert '<div id="desktop" data-backdrop="grid" inert' in html
    assert '<div id="taskbar" inert>' in html
    assert "el.removeAttribute('inert')" in _os_js()
