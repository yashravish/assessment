"""Streamlit UI for the Launch-Readiness Tracker.

Single-page dashboard intended for use in a delivery steering meeting.
Data is loaded fresh on every run from `data/readiness.yaml` — cheap enough
for a local YAML file, and avoids brittle cache-serialization issues with
dataclasses across Streamlit versions.
"""

from __future__ import annotations

from typing import Iterable

import pandas as pd
import streamlit as st

from src.loader import load_readiness
from src.models import Criticality, ReadinessData, ReadinessItem, Status
from src.scoring import (
    at_risk,
    blockers,
    overall_readiness_score,
    score_by_category,
    score_by_workstream,
    status_color,
)
from src.status_generator import generate_weekly_status


DATA_PATH = "data/readiness.yaml"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def load_data_safely(path: str) -> ReadinessData:
    """Load YAML with friendly error handling; halt the app on failure."""
    try:
        return load_readiness(path)
    except FileNotFoundError:
        st.error(
            f"❌ Data file not found at `{path}`. "
            "Make sure `data/readiness.yaml` exists in the project root."
        )
        st.stop()
    except ValueError as e:
        st.error(f"❌ Invalid data in `{path}`:\n\n{e}")
        st.caption(
            "Fix the YAML and reload. Every BLOCKED item needs a "
            "`blocker_reason`; `due_week` must be 1-8; IDs must be unique."
        )
        st.stop()
    raise RuntimeError("load_data_safely reached unreachable branch")


def apply_filters(
    items: list[ReadinessItem],
    workstreams: Iterable[str],
    categories: Iterable[str],
    statuses: Iterable[Status],
    criticalities: Iterable[Criticality],
) -> list[ReadinessItem]:
    """Return items matching all filter selections (AND across facets)."""
    ws = set(workstreams)
    cats = set(categories)
    sts = set(statuses)
    crits = set(criticalities)
    return [
        i
        for i in items
        if i.workstream in ws
        and i.category in cats
        and i.status in sts
        and i.criticality in crits
    ]


def items_to_dataframe(items: list[ReadinessItem]) -> pd.DataFrame:
    """Convert items to a display-ready DataFrame with emoji status prefix."""
    rows = [
        {
            "ID": i.id,
            "Status": f"{status_color(i.status)} {i.status.value}",
            "Criticality": i.criticality.value,
            "Category": i.category,
            "Title": i.title,
            "Workstream": i.workstream,
            "Owner": i.owner,
            "Due Week": i.due_week,
        }
        for i in items
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "ID",
            "Status",
            "Criticality",
            "Category",
            "Title",
            "Workstream",
            "Owner",
            "Due Week",
        ],
    )


def _render_item_details(item: ReadinessItem) -> None:
    """Shared details block rendered inside Blocker / At-Risk expanders."""
    meta_cols = st.columns(3)
    meta_cols[0].markdown(f"**Owner**  \n{item.owner}")
    meta_cols[1].markdown(f"**Due Week**  \nWeek {item.due_week} of 8")
    meta_cols[2].markdown(
        f"**Status**  \n{status_color(item.status)} {item.status.value}"
    )
    if item.blocker_reason:
        st.warning(f"**Blocker:** {item.blocker_reason}")
    st.markdown(f"**Description**  \n{item.description}")
    if item.notes:
        st.markdown(f"**Notes**  \n{item.notes}")


def _configure_page() -> None:
    """Call st.set_page_config exactly once per session."""
    st.set_page_config(
        page_title="Launch-Readiness Tracker",
        page_icon="🏥",
        layout="wide",
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def _render_dashboard() -> None:
    """Render the full single-page dashboard (assumes page config is set)."""
    data = load_data_safely(DATA_PATH)
    items = data.items

    if not items:
        st.warning(
            "⚠️ No readiness items loaded. Add items to "
            "`data/readiness.yaml` and reload the page."
        )
        st.stop()

    # --- Sidebar filters --------------------------------------------------
    st.sidebar.header("Filters")
    current_week = st.sidebar.slider(
        "Current week",
        min_value=1,
        max_value=8,
        value=4,
        help=(
            "Which week of the 8-week plan the engagement is in. "
            "Drives the at-risk calculation and the weekly status report."
        ),
    )
    ws_options = sorted({i.workstream for i in items})
    cat_options = sorted({i.category for i in items})
    status_options = list(Status)
    crit_options = list(Criticality)

    sel_ws = st.sidebar.multiselect(
        "Workstreams", options=ws_options, default=ws_options
    )
    sel_cats = st.sidebar.multiselect(
        "Categories", options=cat_options, default=cat_options
    )
    sel_statuses = st.sidebar.multiselect(
        "Statuses",
        options=status_options,
        default=status_options,
        format_func=lambda s: f"{status_color(s)} {s.value}",
    )
    sel_crits = st.sidebar.multiselect(
        "Criticality",
        options=crit_options,
        default=crit_options,
        format_func=lambda c: c.value,
    )
    st.sidebar.divider()
    st.sidebar.caption(
        "Status Legend: 🟢 Done | 🔵 In Progress | 🔴 Blocked | ⚪ Not Started"
    )
    st.sidebar.caption(
        "Due Week = target completion week in the 8-week plan."
    )

    empty_filter_groups = [
        name
        for name, values in [
            ("Workstreams", sel_ws),
            ("Categories", sel_cats),
            ("Statuses", sel_statuses),
            ("Criticality", sel_crits),
        ]
        if not values
    ]

    filtered = apply_filters(items, sel_ws, sel_cats, sel_statuses, sel_crits)

    # --- Header -----------------------------------------------------------
    st.title("🏥 Launch-Readiness Tracker")
    st.subheader(
        f"Patient Acquisition & Growth Agent — {data.pilot_name}"
    )
    st.caption(
        f"Target launch: Week {data.target_launch_week} | "
        f"Last updated: {data.last_updated}"
    )

    if empty_filter_groups:
        st.warning(
            "⚠️ Select at least one option in: "
            f"**{', '.join(empty_filter_groups)}**. "
            "With an empty filter group, no items can match."
        )

    score = overall_readiness_score(filtered)
    n_blockers = sum(1 for i in filtered if i.status == Status.BLOCKED)
    n_at_risk = len(at_risk(filtered, current_week))

    m1, m2, m3 = st.columns(3)
    m1.metric(
        "Overall Readiness",
        f"{score:.0f} / 100",
        delta=f"{len(filtered)} items in view",
        delta_color="off",
        help=(
            "Weighted by criticality: CRITICAL=4, HIGH=3, MEDIUM=2, LOW=1. "
            "DONE=1.0, IN_PROGRESS=0.5, BLOCKED/NOT_STARTED=0.0."
        ),
    )
    m2.metric(
        "Active Blockers",
        f"{n_blockers}",
        delta="BLOCKED items",
        delta_color="off",
    )
    m3.metric(
        "At-Risk Items",
        f"{n_at_risk}",
        delta=f"due ≤ week {current_week}, not DONE",
        delta_color="off",
    )

    st.divider()

    # --- Tabs -------------------------------------------------------------
    tab_overview, tab_items, tab_blockers, tab_risk, tab_weekly = st.tabs(
        [
            "📊 Overview",
            "📋 All Items",
            "🔴 Blockers",
            "⚠️ At Risk",
            "📝 Weekly Status",
        ]
    )

    # --- Tab 1: Overview --------------------------------------------------
    with tab_overview:
        if not filtered:
            st.info("No items match your filters.")
        else:
            cat_scores = score_by_category(filtered)
            ws_scores = score_by_workstream(filtered)

            left, right = st.columns(2)
            with left:
                st.markdown("**Readiness by Category**")
                cat_df = pd.DataFrame({"Score": cat_scores}).sort_index()
                st.bar_chart(cat_df, y="Score", height=320)
            with right:
                st.markdown("**Readiness by Workstream**")
                ws_df = pd.DataFrame({"Score": ws_scores}).sort_index()
                st.bar_chart(ws_df, y="Score", height=320)

            st.divider()
            st.markdown("**Category progress**")
            st.caption("Score is 0-100, weighted by criticality within the category.")
            for cat in sorted(cat_scores.keys()):
                s = cat_scores[cat]
                st.markdown(f"{cat} — **{s:.0f} / 100**")
                st.progress(min(max(s / 100.0, 0.0), 1.0))

    # --- Tab 2: All Items -------------------------------------------------
    with tab_items:
        if not filtered:
            st.info("No items match your filters.")
        else:
            df = items_to_dataframe(filtered)
            st.dataframe(
                df,
                width="stretch",
                hide_index=True,
                column_config={
                    "ID": st.column_config.TextColumn("ID", width="small"),
                    "Status": st.column_config.TextColumn(
                        "Status", width="small"
                    ),
                    "Criticality": st.column_config.TextColumn(
                        "Criticality", width="small"
                    ),
                    "Category": st.column_config.TextColumn(
                        "Category", width="medium"
                    ),
                    "Title": st.column_config.TextColumn(
                        "Title", width="large"
                    ),
                    "Workstream": st.column_config.TextColumn(
                        "WS", width="small"
                    ),
                    "Owner": st.column_config.TextColumn(
                        "Owner", width="medium"
                    ),
                    "Due Week": st.column_config.NumberColumn(
                        "Due Wk",
                        width="small",
                        format="%d",
                        help="Target completion week in the 8-week plan.",
                    ),
                },
            )
            st.caption(
                f"Showing {len(filtered)} of {len(items)} items. "
                "Click any column header to sort."
            )

    # --- Tab 3: Blockers --------------------------------------------------
    with tab_blockers:
        st.markdown("### 🔴 Active Blockers")
        st.caption(
            "Items blocked from progress. Sorted by criticality (highest "
            "first), then by due week."
        )
        active = blockers(filtered)
        if not active:
            st.success("✅ No active blockers.")
        else:
            for item in active:
                with st.expander(
                    f"🔴 [{item.criticality.value}] {item.title} — "
                    f"{item.workstream}"
                ):
                    _render_item_details(item)

    # --- Tab 4: At Risk ---------------------------------------------------
    with tab_risk:
        st.markdown("### ⚠️ At-Risk Items (past due, not done)")
        st.caption(
            f"Items whose due week is ≤ **Week {current_week}** and whose "
            "status is not DONE. Adjust the Current Week slider to reframe."
        )
        risky = at_risk(filtered, current_week)
        if not risky:
            st.success("✅ No at-risk items — on track.")
        else:
            for item in risky:
                with st.expander(
                    f"⚠️ [{item.criticality.value}] {item.title} — "
                    f"{item.workstream} (due Wk {item.due_week})"
                ):
                    _render_item_details(item)

    # --- Tab 5: Weekly Status ---------------------------------------------
    with tab_weekly:
        st.header("📝 Weekly Status Update")
        st.caption(
            f"Auto-generated from the full dataset for Week {current_week}. "
            "Sidebar filters do not apply here — a steering-meeting status "
            "update should reflect the whole engagement."
        )

        status_md = generate_weekly_status(data, current_week)

        st.markdown(status_md)

        st.divider()

        with st.expander("📋 Raw markdown (for copy-paste)"):
            st.code(status_md, language="markdown")

        st.download_button(
            label="⬇️ Download as .md file",
            data=status_md,
            file_name=f"week_{current_week}_status.md",
            mime="text/markdown",
        )


def main() -> None:
    """Entry point: configure the page and run the dashboard under a guard.

    The broad `except Exception` is the last-resort safety net so an
    unexpected runtime error surfaces in-app (with traceback) instead of
    showing Streamlit's generic "Oh no" page. `st.stop()` raises
    `StopException`, a `BaseException` subclass, so it propagates cleanly.
    """
    _configure_page()
    try:
        _render_dashboard()
    except Exception as e:  # noqa: BLE001 — top-level safety net
        st.error(
            "❌ Something went wrong while rendering the dashboard. "
            "Details below — check the YAML and reload."
        )
        st.exception(e)


if __name__ == "__main__":
    main()
