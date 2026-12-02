"""
Onlink-Clone: TDD tests for UI and connection flow fixes

Tests for:
- Map noWrap and bounds configuration
- Start menu app listing
- Map as standalone app
- Connection flow after bounce chain
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from core.game_state import GameState
from core.world_generator import generate_world


# ======================================================================
# Map App
# ======================================================================
class TestMapApp:
    def test_map_app_exists(self):
        from core.apps.map import MapApp

        assert MapApp.app_id == "map"

    def test_map_app_init(self, world):
        from core.apps.map import MapApp

        app = MapApp(world)
        result = app.init()
        assert isinstance(result, dict)
        assert "nodes" in result

    def test_map_app_has_nodes(self, world):
        from core.apps.map import MapApp

        app = MapApp(world)
        result = app.init()
        assert len(result["nodes"]) > 0


# ======================================================================
# Start Menu
# ======================================================================
class TestStartMenu:
    def test_html_has_start_menu(self):
        html_path = os.path.join(os.path.dirname(__file__), "..", "web", "index.html")
        with open(html_path, "r") as f:
            content = f.read()
        assert 'id="start-menu"' in content or 'id="start-btn"' in content

    def test_html_no_desktop_icons(self):
        html_path = os.path.join(os.path.dirname(__file__), "..", "web", "index.html")
        with open(html_path, "r") as f:
            content = f.read()
        assert 'id="desktop-icons"' not in content


# ======================================================================
# Map singularity (no horizontal world repeats)
# ======================================================================
class TestMapNoWrap:
    def test_map_does_not_use_a_wrapping_tile_layer(self):
        """The singularity invariant, expressed structurally.

        The map used to be a raster tile layer configured with ``noWrap: true``.
        It now draws the vendored ``countries.geojson`` as a vector layer, which
        cannot repeat horizontally at all — so the property holds a stronger
        form than the old option did. Asserting the literal ``noWrap`` token
        would have re-blessed a mechanism the map no longer uses.
        """
        js_path = os.path.join(os.path.dirname(__file__), "..", "web", "js", "os.js")
        with open(js_path, "r") as f:
            content = f.read()
        assert "tileLayer(" not in content, "a raster tile layer (which can wrap) was reintroduced"
        assert "L.geoJSON(" in content, "map does not render the GeoJSON basemap"

    def test_os_js_has_bounds(self):
        js_path = os.path.join(os.path.dirname(__file__), "..", "web", "js", "os.js")
        with open(js_path, "r") as f:
            content = f.read()
        assert "maxBounds" in content, "map view is no longer clamped to the world box"


# ======================================================================
# Fixture
# ======================================================================
@pytest.fixture
def world():
    s = GameState()
    generate_world(s)
    return s
