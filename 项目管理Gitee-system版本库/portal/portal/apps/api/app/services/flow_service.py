"""Portal integration with the internal flow-svc approval service."""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.iam.models import (
    IAMPermission,
    IAMRole,
    IAMRolePermission,
    IAMUser,
    IAMUserRole,
    IAMUserTenant,
)
from app.iam.service import Principal

FLOW_SERVICE_URL = (
    os.getenv("FLOW_SERVICE_URL", "http://portal-v1-flow:8000").rstrip("/")
)
FLOW_SERVICE_TOKEN = os.getenv("IAM_INTERNAL_TOKEN", "").strip()


class FlowServiceError(Exception):
    pass


def _request_json_sync(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    timeout: int = 15,
) -> Any:
    body = None
    if not FLOW_SERVICE_TOKEN:
        raise FlowServiceError("未配置 IAM_INTERNAL_TOKEN")
    headers = {
        "Accept": "application/json",
        "X-Internal-Token": FLOW_SERVICE_TOKEN,
    }
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(
        f"{FLOW_SERVICE_URL}{path}",
        data=body,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("detail") or raw
        except json.JSONDecodeError:
            detail = raw
        raise FlowServiceError(
            f"审批服务返回 HTTP {exc.code}: {str(detail)[:300]}"
        ) from exc
    except Exception as exc:
        raise FlowServiceError(f"审批服务不可用: {exc}") from exc
    try:
        return json.loads(raw) if raw else None
    except json.JSONDecodeError as exc:
        raise FlowServiceError("审批服务返回了非 JSON 响应") from exc


async def _request_json(
    method: str, path: str, payload: dict[str, Any] | None = None
) -> Any:
    return await asyncio.to_thread(_request_json_sync, method, path, payload)


async def permission_approvers(
    db: AsyncSession, tenant_id: int, exclude_user_id: int
) -> list[IAMUser]:
    rows = (
        await db.execute(
            select(IAMUser)
            .join(IAMUserTenant, IAMUserTenant.user_id == IAMUser.id)
            .join(IAMUserRole, IAMUserRole.user_id == IAMUser.id)
            .join(IAMRole, IAMRole.id == IAMUserRole.role_id)
            .join(
                IAMRolePermission,
                IAMRolePermission.role_id == IAMRole.id,
            )
            .join(
                IAMPermission,
                IAMPermission.id == IAMRolePermission.permission_id,
            )
            .where(
                IAMUserTenant.tenant_id == tenant_id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
                IAMUser.status == "active",
                IAMUser.deleted_at.is_(None),
                IAMUser.id != exclude_user_id,
                IAMUserRole.tenant_id == tenant_id,
                IAMUserRole.status == "active",
                IAMUserRole.deleted_at.is_(None),
                IAMRole.tenant_id == tenant_id,
                IAMRole.status == "enabled",
                IAMRole.deleted_at.is_(None),
                IAMRolePermission.tenant_id == tenant_id,
                IAMRolePermission.effect == "allow",
                IAMRolePermission.deleted_at.is_(None),
                IAMPermission.status == "enabled",
                IAMPermission.deleted_at.is_(None),
                or_(
                    IAMPermission.code == "iam:permission:assign",
                    IAMPermission.code == "*",
                ),
            )
            .order_by(IAMUser.id.asc())
        )
    ).scalars().unique().all()
    return list(rows)


async def select_permission_approver(
    db: AsyncSession, principal: Principal
) -> IAMUser | None:
    candidates = await permission_approvers(
        db, principal.tenant_id, principal.user_id
    )
    if not candidates:
        return None
    return secrets.choice(candidates)


async def submit_permission_import_approval(
    principal: Principal,
    approver: IAMUser,
    *,
    app_code: str,
    app_name: str,
    content: str,
    format: str,
    summary: dict[str, int],
) -> dict[str, Any]:
    title = f"权限点导入审批 · {app_name} ({app_code})"[:200]
    result = await _request_json(
        "POST",
        "/api/v1/flow/instances",
        {
            "template_code": "permission",
            "title": title,
            "applicant_id": str(principal.user_id),
            "applicant_name": principal.display_name or principal.username,
            "assignee_id": str(approver.id),
            "assignee_name": approver.display_name or approver.username,
            "form_data": {
                "action": "permission_import",
                "app_code": app_code,
                "app_name": app_name,
                "content": content,
                "format": format,
                "summary": summary,
                "tenant_id": principal.tenant_id,
                "requested_by": {
                    "user_id": principal.user_id,
                    "username": principal.username,
                    "display_name": principal.display_name,
                },
            },
        },
    )
    instance = (result or {}).get("instance") or {}
    task = (result or {}).get("task") or {}
    return {
        "instance_id": instance.get("id"),
        "task_id": task.get("id"),
        "assignee_id": task.get("assignee_id"),
        "assignee_name": task.get("assignee_name"),
        "title": title,
        "status": instance.get("status"),
    }


async def pending_permission_import_tasks(
    assignee_id: int | None = None,
) -> list[dict[str, Any]]:
    params = {"status": "pending", "limit": 300}
    if assignee_id is not None:
        params["assignee_id"] = str(assignee_id)
    query = urllib.parse.urlencode(params)
    tasks = await _request_json("GET", f"/api/v1/flow/tasks?{query}")
    output: list[dict[str, Any]] = []
    for task in tasks or []:
        if task.get("template_code") != "permission":
            continue
        detail = await _request_json(
            "GET", f"/api/v1/flow/instances/{task['instance_id']}"
        )
        instance = (detail or {}).get("instance") or {}
        form_data = instance.get("form_data") or {}
        if form_data.get("action") != "permission_import":
            continue
        output.append(
            {
                "task_id": task.get("id"),
                "instance_id": task.get("instance_id"),
                "title": task.get("title"),
                "applicant_id": task.get("applicant_id"),
                "applicant_name": task.get("applicant_name"),
                "created_at": task.get("created_at"),
                "app_code": form_data.get("app_code"),
                "app_name": form_data.get("app_name"),
                "content": form_data.get("content"),
                "format": form_data.get("format") or "auto",
                "summary": form_data.get("summary") or {},
            }
        )
    return output


async def act_on_permission_import_task(
    task_id: str,
    principal: Principal,
    *,
    approved: bool,
    comment: str | None,
) -> dict[str, Any]:
    return await _request_json(
        "POST",
        f"/api/v1/flow/tasks/{task_id}/actions",
        {
            "action": "approve" if approved else "reject",
            "actor_id": str(principal.user_id),
            "actor_name": principal.display_name or principal.username,
            "comment": comment,
            "override": True,
        },
    )


async def list_flow_tasks(
    *,
    assignee_id: int | None = None,
    actor_id: int | None = None,
    status_filter: str | None = "pending",
    limit: int = 300,
) -> list[dict[str, Any]]:
    query: dict[str, str] = {"limit": str(max(1, min(limit, 300)))}
    if assignee_id is not None:
        query["assignee_id"] = str(assignee_id)
    if actor_id is not None:
        query["actor_id"] = str(actor_id)
    if status_filter:
        query["status"] = status_filter
    result = await _request_json(
        "GET", f"/api/v1/flow/tasks?{urllib.parse.urlencode(query)}"
    )
    return list(result or [])


async def list_flow_instances(
    *,
    applicant_id: int | None = None,
    status_filter: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    query: dict[str, str] = {"limit": str(max(1, min(limit, 200)))}
    if applicant_id is not None:
        query["applicant_id"] = str(applicant_id)
    if status_filter:
        query["status"] = status_filter
    result = await _request_json(
        "GET", f"/api/v1/flow/instances?{urllib.parse.urlencode(query)}"
    )
    return list(result or [])


async def act_on_flow_task(
    task_id: str,
    principal: Principal,
    *,
    action: str,
    comment: str | None,
    override: bool = False,
) -> dict[str, Any]:
    return await _request_json(
        "POST",
        f"/api/v1/flow/tasks/{task_id}/actions",
        {
            "action": action,
            "actor_id": str(principal.user_id),
            "actor_name": principal.display_name or principal.username,
            "comment": comment,
            "override": override,
        },
    )


async def list_flow_templates() -> list[dict[str, Any]]:
    result = await _request_json("GET", "/api/v1/flow/templates")
    return list(result or [])
