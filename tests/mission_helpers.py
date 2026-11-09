"""Shared helpers for tests that depend on stochastic mission generation.

``core.mission_engine.generate_missions`` chooses each mission's type with an
unseeded ``random.Random()``, so any single batch can legitimately contain none
of the type a test needs. Skipping in that case silently drops the assertion;
these helpers retry in bounded batches and fail loudly when the type never
appears, so a real generator regression cannot hide behind a green run.
"""

import pytest

from core.mission_engine import (
    MISSION_CHANGEACADEMIC,
    MISSION_CHANGECRIMINAL,
    MISSION_CHANGEMEDICAL,
    MISSION_CHANGESOCIAL,
    MISSION_DELETEDATA,
    MISSION_STEALFILE,
    generate_missions,
)

TYPE_NAMES = {
    MISSION_STEALFILE: "steal-file",
    MISSION_DELETEDATA: "delete-data",
    MISSION_CHANGEACADEMIC: "change-academic",
    MISSION_CHANGECRIMINAL: "change-criminal",
    MISSION_CHANGESOCIAL: "change-social",
    MISSION_CHANGEMEDICAL: "change-medical",
}


def require_mission_of_type(state, mission_type, batch=5, attempts=40):
    """Return a generated mission of ``mission_type``, retrying in bounded batches."""
    for _ in range(attempts):
        matches = [m for m in generate_missions(state, batch) if m.mission_type == mission_type]
        if matches:
            return matches[0]
    label = TYPE_NAMES.get(mission_type, mission_type)
    pytest.fail(
        f"mission generator produced no {label} mission in {attempts} batches "
        f"of {batch} ({attempts * batch} draws)"
    )


def require_available_mission_of_type(state, mission_type, batch=5, attempts=40):
    """Same as :func:`require_mission_of_type`, but returns an unaccepted mission."""
    for _ in range(attempts):
        matches = [
            m
            for m in generate_missions(state, batch)
            if m.mission_type == mission_type and not m.is_accepted and not m.is_completed
        ]
        if matches:
            return matches[0]
    label = TYPE_NAMES.get(mission_type, mission_type)
    pytest.fail(
        f"mission generator produced no available {label} mission in {attempts} "
        f"batches of {batch} ({attempts * batch} draws)"
    )
