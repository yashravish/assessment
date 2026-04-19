"""Template-based weekly status report generator.

Pure Python. No LLM calls, no network, no Streamlit imports — generation
is deterministic so the demo is reproducible from the YAML alone.

The output is a Markdown string that matches the template in the product
spec, with RAG thresholds:

- RED    score < 60  OR any CRITICAL-severity blocker
- YELLOW score 60-79 OR any HIGH-severity blocker (no CRITICAL blockers)
- GREEN  score >= 80 AND no CRITICAL or HIGH blockers
"""

from __future__ import annotations

from src.models import Criticality, ReadinessData, ReadinessItem, Status
from src.scoring import (
    blockers,
    criticality_weight,
    overall_readiness_score,
    score_by_workstream,
)


_GREEN = "🟢"
_YELLOW = "🟡"
_RED = "🔴"

_DECISION_PREFIX = "DECISION:"


def _score_emoji(score: float) -> str:
    if score >= 80.0:
        return _GREEN
    if score >= 60.0:
        return _YELLOW
    return _RED


def _overall_rag(score: float, items: list[ReadinessItem]) -> str:
    """Return the overall status label, e.g. '🟢 GREEN', '🟡 YELLOW', '🔴 RED'.

    Precedence: any CRITICAL blocker -> RED. Else score < 60 -> RED.
    Else any HIGH blocker -> YELLOW. Else score < 80 -> YELLOW. Else GREEN.
    """
    active = [i for i in items if i.status == Status.BLOCKED]
    has_critical_blocker = any(
        i.criticality == Criticality.CRITICAL for i in active
    )
    has_high_blocker = any(
        i.criticality == Criticality.HIGH for i in active
    )

    if has_critical_blocker or score < 60.0:
        return f"{_RED} RED"
    if has_high_blocker or score < 80.0:
        return f"{_YELLOW} YELLOW"
    return f"{_GREEN} GREEN"


def _progress_this_week(
    items: list[ReadinessItem], current_week: int
) -> list[ReadinessItem]:
    """DONE items whose due_week is current_week or current_week - 1, max 5."""
    window = {current_week - 1, current_week}
    done_recent = [
        i
        for i in items
        if i.status == Status.DONE and i.due_week in window
    ]
    done_recent.sort(
        key=lambda i: (-criticality_weight(i.criticality), i.due_week, i.id)
    )
    return done_recent[:5]


def _upcoming(
    items: list[ReadinessItem], current_week: int
) -> list[ReadinessItem]:
    """Not-DONE items due in (current_week, current_week + 2], criticality desc, max 6."""
    lo = current_week
    hi = current_week + 2
    pending = [
        i
        for i in items
        if i.status != Status.DONE and lo < i.due_week <= hi
    ]
    pending.sort(
        key=lambda i: (-criticality_weight(i.criticality), i.due_week, i.id)
    )
    return pending[:6]


def _decisions_needed(items: list[ReadinessItem]) -> list[ReadinessItem]:
    """DECISION-flagged items plus any CRITICAL blockers, de-duplicated."""
    chosen: list[ReadinessItem] = []
    seen: set[str] = set()
    for i in items:
        if i.notes.strip().startswith(_DECISION_PREFIX):
            if i.id not in seen:
                chosen.append(i)
                seen.add(i.id)
    for i in items:
        if (
            i.status == Status.BLOCKED
            and i.criticality == Criticality.CRITICAL
            and i.id not in seen
        ):
            chosen.append(i)
            seen.add(i.id)
    chosen.sort(
        key=lambda i: (-criticality_weight(i.criticality), i.due_week, i.id)
    )
    return chosen


def _strip_decision_prefix(notes: str) -> str:
    stripped = notes.strip()
    if stripped.startswith(_DECISION_PREFIX):
        return stripped[len(_DECISION_PREFIX):].strip()
    return stripped


def _format_progress_section(
    items: list[ReadinessItem], current_week: int
) -> str:
    progress = _progress_this_week(items, current_week)
    if not progress:
        return "- No items completed this week."
    return "\n".join(
        f"- {i.title} — {i.owner} (W{i.due_week})" for i in progress
    )


def _format_upcoming_section(
    items: list[ReadinessItem], current_week: int
) -> str:
    upcoming = _upcoming(items, current_week)
    if not upcoming:
        return "- No items scheduled in the next two weeks."
    grouped: dict[str, list[ReadinessItem]] = {}
    for i in upcoming:
        grouped.setdefault(i.workstream, []).append(i)
    for ws in grouped:
        grouped[ws].sort(
            key=lambda i: (
                -criticality_weight(i.criticality),
                i.due_week,
                i.id,
            )
        )

    out: list[str] = []
    for ws in sorted(grouped.keys()):
        out.append(f"**{ws}**")
        for i in grouped[ws]:
            out.append(
                f"- [{i.criticality.value}] {i.title} — {i.owner} "
                f"(due W{i.due_week})"
            )
    return "\n".join(out)


def _format_blockers_section(items: list[ReadinessItem]) -> str:
    active = blockers(items)
    if not active:
        return "No active blockers."
    lines: list[str] = []
    for i in active:
        lines.append(
            f"- **[{i.criticality.value}] {i.title}** — "
            f"{i.workstream}, {i.owner}"
        )
        lines.append(f"  - *Blocker:* {i.blocker_reason}")
    return "\n".join(lines)


def _format_decisions_section(items: list[ReadinessItem]) -> str:
    decisions = _decisions_needed(items)
    if not decisions:
        return "No pending decisions."
    lines: list[str] = []
    for i in decisions:
        if i.notes.strip().startswith(_DECISION_PREFIX):
            detail = _strip_decision_prefix(i.notes)
        else:
            detail = i.blocker_reason or "Escalation required"
        lines.append(f"- {i.title} ({i.workstream}) — {detail}")
    return "\n".join(lines)


def _format_workstream_table(items: list[ReadinessItem]) -> str:
    ws_scores = score_by_workstream(items)
    header = (
        "| Workstream | Score | Status |\n"
        "|---|---|---|"
    )
    if not ws_scores:
        return header + "\n| — | — | — |"
    rows = [
        f"| {ws} | {ws_scores[ws]:.0f} / 100 | {_score_emoji(ws_scores[ws])} |"
        for ws in sorted(ws_scores.keys())
    ]
    return header + "\n" + "\n".join(rows)


def generate_weekly_status(data: ReadinessData, current_week: int) -> str:
    """Generate a Markdown-formatted weekly status update."""
    items = data.items
    score = overall_readiness_score(items)
    rag = _overall_rag(score, items)
    n_done = sum(1 for i in items if i.status == Status.DONE)
    total = len(items)

    parts = [
        "# Weekly Status — Patient Acquisition & Growth Agent",
        (
            f"**{data.pilot_name}** | Week {current_week} of "
            f"{data.target_launch_week} | {data.last_updated}"
        ),
        "",
        f"## Overall Status: {rag}",
        f"Readiness score: **{score:.0f}/100** "
        f"({n_done} of {total} items complete)",
        "",
        "## Progress This Week",
        _format_progress_section(items, current_week),
        "",
        "## Upcoming Priorities (Next 2 Weeks)",
        _format_upcoming_section(items, current_week),
        "",
        "## Risks & Blockers",
        _format_blockers_section(items),
        "",
        "## Decisions Needed",
        _format_decisions_section(items),
        "",
        "## Readiness by Workstream",
        _format_workstream_table(items),
        "",
        "---",
        f"*Auto-generated from readiness.yaml on {data.last_updated}.*",
    ]
    return "\n".join(parts) + "\n"


__all__ = ["generate_weekly_status"]
