"""
Onlink-Clone: PMC Engine

Manages tactical squads, interceptions, and combat simulation.
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from core.game_state import GameState, ManifestStatus, PMCSquad, TransportManifest
from dataclasses import dataclass

if TYPE_CHECKING:
    from core.engine import EventEmitter


@dataclass
class BallisticResult:
    hit: bool
    drop_cm: float
    drift_cm: float
    message: str


class KineticEngine:
    """Ballistic calculator for PMC tactical operations."""
    
    def __init__(self):
        # Constants for .338 Lapua Magnum (approximate)
        self.GRAVITY = 9.81
        self.VELOCITY = 900  # m/s

    def calculate_shot(self, range_m: float, wind_ms: float, wind_dir_deg: float, elev_moa: float, windage_moa: float) -> BallisticResult:
        """
        Calculate ballistic solution for a shot.
        """
        # Time of flight
        tof = range_m / self.VELOCITY
        
        # Gravity Drop (cm)
        drop = 0.5 * self.GRAVITY * (tof ** 2) * 100
        
        # Wind Drift (cm)
        rad = math.radians(wind_dir_deg)
        cross_wind = wind_ms * math.sin(rad)
        drift = cross_wind * tof * 50  # Arbitrary factor for visible drift
        
        # Scope Compensation (MOA to cm at range)
        # 1 MOA is ~2.9cm at 100m
        moa_to_cm = (range_m / 100.0) * 2.908
        comp_elev = elev_moa * moa_to_cm
        comp_wind = windage_moa * moa_to_cm
        
        final_y = drop - comp_elev
        final_x = drift - comp_wind
        
        # Hit detection (Target is 20cm x 40cm)
        is_hit = abs(final_x) < 10 and abs(final_y) < 20
        
        msg = "TARGET NEUTRALIZED" if is_hit else "MISS: ADJUST AND RE-ENGAGE"
        if not is_hit:
            if final_y > 20: msg += " (SHOT LOW)"
            elif final_y < -20: msg += " (SHOT HIGH)"
            if final_x > 10: msg += " (DRIFT RIGHT)"
            elif final_x < -10: msg += " (DRIFT LEFT)"
        
        return BallisticResult(is_hit, drop, drift, msg)


class PMCEngine:
    def __init__(self, events: EventEmitter):
        self.events = events
        self.kinetic = KineticEngine()

    def tick(self, state: GameState):
        """Advance autonomous PMC missions and squad movements."""
        pass

    def calculate_ballistic_solution(self, range_m: float, wind_ms: float, wind_dir_deg: float) -> tuple[float, float]:
        """Calculate required MOA elevation and windage for a target at range."""
        # Simplified: calculate required elevation and windage
        tof = range_m / self.kinetic.VELOCITY
        drop = 0.5 * self.kinetic.GRAVITY * (tof ** 2) * 100
        moa_to_cm = (range_m / 100.0) * 2.908
        elev_moa = drop / moa_to_cm
        
        # Calculate windage based on actual wind
        rad = math.radians(wind_dir_deg)
        cross_wind = wind_ms * math.sin(rad)
        drift = cross_wind * tof * 50  # Same factor as calculate_shot
        windage_moa = drift / moa_to_cm if moa_to_cm != 0 else 0
        
        return elev_moa, windage_moa

    def attempt_intercept(self, state: GameState, manifest: TransportManifest, squad: PMCSquad) -> bool:
        """
        Attempt to hijack/intercept a logistics shipment using a specific squad.
        Success depends on combat rating vs shipment security level.
        Now includes ballistic interception option for aerial/long-range targets.
        """
        # Sabotage bonus: -50% security level if sabotaged
        effective_security = manifest.security_level
        if manifest.is_security_sabotaged:
            effective_security *= 0.5

        # Combat math: squad skill vs manifest security
        base_chance = squad.combat_rating / (squad.combat_rating + effective_security)

        # Variance +/- 10%
        variance = random.uniform(-0.1, 0.1)
        success_chance = max(0.05, min(0.95, base_chance + variance))

        success = random.random() < success_chance

        pmc_company = next((c for c in state.world.companies if c.name == squad.owner_company), None)

        if success:
            manifest.status = ManifestStatus.HIJACKED
            # Emit event for news/finance to pick up
            self.events.emit("hijack_success", manifest=manifest, pmc=pmc_company)
            return True
        else:
            self.events.emit("hijack_failed", manifest=manifest, pmc=pmc_company)
            return False
