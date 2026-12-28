"""平台前端自动重建时的维护状态。"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(os.getenv("JXSPACE_PROJECT_DIR", "/app/project"))
DATA_ROOT = Path(
    os.getenv("JXSPACE_DATA_DIR", PROJECT_ROOT / "jxspace-framework")
)
STATE_PATH = DATA_ROOT / "system-maintenance.json"
_LOCK = threading.RLock()
_STALE_SECONDS = 30 * 60


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _inactive() -> dict[str, Any]:
    return {
        "active": False,
        "message": "",
        "reason": "",
        "started_at": "",
        "updated_at": _now().isoformat(timespec="seconds"),
    }


def maintenance_state() -> dict[str, Any]:
    with _LOCK:
        if not STATE_PATH.is_file():
            return _inactive()
        try:
            payload = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return _inactive()
        if not isinstance(payload, dict) or not payload.get("active"):
            return _inactive()
        updated = str(payload.get("updated_at") or "")
        try:
            age = (_now() - datetime.fromisoformat(updated)).total_seconds()
        except ValueError:
            age = _STALE_SECONDS + 1
        if age > _STALE_SECONDS:
            return _inactive()
        return payload


def set_maintenance(
    active: bool,
    *,
    message: str = "",
    reason: str = "",
) -> dict[str, Any]:
    with _LOCK:
        if not active:
            payload = _inactive()
        else:
            existing = maintenance_state()
            now = _now().isoformat(timespec="seconds")
            payload = {
                "active": True,
                "message": message or "系统正在重建页面，请稍候…",
                "reason": reason,
                "started_at": existing.get("started_at") or now,
                "updated_at": now,
            }
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        temp = STATE_PATH.with_suffix(".json.tmp")
        temp.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temp.replace(STATE_PATH)
        return payload
