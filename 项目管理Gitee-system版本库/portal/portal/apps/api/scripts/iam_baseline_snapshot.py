"""Export an IAM/resource baseline for the multi-tenant migration.

The output is intentionally a plain JSON document so it can be compared before
and after the Alembic 0008-0012 rollout without depending on application code.
Run this inside the portal-api container so DATABASE_URL is available.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import asyncpg


def _dsn() -> str:
    value = os.getenv("DATABASE_URL", "").strip()
    if not value:
        raise SystemExit("DATABASE_URL is not configured")
    return value.replace("postgresql+asyncpg://", "postgresql://", 1)


def _json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"unsupported JSON value: {type(value).__name__}")


async def _rows(conn: asyncpg.Connection, sql: str) -> list[dict[str, Any]]:
    return [dict(row) for row in await conn.fetch(sql)]


async def export_snapshot(output: Path) -> None:
    conn = await asyncpg.connect(_dsn())
    try:
        snapshot: dict[str, Any] = {
            "alembic_versions": await _rows(
                conn, "SELECT version_num FROM alembic_version ORDER BY version_num"
            ),
            "iam_users": await _rows(
                conn,
                """
                SELECT id, username, display_name, email, user_type, status,
                       legacy_user_id, is_platform_admin, created_at, updated_at
                  FROM iam_user
                 WHERE deleted_at IS NULL
                 ORDER BY id
                """,
            ),
            "iam_memberships": await _rows(
                conn,
                """
                SELECT id, tenant_id, user_id, is_default, perm_version, status,
                       source, joined_at, left_at
                  FROM iam_user_tenant
                 WHERE deleted_at IS NULL
                 ORDER BY tenant_id, user_id
                """,
            ),
            "iam_roles": await _rows(
                conn,
                """
                SELECT id, tenant_id, role_code, role_name, legacy_role_id,
                       role_type, scope_level, is_system, is_assignable, status
                  FROM iam_role
                 WHERE deleted_at IS NULL
                 ORDER BY tenant_id, id
                """,
            ),
            "iam_user_roles": await _rows(
                conn,
                """
                SELECT id, tenant_id, user_id, role_id, grant_source, status,
                       effective_from, effective_to
                  FROM iam_user_role
                 WHERE deleted_at IS NULL
                 ORDER BY tenant_id, user_id, role_id
                """,
            ),
            "iam_role_permissions": await _rows(
                conn,
                """
                SELECT rp.id, rp.tenant_id, rp.role_id, p.code,
                       rp.effect, rp.created_at
                  FROM iam_role_permission rp
                  JOIN iam_permission p ON p.id = rp.permission_id
                 WHERE rp.deleted_at IS NULL
                 ORDER BY rp.tenant_id, rp.role_id, p.code
                """,
            ),
            "legacy_users": await _rows(
                conn,
                """
                SELECT id, username, display_name, email, enabled,
                       created_at, updated_at
                  FROM users
                 ORDER BY id
                """,
            ),
            "legacy_roles": await _rows(
                conn,
                """
                SELECT id, name, description, is_system, created_at
                  FROM roles
                 ORDER BY id
                """,
            ),
            "legacy_user_roles": await _rows(
                conn,
                """
                SELECT user_id, role_id
                  FROM user_roles
                 ORDER BY user_id, role_id
                """,
            ),
            "apps": await _rows(
                conn,
                """
                SELECT id, name, url, category, open_mode, sort_order, enabled,
                       created_at, updated_at
                  FROM apps
                 ORDER BY id
                """,
            ),
            "vms": await _rows(
                conn,
                """
                SELECT id, name, ip, port, enabled, sort_order,
                       created_at, updated_at
                  FROM vms
                 ORDER BY id
                """,
            ),
            "app_roles": await _rows(
                conn,
                "SELECT app_id, role_id FROM app_roles ORDER BY app_id, role_id",
            ),
            "vm_roles": await _rows(
                conn,
                "SELECT vm_id, role_id FROM vm_roles ORDER BY vm_id, role_id",
            ),
            "notifications": await _rows(
                conn,
                """
                SELECT username, id, title, created_at, read_at, acknowledged_at
                  FROM notifications
                 ORDER BY username, id
                """,
            ),
        }

        # Reproduce the current legacy visibility algorithm for P3 comparison.
        users = snapshot["iam_users"]
        apps = snapshot["apps"]
        vms = snapshot["vms"]
        app_roles: dict[int, set[int]] = {}
        vm_roles: dict[int, set[int]] = {}
        for row in snapshot["app_roles"]:
            app_roles.setdefault(int(row["app_id"]), set()).add(int(row["role_id"]))
        for row in snapshot["vm_roles"]:
            vm_roles.setdefault(int(row["vm_id"]), set()).add(int(row["role_id"]))

        user_roles: dict[int, set[int]] = {}
        for row in snapshot["legacy_user_roles"]:
            user_roles.setdefault(int(row["user_id"]), set()).add(int(row["role_id"]))

        permissions_by_user: dict[int, set[str]] = {}
        for user in users:
            legacy_id = int(user["legacy_user_id"] or 0)
            role_ids = user_roles.get(legacy_id, set())
            codes = {
                str(row["code"])
                for row in snapshot["iam_role_permissions"]
                if int(row["role_id"])
                in {
                    int(iam_role["id"])
                    for iam_role in snapshot["iam_roles"]
                    if int(iam_role["legacy_role_id"] or 0) in role_ids
                }
                and row["effect"] != "deny"
            }
            permissions_by_user[int(user["id"])] = codes

        visible: list[dict[str, Any]] = []
        for user in users:
            legacy_id = int(user["legacy_user_id"] or 0)
            role_ids = user_roles.get(legacy_id, set())
            permissions = permissions_by_user.get(int(user["id"]), set())
            app_all = bool(
                "*" in permissions
                or "portal:app:read:all" in permissions
                or "portal:app:manage" in permissions
            )
            vm_all = bool(
                "*" in permissions
                or "portal:vm:read:all" in permissions
                or "portal:vm:manage" in permissions
            )
            visible.append(
                {
                    "iam_user_id": int(user["id"]),
                    "username": user["username"],
                    "permissions": sorted(permissions),
                    "visible_app_ids": [
                        int(app["id"])
                        for app in apps
                        if bool(app["enabled"])
                        and (
                            app_all
                            or bool(app_roles.get(int(app["id"]), set()) & role_ids)
                        )
                    ],
                    "visible_vm_ids": [
                        int(vm["id"])
                        for vm in vms
                        if bool(vm["enabled"])
                        and (
                            vm_all
                            or bool(vm_roles.get(int(vm["id"]), set()) & role_ids)
                        )
                    ],
                }
            )
        snapshot["visible_resources_by_user"] = visible
    finally:
        await conn.close()

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2, default=_json_default),
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    asyncio.run(export_snapshot(args.output))


if __name__ == "__main__":
    main()
