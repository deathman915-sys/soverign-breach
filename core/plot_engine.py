"""
Onlink-Clone: Plot Engine

Manages the three Uplink story arcs (Revelation, Faith, ARC).
Ported from the ajhenley fork — simplified for initial release.
"""
from __future__ import annotations

import logging
import random

from core.game_state import GameState, Message

log = logging.getLogger(__name__)

# Plot states
PLOT_IDLE = 0
PLOT_REVELATION_ACT1 = 1
PLOT_REVELATION_ACT2 = 2
PLOT_REVELATION_ACT3 = 3
PLOT_FAITH_INTRO = 10
PLOT_FAITH_ACT1 = 11
PLOT_FAITH_ACT2 = 12
PLOT_FAITH_ACT3 = 13
PLOT_ARC_INTRO = 20
PLOT_ARC_ACT1 = 21
PLOT_ARC_ACT2 = 22
PLOT_ARC_ACT3 = 23

# Revelation/ARC virus state
REVELATION_INFECTED = set()  # IPs infected by Revelation


def check_plot_triggers(state: GameState) -> list[dict]:
    """Check for plot progression triggers. Called periodically."""
    events = []

    # Revelation storyline triggered at rating 5+
    if state.player.uplink_rating >= 5 and state.plot_state == PLOT_IDLE:
        state.plot_state = PLOT_REVELATION_ACT1
        state.messages.append(Message(
            id=state.next_message_id,
            from_name="INTERNAL",
            subject="Special Assignment",
            body=(
                "Agent,\n\n"
                "Uplink Corporation has identified a situation requiring "
                "an experienced operative. Details to follow.\n\n"
                "This message will self-destruct.\n\n"
                "- Uplink Internal Services"
            ),
            created_at_tick=state.clock.tick_count,
        ))
        state.next_message_id += 1
        events.append({
            "type": "plot_advance",
            "plot": "revelation",
            "act": 1,
        })

    # Revelation Act 1 -> Act 2: After completing a Revelation-related mission
    if state.plot_state == PLOT_REVELATION_ACT1:
        # Check if player has Revelation tool
        has_revelation = any("Revelation" in f.filename for f in state.vfs.files)
        if has_revelation:
            state.plot_state = PLOT_REVELATION_ACT2
            state.messages.append(Message(
                id=state.next_message_id,
                from_name="INTERNAL",
                subject="Revelation: Act 2",
                body=(
                    "Agent,\n\n"
                    "The Revelation virus is now in your possession. "
                    "Deploy it on the target mainframe to advance the investigation.\n\n"
                    "Target: ARC Mainframe (10.0.6.1)\n\n"
                    "- Uplink Internal Services"
                ),
                created_at_tick=state.clock.tick_count,
            ))
            state.next_message_id += 1
            events.append({
                "type": "plot_advance",
                "plot": "revelation",
                "act": 2,
            })

    # Revelation Act 2 -> Act 3: Infect ARC Mainframe
    if state.plot_state == PLOT_REVELATION_ACT2:
        arc_ip = "10.0.6.1"
        if arc_ip in REVELATION_INFECTED:
            state.plot_state = PLOT_REVELATION_ACT3
            state.messages.append(Message(
                id=state.next_message_id,
                from_name="INTERNAL",
                subject="Revelation: Act 3 - Climax",
                body=(
                    "Agent,\n\n"
                    "The Revelation virus has infiltrated ARC's core. "
                    "Their secrets are now exposed. The world will know the truth.\n\n"
                    "Stand by for further instructions.\n\n"
                    "- Uplink Internal Services"
                ),
                created_at_tick=state.clock.tick_count,
            ))
            state.next_message_id += 1
            events.append({
                "type": "plot_advance",
                "plot": "revelation",
                "act": 3,
            })
            # Generate news
            from core.news_engine import add_news
            add_news(state, "custom", headline="BREAKING: ARC Mainframe Compromised — Revelation Virus Exposes Global Conspiracy", 
                     body="The ARC Mainframe has been infiltrated by the Revelation virus. Classified documents revealing a global conspiracy are being leaked worldwide.")

    # Faith storyline triggered at negative neuromancer rating
    if state.player.neuromancer_rating <= -10 and state.plot_state in (PLOT_IDLE, PLOT_REVELATION_ACT3):
        if state.plot_state != PLOT_FAITH_INTRO and state.plot_state != PLOT_FAITH_ACT1:
            state.plot_state = PLOT_FAITH_INTRO
            state.messages.append(Message(
                id=state.next_message_id,
                from_name="ARUNMOR",
                subject="Faith: Contact",
                body=(
                    "Agent,\n\n"
                    "We are Arunmor. We know what Uplink has done. "
                    "We need your help to stop them.\n\n"
                    "The Faith virus can purge the Revelation infection. "
                    "We will provide it when you are ready.\n\n"
                    "- Arunmor"
                ),
                created_at_tick=state.clock.tick_count,
            ))
            state.next_message_id += 1
            events.append({
                "type": "plot_advance",
                "plot": "faith",
                "act": "intro",
            })

    # Faith Act 1 -> Act 2: Player gets Faith tool
    if state.plot_state == PLOT_FAITH_INTRO:
        has_faith = any("Faith" in f.filename for f in state.vfs.files)
        if has_faith:
            state.plot_state = PLOT_FAITH_ACT1
            state.messages.append(Message(
                id=state.next_message_id,
                from_name="ARUNMOR",
                subject="Faith: Act 1",
                body=(
                    "Agent,\n\n"
                    "The Faith virus is now in your possession. "
                    "Use it to cleanse Revelation-infected systems.\n\n"
                    "Target: Any system infected by Revelation.\n\n"
                    "- Arunmor"
                ),
                created_at_tick=state.clock.tick_count,
            ))
            state.next_message_id += 1
            events.append({
                "type": "plot_advance",
                "plot": "faith",
                "act": 1,
            })

    # Faith Act 2 -> Act 3: Purge all Revelation infections
    if state.plot_state == PLOT_FAITH_ACT1:
        if len(REVELATION_INFECTED) == 0:
            state.plot_state = PLOT_FAITH_ACT2
            state.messages.append(Message(
                id=state.next_message_id,
                from_name="ARUNMOR",
                subject="Faith: Act 2 - Complete",
                body=(
                    "Agent,\n\n"
                    "All Revelation infections have been purged. "
                    "The threat is neutralized.\n\n"
                    "Your service to Arunmor is complete.\n\n"
                    "- Arunmor"
                ),
                created_at_tick=state.clock.tick_count,
            ))
            state.next_message_id += 1
            events.append({
                "type": "plot_advance",
                "plot": "faith",
                "act": 2,
            })

    # ARC storyline
    if state.player.uplink_rating >= 20 and state.plot_state not in (PLOT_ARC_INTRO, PLOT_ARC_ACT1, PLOT_ARC_ACT2, PLOT_ARC_ACT3):
        if state.plot_state == PLOT_REVELATION_ACT3:
            state.plot_state = PLOT_ARC_INTRO
            state.messages.append(Message(
                id=state.next_message_id,
                from_name="ARC",
                subject="ARC: Protocol Initiated",
                body=(
                    "Agent,\n\n"
                    "You have served Uplink well. "
                    "But the truth runs deeper. "
                    "ARC requires your unique skills.\n\n"
                    "Await further contact.\n\n"
                    "- ARC"
                ),
                created_at_tick=state.clock.tick_count,
            ))
            state.next_message_id += 1
            events.append({
                "type": "plot_advance",
                "plot": "arc",
                "act": "intro",
            })

    return events


def reveal_revelation_on_ip(state: GameState, ip: str):
    """Mark an IP as infected by Revelation virus."""
    REVELATION_INFECTED.add(ip)
    # Trigger plot progression
    if state.plot_state == PLOT_REVELATION_ACT2 and ip == "10.0.6.1":
        # ARC mainframe infected - will advance to Act 3 on next check
        pass


def cleanse_revelation_from_ip(state: GameState, ip: str):
    """Remove Revelation infection from an IP using Faith."""
    if ip in REVELATION_INFECTED:
        REVELATION_INFECTED.discard(ip)


def get_plot_state(state: GameState) -> dict:
    """Return current plot progression info."""
    return {
        "state": state.plot_state,
        "description": _describe_state(state.plot_state),
        "revelation_infected": list(REVELATION_INFECTED),
    }


def _describe_state(plot_state: int) -> str:
    descriptions = {
        PLOT_IDLE: "No active storyline",
        PLOT_REVELATION_ACT1: "Revelation: Act 1 — Initial contact",
        PLOT_REVELATION_ACT2: "Revelation: Act 2 — Investigation",
        PLOT_REVELATION_ACT3: "Revelation: Act 3 — Climax",
        PLOT_FAITH_INTRO: "Faith storyline introduced",
        PLOT_FAITH_ACT1: "Faith: Act 1 — Cleansing",
        PLOT_FAITH_ACT2: "Faith: Act 2 — Complete",
        PLOT_ARC_INTRO: "ARC storyline introduced",
        PLOT_ARC_ACT1: "ARC: Act 1",
        PLOT_ARC_ACT2: "ARC: Act 2",
        PLOT_ARC_ACT3: "ARC: Act 3",
    }
    return descriptions.get(plot_state, "Unknown")
