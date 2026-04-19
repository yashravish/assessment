"""Tests for src/loader.py."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from src.loader import load_readiness
from src.models import Criticality, Status


DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "readiness.yaml"


def test_real_yaml_loads_30_items() -> None:
    data = load_readiness(str(DATA_FILE))
    assert len(data.items) == 30
    assert data.pilot_name
    assert data.target_launch_week == 7
    assert data.last_updated
    ids = {i.id for i in data.items}
    assert len(ids) == 30

    blocked = [i for i in data.items if i.status == Status.BLOCKED]
    assert len(blocked) >= 4
    assert all(i.blocker_reason.strip() for i in blocked)

    decisions = [i for i in data.items if i.notes.startswith("DECISION: ")]
    assert len(decisions) >= 3

    categories = {i.category for i in data.items}
    assert categories == {
        "Access & Contracts",
        "Design Artifacts",
        "Scope & Rules",
        "Technical Foundation",
        "Test Readiness",
        "Team & Process",
    }


def test_tmp_yaml_fixture_loads(tmp_yaml_file: Path) -> None:
    data = load_readiness(str(tmp_yaml_file))
    assert len(data.items) == 2
    assert data.items[0].status == Status.BLOCKED
    assert data.items[0].criticality == Criticality.CRITICAL


def test_missing_file_raises() -> None:
    with pytest.raises(FileNotFoundError):
        load_readiness("/nonexistent/path/to/readiness.yaml")


def test_malformed_yaml_raises(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("pilot_name: 'unterminated\nitems: [", encoding="utf-8")
    with pytest.raises(ValueError) as ei:
        load_readiness(str(bad))
    assert "parse YAML" in str(ei.value) or "YAML" in str(ei.value)


def _write(tmp_path: Path, payload: dict) -> Path:
    p = tmp_path / "readiness.yaml"
    p.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return p


def _base_payload() -> dict:
    return {
        "pilot_name": "Test Pilot",
        "target_launch_week": 7,
        "last_updated": "2026-04-19",
        "items": [
            {
                "id": "A1",
                "category": "Access & Contracts",
                "title": "Item A",
                "description": "desc",
                "workstream": "WS4",
                "owner": "Compliance",
                "status": "DONE",
                "criticality": "HIGH",
                "due_week": 2,
                "notes": "",
                "blocker_reason": "",
            }
        ],
    }


def test_missing_required_field_mentions_field_name(tmp_path: Path) -> None:
    payload = _base_payload()
    del payload["items"][0]["owner"]
    p = _write(tmp_path, payload)
    with pytest.raises(ValueError) as ei:
        load_readiness(str(p))
    assert "owner" in str(ei.value)


def test_missing_top_level_field_raises(tmp_path: Path) -> None:
    payload = _base_payload()
    del payload["pilot_name"]
    p = _write(tmp_path, payload)
    with pytest.raises(ValueError) as ei:
        load_readiness(str(p))
    assert "pilot_name" in str(ei.value)


def test_invalid_status_raises(tmp_path: Path) -> None:
    payload = _base_payload()
    payload["items"][0]["status"] = "DEFINITELY_NOT_A_STATUS"
    p = _write(tmp_path, payload)
    with pytest.raises(ValueError) as ei:
        load_readiness(str(p))
    assert "status" in str(ei.value).lower()


def test_invalid_criticality_raises(tmp_path: Path) -> None:
    payload = _base_payload()
    payload["items"][0]["criticality"] = "SUPER_DUPER"
    p = _write(tmp_path, payload)
    with pytest.raises(ValueError) as ei:
        load_readiness(str(p))
    assert "criticality" in str(ei.value).lower()


def test_blocked_without_reason_raises(tmp_path: Path) -> None:
    payload = _base_payload()
    payload["items"][0]["status"] = "BLOCKED"
    payload["items"][0]["blocker_reason"] = ""
    p = _write(tmp_path, payload)
    with pytest.raises(ValueError) as ei:
        load_readiness(str(p))
    assert "blocker_reason" in str(ei.value)


def test_duplicate_ids_raise(tmp_path: Path) -> None:
    payload = _base_payload()
    dup = dict(payload["items"][0])
    dup["title"] = "duplicate"
    payload["items"].append(dup)
    p = _write(tmp_path, payload)
    with pytest.raises(ValueError) as ei:
        load_readiness(str(p))
    assert "Duplicate" in str(ei.value) or "duplicate" in str(ei.value).lower()


def test_due_week_out_of_range_raises(tmp_path: Path) -> None:
    payload = _base_payload()
    payload["items"][0]["due_week"] = 0
    p = _write(tmp_path, payload)
    with pytest.raises(ValueError) as ei:
        load_readiness(str(p))
    assert "due_week" in str(ei.value)

    payload2 = _base_payload()
    payload2["items"][0]["due_week"] = 9
    p2 = tmp_path / "r2.yaml"
    p2.write_text(yaml.safe_dump(payload2, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError) as ei2:
        load_readiness(str(p2))
    assert "due_week" in str(ei2.value)
