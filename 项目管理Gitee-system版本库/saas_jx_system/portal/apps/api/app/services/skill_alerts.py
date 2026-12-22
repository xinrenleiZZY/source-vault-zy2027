"""Poll Skill runs and notify the responsible portal account."""
from __future__ import annotations

import asyncio
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select

from app.database import AsyncSessionLocal, set_tenant_context
from app.iam.models import IAMUser, IAMUserTenant
from app.models.feishu import FeishuBinding
from app.models.notification import Notification
from app.services.feishu import send_text_to_open_id
from app.services.notifications import now_ms, upsert_notification
from app.services.branding import get_brand_profile_async


logger = logging.getLogger("portal-api.skill-alerts")

ALERT_STATUSES = {"failed", "lost", "timeout", "cancelled"}
STATUS_LABELS = {
    "failed": "失败",
    "lost": "失联",
    "timeout": "超时",
    "cancelled": "已取消",
}

_service_client: httpx.AsyncClient | None = None
_service_token = ""
_service_token_exp = 0.0
_service_tenant_id: int | None = None


def _enabled() -> bool:
    return os.getenv("SKILL_ALERT_ENABLED", "true").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _float_env(name: str, default: float, minimum: float = 1.0) -> float:
    try:
        return max(minimum, float(os.getenv(name, str(default))))
    except ValueError:
        return default


def _portal_base() -> str:
    return os.getenv("PORTAL_INTERNAL_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def _skill_base() -> str:
    root = os.getenv("SKILL_CENTER_BASE_URL", "http://192.168.40.34:3002").rstrip("/")
    prefix = os.getenv(
        "SKILL_CENTER_API_PREFIX", "/skill-v2-backend/api/v2"
    ).strip()
    return f"{root}/{prefix.strip('/')}"


async def _client() -> httpx.AsyncClient:
    global _service_client
    if _service_client is None:
        _service_client = httpx.AsyncClient(
            base_url=_portal_base(),
            timeout=httpx.Timeout(20.0, connect=5.0),
            follow_redirects=False,
        )
    return _service_client


async def _service_access_token(force: bool = False) -> tuple[str, int]:
    global _service_token, _service_token_exp, _service_tenant_id

    if (
        not force
        and _service_token
        and _service_tenant_id is not None
        and time.monotonic() < _service_token_exp - 120
    ):
        return _service_token, _service_tenant_id

    client = await _client()
    if not force and _service_token and _service_tenant_id is not None:
        refreshed = await client.post("/api/v1/iam/auth/refresh")
        if refreshed.is_success:
            data = refreshed.json()
            token = str(data.get("access_token") or "")
            if token:
                _service_token = token
                _service_token_exp = time.monotonic() + int(
                    data.get("expires_in") or 1800
                )
                return _service_token, _service_tenant_id

    username = os.getenv("BOT_PORTAL_USERNAME", "").strip()
    password = os.getenv("BOT_PORTAL_PASSWORD", "")
    if not username or not password:
        raise RuntimeError("未配置 BOT_PORTAL_USERNAME / BOT_PORTAL_PASSWORD")

    login = await client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    login.raise_for_status()
    data = login.json()
    token = str(data.get("access_token") or "")
    expires_in = int(data.get("expires_in") or 1800)
    if not token and data.get("requires_tenant_selection"):
        tenants = list(data.get("tenants") or [])
        requested_id = os.getenv("BOT_PORTAL_TENANT_ID", "").strip()
        requested_code = os.getenv("BOT_PORTAL_TENANT_CODE", "").strip()
        selected = next(
            (
                item
                for item in tenants
                if requested_id
                and str(item.get("tenant_id")) == requested_id
            ),
            None,
        )
        if selected is None and requested_code:
            selected = next(
                (
                    item
                    for item in tenants
                    if str(item.get("tenant_code")) == requested_code
                ),
                None,
            )
        if selected is None:
            selected = next(
                (item for item in tenants if item.get("is_default")),
                tenants[0] if tenants else None,
            )
        if selected is None or not data.get("tenant_ticket"):
            raise RuntimeError("Skill 通知服务账号没有可用租户")
        selected_response = await client.post(
            "/api/auth/select-tenant",
            params={
                "ticket": data["tenant_ticket"],
                "tenant_id": int(selected["tenant_id"]),
            },
        )
        selected_response.raise_for_status()
        selected_data = selected_response.json()
        token = str(selected_data.get("access_token") or "")
        expires_in = int(selected_data.get("expires_in") or 1800)
    if not token:
        raise RuntimeError("Skill 通知服务账号登录未返回 access_token")

    me = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    me.raise_for_status()
    tenant_id = int(me.json().get("tenant_id") or 0)
    if tenant_id <= 0:
        raise RuntimeError("Skill 通知服务账号缺少租户上下文")

    _service_token = token
    _service_token_exp = time.monotonic() + expires_in
    _service_tenant_id = tenant_id
    return token, tenant_id


async def _skill_json(path: str) -> dict[str, Any]:
    token, _ = await _service_access_token()
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(20.0, connect=5.0)
    ) as client:
        response = await client.get(
            f"{_skill_base()}/{path.lstrip('/')}",
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {token}",
            },
        )
        if response.status_code == 401:
            token, _ = await _service_access_token(force=True)
            response = await client.get(
                f"{_skill_base()}/{path.lstrip('/')}",
                headers={
                    "Accept": "application/json",
                    "Authorization": f"Bearer {token}",
                },
            )
        response.raise_for_status()
        return response.json()


def _run_time(run: dict[str, Any]) -> datetime:
    value = run.get("finished_at") or run.get("started_at") or run.get("created_at")
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except ValueError:
            pass
    return datetime.min.replace(tzinfo=timezone.utc)


def _local_ip(run: dict[str, Any]) -> str:
    snapshot = run.get("trigger_snapshot") or {}
    upstream = snapshot.get("upstream") or {}
    queue_trigger = upstream.get("queue_trigger") or {}
    return str(
        snapshot.get("local_ip")
        or queue_trigger.get("local_ip")
        or run.get("trigger_local_ip")
        or ""
    ).strip()


def _operator(run: dict[str, Any]) -> str:
    snapshot = run.get("trigger_snapshot") or {}
    upstream = snapshot.get("upstream") or {}
    queue_trigger = upstream.get("queue_trigger") or {}
    return str(
        queue_trigger.get("operator") or snapshot.get("operator") or ""
    ).strip()


def _result_code(run: dict[str, Any]) -> str:
    return str(
        run.get("code")
        or run.get("error_code")
        or run.get("result_code")
        or run.get("exit_code")
        or ""
    ).strip()


def _public_link(path: str) -> str:
    base = (
        os.getenv("PORTAL_PUBLIC_BASE_URL", "").strip()
        or os.getenv("PORTAL_PUBLIC_BASE", "").strip()
    ).rstrip("/")
    return f"{base}{path}" if base else path


async def check_skill_alerts_once() -> int:
    _, tenant_id = await _service_access_token()
    skill_payload = await _skill_json("skills")
    run_payload = await _skill_json("runs?limit=200&offset=0")
    skills = list(skill_payload.get("skills") or skill_payload.get("items") or [])
    runs = list(run_payload.get("runs") or [])
    if not skills or not runs:
        return 0

    skill_map: dict[str, dict[str, Any]] = {}
    for skill in skills:
        for key in (skill.get("instance_id"), skill.get("id")):
            if key is not None:
                skill_map[str(key)] = skill

    latest_by_skill: dict[str, dict[str, Any]] = {}
    for run in sorted(runs, key=_run_time, reverse=True):
        key = str(
            run.get("instance_id")
            or run.get("skill_instance_id")
            or run.get("skill_id")
            or run.get("skill_name")
            or ""
        )
        if key and key not in latest_by_skill:
            latest_by_skill[key] = run

    max_age = timedelta(
        hours=_float_env("SKILL_ALERT_MAX_AGE_HOURS", 24.0, 0.1)
    )
    cutoff = datetime.now(timezone.utc) - max_age
    created = 0

    async with AsyncSessionLocal() as db:
        await set_tenant_context(db, tenant_id)
        for key, run in latest_by_skill.items():
            status = str(run.get("status") or "")
            if status not in ALERT_STATUSES or _run_time(run) < cutoff:
                continue
            run_id = run.get("id")
            if run_id is None:
                continue
            skill = skill_map.get(key, {})
            developer_username = str(skill.get("developer_username") or "").strip()
            recipient_username = developer_username or _operator(run)
            if not recipient_username:
                continue

            iam_user = (
                await db.execute(
                    select(IAMUser).where(
                        IAMUser.username == recipient_username,
                        IAMUser.deleted_at.is_(None),
                        IAMUser.status == "active",
                    )
                )
            ).scalar_one_or_none()
            if iam_user is None:
                logger.warning(
                    "Skill alert recipient not found: username=%s run=%s",
                    recipient_username,
                    run.get("run_no"),
                )
                continue
            membership = (
                await db.execute(
                    select(IAMUserTenant).where(
                        IAMUserTenant.user_id == iam_user.id,
                        IAMUserTenant.tenant_id == tenant_id,
                        IAMUserTenant.deleted_at.is_(None),
                        IAMUserTenant.status == "active",
                    )
                )
            ).scalar_one_or_none()
            if membership is None:
                continue

            notification_id = f"skill-run-alert-{run_id}"
            exists = (
                await db.execute(
                    select(Notification.id).where(
                        Notification.tenant_id == tenant_id,
                        Notification.username == recipient_username,
                        Notification.id == notification_id,
                    )
                )
            ).scalar_one_or_none()
            if exists:
                continue

            skill_name = (
                skill.get("instance_name")
                or skill.get("skill_name")
                or run.get("skill_name")
                or "未命名 Skill"
            )
            status_label = STATUS_LABELS[status]
            result_code = _result_code(run) or "—"
            source = _local_ip(run) or "未知来源"
            operator = _operator(run) or "—"
            message = (
                run.get("msg")
                or run.get("error_summary")
                or run.get("error_msg")
                or run.get("result_message")
                or ""
            )
            href = (
                "/app-center/skill-center/logs?tab=runs"
                f"&run={int(run_id)}"
            )
            description = (
                f"Skill：{skill_name}\n"
                f"运行编号：{run.get('run_no') or run_id}\n"
                f"状态：{status_label}\n"
                f"结果码：{result_code}\n"
                f"触发来源：{source}\n"
                f"触发人：{operator}"
            )
            if message:
                description += f"\n结果信息：{message}"

            await upsert_notification(
                db,
                tenant_id,
                recipient_username,
                {
                    "id": notification_id,
                    "type": "warning" if status == "cancelled" else "error",
                    "title": f"Skill 运行{status_label}：{skill_name}",
                    "description": description,
                    "href": href,
                    "createdAt": now_ms(),
                },
                reset_state=True,
            )
            await db.commit()
            created += 1

            if iam_user.legacy_user_id:
                binding = (
                    await db.execute(
                        select(FeishuBinding).where(
                            FeishuBinding.user_id == iam_user.legacy_user_id
                        )
                    )
                ).scalar_one_or_none()
                if binding is not None and binding.open_id:
                    brand = await get_brand_profile_async()
                    feishu_text = (
                        f"【{brand.messaging.notification_prefix}】Skill「{skill_name}」运行{status_label}\n"
                        f"运行编号：{run.get('run_no') or run_id}\n"
                        f"结果码：{result_code}\n"
                        f"触发来源：{source}\n"
                        f"详情：{_public_link(href)}"
                    )
                    result = await send_text_to_open_id(
                        binding.open_id, feishu_text
                    )
                    if not result.ok:
                        logger.warning(
                            "Skill alert Feishu send failed: user=%s run=%s message=%s",
                            recipient_username,
                            run.get("run_no"),
                            result.message,
                        )
    return created


async def skill_alert_monitor() -> None:
    if not _enabled():
        logger.info("Skill alert monitor disabled")
        return
    interval = _float_env("SKILL_ALERT_POLL_SECONDS", 60.0, 15.0)
    await asyncio.sleep(min(10.0, interval))
    while True:
        try:
            from redis.asyncio import from_url

            redis = from_url(
                os.getenv("REDIS_URL", "redis://redis:6379/0"),
                decode_responses=True,
            )
            acquired = False
            try:
                acquired = bool(
                    await redis.set(
                        "portal:skill-alert:leader",
                        str(os.getpid()),
                        nx=True,
                        ex=max(15, int(interval)),
                    )
                )
                if acquired:
                    created = await check_skill_alerts_once()
                    if created:
                        logger.info("Created %d Skill run notifications", created)
            finally:
                await redis.aclose()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Skill alert monitor failed: %s", exc)
        await asyncio.sleep(interval)
