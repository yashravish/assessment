"""Tests for src/scoring.py."""

from __future__ import annotations

import copy

from src.models import Criticality, ReadinessItem, Status
from src.scoring import (
    at_risk,
    blockers,
    overall_readiness_score,
    score_by_category,
    score_by_workstream,
    status_color,
)


def _mk(
    id_: str,
    status: Status,
    criticality: Criticality,
    due_week: int = 3,
    category: str = "Access & Contracts",
    workstream: str = "WS1",
) -> ReadinessItem:
    return ReadinessItem(
        id=id_,
        category=category,
        title=id_,
        description="desc",
        workstream=workstream,
        owner="owner",
        status=status,
        criticality=criticality,
        due_week=due_week,
        blocker_reason="reason" if status == Status.BLOCKED else "",
    )


def test_empty_list_returns_zero() -> None:
    assert overall_readiness_score([]) == 0.0


def test_all_done_returns_100(sample_items: list[ReadinessItem]) -> None:
    all_done = [
        _mk("X1", Status.DONE, Criticality.CRITICAL),
        _mk("X2", Status.DONE, Criticality.HIGH),
        _mk("X3", Status.DONE, Criticality.MEDIUM),
        _mk("X4", Status.DONE, Criticality.LOW),
    ]
    assert overall_readiness_score(all_done) == 100.0


def test_weighted_math_critical_done_plus_low_not_started() -> None:
    items = [
        _mk("C1", Status.DONE, Criticality.CRITICAL),
        _mk("L1", Status.NOT_STARTED, Criticality.LOW),
    ]
    assert overall_readiness_score(items) == 80.0


def test_in_progress_counts_half_weight() -> None:
    items = [
        _mk("H1", Status.IN_PROGRESS, Criticality.HIGH),
    ]
    assert overall_readiness_score(items) == 50.0

    mixed = [
        _mk("C1", Status.DONE, Criticality.CRITICAL),
        _mk("C2", Status.IN_PROGRESS, Criticality.CRITICAL),
    ]
    assert overall_readiness_score(mixed) == 75.0


def test_blocked_counts_as_zero() -> None:
    items = [
        _mk("B1", Status.BLOCKED, Criticality.CRITICAL),
        _mk("D1", Status.DONE, Criticality.CRITICAL),
    ]
    assert overall_readiness_score(items) == 50.0


def test_scoring_does_not_mutate_input(
    sample_items: list[ReadinessItem],
) -> None:
    snapshot = copy.deepcopy(sample_items)
    overall_readiness_score(sample_items)
    score_by_category(sample_items)
    score_by_workstream(sample_items)
    blockers(sample_items)
    at_risk(sample_items, 4)
    assert sample_items == snapshot


def test_blockers_returns_only_blocked_sorted(
    sample_items: list[ReadinessItem],
) -> None:
    result = blockers(sample_items)
    assert all(i.status == Status.BLOCKED for i in result)
    assert [i.id for i in result] == ["T005", "T006"]


def test_blockers_sort_prioritizes_criticality_then_due_week() -> None:
    items = [
        _mk("A", Status.BLOCKED, Criticality.HIGH, due_week=2),
        _mk("B", Status.BLOCKED, Criticality.CRITICAL, due_week=5),
        _mk("C", Status.BLOCKED, Criticality.CRITICAL, due_week=1),
        _mk("D", Status.DONE, Criticality.CRITICAL, due_week=1),
    ]
    result = blockers(items)
    assert [i.id for i in result] == ["C", "B", "A"]


def test_at_risk_includes_past_due_non_done_excludes_done() -> None:
    items = [
        _mk("P1", Status.IN_PROGRESS, Criticality.HIGH, due_week=2),
        _mk("P2", Status.NOT_STARTED, Criticality.CRITICAL, due_week=3),
        _mk("P3", Status.DONE, Criticality.CRITICAL, due_week=1),
        _mk("P4", Status.IN_PROGRESS, Criticality.LOW, due_week=6),
        _mk("P5", Status.BLOCKED, Criticality.HIGH, due_week=4),
    ]
    current_week = 4
    result = at_risk(items, current_week)
    ids = [i.id for i in result]
    assert "P3" not in ids
    assert "P4" not in ids
    assert set(ids) == {"P1", "P2", "P5"}
    assert ids[0] == "P2"


def test_score_by_category_keys(sample_items: list[ReadinessItem]) -> None:
    result = score_by_category(sample_items)
    assert set(result.keys()) == {
        "Access & Contracts",
        "Design Artifacts",
        "Scope & Rules",
        "Technical Foundation",
        "Test Readiness",
        "Team & Process",
    }
    assert result["Access & Contracts"] == 100.0
    assert result["Test Readiness"] == 0.0
    for v in result.values():
        assert 0.0 <= v <= 100.0


def test_score_by_workstream_keys(sample_items: list[ReadinessItem]) -> None:
    result = score_by_workstream(sample_items)
    assert set(result.keys()) == {"WS1", "WS2", "WS4", "WS5", "WS6"}
    assert result["WS4"] == 100.0
    assert result["WS5"] == 0.0


def test_status_color_mapping() -> None:
    assert status_color(Status.DONE) == "🟢"
    assert status_color(Status.IN_PROGRESS) == "🔵"
    assert status_color(Status.BLOCKED) == "🔴"
    assert status_color(Status.NOT_STARTED) == "⚪"
