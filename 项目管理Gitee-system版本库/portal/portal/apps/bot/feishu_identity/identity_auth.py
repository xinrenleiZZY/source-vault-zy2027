"""身份认证申请、审批与有效期绑定。"""
from __future__ import annotations

import json
import os
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SHANGHAI = timezone(timedelta(hours=8))
VALIDITY_DAYS = {
    "1d": 1,
    "1w": 7,
    "1m": 30,
    "1y": 365,
}


def validity_label(value: str) -> str:
    return {
        "1d": "1天",
        "1w": "一周",
        "1m": "一个月",
        "1y": "一年",
    }.get(value, value)


def expires_at(value: str) -> str:
    days = VALIDITY_DAYS[value]
    return (datetime.now(SHANGHAI) + timedelta(days=days)).isoformat(
        timespec="seconds"
    )


class IdentityAuthStore:
    def __init__(self, path: str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.bootstrap_superadmin()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {
                "schema_version": "1.0",
                "requests": [],
                "bindings": [],
                "superadmin": None,
            }
        with self.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise RuntimeError("身份认证文件格式错误")
        data.setdefault("requests", [])
        data.setdefault("bindings", [])
        data.setdefault("superadmin", None)
        return data

    def _save(self, data: dict[str, Any]) -> None:
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        with temp.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, self.path)

    def create_request(self, record: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            data = self._load()
            request_id = (
                f"auth-{datetime.now(SHANGHAI):%Y%m%d%H%M%S}-"
                f"{secrets.token_hex(3)}"
            )
            row = {
                **record,
                "id": request_id,
                "status": "PENDING",
                "requested_at": datetime.now(SHANGHAI).isoformat(
                    timespec="seconds"
                ),
            }
            data["requests"].append(row)
            self._save(data)
            return dict(row)

    def bootstrap_superadmin(self) -> dict[str, Any] | None:
        with self._lock:
            data = self._load()
            existing = data.get("superadmin")
            if isinstance(existing, dict) and existing.get("open_id"):
                return dict(existing)
            candidates = [
                row for row in data["bindings"]
                if row.get("source") == "admin"
                and (
                    row.get("approved_by_open_id")
                    or row.get("open_id")
                )
            ]
            open_ids = {
                str(row.get("approved_by_open_id") or row.get("open_id"))
                for row in candidates
            }
            if len(open_ids) != 1:
                return None
            candidate = candidates[-1]
            superadmin = {
                "app_id": candidate["app_id"],
                "bot_name": candidate.get("bot_name") or "",
                "open_id": next(iter(open_ids)),
                "employee_name": candidate.get("employee_name") or "",
                "since": datetime.now(SHANGHAI).isoformat(timespec="seconds"),
                "permanent": True,
                "admin_scope_validity": "permanent",
                "admin_scope_expires_at": None,
            }
            data["superadmin"] = superadmin
            for binding in data["bindings"]:
                if (
                    binding.get("app_id") == superadmin["app_id"]
                    and binding.get("open_id") == superadmin["open_id"]
                ):
                    binding["validity"] = "permanent"
                    binding["expires_at"] = None
            self._save(data)
            return dict(superadmin)

    def list_requests(self, status: str = "") -> list[dict[str, Any]]:
        with self._lock:
            rows = list(self._load()["requests"])
        if status:
            rows = [
                row for row in rows
                if str(row.get("status") or "").upper() == status.upper()
            ]
        return rows

    def approve(
        self,
        request_id: str,
        approved_by_open_id: str,
        expires: str,
    ) -> dict[str, Any]:
        with self._lock:
            data = self._load()
            request = next(
                (
                    row for row in data["requests"]
                    if row.get("id") == request_id
                ),
                None,
            )
            if request is None:
                raise RuntimeError("身份认证申请不存在")
            if request.get("status") != "PENDING":
                raise RuntimeError("该身份认证申请不是待审核状态")
            now = datetime.now(SHANGHAI).isoformat(timespec="seconds")
            request["status"] = "APPROVED"
            request["approved_at"] = now
            request["approved_by_open_id"] = approved_by_open_id
            request["expires_at"] = expires
            request["scope"] = "all_bots"
            binding = {
                "app_id": request["app_id"],
                "bot_name": request["bot_name"],
                "open_id": request["open_id"],
                "union_id": request.get("union_id") or "",
                "user_identity": request.get("user_identity") or "",
                "employee_name": request.get("employee_name") or "",
                "validity": request["validity"],
                "approved_at": now,
                "expires_at": expires,
                "approved_by_open_id": approved_by_open_id,
                "source": "approval",
                "scope": "all_bots",
            }
            data["bindings"] = [
                row for row in data["bindings"]
                if not (
                    row.get("app_id") == binding["app_id"]
                    and row.get("open_id") == binding["open_id"]
                )
            ]
            data["bindings"].append(binding)
            self._save(data)
            return dict(request)

    def direct_register(self, record: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            data = self._load()
            request_id = (
                f"auth-admin-{datetime.now(SHANGHAI):%Y%m%d%H%M%S}-"
                f"{secrets.token_hex(3)}"
            )
            now = datetime.now(SHANGHAI).isoformat(timespec="seconds")
            row = {
                **record,
                "id": request_id,
                "status": "APPROVED",
                "requested_at": now,
                "approved_at": now,
            }
            data["requests"].append(row)
            data["bindings"] = [
                binding for binding in data["bindings"]
                if not (
                    binding.get("app_id") == row["app_id"]
                    and binding.get("open_id") == row["open_id"]
                )
            ]
            data["bindings"].append({
                "app_id": row["app_id"],
                "bot_name": row["bot_name"],
                "open_id": row["open_id"],
                "union_id": row.get("union_id") or "",
                "user_identity": row.get("user_identity") or "",
                "employee_name": row.get("employee_name") or "",
                "validity": row["validity"],
                "approved_at": now,
                "expires_at": row["expires_at"],
                "approved_by_open_id": row.get("approved_by_open_id") or "",
                "source": "admin",
                "scope": row.get("scope") or "selected_bot",
            })
            if not data.get("superadmin"):
                data["superadmin"] = {
                    "app_id": row["app_id"],
                    "bot_name": row.get("bot_name") or "",
                    "open_id": row.get("approved_by_open_id") or "",
                    "employee_name": row.get("employee_name") or "",
                    "since": now,
                    "permanent": True,
                    "admin_scope_validity": "permanent",
                    "admin_scope_expires_at": None,
                }
                for binding in data["bindings"]:
                    if (
                        binding.get("app_id") == row["app_id"]
                        and binding.get("open_id") == row["open_id"]
                    ):
                        binding["validity"] = "permanent"
                        binding["expires_at"] = None
            self._save(data)
            return dict(row)

    def list_bindings(self, active_only: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            rows = list(self._load()["bindings"])
        if active_only:
            now = datetime.now(SHANGHAI)
            rows = [
                row for row in rows
                if (
                    not row.get("expires_at")
                    or datetime.fromisoformat(str(row["expires_at"])) > now
                )
            ]
        return rows

    def get_superadmin(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._load().get("superadmin")
            return dict(row) if isinstance(row, dict) else None

    def is_superadmin_identity(self, app_id: str, open_id: str) -> bool:
        row = self.get_superadmin()
        return bool(
            row
            and row.get("app_id") == app_id
            and row.get("open_id") == open_id
        )

    def is_superadmin(self, app_id: str, open_id: str) -> bool:
        row = self.get_superadmin()
        if not (
            row
            and row.get("app_id") == app_id
            and row.get("open_id") == open_id
        ):
            return False
        expires = row.get("admin_scope_expires_at")
        return not expires or datetime.fromisoformat(str(expires)) > datetime.now(SHANGHAI)

    def set_admin_scope(
        self,
        app_id: str,
        open_id: str,
        validity: str,
        expires: str,
    ) -> dict[str, Any]:
        with self._lock:
            data = self._load()
            row = data.get("superadmin")
            if not (
                isinstance(row, dict)
                and row.get("app_id") == app_id
                and row.get("open_id") == open_id
            ):
                raise PermissionError("当前账号不是唯一超管")
            row["admin_scope_validity"] = validity
            row["admin_scope_expires_at"] = expires
            row["admin_scope_updated_at"] = datetime.now(SHANGHAI).isoformat(
                timespec="seconds"
            )
            self._save(data)
            return dict(row)

    def relocate_auto_grants(
        self,
        default_app_id: str,
        default_bot_name: str,
    ) -> int:
        """修正旧卡片把发送机器人 open_id 写到所选机器人下的记录。"""
        if not default_app_id:
            return 0
        changed = 0
        with self._lock:
            data = self._load()
            for key in ("requests", "bindings"):
                for row in data.get(key) or []:
                    original = dict(row)
                    if (
                        row.get("open_id")
                        and row.get("user_identity") == row.get("open_id")
                        and row.get("app_id") != default_app_id
                    ):
                        row["app_id"] = default_app_id
                        row["context_migrated_at"] = datetime.now(
                            SHANGHAI
                        ).isoformat(timespec="seconds")
                    row.setdefault("source_app_id", original.get("app_id"))
                    row.setdefault("source_bot_name", original.get("bot_name"))
                    row["bot_name"] = "全部机器人"
                    row["scope"] = "all_bots"
                    if row != original:
                        changed += 1
            if changed:
                self._save(data)
        return changed

    def get_active_binding(
        self,
        app_id: str,
        open_id: str,
        union_id: str = "",
    ) -> dict[str, Any] | None:
        now = datetime.now(SHANGHAI)
        with self._lock:
            rows = list(self._load()["bindings"])
        for row in rows:
            expires = row.get("expires_at")
            if expires and datetime.fromisoformat(str(expires)) <= now:
                continue
            same_open_id = (
                row.get("app_id") == app_id
                and row.get("open_id") == open_id
            )
            same_union = bool(
                union_id
                and row.get("union_id")
                and row.get("union_id") == union_id
            )
            if same_open_id or (
                row.get("scope") == "all_bots" and same_union
            ):
                return dict(row)
        return None
