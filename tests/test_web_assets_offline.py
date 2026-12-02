"""Offline-asset contract for the web UI.

Measured defect (2026-12-02, headless UI smoke): the world map depended on three
external services — Leaflet from unpkg, CARTO raster tiles, and pravatar avatars.
With any of them blocked (offline play, CORS, referrer policy) the map rendered
literal "API KEY REQUIRED" placeholder tiles and the record dossier showed a
broken-image box. The fix vendors Leaflet under ``web/vendor/leaflet`` and draws
the basemap from the repo's own ``web/countries.geojson`` (which existed but was
never referenced) plus a deterministic local identicon.

These tests are a *static* gate: they fail if a future edit reintroduces a
network dependency into the shell. They do not prove rendering — the headless
CDP rig (``scripts/ui_smoke.py``) covers that.
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

# Third-party hosts we deliberately no longer depend on.
BANNED_HOSTS = ["unpkg.com", "basemaps.cartocdn.com", "pravatar.cc", "cdn.jsdelivr.net", "cdnjs.cloudflare.com"]


def _read(rel: str) -> str:
    with open(os.path.join(WEB, rel), encoding="utf-8") as fh:
        return fh.read()


class TestShellIsSelfContained:
    def test_index_html_has_no_external_script_or_stylesheet(self):
        html = _read("index.html")
        external = re.findall(r'(?:src|href)\s*=\s*["\'](https?://[^"\']+)', html, re.IGNORECASE)
        assert external == [], f"index.html still loads remote assets: {external}"

    def test_index_html_uses_vendored_leaflet(self):
        html = _read("index.html")
        assert "vendor/leaflet/leaflet.js" in html
        assert "vendor/leaflet/leaflet.css" in html

    def test_no_banned_hosts_anywhere_in_shell_assets(self):
        offenders = []
        for root, _dirs, files in os.walk(WEB):
            if os.sep + "vendor" + os.sep in root + os.sep:
                continue
            for name in files:
                if not name.endswith((".js", ".html", ".css")):
                    continue
                path = os.path.join(root, name)
                with open(path, encoding="utf-8", errors="replace") as fh:
                    body = fh.read()
                for host in BANNED_HOSTS:
                    # Ignore plain comment mentions (documented history).
                    for line in body.splitlines():
                        if host in line and not line.strip().startswith(("//", "*", "/*", "<!--")):
                            offenders.append((os.path.relpath(path, WEB), host))
        assert offenders == [], f"remote asset hosts still live in client code: {offenders}"


class TestVendoredLeaflet:
    def test_leaflet_bundle_is_present_and_complete(self):
        js = os.path.join(WEB, "vendor", "leaflet", "leaflet.js")
        css = os.path.join(WEB, "vendor", "leaflet", "leaflet.css")
        assert os.path.getsize(js) > 100_000, "leaflet.js looks truncated"
        assert os.path.getsize(css) > 10_000, "leaflet.css looks truncated"
        with open(js, encoding="utf-8", errors="replace") as fh:
            assert "leaflet" in fh.read(4000).lower()


class TestLocalBasemap:
    def test_countries_geojson_is_a_usable_feature_collection(self):
        with open(os.path.join(WEB, "countries.geojson"), encoding="utf-8") as fh:
            geo = json.load(fh)
        assert geo["type"] == "FeatureCollection"
        assert len(geo["features"]) >= 150, f"basemap has only {len(geo['features'])} features"

    def test_map_uses_the_local_geojson_not_a_tile_server(self):
        js = _read("js/os.js")
        assert "countries.geojson" in js, "map no longer loads the local basemap"
        assert "tileLayer(" not in js, "map reintroduced a raster tile layer"
        assert "L.geoJSON(" in js, "map does not render the GeoJSON basemap"

    def test_record_dossier_uses_a_local_identicon(self):
        js = _read("js/os.js")
        assert "function recordIdenticon" in js
        assert "data:image/svg+xml" in js, "identicon is not a self-contained data URI"

    def test_record_data_reaches_the_client_via_the_payload(self):
        """innerHTML never executes injected <script>, so the payload is the only path."""
        js = _read("js/os.js")
        assert "s.recordbank" in js, "client does not read recordbank from the screen payload"
        assert "window._recordData = s.recordbank" in js


class TestDossierRendersDataAsText:
    """Record fields are simulation data that missions rewrite; the dossier builds its
    markup with innerHTML, so values must be escaped and their newlines preserved
    (convictions are seeded newline-joined). Verified live by the rig's
    record_render_escaping phase: an injected <img onerror> does not execute and a
    newline-bearing value renders as multiple lines."""

    def test_escaper_exists_and_is_used_for_values(self):
        js = _read("js/os.js")
        assert "function escHtml" in js
        assert "escHtml(v)" in js, "record field values are not escaped"
        assert "escHtml(r.name)" in js or "escHtml(r.name" in js

    def test_dossier_preserves_newlines(self):
        js = _read("js/os.js")
        assert "white-space:pre-wrap" in js, "multi-line record values would collapse"


class TestPaletteHasOneAuthority:
    """Measured 2026-12-02: index.html carried an inline :root AFTER the stylesheet
    <link>, so it silently overrode web/css/style.css for every shared key
    (--cyan was #66ccff on screen while the file said #00aaff). Editing the stylesheet
    alone was a no-op — the classic "why did my restyle not apply?" trap."""

    PALETTE_KEYS = ["--cyan", "--p-blue", "--d-blue", "--green", "--red", "--text-dim"]

    def test_only_stylesheet_defines_the_palette(self):
        html = _read("index.html")
        for key in self.PALETTE_KEYS:
            rounds = re.findall(rf"{re.escape(key)}\s*:", html)
            assert rounds == [], f"index.html re-declares {key}; palette must live in style.css only"

    def test_stylesheet_declares_every_palette_key(self):
        css = _read("css/style.css")
        for key in self.PALETTE_KEYS:
            assert re.search(rf"{re.escape(key)}\s*:", css), f"style.css is missing {key}"

    def test_stylesheet_is_linked_before_any_inline_style(self):
        html = _read("index.html")
        link_at = html.find('href="css/style.css"')
        style_at = html.find("<style")
        assert link_at != -1 and style_at != -1
        assert link_at < style_at, "an inline <style> precedes the stylesheet link and can win the cascade"
