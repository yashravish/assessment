"""Tests for src/status_generator.py."""

from __future__ import annotations

from src.models import (
    Criticality,
    ReadinessData,
    ReadinessItem,
    Status,
)
from src.status_generator import generate_weekly_status


REQUIRED_HEADERS = [
    "## Overall Status",
    "## Progress This Week",
    "## Upcoming Priorities",
    "## Risks & Blockers",
    "## Decisions Needed",
    "## Readiness by Workstream",
]


def _mk(
    id_: str,
    status: Status,
    criticality: Criticality,
    *,
    due_week: int = 3,
    category: str = "Access & Contracts",
    workstream: str = "WS1",
    title: str | None = None,
    notes: str = "",
    blocker_reason: str = "",
) -> ReadinessItem:
    return ReadinessItem(
        id=id_,
        category=category,
        title=title or f"Item {id_}",
        description="desc",
        workstream=workstream,
        owner="owner",
        status=status,
        criticality=criticality,
        due_week=due_week,
        notes=notes,
        blocker_reason=blocker_reason
        or ("auto reason" if status == Status.BLOCKED else ""),
    )


def _wrap(items: list[ReadinessItem]) -> ReadinessData:
    return ReadinessData(
        items=items,
        pilot_name="Test Pilot",
        target_launch_week=7,
        last_updated="2026-04-19",
    )


def test_required_section_headers_present() -> None:
    data = _wrap(
        [
            _mk("A", Status.DONE, Criticality.HIGH, due_week=2),
            _mk("B", Status.IN_PROGRESS, Criticality.MEDIUM, due_week=5),
        ]
    )
    out = generate_weekly_status(data, current_week=3)
    for header in REQUIRED_HEADERS:
        assert header in out, f"missing header: {header}"


def test_output_is_non_empty_markdown() -> None:
    data = _wrap([_mk("A", Status.DONE, Criticality.HIGH)])
    out = generate_weekly_status(data, current_week=4)
    assert isinstance(out, str)
    assert out.strip()
    assert out.startswith("# Weekly Status")


def test_empty_items_returns_string_without_crash() -> None:
    data = _wrap([])
    out = generate_weekly_status(data, current_week=1)
    assert isinstance(out, str)
    assert out.strip()
    for header in REQUIRED_HEADERS:
        assert header in out
    assert "No active blockers." in out
    assert "No pending decisions." in out
    assert "No items completed this week." in out


def test_green_when_high_score_and_no_critical_blocker() -> None:
    items = [
        _mk("A", Status.DONE, Criticality.CRITICAL),
        _mk("B", Status.DONE, Criticality.CRITICAL),
        _mk("C", Status.DONE, Criticality.HIGH),
        _mk("D", Status.DONE, Criticality.MEDIUM),
        _mk("E", Status.IN_PROGRESS, Criticality.LOW),
    ]
    data = _wrap(items)
    out = generate_weekly_status(data, current_week=3)
    assert "## Overall Status: 🟢 GREEN" in out


def test_red_when_critical_blocker_exists_even_if_score_high() -> None:
    items = [
        _mk("A", Status.DONE, Criticality.CRITICAL),
        _mk("B", Status.DONE, Criticality.CRITICAL),
        _mk("C", Status.DONE, Criticality.HIGH),
        _mk("D", Status.DONE, Criticality.HIGH),
        _mk(
            "E",
            Status.BLOCKED,
            Criticality.CRITICAL,
            blocker_reason="Legal stuck on PHI scope",
        ),
    ]
    data = _wrap(items)
    out = generate_weekly_status(data, current_week=3)
    assert "## Overall Status: 🔴 RED" in out


def test_yellow_when_score_in_60_to_79_band_and_no_critical_blocker() -> None:
    items = [
        _mk("A", Status.DONE, Criticality.CRITICAL),
        _mk("B", Status.IN_PROGRESS, Criticality.CRITICAL),
        _mk("C", Status.IN_PROGRESS, Criticality.CRITICAL),
    ]
    data = _wrap(items)
    out = generate_weekly_status(data, current_week=3)
    assert "## Overall Status: 🟡 YELLOW" in out


def test_yellow_when_high_blocker_but_no_critical() -> None:
    items = [_mk("A", Status.DONE, Criticality.CRITICAL)] * 0 + [
        _mk("A", Status.DONE, Criticality.CRITICAL),
        _mk("B", Status.DONE, Criticality.CRITICAL),
        _mk("C", Status.DONE, Criticality.CRITICAL),
        _mk("D", Status.DONE, Criticality.CRITICAL),
        _mk(
            "E",
            Status.BLOCKED,
            Criticality.HIGH,
            blocker_reason="waiting on CMO",
        ),
    ]
    data = _wrap(items)
    out = generate_weekly_status(data, current_week=3)
    assert "## Overall Status: 🟡 YELLOW" in out


def test_red_when_score_below_60() -> None:
    items = [
        _mk("A", Status.NOT_STARTED, Criticality.CRITICAL),
        _mk("B", Status.NOT_STARTED, Criticality.CRITICAL),
        _mk("C", Status.DONE, Criticality.LOW),
    ]
    data = _wrap(items)
    out = generate_weekly_status(data, current_week=3)
    assert "## Overall Status: 🔴 RED" in out


def test_blockers_section_includes_blocker_reason() -> None:
    items = [
        _mk("A", Status.DONE, Criticality.HIGH),
        _mk(
            "B",
            Status.BLOCKED,
            Criticality.CRITICAL,
            blocker_reason="Legal review pending vendor redlines on PHI scope",
            title="BAA signed with EHR vendor",
            workstream="WS4",
        ),
    ]
    data = _wrap(items)
    out = generate_weekly_status(data, current_week=2)
    assert "Legal review pending vendor redlines on PHI scope" in out
    assert "BAA signed with EHR vendor" in out
    assert "WS4" in out


def test_decisions_section_picks_up_decision_prefixed_notes() -> None:
    items = [
        _mk("A", Status.DONE, Criticality.HIGH),
        _mk(
            "B",
            Status.IN_PROGRESS,
            Criticality.HIGH,
            title="Scheduling rule catalog complete",
            notes="DECISION: Need client to confirm Dr. Smith's Friday rule",
            workstream="WS1",
        ),
    ]
    data = _wrap(items)
    out = generate_weekly_status(data, current_week=3)
    assert "## Decisions Needed" in out
    assert "Scheduling rule catalog complete" in out
    assert "Dr. Smith" in out
    assert "DECISION:" not in out.split("## Decisions Needed", 1)[1].split(
        "## Readiness by Workstream", 1
    )[0]


def test_decisions_section_includes_critical_blockers() -> None:
    items = [
        _mk("A", Status.DONE, Criticality.HIGH),
        _mk(
            "B",
            Status.BLOCKED,
            Criticality.CRITICAL,
            title="BAA signed with EHR vendor",
            blocker_reason="Legal review pending vendor redlines",
            workstream="WS4",
        ),
    ]
    data = _wrap(items)
    out = generate_weekly_status(data, current_week=2)
    decisions_section = out.split("## Decisions Needed", 1)[1].split(
        "## Readiness by Workstream", 1
    )[0]
    assert "BAA signed with EHR vendor" in decisions_section


def test_progress_this_week_lists_done_items_in_window() -> None:
    items = [
        _mk("A", Status.DONE, Criticality.HIGH, due_week=3, title="Thing A"),
        _mk("B", Status.DONE, Criticality.HIGH, due_week=4, title="Thing B"),
        _mk("C", Status.DONE, Criticality.HIGH, due_week=6, title="Thing C"),
    ]
    data = _wrap(items)
    out = generate_weekly_status(data, current_week=4)
    progress = out.split("## Progress This Week", 1)[1].split(
        "## Upcoming Priorities", 1
    )[0]
    assert "Thing A" in progress
    assert "Thing B" in progress
    assert "Thing C" not in progress


def test_upcoming_lists_non_done_in_next_two_weeks_grouped_by_workstream() -> None:
    items = [
        _mk(
            "A",
            Status.IN_PROGRESS,
            Criticality.CRITICAL,
            due_week=5,
            workstream="WS5",
            title="Crisis guardrail",
        ),
        _mk(
            "B",
            Status.NOT_STARTED,
            Criticality.HIGH,
            due_week=6,
            workstream="WS6",
            title="Training deck",
        ),
        _mk(
            "C",
            Status.DONE,
            Criticality.CRITICAL,
            due_week=5,
            workstream="WS5",
            title="Already done",
        ),
        _mk(
            "D",
            Status.IN_PROGRESS,
            Criticality.MEDIUM,
            due_week=8,
            workstream="WS7",
            title="Too far",
        ),
    ]
    data = _wrap(items)
    out = generate_weekly_status(data, current_week=4)
    upcoming = out.split("## Upcoming Priorities", 1)[1].split(
        "## Risks & Blockers", 1
    )[0]
    assert "Crisis guardrail" in upcoming
    assert "Training deck" in upcoming
    assert "Already done" not in upcoming
    assert "Too far" not in upcoming
    assert "**WS5**" in upcoming
    assert "**WS6**" in upcoming


def test_workstream_table_renders_for_real_data() -> None:
    data = _wrap(
        [
            _mk("A", Status.DONE, Criticality.HIGH, workstream="WS1"),
            _mk("B", Status.BLOCKED, Criticality.HIGH, workstream="WS2"),
        ]
    )
    out = generate_weekly_status(data, current_week=3)
    table = out.split("## Readiness by Workstream", 1)[1]
    assert "| Workstream | Score | Status |" in table
    assert "WS1" in table
    assert "WS2" in table
