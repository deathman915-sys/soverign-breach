"""Immersion layer (docs/PLAN_immersion_layer.md).

C1: Piper system voice lines — one OGG per key under web/assets/audio/voice/,
    built by tools/build_voice_lines.py (VOICE_LINES is the source of truth),
    played by VoiceSystem in web/js/os.js.
C2: playUISound extra synth types + persisted master SFX mute + HUD toggles.
C3: Mission.brief generated per mission, persisted, rendered in Missions; the
    News window shows NewsItem.body.
"""

import importlib.util
import json
import os
import random
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core import persistence
from core.game_state import DataFile, GameState, Mission, NodeType
from core.mission_engine import (
    MISSION_STEALFILE,
    _build_brief,
    _generate_file_mission,
    generate_missions,
    get_active_missions,
    get_available_missions,
)
from core.world_generator import generate_world

ROOT = Path(__file__).resolve().parent.parent
VOICE_DIR = ROOT / "web" / "assets" / "audio" / "voice"

EXPECTED_VOICE_KEYS = {
    "boot", "connect", "disconnect", "trace", "trace_half", "cracked",
    "accepted", "complete", "failed", "arrest", "released", "warning",
}
SFX_TYPES = ("connect", "crack", "trace", "mission", "fail", "cash", "disconnect")


def _load_voice_table():
    spec = importlib.util.spec_from_file_location(
        "build_voice_lines", ROOT / "tools" / "build_voice_lines.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod.VOICE_LINES


def _os_js():
    return (ROOT / "web" / "js" / "os.js").read_text(encoding="utf-8")


def _index_html():
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _style_css():
    return (ROOT / "web" / "css" / "style.css").read_text(encoding="utf-8")


def _opus_head(blob: bytes):
    assert blob[:4] == b"OggS", "not an Ogg stream"
    n_segments = blob[26]
    payload = blob[27 + n_segments:]
    assert payload[:8] == b"OpusHead", "Ogg stream is not Opus"
    channels = payload[9]
    sample_rate = int.from_bytes(payload[12:16], "little")
    return channels, sample_rate


# ======================================================================
# C1 — voice line assets
# ======================================================================
def test_voice_lines_table_matches_plan_keys():
    table = _load_voice_table()
    assert set(table) == EXPECTED_VOICE_KEYS
    for key, text in table.items():
        assert text and text.strip(), f"empty line for {key}"


def test_every_voice_line_has_a_valid_opus_file():
    table = _load_voice_table()
    for key in table:
        path = VOICE_DIR / f"{key}.ogg"
        assert path.is_file(), f"missing voice line {path.name}"
        blob = path.read_bytes()
        assert len(blob) > 1000, f"{path.name} is empty or truncated"
        assert blob[:4] == b"OggS", f"{path.name} lacks the OggS magic"
        channels, sample_rate = _opus_head(blob)
        assert channels == 1, f"{path.name} must be mono"
        assert sample_rate == 48000, f"{path.name} must be 48 kHz"


def test_voice_system_module_has_queue_antispam_and_mute():
    js = _os_js()
    assert "const VoiceSystem = {" in js
    assert "assets/audio/voice/" in js
    assert "sb.voiceMuted" in js
    assert "antiSpamMs: 3000" in js
    assert "maxQueueWaitMs: 1500" in js
    assert "this.queue" in js and "this.drain()" in js
    assert "this.interacted" in js
    assert "function playCue(voiceKey, sfxType)" in js


def test_voice_and_sfx_toggles_in_hud():
    html = _index_html()
    assert 'id="voice-toggle"' in html and 'id="sfx-toggle"' in html
    for toggle in ('id="voice-toggle"', 'id="sfx-toggle"'):
        tag = html[html.index(toggle) - 120:html.index(toggle) + 200]
        assert 'role="button" tabindex="0"' in tag, toggle
        assert "aria-label=" in tag, toggle
        assert "hud-clickable" in tag, toggle
    assert "VoiceSystem.toggle()" in html
    assert "toggleSfxMuted()" in html
    css = _style_css()
    assert ".hud-audio.muted" in css
    assert ".hud-audio:focus-visible" in css


def test_voice_and_sfx_wired_to_the_same_events():
    js = _os_js()
    table = _load_voice_table()
    # Every voice key is referenced as an event cue in the shell.
    for key in table:
        assert f"'{key}'" in js, f"voice key {key} is not wired in os.js"
    # Every new synth type exists in playUISound.
    for sfx in SFX_TYPES:
        assert f"type === '{sfx}'" in js, f"missing SFX synth {sfx}"
    # One cue per event, no doubled cue: playCue(voice, fallback).
    assert "setTimeout(() => VoiceSystem.play('boot'), 800)" in js
    assert "playCue('connect', 'connect')" in js
    assert "playCue('disconnect', 'disconnect')" in js
    assert "playCue('cracked', 'crack')" in js
    assert "playCue('trace', 'trace')" in js
    assert "playCue('trace_half', 'trace')" in js
    assert "playCue('accepted', 'mission')" in js
    assert "playCue('complete', 'cash')" in js
    assert "playCue('failed', 'fail')" in js
    assert "playCue('arrest', 'fail')" in js
    assert "playCue('released', null)" in js
    assert "playCue('warning', null)" in js
    # All three connect paths (map button, marker dblclick, Remote CONNECT), plus disconnect.
    assert js.count("playCue('connect', 'connect')") == 3
    assert 'evt.type==="mission_failed"' in js
    assert 'evt.type==="npc_claimed_mission"' in js
    assert 'evt.type==="warning" || evt.type==="bank_robbery_warning"' in js
    assert 'evt.type==="arrest"' in js and 'evt.type==="released"' in js


def test_sfx_master_mute_guards_play_ui_sound():
    js = _os_js()
    body = js[js.index("function playUISound(type)"):js.index("document.addEventListener('mousedown', (e) => { if (e.target.tagName === 'BUTTON'")]
    assert "localStorage.getItem('sb.sfxMuted')" in body
    assert body.index("sb.sfxMuted") < body.index("createOscillator")
    assert "function toggleSfxMuted()" in js
    assert "function syncSfxToggle()" in js


def test_web_main_forwards_world_events_to_trigger_event():
    src = (ROOT / "web_main.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "def on_world_event(evt):" in src
    assert 'engine.events.connect("world_event", on_world_event)' in src
    for evt in ('"arrest"', '"released"', '"mission_failed"', '"warning"'):
        assert evt in src, evt


# ======================================================================
# C3 — mission briefs + persistence + render
# ======================================================================
def test_generated_missions_have_a_brief():
    state = GameState()
    generate_world(state)
    missions = generate_missions(state, count=15)
    assert missions, "expected the generator to produce missions"
    for m in missions:
        assert m.brief, f"mission {m.id} has no brief"
        lines = m.brief.splitlines()
        assert len(lines) == 3, m.brief
        assert lines[0].startswith("Client: ") and "Target: " in lines[0]
        assert lines[1] == f"The job: {m.description}"
        assert lines[2].startswith(f"Fee: {m.payment}c · Due: ")
        assert f"Due: {m.due_at_tick - m.created_at_tick} ticks" in lines[2]

    # Both lists the Missions app hands to the shell expose the brief.
    available = get_available_missions(state)
    assert available and all(a["brief"] for a in available)
    first = missions[0]
    assert first.is_accepted is False
    from core.mission_engine import accept_mission
    accept_mission(state, first.id)
    active = get_active_missions(state)
    assert any(a["id"] == first.id and a["brief"] == first.brief for a in active)


def test_brief_is_deterministic_for_a_given_rng():
    kwargs = dict(
        employer="Acme", target="DataSoft", target_ip="1.2.3.4",
        description="Steal the file 'x.dat'.", payment=1200,
        created_tick=100, due_tick=3100,
    )
    a = _build_brief(random.Random(7), **kwargs)
    b = _build_brief(random.Random(7), **kwargs)
    assert a == b

    # Two independent generators seeded identically produce the same brief.
    def _fresh_state():
        from core.game_state import Computer
        s = GameState()
        c = Computer(ip="2.2.2.2", name="Hard", company_name="EvilCorp",
                     computer_type=NodeType.INTERNAL_SRV, hack_difficulty=40)
        c.files.append(DataFile(filename="secret.dat", size=5))
        s.computers[c.ip] = c
        return s, [c]

    state1, targets1 = _fresh_state()
    state2, targets2 = _fresh_state()
    m1 = _generate_file_mission(state1, random.Random(42), MISSION_STEALFILE, "Acme", targets1)
    m2 = _generate_file_mission(state2, random.Random(42), MISSION_STEALFILE, "Acme", targets2)
    assert m1 and m2
    assert m1.brief == m2.brief


def test_mission_brief_persists_round_trip_and_old_profiles_load():
    brief = "Client: Acme. Target: DataSoft (1.2.3.4).\nThe job: Steal it.\nFee: 900c · Due: 2000 ticks. No collateral."
    state = GameState()
    state.player.handle = "BRIEFTEST"
    state.missions.append(Mission(id=7, mission_type=1, description="Steal it.", brief=brief,
                                  employer_name="Acme", payment=900, target_computer_ip="1.2.3.4"))
    data = json.loads(json.dumps(asdict(state)))
    assert data["missions"][0]["brief"] == brief

    loaded = GameState()
    assert persistence.load_profile_from_data(loaded, data) is True
    assert loaded.missions[0].brief == brief

    # A pre-brief profile (field absent) loads with the default; unknown keys are ignored.
    legacy = json.loads(json.dumps(data))
    del legacy["missions"][0]["brief"]
    legacy["missions"][0]["future_field"] = "ignored"
    old = GameState()
    assert persistence.load_profile_from_data(old, legacy) is True
    assert old.missions[0].brief == ""
    assert old.missions[0].description == "Steal it."


def test_missions_and_news_renderers_show_brief_and_body():
    js = _os_js()
    missions_src = js[js.index("function renderMissions(el, data)"):js.index("async function completeMission")]
    assert "m.brief" in missions_src
    assert "mission-brief" in missions_src
    assert "white-space:pre-line" in missions_src.replace(" ", "")
    assert "ACCEPT" in missions_src and "COMPLETE" in missions_src
    news_src = js[js.index("function renderNews(el, data)"):js.index("// Tutorial: onboarding steps")]
    assert "a.body" in news_src
