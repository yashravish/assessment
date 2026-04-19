"""Shared pytest fixtures for loader and scoring tests."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from src.models import (
    Criticality,
    ReadinessData,
    ReadinessItem,
    Status,
)


@pytest.fixture
def sample_items() -> list[ReadinessItem]:
    """Return six items covering the status x criticality combos the tests need."""
    return [
        ReadinessItem(
            id="T001",
            category="Access & Contracts",
            title="Critical done item",
            description="desc",
            workstream="WS4",
            owner="Compliance",
            status=Status.DONE,
            criticality=Criticality.CRITICAL,
            due_week=1,
        ),
        ReadinessItem(
            id="T002",
            category="Design Artifacts",
            title="High in-progress item",
            description="desc",
            workstream="WS2",
            owner="Arch",
            status=Status.IN_PROGRESS,
            criticality=Criticality.HIGH,
            due_week=3,
        ),
        ReadinessItem(
            id="T003",
            category="Scope & Rules",
            title="Medium not-started item",
            description="desc",
            workstream="WS1",
            owner="Delivery",
            status=Status.NOT_STARTED,
            criticality=Criticality.MEDIUM,
            due_week=5,
        ),
        ReadinessItem(
            id="T004",
            category="Technical Foundation",
            title="Low not-started item",
            description="desc",
            workstream="WS2",
            owner="Tech",
            status=Status.NOT_STARTED,
            criticality=Criticality.LOW,
            due_week=8,
        ),
        ReadinessItem(
            id="T005",
            category="Test Readiness",
            title="Critical blocked item",
            description="desc",
            workstream="WS5",
            owner="QA",
            status=Status.BLOCKED,
            criticality=Criticality.CRITICAL,
            due_week=2,
            blocker_reason="legal review pending",
        ),
        ReadinessItem(
            id="T006",
            category="Team & Process",
            title="High blocked item",
            description="desc",
            workstream="WS6",
            owner="Change Mgmt",
            status=Status.BLOCKED,
            criticality=Criticality.HIGH,
            due_week=4,
            blocker_reason="awaiting CMO sign-off",
        ),
    ]


@pytest.fixture
def sample_data(sample_items: list[ReadinessItem]) -> ReadinessData:
    """ReadinessData wrapper around sample_items."""
    return ReadinessData(
        items=sample_items,
        pilot_name="Test Pilot",
        target_launch_week=7,
        last_updated="2026-04-19",
    )


@pytest.fixture
def tmp_yaml_file(tmp_path: Path) -> Path:
    """Write a minimal valid readiness YAML to tmp_path and return the path."""
    payload = {
        "pilot_name": "Test Pilot",
        "target_launch_week": 7,
        "last_updated": "2026-04-19",
        "items": [
            {
                "id": "T001",
                "category": "Access & Contracts",
                "title": "BAA signed",
                "description": "desc",
                "workstream": "WS4",
                "owner": "Compliance",
                "status": "BLOCKED",
                "criticality": "CRITICAL",
                "due_week": 1,
                "notes": "",
                "blocker_reason": "pending legal",
            },
            {
                "id": "T002",
                "category": "Test Readiness",
                "title": "Golden set",
                "description": "desc",
                "workstream": "WS5",
                "owner": "QA",
                "status": "DONE",
                "criticality": "HIGH",
                "due_week": 3,
                "notes": "",
                "blocker_reason": "",
            },
        ],
    }
    path = tmp_path / "readiness.yaml"
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return path
