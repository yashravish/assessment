# Launch-Readiness Tracker

Lightweight Streamlit app that tracks readiness for the launch of a
healthcare AI agent (Patient Acquisition & Growth Agent) against a
Week-7 go/no-go review.

## Context

This prototype supports a hospital client deploying an AI-powered patient
acquisition agent. It operationalizes the "Ready to Build" checklist from
the Technical Readiness Note (Part 2) and the launch readiness milestone
from the Delivery Plan (Part 1).

The target user is the delivery lead / engagement manager running the
weekly steering meeting. They need one view that answers: *is this pilot
on track for Week 7, and if not, what's in the way and who owns it?*

## Features

- **Overall readiness score** weighted by item criticality
  (CRITICAL=4, HIGH=3, MEDIUM=2, LOW=1; DONE=1.0, IN_PROGRESS=0.5,
  BLOCKED/NOT_STARTED=0.0)
- **Filter** by workstream, category, status, criticality
- **Blockers tab** — surfaces every blocked item with its reason
- **At-Risk tab** — items past due whose status isn't DONE
- **Weekly Status generator** — deterministically auto-creates a
  copy-pasteable Markdown status report for the steering committee, with
  RAG rollup, blockers, decisions needed, and a workstream readiness table

## Assumptions

- Single-specialty pilot, one clinic (cardiology in the seed data)
- EHR assumed Epic-class with FHIR R4 — items phrased generically so it
  can be swapped
- 8-week timeline: soft launch in Week 7, full pilot in Week 8
- LLM provider with a signed BAA and zero-retention terms already in place

## Stack

- **Python 3.10+** (uses `list[...]` / `dict[...]` hints and
  `from __future__ import annotations`)
- **Streamlit** — UI
- **PyYAML** — data file
- **pandas** — table and chart data frames
- **pytest** — test suite

No database, no API keys, no network calls. Fully offline.

## Setup

macOS / Linux:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run tests

```bash
pytest tests/ -v
```

Expected: 37 tests pass (loader validation, scoring math, and weekly
status generator).

## Run the app

```bash
streamlit run app.py
```

Opens at http://localhost:8501.

> Windows note: if you re-run setup, make sure any previous `streamlit`
> process is stopped first (Ctrl+C in the running terminal, or end the
> `streamlit.exe` / `python.exe` process in Task Manager). Otherwise
> Windows will hold open handles on files inside `.venv`, and
> `pip install` or a venv rebuild may fail with "Access is denied".

## Modifying data

Edit `data/readiness.yaml`. The app re-reads on each script run, so
reload the browser tab to pick up changes. Validation rules:

- Every item needs `id`, `category`, `title`, `description`,
  `workstream`, `owner`, `status`, `criticality`, `due_week`
- `status` ∈ `{DONE, IN_PROGRESS, BLOCKED, NOT_STARTED}`
- `criticality` ∈ `{CRITICAL, HIGH, MEDIUM, LOW}`
- `due_week` is an integer 1–8
- Every BLOCKED item must have a non-empty `blocker_reason`
- IDs must be unique

If the YAML fails to load, the app shows a friendly error (no stack trace)
pointing at the problematic field.

## Project structure

```
launch-readiness-tracker/
├── app.py                          # Streamlit UI
├── data/readiness.yaml             # Readiness items (editable)
├── src/
│   ├── models.py                   # Dataclasses + enums
│   ├── loader.py                   # YAML load + validate
│   ├── scoring.py                  # Score + filter logic
│   └── status_generator.py         # Weekly status report template
├── tests/
│   ├── conftest.py                 # Pytest fixtures
│   ├── test_loader.py
│   ├── test_scoring.py
│   └── test_status_generator.py
├── requirements.txt
├── AI_WORKFLOW.md                  # How AI tools were used (Part 5)
├── README.md
└── .gitignore
```

## Design decisions

- **Streamlit over Flask/FastAPI** — zero frontend code, fastest path to
  a usable UI for a take-home build.
- **YAML over SQLite** — editable by hand, demo-friendly, the file itself
  is the source of truth, trivial to inspect in code review.
- **Template-based status generator (no LLM)** — reliable offline,
  no API keys, deterministic output. Every run of the generator produces
  the same Markdown for the same input.
- **Emoji status indicators (🟢🔵🔴⚪) over CSS styling** — renders
  consistently across Streamlit versions. Pandas Styler and
  `st.dataframe` color APIs drift between releases.
- **No `@st.cache_data`** — dataclasses serialize inconsistently across
  Streamlit versions; YAML load is sub-millisecond so reloading every
  run is safer and cheaper than debugging cache invalidation.
- **Read-only UI** — scope control for the prototype; editing happens
  directly in the YAML file, which keeps a diffable audit trail.

## What I'd add with more time

- Role-based views (PM / Tech Lead / Client sponsor) with different
  tab defaults and metric emphasis
- Edit-in-UI with git commits as the change history mechanism
- Dependency graph view (which items block which)
- Slack alerts when a new blocker appears or an item goes past-due
- Historical readiness-score trend line across weeks
- Bidirectional sync with Jira / Linear so individual items track to
  existing engineering tickets rather than duplicating state
