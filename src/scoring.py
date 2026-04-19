"""Pure scoring and filtering helpers over a list of ReadinessItem.

All functions are side-effect free and do not mutate their inputs. They take
plain `list[ReadinessItem]` so they can be composed easily from the loader
output or from test fixtures.
"""

from __future__ import annotations

from .models import Criticality, ReadinessItem, Status, criticality_weight


_STATUS_COMPLETION: dict[Status, float] = {
    Status.DONE: 1.0,
    Status.IN_PROGRESS: 0.5,
    Status.BLOCKED: 0.0,
    Status.NOT_STARTED: 0.0,
}

_STATUS_COLOR: dict[Status, str] = {
    Status.DONE: "🟢",
    Status.IN_PROGRESS: "🔵",
    Status.BLOCKED: "🔴",
    Status.NOT_STARTED: "⚪",
}


def overall_readiness_score(items: list[ReadinessItem]) -> float:
    """Return a 0-100 readiness score weighted by criticality.

    DONE contributes 1.0, IN_PROGRESS 0.5, BLOCKED and NOT_STARTED 0.0.
    Returns 0.0 for an empty list.
    """
    if not items:
        return 0.0
    total_weight = 0
    earned = 0.0
    for item in items:
        w = criticality_weight(item.criticality)
        total_weight += w
        earned += w * _STATUS_COMPLETION[item.status]
    if total_weight == 0:
        return 0.0
    return round((earned / total_weight) * 100.0, 2)


def _group_scores(
    items: list[ReadinessItem], key: str
) -> dict[str, float]:
    """Group items by the given attribute name and score each bucket."""
    buckets: dict[str, list[ReadinessItem]] = {}
    for item in items:
        k = getattr(item, key)
        buckets.setdefault(k, []).append(item)
    return {k: overall_readiness_score(v) for k, v in buckets.items()}


def score_by_category(items: list[ReadinessItem]) -> dict[str, float]:
    """Return readiness score per category name."""
    return _group_scores(items, "category")


def score_by_workstream(items: list[ReadinessItem]) -> dict[str, float]:
    """Return readiness score per workstream code (WS1..WS7)."""
    return _group_scores(items, "workstream")


def _risk_sort_key(item: ReadinessItem) -> tuple[int, int]:
    # Higher criticality first (negate weight), then earlier due_week first.
    return (-criticality_weight(item.criticality), item.due_week)


def blockers(items: list[ReadinessItem]) -> list[ReadinessItem]:
    """Return BLOCKED items, sorted by criticality desc then due_week asc."""
    filtered = [i for i in items if i.status == Status.BLOCKED]
    return sorted(filtered, key=_risk_sort_key)


def at_risk(
    items: list[ReadinessItem], current_week: int
) -> list[ReadinessItem]:
    """Return non-DONE items whose due_week is at or before current_week."""
    filtered = [
        i
        for i in items
        if i.status != Status.DONE and i.due_week <= current_week
    ]
    return sorted(filtered, key=_risk_sort_key)


def status_color(status: Status) -> str:
    """Return a status emoji: 🟢 DONE, 🔵 IN_PROGRESS, 🔴 BLOCKED, ⚪ NOT_STARTED."""
    return _STATUS_COLOR[status]


__all__ = [
    "overall_readiness_score",
    "score_by_category",
    "score_by_workstream",
    "blockers",
    "at_risk",
    "status_color",
    "Criticality",
    "Status",
]
