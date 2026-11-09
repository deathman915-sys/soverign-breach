"""Shared pytest configuration.

Isolates the real ``profiles/`` save directory so that running the test suite
never overwrites a player's save file. Several tests connect to servers via
``core.connection_manager.connect()``, which calls ``persistence.save_profile()``
with no explicit path — that resolves to ``profiles/{handle}.json`` in the
project root and would clobber a live profile (default handle: ``AGENT``).
"""

import os
import sys

import pytest

# Make the project root importable regardless of how pytest is invoked.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
# ...and the tests directory itself, so shared helpers (mission_helpers) resolve.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def _isolate_profiles(tmp_path, monkeypatch):
    """Redirect every profile save/load during a test into a temp directory."""
    from core import persistence

    profiles_dir = tmp_path / "_isolated_profiles"
    profiles_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(persistence, "PROFILES_DIR", str(profiles_dir))
    return profiles_dir
