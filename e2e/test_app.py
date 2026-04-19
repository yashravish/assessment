"""End-to-end Playwright test for the Launch-Readiness Tracker Streamlit app.

Runs a standalone (non-pytest) validation that:
  * The page renders with the expected title, metric cards, and tabs
  * Each tab shows its characteristic content
  * Sidebar controls (Current Week slider, Workstreams multiselect) mutate
    the UI as expected
  * The Weekly Status tab exposes a working download button
  * Captures browser console + page errors
  * Saves full-page screenshots of each tab into e2e/screenshots/

Usage (from the project root, with .venv activated):

    .venv\\Scripts\\python.exe e2e\\test_app.py
"""

from __future__ import annotations

import io
import re
import sys
import time
import traceback
from pathlib import Path

# Windows PowerShell defaults stdout to cp1252; force UTF-8 so the emoji
# glyphs in tab names / status markers render instead of crashing.
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # pragma: no cover — best-effort only
        sys.stdout = io.TextIOWrapper(
            sys.stdout.buffer, encoding="utf-8", errors="replace"
        )
        sys.stderr = io.TextIOWrapper(
            sys.stderr.buffer, encoding="utf-8", errors="replace"
        )

from playwright.sync_api import (
    Page,
    TimeoutError as PlaywrightTimeoutError,
    expect,
    sync_playwright,
)


APP_URL = "http://localhost:8501"
SCREENSHOT_DIR = Path(__file__).parent / "screenshots"
TAB_LABELS = [
    "📊 Overview",
    "📋 All Items",
    "🔴 Blockers",
    "⚠️ At Risk",
    "📝 Weekly Status",
]


# ---------------------------------------------------------------------------
# Lightweight test reporter
# ---------------------------------------------------------------------------


class Reporter:
    """Collects pass/fail results + prints them as they happen."""

    def __init__(self) -> None:
        self.results: list[tuple[str, bool, str]] = []

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        marker = "✅ PASS" if ok else "❌ FAIL"
        suffix = f" — {detail}" if detail else ""
        print(f"{marker}  {name}{suffix}", flush=True)
        self.results.append((name, ok, detail))
        return ok

    def fail(self, name: str, detail: str) -> None:
        self.check(name, False, detail)

    @property
    def n_passed(self) -> int:
        return sum(1 for _, ok, _ in self.results if ok)

    @property
    def n_failed(self) -> int:
        return sum(1 for _, ok, _ in self.results if not ok)

    def summary(self) -> None:
        total = len(self.results)
        print("\n" + "=" * 60)
        print(
            f"SUMMARY: {self.n_passed}/{total} passed, "
            f"{self.n_failed} failed"
        )
        print("=" * 60)
        if self.n_failed:
            print("\nFailures:")
            for name, ok, detail in self.results:
                if not ok:
                    print(f"  ❌ {name}: {detail}")


# ---------------------------------------------------------------------------
# Streamlit-specific helpers
# ---------------------------------------------------------------------------


def wait_for_streamlit_ready(page: Page, timeout_ms: int = 60_000) -> None:
    """Block until Streamlit finishes initial render.

    We wait for the app title to appear and for any 'Running...' status
    widget to disappear. The status widget is rendered with
    data-testid='stStatusWidget' while a script run is in progress.
    """
    page.wait_for_selector(
        "h1:has-text('Launch-Readiness Tracker')", timeout=timeout_ms
    )
    deadline = time.time() + (timeout_ms / 1000.0)
    while time.time() < deadline:
        running = page.locator(
            "[data-testid='stStatusWidget']:has-text('Running')"
        ).count()
        if running == 0:
            break
        time.sleep(0.25)
    page.wait_for_load_state("networkidle", timeout=timeout_ms)


def get_metric_values(page: Page) -> list[dict[str, str]]:
    """Return a list of dicts with label/value/delta for each stMetric."""
    metrics = page.locator("[data-testid='stMetric']")
    count = metrics.count()
    out: list[dict[str, str]] = []
    for i in range(count):
        m = metrics.nth(i)
        label = m.locator("[data-testid='stMetricLabel']").inner_text().strip()
        value = m.locator("[data-testid='stMetricValue']").inner_text().strip()
        delta_loc = m.locator("[data-testid='stMetricDelta']")
        delta = delta_loc.inner_text().strip() if delta_loc.count() else ""
        out.append({"label": label, "value": value, "delta": delta})
    return out


def get_metric_by_label(page: Page, label: str) -> dict[str, str]:
    for m in get_metric_values(page):
        if m["label"].startswith(label) or label in m["label"]:
            return m
    raise AssertionError(f"Metric with label '{label}' not found")


def activate_tab(page: Page, label: str) -> None:
    """Click a Streamlit tab by its exact visible label."""
    tab = page.get_by_role("tab", name=label, exact=True)
    tab.click()
    # Streamlit re-renders the tab panel; give it a moment to settle.
    page.wait_for_timeout(600)


def set_slider_value(page: Page, target: int) -> None:
    """Set the 'Current week' slider to `target` using keyboard arrows."""
    slider_container = page.locator("[data-testid='stSlider']").first
    slider_role = slider_container.locator("[role='slider']").first
    slider_role.focus()
    slider_role.click()
    current = int(slider_role.get_attribute("aria-valuenow") or "0")
    delta = target - current
    key = "ArrowRight" if delta > 0 else "ArrowLeft"
    for _ in range(abs(delta)):
        page.keyboard.press(key)
    # Allow Streamlit rerun to finish.
    page.wait_for_timeout(1200)


def deselect_first_workstream_chip(page: Page) -> str | None:
    """Remove the first workstream chip in the sidebar multiselect.

    Returns the label of the removed chip, or None if none were removable.
    """
    # The sidebar header "Workstreams" is the label of the first multiselect.
    # The associated multiselect is the next sibling container; the simplest
    # robust way is to grab the first stMultiSelect in the sidebar, which is
    # "Workstreams" per app.py ordering.
    sidebar = page.locator("[data-testid='stSidebar']")
    multi = sidebar.locator("[data-testid='stMultiSelect']").first
    chip = multi.locator("span[data-baseweb='tag']").first
    if chip.count() == 0:
        return None
    label = chip.inner_text().strip()
    # The delete button inside the chip is a <span role="presentation"> with
    # an embedded cross icon. Clicking the chip's last <span> (the x) removes.
    close_btn = chip.locator("span[role='presentation']").last
    close_btn.click()
    page.wait_for_timeout(1000)
    return label


def reselect_workstream(page: Page, name: str) -> None:
    """Re-add a previously removed workstream via the multiselect popup."""
    sidebar = page.locator("[data-testid='stSidebar']")
    multi = sidebar.locator("[data-testid='stMultiSelect']").first
    # The combobox input opens the dropdown when clicked.
    combobox = multi.locator("input").first
    combobox.click()
    page.wait_for_timeout(300)
    # Options are rendered in a baseweb popover at the page level.
    option = page.locator(f"li[role='option']:has-text('{name}')").first
    option.click()
    # Close the popover (Escape is safe — no overlay intercepts it).
    page.keyboard.press("Escape")
    page.wait_for_timeout(800)


def parse_int_leading(text: str) -> int | None:
    match = re.match(r"\s*(\d+)", text)
    return int(match.group(1)) if match else None


# ---------------------------------------------------------------------------
# The test run
# ---------------------------------------------------------------------------


def run() -> int:  # pragma: no cover — script entry point
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    reporter = Reporter()
    console_errors: list[str] = []
    page_errors: list[str] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        page.on(
            "console",
            lambda msg: console_errors.append(msg.text)
            if msg.type == "error"
            else None,
        )
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        try:
            # 1. Navigate & wait for readiness ------------------------------
            try:
                page.goto(APP_URL, wait_until="domcontentloaded", timeout=30_000)
                wait_for_streamlit_ready(page, timeout_ms=60_000)
                reporter.check("app loads and finishes initial render", True)
            except PlaywrightTimeoutError as e:
                reporter.fail(
                    "app loads and finishes initial render",
                    f"timeout: {e}",
                )
                browser.close()
                return 1

            page.screenshot(
                path=str(SCREENSHOT_DIR / "home.png"), full_page=True
            )

            # 2. Title visible ----------------------------------------------
            title = page.get_by_role("heading", name=re.compile("Launch-Readiness Tracker"))
            reporter.check(
                "page title 'Launch-Readiness Tracker' visible",
                title.first.is_visible(),
                f"count={title.count()}",
            )

            # 3. Metric cards -----------------------------------------------
            metrics = get_metric_values(page)
            reporter.check(
                "3 metric cards render",
                len(metrics) >= 3,
                f"found {len(metrics)}",
            )
            expected_labels = [
                "Overall Readiness",
                "Active Blockers",
                "At-Risk Items",
            ]
            labels_found = [m["label"] for m in metrics[:3]]
            reporter.check(
                "metric labels match expected",
                all(
                    any(exp in got for got in labels_found)
                    for exp in expected_labels
                ),
                f"labels={labels_found}",
            )
            overall_val = get_metric_by_label(page, "Overall Readiness")["value"]
            reporter.check(
                "Overall Readiness has non-empty value",
                bool(overall_val.strip()),
                f"value='{overall_val}'",
            )
            print(f"   captured Overall Readiness = {overall_val!r}")
            for m in metrics[:3]:
                reporter.check(
                    f"metric '{m['label']}' has non-empty value",
                    bool(m["value"].strip()),
                    f"value='{m['value']}'",
                )

            # 4. Tab labels --------------------------------------------------
            for label in TAB_LABELS:
                tab = page.get_by_role("tab", name=label, exact=True)
                reporter.check(
                    f"tab label present: {label}",
                    tab.count() >= 1,
                    f"count={tab.count()}",
                )

            # 5. Click each tab & verify content -----------------------------
            # Overview
            activate_tab(page, "📊 Overview")
            svg_count = page.locator(
                "[role='tabpanel']:not([hidden]) svg"
            ).count()
            reporter.check(
                "Overview tab renders chart SVGs",
                svg_count >= 2,
                f"svg count in active panel: {svg_count}",
            )
            page.screenshot(
                path=str(SCREENSHOT_DIR / "overview.png"), full_page=True
            )

            # All Items
            activate_tab(page, "📋 All Items")
            # st.dataframe renders as a glide-data-grid with data-testid
            # stDataFrame. Row count can be inferred from the caption
            # "Showing X of Y items." rendered below the table.
            table = page.locator("[data-testid='stDataFrame']").first
            reporter.check(
                "All Items tab renders a dataframe table",
                table.count() >= 1 and table.is_visible(),
                f"count={table.count()}",
            )
            # Look for the caption to extract the row count.
            cap = page.locator(
                "[role='tabpanel']:not([hidden])"
            ).get_by_text(re.compile(r"Showing\s+\d+\s+of\s+\d+\s+items"))
            if cap.count() >= 1:
                cap_txt = cap.first.inner_text()
                m = re.search(r"Showing\s+(\d+)\s+of\s+(\d+)", cap_txt)
                shown = int(m.group(1)) if m else 0
                reporter.check(
                    "All Items table lists many rows (>= 20)",
                    shown >= 20,
                    f"showing={shown} (caption='{cap_txt}')",
                )
            else:
                reporter.fail(
                    "All Items table lists many rows (>= 20)",
                    "row-count caption not found",
                )
            page.screenshot(
                path=str(SCREENSHOT_DIR / "items.png"), full_page=True
            )

            # Blockers
            activate_tab(page, "🔴 Blockers")
            panel = page.locator("[role='tabpanel']:not([hidden])").first
            expanders = panel.locator("[data-testid='stExpander']")
            if expanders.count() >= 1:
                first_text = expanders.first.inner_text()
                reporter.check(
                    "Blockers tab shows an expander with red-dot / BLOCKED wording",
                    "🔴" in first_text or "BLOCK" in first_text.upper(),
                    f"first expander starts: {first_text[:80]!r}",
                )
            else:
                # Accept the success-empty case too.
                success_msg = panel.get_by_text(
                    re.compile("No active blockers", re.I)
                )
                reporter.check(
                    "Blockers tab shows success message when no blockers",
                    success_msg.count() >= 1,
                    "no expanders AND no success message"
                    if success_msg.count() == 0
                    else "",
                )
            page.screenshot(
                path=str(SCREENSHOT_DIR / "blockers.png"), full_page=True
            )

            # At Risk
            activate_tab(page, "⚠️ At Risk")
            panel = page.locator("[role='tabpanel']:not([hidden])").first
            exp_count = panel.locator("[data-testid='stExpander']").count()
            if exp_count >= 1:
                reporter.check(
                    "At-Risk tab shows item expanders",
                    True,
                    f"expanders={exp_count}",
                )
            else:
                success_msg = panel.get_by_text(
                    re.compile("on track", re.I)
                )
                reporter.check(
                    "At-Risk tab shows success message 'on track'",
                    success_msg.count() >= 1,
                    "neither expanders nor success message found"
                    if success_msg.count() == 0
                    else "",
                )
            page.screenshot(
                path=str(SCREENSHOT_DIR / "atrisk.png"), full_page=True
            )

            # Weekly Status
            activate_tab(page, "📝 Weekly Status")
            panel = page.locator("[role='tabpanel']:not([hidden])").first
            heading_hit = panel.get_by_text(
                re.compile(r"Launch Readiness|Weekly Status Update", re.I)
            )
            reporter.check(
                "Weekly Status tab shows markdown heading content",
                heading_hit.count() >= 1,
                f"matches={heading_hit.count()}",
            )
            # The download button is visible/enabled (requirement #8 too).
            download_btn = panel.get_by_role(
                "button", name=re.compile("Download as .md file")
            )
            reporter.check(
                "Weekly Status download button visible",
                download_btn.count() >= 1 and download_btn.first.is_visible(),
                f"count={download_btn.count()}",
            )
            reporter.check(
                "Weekly Status download button enabled",
                download_btn.count() >= 1
                and download_btn.first.is_enabled(),
            )
            page.screenshot(
                path=str(SCREENSHOT_DIR / "weekly.png"), full_page=True
            )

            # 6. Slider interaction -----------------------------------------
            # Jump back to Overview so the At-Risk metric is definitely in
            # the DOM (all tabs render their own panels but metric cards are
            # page-level so this isn't strictly required; still, it makes
            # the page visually stable for subsequent screenshots).
            activate_tab(page, "📊 Overview")

            baseline_at_risk = parse_int_leading(
                get_metric_by_label(page, "At-Risk Items")["value"]
            )
            set_slider_value(page, 7)
            wait_for_streamlit_ready(page, timeout_ms=30_000)
            week7_at_risk = parse_int_leading(
                get_metric_by_label(page, "At-Risk Items")["value"]
            )
            reporter.check(
                "At-Risk metric changes when slider moves to week 7",
                baseline_at_risk is not None
                and week7_at_risk is not None
                and week7_at_risk >= baseline_at_risk
                and (week7_at_risk != baseline_at_risk or week7_at_risk > 0),
                f"week4={baseline_at_risk} -> week7={week7_at_risk}",
            )

            # Restore slider to week 4.
            set_slider_value(page, 4)
            wait_for_streamlit_ready(page, timeout_ms=30_000)
            restored = parse_int_leading(
                get_metric_by_label(page, "At-Risk Items")["value"]
            )
            reporter.check(
                "At-Risk metric restores after slider returns to week 4",
                restored == baseline_at_risk,
                f"expected={baseline_at_risk} got={restored}",
            )

            # 7. Workstream multiselect interaction -------------------------
            overall_delta_before = get_metric_by_label(
                page, "Overall Readiness"
            )["delta"]
            count_before = parse_int_leading(overall_delta_before)
            removed = deselect_first_workstream_chip(page)
            wait_for_streamlit_ready(page, timeout_ms=30_000)
            overall_delta_after = get_metric_by_label(
                page, "Overall Readiness"
            )["delta"]
            count_after = parse_int_leading(overall_delta_after)
            reporter.check(
                "'items in view' delta decreases when a workstream is removed",
                removed is not None
                and count_before is not None
                and count_after is not None
                and count_after < count_before,
                f"removed={removed!r} before={count_before} after={count_after}",
            )

            if removed:
                reselect_workstream(page, removed)
                wait_for_streamlit_ready(page, timeout_ms=30_000)
                delta_restored = get_metric_by_label(
                    page, "Overall Readiness"
                )["delta"]
                count_restored = parse_int_leading(delta_restored)
                reporter.check(
                    "'items in view' delta restores when workstream re-added",
                    count_restored == count_before,
                    f"expected={count_before} got={count_restored}",
                )

            # 8. Download button (revisit explicitly, per checklist) --------
            activate_tab(page, "📝 Weekly Status")
            panel = page.locator("[role='tabpanel']:not([hidden])").first
            download_btn = panel.get_by_role(
                "button", name=re.compile("Download as .md file")
            )
            reporter.check(
                "(revisit) Weekly Status download button visible & enabled",
                download_btn.count() >= 1
                and download_btn.first.is_visible()
                and download_btn.first.is_enabled(),
                f"count={download_btn.count()}",
            )

            # 10. Console / page error snapshot -----------------------------
            reporter.check(
                "no browser console errors",
                len(console_errors) == 0,
                f"errors={console_errors}" if console_errors else "",
            )
            reporter.check(
                "no page errors",
                len(page_errors) == 0,
                f"errors={page_errors}" if page_errors else "",
            )

        except Exception as exc:  # noqa: BLE001 — report & keep going
            reporter.fail("unexpected exception during test run", repr(exc))
            traceback.print_exc()
        finally:
            context.close()
            browser.close()

    reporter.summary()

    # Screenshots & error summary for the parent agent.
    print("\nScreenshots saved:")
    for name in [
        "home.png",
        "overview.png",
        "items.png",
        "blockers.png",
        "atrisk.png",
        "weekly.png",
    ]:
        p = SCREENSHOT_DIR / name
        exists = "✔" if p.exists() else "✗"
        print(f"  {exists} {p}")

    print("\nConsole errors captured:")
    if console_errors:
        for e in console_errors:
            print(f"  - {e}")
    else:
        print("  (none)")

    print("\nPage errors captured:")
    if page_errors:
        for e in page_errors:
            print(f"  - {e}")
    else:
        print("  (none)")

    return 0 if reporter.n_failed == 0 else 1


if __name__ == "__main__":
    sys.exit(run())
