"""Read-only and launch-only gateway for the HZX Skill management center.

The portal never exposes a shared service account to the browser. Requests are
authenticated by portal-api and the current portal JWT is forwarded to the
Skill center as a Bearer credential. The allowlist intentionally excludes all
configuration, version, cancel, and rerun endpoints.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any, Callable

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, Field

from app.iam.service import permission_matches
from app.models.user import User
from app.security import get_current_user, oauth2_scheme


logger = logging.getLogger("portal-api.skill-center")
router = APIRouter(prefix="/api/v2/skill-center", tags=["skill-center"])


def _skill_center_base() -> str:
    return os.getenv("SKILL_CENTER_BASE_URL", "http://192.168.40.34:3002").rstrip("/")


def _skill_center_prefix() -> str:
    prefix = os.getenv(
        "SKILL_CENTER_API_PREFIX", "/skill-v2-backend/api/v2"
    ).strip()
    return f"/{prefix.strip('/')}" if prefix else ""


def _timeout() -> httpx.Timeout:
    try:
        total = float(os.getenv("SKILL_CENTER_TIMEOUT", "20"))
    except ValueError:
        total = 20.0
    return httpx.Timeout(total, connect=min(5.0, total))


def _permission_dependency(*codes: str) -> Callable[..., Any]:
    async def dependency(
        current_user: User = Depends(get_current_user),
        token: str | None = Depends(oauth2_scheme),
    ) -> str:
        if not token:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "无效的认证凭据，请重新登录",
                headers={"WWW-Authenticate": "Bearer"},
            )
        permissions = getattr(current_user, "iam_permissions", frozenset()) or frozenset()
        if not any(
            permission_matches(permission, code)
            for permission in permissions
            for code in codes
        ):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"权限不足：需要 {' 或 '.join(codes)}",
            )
        return token

    return dependency


async def _forward(
    request: Request,
    token: str,
    path: str,
    *,
    method: str = "GET",
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> Response:
    query = request.url.query
    target = f"{_skill_center_base()}{_skill_center_prefix()}/{path.lstrip('/')}"
    if query:
        target = f"{target}?{query}"

    forwarded_headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}",
        **(headers or {}),
    }
    for source, target_header in (
        ("idempotency-key", "Idempotency-Key"),
        ("x-hzx-task-id", "X-HZX-Task-Id"),
        ("x-request-id", "X-Request-Id"),
    ):
        value = request.headers.get(source)
        if value:
            forwarded_headers[target_header] = value

    try:
        async with httpx.AsyncClient(
            timeout=_timeout(), follow_redirects=False
        ) as client:
            upstream = await client.request(
                method,
                target,
                content=content,
                headers=forwarded_headers,
            )
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT,
            "Skill 管理中心响应超时",
        ) from exc
    except httpx.HTTPError as exc:
        logger.warning("Skill center request failed: %s %s: %s", method, target, exc)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Skill 管理中心暂时不可用",
        ) from exc

    if upstream.status_code == status.HTTP_401_UNAUTHORIZED:
        # Do not propagate this as a portal 401: the portal session is valid,
        # but the Skill center rejected the delegated portal JWT.
        logger.warning(
            "Skill center rejected delegated JWT: path=%s request_id=%s",
            target,
            request.headers.get("x-request-id", ""),
        )
        return Response(
            content=(
                '{"detail":"Skill 管理中心拒绝了当前门户 JWT，请检查 Bearer 验签配置"}'
            ),
            status_code=status.HTTP_502_BAD_GATEWAY,
            media_type="application/json",
        )

    response_headers: dict[str, str] = {}
    if retry_after := upstream.headers.get("retry-after"):
        response_headers["Retry-After"] = retry_after
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "application/json").split(
            ";", 1
        )[0],
        headers=response_headers,
    )


class SkillLaunchRequest(BaseModel):
    """Portal launch payload: an existing profile only, no operator field."""

    profile_id: str = Field(min_length=1, max_length=100)


@router.get("/dashboard")
async def dashboard(
    request: Request,
    token: str = Depends(
        _permission_dependency("hzx_skill:overview:read", "hzx_skill:skill:read")
    ),
) -> Response:
    return await _forward(request, token, "dashboard")


@router.get("/skills")
async def skills(
    request: Request,
    token: str = Depends(_permission_dependency("hzx_skill:skill:read")),
) -> Response:
    return await _forward(request, token, "skills")


@router.get("/departments")
async def departments(
    request: Request,
    token: str = Depends(
        _permission_dependency(
            "hzx_skill:department:read",
            "hzx_skill:skill:read",
        )
    ),
) -> Response:
    return await _forward(request, token, "departments")


@router.get("/skills/{instance_id}/run-profiles")
async def run_profiles(
    instance_id: int,
    request: Request,
    token: str = Depends(_permission_dependency("hzx_skill:skill:read")),
) -> Response:
    return await _forward(
        request, token, f"skills/{instance_id}/run-profiles"
    )


@router.post("/skills/{instance_id}/runs")
async def launch_skill(
    instance_id: int,
    payload: SkillLaunchRequest,
    request: Request,
    token: str = Depends(_permission_dependency("hzx_skill:skill:execute")),
) -> Response:
    # trigger_snapshot is deliberately constructed server-side. In particular,
    # no caller-provided operator is accepted; the Skill center must derive the
    # trigger identity from the delegated JWT.
    upstream_payload = {
        "input": {},
        "profile_id": payload.profile_id,
        "trigger_type": 1,
        "trigger_snapshot": {
            "source": "page",
            "action": "manual-run",
        },
    }
    return await _forward(
        request,
        token,
        f"skills/{instance_id}/runs",
        method="POST",
        content=(
            json.dumps(
                upstream_payload, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
        ),
        headers={"Content-Type": "application/json"},
    )


@router.get("/runs")
async def runs(
    request: Request,
    token: str = Depends(_permission_dependency("hzx_skill:run_history:read")),
) -> Response:
    return await _forward(request, token, "runs")


@router.get("/runs/{run_id}")
async def run_detail(
    run_id: int,
    request: Request,
    token: str = Depends(_permission_dependency("hzx_skill:run_history:read")),
) -> Response:
    return await _forward(request, token, f"runs/{run_id}")


@router.get("/change-history")
async def change_history(
    request: Request,
    token: str = Depends(
        _permission_dependency("hzx_skill:change_history:read")
    ),
) -> Response:
    return await _forward(request, token, "change-history")


@router.get("/skills/{instance_id}/history")
async def skill_change_history(
    instance_id: int,
    request: Request,
    token: str = Depends(
        _permission_dependency("hzx_skill:change_history:read")
    ),
) -> Response:
    return await _forward(request, token, f"skills/{instance_id}/history")
