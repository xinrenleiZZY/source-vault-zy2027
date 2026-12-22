from __future__ import annotations

import os
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from feishu_api.app_registry import FeishuApp
from feishu_api.attendance import AttendanceApi
from feishu_api.client import FeishuClient

from .models import FeishuConnector, ScheduleApprover, utc_now


class ScheduleApproverSyncService:
    def __init__(self, session: Session, connector: FeishuConnector):
        self.session = session
        self.connector = connector
        secret = os.getenv(connector.secret_env)
        if not secret:
            raise ValueError(
                f"connector secret environment is missing: {connector.secret_env}"
            )
        app = FeishuApp(
            app_key=connector.connector_id,
            name=connector.connector_name,
            app_id=connector.app_id,
            secret_env=connector.secret_env,
            status="ACTIVE",
            capabilities=["attendance", "contact"],
        )
        self.client = FeishuClient(app)
        self.attendance = AttendanceApi(self.client)

    def sync(self) -> dict:
        groups = self.attendance.list_groups()
        leader_groups: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for group in groups:
            group_id = str(group.get("group_id") or "")
            detail = self.attendance.get_group(group_id)
            group_name = str(
                detail.get("group_name")
                or group.get("group_name")
                or group_id
            )
            for user_id in detail.get("group_leader_ids") or []:
                value = str(user_id or "").strip()
                if value:
                    leader_groups[value].append((group_id, group_name))

        names = self._resolve_names(list(leader_groups))
        existing = {
            item.user_id: item
            for item in self.session.scalars(
                select(ScheduleApprover).where(
                    ScheduleApprover.company_id == self.connector.company_id
                )
            ).all()
        }
        synced_at = utc_now()
        for user_id, groups_for_user in leader_groups.items():
            row = existing.get(user_id)
            if row is None:
                row = ScheduleApprover(
                    company_id=self.connector.company_id,
                    user_id=user_id,
                    user_name=names.get(user_id, user_id),
                )
                self.session.add(row)
                existing[user_id] = row
            row.user_name = names.get(user_id, row.user_name or user_id)
            row.group_ids = sorted({item[0] for item in groups_for_user})
            row.group_names = sorted({item[1] for item in groups_for_user})
            row.source_connector_id = self.connector.connector_id
            row.status = "ACTIVE"
            row.synced_at = synced_at
        for user_id, row in existing.items():
            if user_id not in leader_groups:
                row.status = "INACTIVE"
                row.is_selected = False
                row.synced_at = synced_at
        self.session.flush()
        return {
            "connector_id": self.connector.connector_id,
            "connector_name": self.connector.connector_name,
            "group_count": len(groups),
            "approver_count": len(leader_groups),
            "synced_at": synced_at,
            "approvers": [
                {
                    "user_id": user_id,
                    "user_name": names.get(user_id, user_id),
                    "group_ids": sorted({item[0] for item in values}),
                    "group_names": sorted({item[1] for item in values}),
                }
                for user_id, values in sorted(
                    leader_groups.items(),
                    key=lambda item: names.get(item[0], item[0]),
                )
            ],
        }

    def _resolve_names(self, user_ids: list[str]) -> dict[str, str]:
        names: dict[str, str] = {}
        for offset in range(0, len(user_ids), 10):
            payload = self.client.request(
                "POST",
                "/open-apis/contact/v3/users/basic_batch",
                query={"user_id_type": "user_id"},
                body={"user_ids": user_ids[offset : offset + 10]},
            )
            for user in (payload.get("data") or {}).get("users") or []:
                user_id = str(user.get("user_id") or "")
                if user_id:
                    names[user_id] = (
                        (user.get("i18n_name") or {}).get("zh_cn")
                        or user.get("name")
                        or user_id
                    )
        return names
