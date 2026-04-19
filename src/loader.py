"""YAML loader for readiness data, with strict validation.

Loads a `ReadinessData` from a YAML file and validates every item. Any
structural or semantic error is raised as `ValueError` with a clear message
that names the offending item and field so operators can fix the YAML fast.
"""

from __future__ import annotations

import os
from typing import Any

import yaml

from .models import Criticality, ReadinessData, ReadinessItem, Status


_REQUIRED_ITEM_FIELDS: tuple[str, ...] = (
    "id",
    "category",
    "title",
    "description",
    "workstream",
    "owner",
    "status",
    "criticality",
    "due_week",
)

_REQUIRED_TOP_FIELDS: tuple[str, ...] = (
    "pilot_name",
    "target_launch_week",
    "last_updated",
    "items",
)


def _require(mapping: dict[str, Any], field: str, where: str) -> Any:
    if field not in mapping:
        raise ValueError(f"Missing required field '{field}' in {where}")
    return mapping[field]


def _parse_item(raw: dict[str, Any], index: int) -> ReadinessItem:
    where = f"item #{index} (id={raw.get('id', '?')})"
    for f in _REQUIRED_ITEM_FIELDS:
        if f not in raw:
            raise ValueError(f"Missing required field '{f}' in {where}")

    raw_status = raw["status"]
    try:
        status = Status(raw_status)
    except ValueError as e:
        valid = ", ".join(s.value for s in Status)
        raise ValueError(
            f"Invalid status '{raw_status}' in {where}. Valid: {valid}"
        ) from e

    raw_crit = raw["criticality"]
    try:
        criticality = Criticality(raw_crit)
    except ValueError as e:
        valid = ", ".join(c.value for c in Criticality)
        raise ValueError(
            f"Invalid criticality '{raw_crit}' in {where}. Valid: {valid}"
        ) from e

    raw_week = raw["due_week"]
    if not isinstance(raw_week, int) or isinstance(raw_week, bool):
        raise ValueError(
            f"due_week must be an int in {where}, got {type(raw_week).__name__}"
        )
    if not (1 <= raw_week <= 8):
        raise ValueError(
            f"due_week {raw_week} out of range 1-8 in {where}"
        )

    blocker_reason = raw.get("blocker_reason", "") or ""
    if status == Status.BLOCKED and not blocker_reason.strip():
        raise ValueError(
            f"BLOCKED item in {where} must have a non-empty blocker_reason"
        )

    return ReadinessItem(
        id=str(raw["id"]),
        category=str(raw["category"]),
        title=str(raw["title"]),
        description=str(raw["description"]),
        workstream=str(raw["workstream"]),
        owner=str(raw["owner"]),
        status=status,
        criticality=criticality,
        due_week=raw_week,
        notes=str(raw.get("notes", "") or ""),
        blocker_reason=str(blocker_reason),
    )


def load_readiness(path: str) -> ReadinessData:
    """Load and validate a readiness YAML file into a ReadinessData."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"Readiness YAML not found at: {path}")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
    except yaml.YAMLError as e:
        raise ValueError(f"Failed to parse YAML at {path}: {e}") from e

    if not isinstance(raw, dict):
        raise ValueError(
            f"Top-level YAML in {path} must be a mapping, got "
            f"{type(raw).__name__}"
        )

    for f in _REQUIRED_TOP_FIELDS:
        if f not in raw:
            raise ValueError(f"Missing required top-level field '{f}' in {path}")

    pilot_name = raw["pilot_name"]
    if not isinstance(pilot_name, str) or not pilot_name.strip():
        raise ValueError("pilot_name must be a non-empty string")

    target_launch_week = raw["target_launch_week"]
    if (
        not isinstance(target_launch_week, int)
        or isinstance(target_launch_week, bool)
    ):
        raise ValueError("target_launch_week must be an int")

    last_updated = raw["last_updated"]
    if not isinstance(last_updated, str) or not last_updated.strip():
        raise ValueError("last_updated must be a non-empty string")

    raw_items = raw["items"]
    if not isinstance(raw_items, list):
        raise ValueError("items must be a list")

    items: list[ReadinessItem] = []
    seen_ids: set[str] = set()
    for idx, raw_item in enumerate(raw_items, start=1):
        if not isinstance(raw_item, dict):
            raise ValueError(
                f"item #{idx} must be a mapping, got {type(raw_item).__name__}"
            )
        item = _parse_item(raw_item, idx)
        if item.id in seen_ids:
            raise ValueError(f"Duplicate item id '{item.id}'")
        seen_ids.add(item.id)
        items.append(item)

    return ReadinessData(
        items=items,
        pilot_name=pilot_name,
        target_launch_week=target_launch_week,
        last_updated=last_updated,
    )


__all__ = ["load_readiness"]
