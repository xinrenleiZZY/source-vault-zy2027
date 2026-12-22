"""Verify 0008-0012 against the pre-migration visibility snapshot."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any

import asyncpg


def _dsn() -> str:
    value = os.getenv("DATABASE_URL", "").strip()
    if not value:
        raise SystemExit("DATABASE_URL is not configured")
    return value.replace("postgresql+asyncpg://", "postgresql://", 1)


async def verify(
    snapshot_path: Path,
    tenant_id: int,
    allowed_app_adds: set[tuple[str, int]],
) -> dict[str, Any]:
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    old = {
        item["username"]: item
        for item in snapshot.get("visible_resources_by_user", [])
    }
    conn = await asyncpg.connect(_dsn())
    try:
        users = await conn.fetch(
            """
            SELECT iu.id, iu.username
              FROM iam_user iu
              JOIN iam_user_tenant ut ON ut.user_id = iu.id
             WHERE iu.deleted_at IS NULL
               AND ut.tenant_id = $1
               AND ut.deleted_at IS NULL
             ORDER BY iu.id
            """,
            tenant_id,
        )
        role_rows = await conn.fetch(
            """
            SELECT user_id, role_id
              FROM iam_user_role
             WHERE tenant_id = $1
               AND status = 'active'
               AND deleted_at IS NULL
            """,
            tenant_id,
        )
        edges = await conn.fetch(
            """
            SELECT role_id, inherits_role_id
              FROM iam_role_inherit
             WHERE tenant_id = $1
               AND include_permissions
               AND deleted_at IS NULL
            """,
            tenant_id,
        )
        permission_rows = await conn.fetch(
            """
            SELECT rp.role_id, p.code, rp.effect
              FROM iam_role_permission rp
              JOIN iam_permission p ON p.id = rp.permission_id
             WHERE rp.tenant_id = $1
               AND rp.deleted_at IS NULL
               AND p.deleted_at IS NULL
            """,
            tenant_id,
        )
        grant_rows = await conn.fetch(
            """
            SELECT role_id, resource_type, resource_id, effect
              FROM iam_resource_grant
             WHERE tenant_id = $1
               AND deleted_at IS NULL
            """,
            tenant_id,
        )
        app_ids = {
            int(row["id"])
            for row in await conn.fetch(
                "SELECT id FROM apps WHERE tenant_id = $1 AND enabled",
                tenant_id,
            )
        }
        vm_ids = {
            int(row["id"])
            for row in await conn.fetch(
                "SELECT id FROM vms WHERE tenant_id = $1 AND enabled",
                tenant_id,
            )
        }
        alembic = (
            await conn.fetchval("SELECT version_num FROM alembic_version")
        )
    finally:
        await conn.close()

    direct_roles: dict[int, set[int]] = defaultdict(set)
    for row in role_rows:
        direct_roles[int(row["user_id"])].add(int(row["role_id"]))
    parent_map: dict[int, set[int]] = defaultdict(set)
    for row in edges:
        parent_map[int(row["role_id"])].add(int(row["inherits_role_id"]))
    permissions: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for row in permission_rows:
        permissions[int(row["role_id"])].append(
            (str(row["code"]), str(row["effect"]))
        )
    grants: dict[int, list[tuple[str, int, str]]] = defaultdict(list)
    for row in grant_rows:
        grants[int(row["role_id"])].append(
            (
                str(row["resource_type"]),
                int(row["resource_id"]),
                str(row["effect"]),
            )
        )

    current: dict[str, dict[str, Any]] = {}
    differences: list[dict[str, Any]] = []
    expected_differences: list[dict[str, Any]] = []
    for user in users:
        user_id = int(user["id"])
        username = str(user["username"])
        effective_roles = set(direct_roles[user_id])
        while True:
            before = len(effective_roles)
            for role_id in tuple(effective_roles):
                effective_roles.update(parent_map.get(role_id, set()))
            if len(effective_roles) == before:
                break
        allowed: set[str] = set()
        denied: set[str] = set()
        for role_id in effective_roles:
            for code, effect in permissions.get(role_id, []):
                (denied if effect == "deny" else allowed).add(code)
        allowed -= denied
        app_all = bool(
            "*" in allowed
            or "portal:app:read:all" in allowed
            or "portal:app:manage" in allowed
        )
        vm_all = bool(
            "*" in allowed
            or "portal:vm:read:all" in allowed
            or "portal:vm:manage" in allowed
        )
        allowed_apps: set[int] = set()
        allowed_vms: set[int] = set()
        denied_apps: set[int] = set()
        denied_vms: set[int] = set()
        for role_id in effective_roles:
            for resource_type, resource_id, effect in grants.get(role_id, []):
                if resource_type == "app":
                    (denied_apps if effect == "deny" else allowed_apps).add(resource_id)
                else:
                    (denied_vms if effect == "deny" else allowed_vms).add(resource_id)
        current_apps = (
            app_ids if app_all else (allowed_apps - denied_apps) & app_ids
        )
        current_vms = vm_ids if vm_all else (allowed_vms - denied_vms) & vm_ids
        current[username] = {
            "visible_app_ids": sorted(current_apps),
            "visible_vm_ids": sorted(current_vms),
        }
        old_item = old.get(username, {"visible_app_ids": [], "visible_vm_ids": []})
        old_apps = set(old_item.get("visible_app_ids", []))
        old_vms = set(old_item.get("visible_vm_ids", []))
        if old_apps != current_apps or old_vms != current_vms:
            item = {
                "username": username,
                "apps_added": sorted(current_apps - old_apps),
                "apps_removed": sorted(old_apps - current_apps),
                "vms_added": sorted(current_vms - old_vms),
                "vms_removed": sorted(old_vms - current_vms),
            }
            explicitly_allowed = (
                not item["apps_removed"]
                and not item["vms_added"]
                and not item["vms_removed"]
                and bool(item["apps_added"])
                and all(
                    (username, app_id) in allowed_app_adds
                    for app_id in item["apps_added"]
                )
            )
            (expected_differences if explicitly_allowed else differences).append(item)

    return {
        "alembic": alembic,
        "tenant_id": tenant_id,
        "users_compared": len(users),
        "difference_count": len(differences),
        "differences": differences,
        "expected_difference_count": len(expected_differences),
        "expected_differences": expected_differences,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--tenant-id", type=int, default=1)
    parser.add_argument(
        "--allow-added-app",
        action="append",
        default=[],
        help="Expected auto-baseline addition in username:app_id form",
    )
    args = parser.parse_args()
    allowed = set()
    for item in args.allow_added_app:
        username, raw_id = item.rsplit(":", 1)
        allowed.add((username, int(raw_id)))
    result = asyncio.run(verify(args.snapshot, args.tenant_id, allowed))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["difference_count"] == 0 else 2)


if __name__ == "__main__":
    main()
