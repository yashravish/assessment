"""Data model for the Launch-Readiness Tracker.

Defines the enums and dataclasses that describe readiness items and the
aggregate tracker state. Kept intentionally framework-agnostic so the same
types are used by the loader, scoring, and (later) the Streamlit UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Status(str, Enum):
    """Lifecycle status of a readiness item."""

    DONE = "DONE"
    IN_PROGRESS = "IN_PROGRESS"
    BLOCKED = "BLOCKED"
    NOT_STARTED = "NOT_STARTED"


class Criticality(str, Enum):
    """How critical an item is to the go/no-go launch decision."""

    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


def criticality_weight(c: Criticality) -> int:
    """Return the numeric weight for a criticality level (4/3/2/1)."""
    mapping: dict[Criticality, int] = {
        Criticality.CRITICAL: 4,
        Criticality.HIGH: 3,
        Criticality.MEDIUM: 2,
        Criticality.LOW: 1,
    }
    return mapping[c]


@dataclass(frozen=False)
class ReadinessItem:
    """A single tracked readiness item tied to a workstream and category."""

    id: str
    category: str
    title: str
    description: str
    workstream: str
    owner: str
    status: Status
    criticality: Criticality
    due_week: int
    notes: str = ""
    blocker_reason: str = ""


@dataclass(frozen=False)
class ReadinessData:
    """Top-level tracker state: pilot metadata plus all readiness items."""

    items: list[ReadinessItem] = field(default_factory=list)
    pilot_name: str = ""
    target_launch_week: int = 7
    last_updated: str = ""
