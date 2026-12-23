from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "config" / "attendance-permissions.json"
PERMISSION_PATTERN = re.compile(r"attendance:[a-z0-9-]+:[a-z0-9-]+")


def _catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def test_attendance_permission_catalog_is_well_formed():
    catalog = _catalog()
    assert catalog["app_code"] == "attendance"
    permissions = catalog["permissions"]
    codes = [item["code"] for item in permissions]
    assert len(codes) == 35
    assert len(codes) == len(set(codes))

    for item in permissions:
        resource, action = item["code"].split(":")[1:]
        assert item["resource"] == resource
        assert item["action"] == action
        assert item["name"].strip()
        assert item["description"].strip()


def test_every_permission_used_by_service_is_registered():
    configured = {
        item["code"] for item in _catalog()["permissions"]
    }
    used: set[str] = set()
    for path in (ROOT / "src" / "hr_attendance_service").rglob("*.py"):
        used.update(PERMISSION_PATTERN.findall(path.read_text(encoding="utf-8")))

    assert used - configured == set()
    assert {
        "attendance:employee-attendance:read",
        "attendance:worktime:view",
        "attendance:worktime:run",
        "attendance:worktime:export",
        "attendance:settings:manage",
    }.issubset(configured)
