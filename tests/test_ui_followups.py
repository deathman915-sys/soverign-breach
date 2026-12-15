"""
Onlink-Clone: UI follow-ups after the Sovereign Shell pass.

1. Launcher rail icons must be unique — the rail is a column of glyphs and the
   app registry used to hand out M twice (Missions, Memory Banks) and T twice
   (Task Manager, Tutorial).
2. The map basemap must be a keyless tile source — the old CARTO dark_all URL
   now answers 200 with an "API KEY REQUIRED" placeholder tile.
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
