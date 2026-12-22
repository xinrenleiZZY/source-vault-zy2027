"""线程安全的 JSON 身份映射文件。"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


class JsonIdentityStore:
    def __init__(self, path: str) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"schema_version": "1.0", "identities": []}
        with self.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise RuntimeError("身份映射文件格式错误")
        if not isinstance(data.get("identities"), list):
            data["identities"] = []
        data.setdefault("schema_version", "1.0")
        return data

    def _save(self, data: dict[str, Any]) -> None:
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        with temp.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, self.path)

    def identities(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._load()["identities"])

    def get_employee(self, open_id: str) -> dict[str, Any] | None:
        with self._lock:
            for row in self._load()["identities"]:
                if row.get("open_id") == open_id:
                    return dict(row)
        return None

    def find_event(self, source_event_id: str) -> dict[str, Any] | None:
        if not source_event_id:
            return None
        with self._lock:
            for item in self._load()["identities"]:
                if item.get("source_event_id") == source_event_id:
                    return item
        return None

    def bind(self, identity: dict[str, Any]) -> tuple[dict[str, Any], str]:
        """保存身份；返回（记录，状态）。"""
        with self._lock:
            data = self._load()
            rows: list[dict[str, Any]] = data["identities"]
            app_id = identity["app_id"]
            open_id = identity["open_id"]
            name = identity["employee_name"]

            for row in rows:
                if (
                    row.get("app_id") == app_id
                    and row.get("open_id") == open_id
                ):
                    if row.get("employee_name") != name:
                        raise RuntimeError(
                            "该 open_id 已绑定其他员工，已阻止覆盖"
                        )
                    return row, "ALREADY_VERIFIED"

            if any(
                row.get("app_id") == app_id
                and row.get("employee_name") == name
                for row in rows
            ):
                identity = dict(identity)
                identity["status"] = "PENDING_REVIEW"

            data["identities"].append(identity)
            self._save(data)
            return identity, identity["status"]

    def import_open_ids(
        self,
        app_id: str,
        open_ids: list[str],
        chat_id: str = "",
        campaign_id: str = "",
        bot_name: str = "",
    ) -> dict[str, Any]:
        """登记尚未获取姓名的 open_id，不覆盖已有姓名。"""
        with self._lock:
            data = self._load()
            rows: list[dict[str, Any]] = data["identities"]
            existing = {
                str(row.get("open_id") or "")
                for row in rows
                if row.get("app_id") == app_id
            }
            added = 0
            for open_id in open_ids:
                if open_id in existing:
                    continue
                rows.append({
                    "open_id": open_id,
                    "employee_id": "",
                    "employee_name": "",
                    "template_name_text": "",
                    "chat_id": chat_id,
                    "campaign_id": campaign_id,
                    "app_id": app_id,
                    "bot_name": bot_name,
                    "source_event_id": "",
                    "name_lookup_source": "",
                    "verified_at": "",
                    "status": "PENDING_NAME",
                })
                existing.add(open_id)
                added += 1
            if added:
                self._save(data)
            return {
                "received": len(open_ids),
                "added": added,
                "existing": len(open_ids) - added,
            }

    def update_name(
        self,
        app_id: str,
        open_id: str,
        employee_name: str,
        lookup_source: str = "contact_basic_batch",
        raw_profile: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """把飞书返回的 i18n_name.zh_cn 写回身份记录。"""
        with self._lock:
            data = self._load()
            rows: list[dict[str, Any]] = data["identities"]
            target = next(
                (
                    row
                    for row in rows
                    if row.get("app_id") == app_id
                    and row.get("open_id") == open_id
                ),
                None,
            )
            if target is None:
                return None
            target["employee_name"] = employee_name
            target["template_name_text"] = employee_name
            target["name_lookup_source"] = lookup_source
            target["status"] = "VERIFIED"
            if raw_profile:
                target["employee_id"] = str(
                    raw_profile.get("employee_no")
                    or raw_profile.get("employee_id")
                    or target.get("employee_id")
                    or ""
                )
            if not target.get("verified_at"):
                target["verified_at"] = datetime.now(
                    timezone(timedelta(hours=8))
                ).isoformat(timespec="seconds")
            self._save(data)
            return dict(target)
