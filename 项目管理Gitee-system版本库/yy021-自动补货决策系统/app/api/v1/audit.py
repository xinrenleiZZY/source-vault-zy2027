"""审计日志查询、页面访问上报与小汇调用审计代理。"""

from __future__ import annotations

import asyncio
import csv
import io
import json
from datetime import date, datetime, time as dt_time, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.models.audit import AuditOperationLog, AuditVisitorLog
from app.security import access_token_from_request
from app.services import audit_service

router = APIRouter()

MAX_AUDIT_RANGE_DAYS = 180
MAX_XIAOHUI_SCAN_ROWS = 5_000
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


class PageViewPayload(BaseModel):
    path: str = Field(min_length=1, max_length=300)


def _result_label(value: str | None) -> str:
    return {
        "success": "成功", "submitted": "已提交", "failed": "失败",
        "denied": "无权限", "cancelled": "已取消", "interrupted": "已中断",
    }.get(value or "", value or "-")


def _iso(value: datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value else None


def _resolve_time_range(
    days: int | None,
    start_date: date | None,
    end_date: date | None,
) -> tuple[datetime, datetime, date, date, bool]:
    """统一解析审计时间范围；自定义区间按自然日闭区间处理。"""
    if bool(start_date) != bool(end_date):
        raise HTTPException(status_code=400, detail="开始日期和结束日期需同时选择")
    if start_date and end_date:
        if start_date > end_date:
            raise HTTPException(status_code=400, detail="开始日期不能晚于结束日期")
        span = (end_date - start_date).days + 1
        if span > MAX_AUDIT_RANGE_DAYS:
            raise HTTPException(
                status_code=400,
                detail=f"时间范围最多选择 {MAX_AUDIT_RANGE_DAYS} 天",
            )
        start_at = datetime.combine(start_date, dt_time.min)
        end_at = datetime.combine(end_date + timedelta(days=1), dt_time.min)
        return start_at, end_at, start_date, end_date, True

    selected_days = days or 30
    today = date.today()
    resolved_start = today - timedelta(days=selected_days - 1)
    start_at = datetime.combine(resolved_start, dt_time.min)
    end_at = datetime.combine(today + timedelta(days=1), dt_time.min)
    return start_at, end_at, resolved_start, today, False


def _range_description(
    days: int | None,
    start_date: date | None,
    end_date: date | None,
) -> str:
    _, _, resolved_start, resolved_end, custom = _resolve_time_range(
        days, start_date, end_date,
    )
    if custom:
        return f"{resolved_start.isoformat()} ~ {resolved_end.isoformat()}"
    return f"最近{(resolved_end - resolved_start).days + 1}天"


def _event_local_datetime(value: object) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
    return parsed


def _event_local_date(value: object) -> date | None:
    parsed = _event_local_datetime(value)
    return parsed.date() if parsed else None


def _record_audit_view(
    request: Request, action: str, description: str,
) -> None:
    audit_service.record_operation_event(
        request,
        {
            "module_code": "audit", "module_name": "审计日志",
            "action_code": action, "action_name": "查看审计日志",
            "description": description, "resource_type": "audit_log",
            "resource_id": action, "result": "success",
        },
        status_code=200,
    )


def _visitor_conditions(
    start_at: datetime,
    end_at: datetime,
    q: str | None = None,
    event_type: str | None = None,
    app_code: str | None = None,
    result: str | None = None,
    channel: str | None = None,
) -> list:
    conditions = [
        AuditVisitorLog.occurred_at >= start_at,
        AuditVisitorLog.occurred_at < end_at,
    ]
    if q and q.strip():
        like = f"%{q.strip()[:100]}%"
        conditions.append(or_(
            AuditVisitorLog.username.ilike(like),
            AuditVisitorLog.display_name.ilike(like),
            AuditVisitorLog.client_ip.ilike(like),
            AuditVisitorLog.user_agent.ilike(like),
            AuditVisitorLog.path.ilike(like),
        ))
    if event_type:
        conditions.append(AuditVisitorLog.event_type == event_type)
    if app_code:
        conditions.append(AuditVisitorLog.app_code == app_code)
    if result:
        conditions.append(AuditVisitorLog.result == result)
    if channel:
        conditions.append(AuditVisitorLog.channel == channel)
    return conditions


def _operation_conditions(
    start_at: datetime,
    end_at: datetime,
    q: str | None = None,
    module_code: str | None = None,
    action_code: str | None = None,
    result: str | None = None,
    channel: str | None = None,
) -> list:
    conditions = [
        AuditOperationLog.occurred_at >= start_at,
        AuditOperationLog.occurred_at < end_at,
    ]
    if q and q.strip():
        like = f"%{q.strip()[:100]}%"
        conditions.append(or_(
            AuditOperationLog.username.ilike(like),
            AuditOperationLog.display_name.ilike(like),
            AuditOperationLog.description.ilike(like),
            AuditOperationLog.resource_id.ilike(like),
            AuditOperationLog.module_name.ilike(like),
            AuditOperationLog.action_name.ilike(like),
        ))
    if module_code:
        conditions.append(AuditOperationLog.module_code == module_code)
    if action_code:
        conditions.append(AuditOperationLog.action_code == action_code)
    if result:
        conditions.append(AuditOperationLog.result == result)
    if channel:
        conditions.append(AuditOperationLog.channel == channel)
    return conditions


def _csv_safe(value: object) -> object:
    """避免用户可控字段在表格软件中被当作公式执行。"""
    if not isinstance(value, str):
        return value
    stripped = value.lstrip()
    if stripped.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@router.post("/page-view")
async def report_page_view(payload: PageViewPayload, request: Request) -> dict:
    user = getattr(request.state, "user", None) or {}
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    raw_path = payload.path.split("?", 1)[0].split("#", 1)[0].strip()
    path = "/" + raw_path.lstrip("/")[:299]
    app_code, app_name = audit_service.app_for_path(path)
    audit_service.record_visitor_event(
        request, event_type="page_view", path=path, method="GET",
        status_code=200, duration_ms=0, result="success",
        detail={"app_code": app_code, "app_name": app_name},
    )
    return {"ok": True}


@router.get("/visitors")
async def list_visitors(
    request: Request,
    days: Optional[int] = Query(None, ge=1, le=MAX_AUDIT_RANGE_DAYS),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    q: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None),
    app_code: Optional[str] = Query(None),
    result: Optional[str] = Query(None),
    channel: Optional[str] = Query(None),
    mask_ip: bool = Query(False, description="为 true 时响应中不返回客户端 IP"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
) -> dict:
    start_at, end_at, _, _, _ = _resolve_time_range(days, start_date, end_date)
    cond = _visitor_conditions(
        start_at, end_at, q, event_type, app_code, result, channel,
    )
    total = (await session.execute(select(func.count()).select_from(AuditVisitorLog).where(*cond))).scalar_one()
    rows = (await session.execute(
        select(AuditVisitorLog).where(*cond)
        .order_by(AuditVisitorLog.occurred_at.desc(), AuditVisitorLog.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()
    _record_audit_view(
        request, "visit_log_read",
        f"查看访客审计，{_range_description(days, start_date, end_date)}",
    )
    return {
        "total": total, "page": page, "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "items": [{
            "id": r.id, "occurred_at": _iso(r.occurred_at),
            "request_id": r.request_id, "username": r.username,
            "display_name": r.display_name, "actor_type": r.actor_type,
            "event_type": r.event_type, "channel": r.channel,
            "app_code": r.app_code, "app_name": r.app_name,
            "method": r.method, "path": r.path,
            "client_ip": None if mask_ip else r.client_ip,
            "user_agent": r.user_agent, "status_code": r.status_code,
            "duration_ms": r.duration_ms, "result": r.result,
            "session_ref": r.session_ref,
            "detail": json.loads(r.detail_json) if r.detail_json else None,
        } for r in rows],
    }


@router.get("/visitor-ips")
async def list_visitor_ips(
    request: Request,
    days: Optional[int] = Query(None, ge=1, le=MAX_AUDIT_RANGE_DAYS),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    q: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None),
    app_code: Optional[str] = Query(None),
    result: Optional[str] = Query(None),
    channel: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """按客户端 IP 去重，聚合时间段内访问过系统的用户、次数和应用。"""
    start_at, end_at, _, _, _ = _resolve_time_range(days, start_date, end_date)
    cond = _visitor_conditions(
        start_at, end_at, q, event_type, app_code, result, channel,
    )
    cond.extend([
        AuditVisitorLog.client_ip.is_not(None),
        AuditVisitorLog.client_ip != "",
    ])
    total_ips = (await session.execute(
        select(func.count(func.distinct(AuditVisitorLog.client_ip))).where(*cond)
    )).scalar_one()
    total_visits = (await session.execute(
        select(func.count(AuditVisitorLog.id)).where(*cond)
    )).scalar_one()
    user_rows = (await session.execute(
        select(
            AuditVisitorLog.client_ip,
            AuditVisitorLog.username,
            AuditVisitorLog.display_name,
            func.count(AuditVisitorLog.id),
            func.min(AuditVisitorLog.occurred_at),
            func.max(AuditVisitorLog.occurred_at),
        )
        .where(*cond)
        .group_by(
            AuditVisitorLog.client_ip,
            AuditVisitorLog.username,
            AuditVisitorLog.display_name,
        )
    )).all()
    app_rows = (await session.execute(
        select(
            AuditVisitorLog.client_ip,
            AuditVisitorLog.app_code,
            AuditVisitorLog.app_name,
            func.count(AuditVisitorLog.id),
        )
        .where(*cond)
        .group_by(
            AuditVisitorLog.client_ip,
            AuditVisitorLog.app_code,
            AuditVisitorLog.app_name,
        )
    )).all()

    grouped: dict[str, dict] = {}
    for ip, username, display_name, count, first_at, last_at in user_rows:
        item = grouped.setdefault(ip, {
            "client_ip": ip,
            "visit_count": 0,
            "first_visit_at": first_at,
            "last_visit_at": last_at,
            "users": {},
            "apps": {},
        })
        count = int(count or 0)
        item["visit_count"] += count
        item["first_visit_at"] = (
            first_at if item["first_visit_at"] is None or first_at < item["first_visit_at"]
            else item["first_visit_at"]
        )
        item["last_visit_at"] = (
            last_at if item["last_visit_at"] is None or last_at > item["last_visit_at"]
            else item["last_visit_at"]
        )
        if username or display_name:
            user_key = (username or "", display_name or "")
            user = item["users"].setdefault(user_key, {
                "username": username,
                "display_name": display_name,
                "visit_count": 0,
                "last_at": last_at,
            })
            user["visit_count"] += count
            if last_at and (user["last_at"] is None or last_at > user["last_at"]):
                user["last_at"] = last_at

    for ip, code, name, count in app_rows:
        item = grouped.get(ip)
        if item is None:
            continue
        key = (code or "", name or "")
        app = item["apps"].setdefault(key, {
            "app_code": code,
            "app_name": name,
            "count": 0,
        })
        app["count"] += int(count or 0)

    records = []
    for item in grouped.values():
        item["users"] = sorted(
            item["users"].values(),
            key=lambda row: (-row["visit_count"], row["username"] or row["display_name"] or ""),
        )
        item["apps"] = sorted(
            item["apps"].values(),
            key=lambda row: (-row["count"], row["app_name"] or row["app_code"] or ""),
        )[:10]
        records.append(item)
    records.sort(
        key=lambda row: (row["last_visit_at"], row["visit_count"]),
        reverse=True,
    )
    start = (page - 1) * page_size
    items = []
    for row in records[start:start + page_size]:
        items.append({
            **row,
            "first_visit_at": _iso(row["first_visit_at"]),
            "last_visit_at": _iso(row["last_visit_at"]),
            "users": [{**user, "last_at": _iso(user["last_at"])} for user in row["users"]],
        })
    _record_audit_view(
        request, "visitor_ip_read",
        f"查看访客IP去重汇总，{_range_description(days, start_date, end_date)}",
    )
    return {
        "total": int(total_ips or 0),
        "total_visits": int(total_visits or 0),
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (int(total_ips or 0) + page_size - 1) // page_size),
        "items": items,
    }


@router.get("/operations")
async def list_operations(
    request: Request,
    days: Optional[int] = Query(None, ge=1, le=MAX_AUDIT_RANGE_DAYS),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    q: Optional[str] = Query(None),
    module_code: Optional[str] = Query(None),
    action_code: Optional[str] = Query(None),
    result: Optional[str] = Query(None),
    channel: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
) -> dict:
    start_at, end_at, _, _, _ = _resolve_time_range(days, start_date, end_date)
    cond = _operation_conditions(
        start_at, end_at, q, module_code, action_code, result, channel,
    )
    total = (await session.execute(select(func.count()).select_from(AuditOperationLog).where(*cond))).scalar_one()
    rows = (await session.execute(
        select(AuditOperationLog).where(*cond)
        .order_by(AuditOperationLog.occurred_at.desc(), AuditOperationLog.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()
    _record_audit_view(
        request, "operation_log_read",
        f"查看操作审计，{_range_description(days, start_date, end_date)}",
    )
    return {
        "total": total, "page": page, "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "items": [{
            "id": r.id, "occurred_at": _iso(r.occurred_at),
            "request_id": r.request_id, "username": r.username,
            "display_name": r.display_name, "channel": r.channel,
            "module_code": r.module_code, "module_name": r.module_name,
            "action_code": r.action_code, "action_name": r.action_name,
            "description": r.description, "resource_type": r.resource_type,
            "resource_id": r.resource_id, "resource_name": r.resource_name,
            "job_id": r.job_id, "result": r.result,
            "error": r.error_message, "client_ip": r.client_ip,
            "user_agent": r.user_agent,
        } for r in rows],
    }


def _portal_payload(response: httpx.Response) -> dict:
    if response.status_code == 401:
        raise HTTPException(status_code=401, detail="门户登录已失效，请重新登录")
    if response.status_code == 403:
        raise HTTPException(status_code=403, detail="当前账号没有主系统小汇审计查看权限")
    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"主系统小汇审计返回异常 HTTP {response.status_code}",
        )
    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="主系统小汇审计返回了无法解析的数据") from exc
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise HTTPException(status_code=502, detail="主系统小汇审计返回结构异常")
    return data


async def _portal_get(
    client: httpx.AsyncClient,
    url: str,
    params: dict[str, object],
    token: str,
) -> httpx.Response:
    try:
        return await client.get(
            url,
            params=params,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail="主系统小汇审计接口暂不可用，请稍后重试",
        ) from exc


async def _fetch_xiaohui_events_for_range(
    url: str,
    token: str,
    filters: dict[str, object],
    resolved_start: date,
    resolved_end: date,
) -> list[dict]:
    """主门户只支持 days；取覆盖开始日期的窗口后按所选自然日精确过滤。"""
    today = date.today()
    earliest = today - timedelta(days=MAX_AUDIT_RANGE_DAYS - 1)
    if resolved_start < earliest:
        raise HTTPException(
            status_code=400,
            detail=f"主系统小汇调用审计仅支持查询最近 {MAX_AUDIT_RANGE_DAYS} 天",
        )
    upstream_days = min(
        MAX_AUDIT_RANGE_DAYS,
        max(1, (today - resolved_start).days + 1),
    )
    base_params: dict[str, object] = {
        **filters,
        "days": upstream_days,
        "page": 1,
        "page_size": 200,
    }
    async with httpx.AsyncClient(timeout=30) as client:
        first_data = _portal_payload(
            await _portal_get(client, url, base_params, token)
        )
        raw_total = first_data.get("total")
        try:
            upstream_total = (
                int(raw_total) if raw_total is not None else len(first_data["items"])
            )
        except (TypeError, ValueError):
            upstream_total = len(first_data["items"])
        if upstream_total > MAX_XIAOHUI_SCAN_ROWS:
            raise HTTPException(
                status_code=400,
                detail=f"小汇调用记录超过 {MAX_XIAOHUI_SCAN_ROWS} 条，请缩小时间范围",
            )
        page_count = max(1, (upstream_total + 199) // 200)
        page_data: list[dict] = [first_data]
        if page_count > 1:
            responses = await asyncio.gather(*[
                _portal_get(
                    client, url, {**base_params, "page": page_no}, token,
                )
                for page_no in range(2, page_count + 1)
            ])
            page_data.extend(_portal_payload(item) for item in responses)

    combined: list[dict] = []
    seen: set[object] = set()
    for chunk in page_data:
        for item in chunk["items"]:
            if not isinstance(item, dict):
                continue
            item_id = item.get("id")
            if item_id is not None:
                if item_id in seen:
                    continue
                seen.add(item_id)
            event_day = _event_local_date(item.get("created_at"))
            if event_day and resolved_start <= event_day <= resolved_end:
                combined.append(item)
    return combined


@router.get("/xiaohui-usage/events")
async def proxy_xiaohui_usage_events(
    request: Request,
    days: Optional[int] = Query(None, ge=1, le=MAX_AUDIT_RANGE_DAYS),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    source: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    tool: Optional[str] = Query(None),
    replenishment: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict:
    _, _, resolved_start, resolved_end, custom_range = _resolve_time_range(
        days, start_date, end_date,
    )
    token = access_token_from_request(request)
    if not token:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")

    url = f"{settings.PORTAL_AUDIT_API_BASE_URL.rstrip('/')}/api/analytics/xiaohui-usage/events"
    filters: dict[str, object] = {}
    for key, value in (
        ("source", source), ("category", category), ("status", status),
        ("q", q), ("tool", tool), ("replenishment", replenishment),
    ):
        if value is not None and value != "":
            filters[key] = str(value).lower() if isinstance(value, bool) else value

    # 无自定义区间时保留原代理语义，直接把 days/page/page_size 交给主门户。
    if not custom_range:
        params: dict[str, object] = {
            **filters,
            "days": days or 30,
            "page": page,
            "page_size": page_size,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await _portal_get(client, url, params, token)
        data = _portal_payload(response)
        _record_audit_view(
            request, "xiaohui_log_read",
            f"查看小汇机器人调用审计，{_range_description(days, None, None)}",
        )
        return data

    combined = await _fetch_xiaohui_events_for_range(
        url, token, filters, resolved_start, resolved_end,
    )

    total = len(combined)
    start_index = (page - 1) * page_size
    _record_audit_view(
        request, "xiaohui_log_read",
        f"查看小汇机器人调用审计，{_range_description(None, resolved_start, resolved_end)}",
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "items": combined[start_index:start_index + page_size],
    }


def _summarize_robot_events(events: list[dict]) -> dict:
    source_counts: dict[str, int] = {}
    status_counts: dict[str, int] = {}
    tool_counts: dict[str, int] = {}
    users: dict[str, dict] = {}
    duration_total = 0
    duration_count = 0

    for item in events:
        source = str(item.get("source") or "unknown")
        source_counts[source] = source_counts.get(source, 0) + 1
        status = str(item.get("status") or "unknown")
        status_counts[status] = status_counts.get(status, 0) + 1
        raw_duration = item.get("duration_ms")
        try:
            duration = int(raw_duration) if raw_duration is not None else None
        except (TypeError, ValueError):
            duration = None
        if duration is not None:
            duration_total += duration
            duration_count += 1

        for tool_item in item.get("tools") or []:
            if not isinstance(tool_item, dict):
                continue
            tool_name = str(tool_item.get("tool") or tool_item.get("category") or "").strip()
            if tool_name:
                tool_counts[tool_name] = tool_counts.get(tool_name, 0) + 1

        actor = item.get("actor") if isinstance(item.get("actor"), dict) else {}
        matched = bool(actor.get("account_matched"))
        portal_username = (
            str(actor.get("portal_username") or "").strip() if matched else ""
        ) or None
        if portal_username:
            key = portal_username.lower()
        else:
            identity = actor.get("ref") or actor.get("name") or "unknown"
            key = f"robot:{str(identity)[:100].lower()}"
        display_name = str(
            actor.get("portal_display_name")
            or actor.get("name")
            or portal_username
            or "未匹配账号"
        )
        user = users.setdefault(key, {
            "key": key,
            "display_name": display_name,
            "portal_username": portal_username,
            "account_matched": matched,
            "calls": 0,
            "success": 0,
            "failed": 0,
            "duration_sum": 0,
            "duration_count": 0,
            "last_dt": None,
        })
        if display_name and user["display_name"] == "未匹配账号":
            user["display_name"] = display_name
        user["calls"] += 1
        if status == "success":
            user["success"] += 1
        elif status == "failed":
            user["failed"] += 1
        if duration is not None:
            user["duration_sum"] += duration
            user["duration_count"] += 1
        event_dt = _event_local_datetime(item.get("created_at"))
        if event_dt and (user["last_dt"] is None or event_dt > user["last_dt"]):
            user["last_dt"] = event_dt

    user_rows = []
    for user in users.values():
        last_dt = user.pop("last_dt")
        duration_sum = user.pop("duration_sum")
        duration_items = user.pop("duration_count")
        user["avg_duration_ms"] = (
            round(duration_sum / duration_items) if duration_items else 0
        )
        user["last_at"] = last_dt.isoformat(timespec="seconds") if last_dt else None
        user_rows.append(user)
    user_rows.sort(key=lambda row: (-row["calls"], row["display_name"]))

    return {
        "total": len(events),
        "unique_users": len(user_rows),
        "success": status_counts.get("success", 0),
        "failed": status_counts.get("failed", 0),
        "cancelled": status_counts.get("cancelled", 0),
        "avg_duration_ms": round(duration_total / duration_count) if duration_count else 0,
        "sources": [
            {"source": key, "count": count}
            for key, count in sorted(source_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
        "top_tools": [
            {"tool": key, "count": count}
            for key, count in sorted(tool_counts.items(), key=lambda item: (-item[1], item[0]))[:20]
        ],
        "users": user_rows[:50],
    }


def _latest_iso(left: str | None, right: str | None) -> str | None:
    if not left:
        return right
    if not right:
        return left
    return left if left >= right else right


def _merge_personnel(
    visitor_users: list[dict],
    operation_users: list[dict],
    robot_users: list[dict],
) -> list[dict]:
    people: dict[str, dict] = {}

    def ensure(key: str, username: str | None, display_name: str | None) -> dict:
        record = people.setdefault(key, {
            "key": key,
            "username": username,
            "display_name": display_name,
            "visitor_count": 0,
            "operation_count": 0,
            "robot_count": 0,
            "total_count": 0,
            "last_at": None,
        })
        if not record["username"] and username:
            record["username"] = username
        if not record["display_name"] and display_name:
            record["display_name"] = display_name
        return record

    for row in visitor_users:
        username = str(row.get("username") or "").strip()
        if not username:
            continue
        record = ensure(username.lower(), username, row.get("display_name"))
        count = int(row.get("count") or 0)
        record["visitor_count"] += count
        record["total_count"] += count
        record["last_at"] = _latest_iso(record["last_at"], row.get("last_at"))

    for row in operation_users:
        username = str(row.get("username") or "").strip()
        if not username:
            continue
        record = ensure(username.lower(), username, row.get("display_name"))
        count = int(row.get("count") or 0)
        record["operation_count"] += count
        record["total_count"] += count
        record["last_at"] = _latest_iso(record["last_at"], row.get("last_at"))

    for row in robot_users:
        portal_username = str(row.get("portal_username") or "").strip() or None
        key = portal_username.lower() if portal_username else str(row.get("key") or "robot:unknown")
        record = ensure(key, portal_username, row.get("display_name"))
        count = int(row.get("calls") or 0)
        record["robot_count"] += count
        record["total_count"] += count
        record["last_at"] = _latest_iso(record["last_at"], row.get("last_at"))

    result = list(people.values())
    result.sort(key=lambda row: (-row["total_count"], row["display_name"] or row["username"] or ""))
    return result


@router.get("/summary")
async def audit_summary(
    request: Request,
    days: Optional[int] = Query(None, ge=1, le=MAX_AUDIT_RANGE_DAYS),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    session: AsyncSession = Depends(get_session),
) -> dict:
    start_at, end_at, resolved_start, resolved_end, _ = _resolve_time_range(
        days, start_date, end_date,
    )
    visitor_cond = _visitor_conditions(start_at, end_at)
    operation_cond = _operation_conditions(start_at, end_at)

    visitor_total, visitor_users_count, visitor_ips_count = (
        await session.execute(
            select(
                func.count(AuditVisitorLog.id),
                func.count(func.distinct(AuditVisitorLog.username)),
                func.count(func.distinct(AuditVisitorLog.client_ip)),
            ).where(*visitor_cond)
        )
    ).one()
    visitor_event_rows = (
        await session.execute(
            select(AuditVisitorLog.event_type, func.count(AuditVisitorLog.id))
            .where(*visitor_cond)
            .group_by(AuditVisitorLog.event_type)
        )
    ).all()
    visitor_result_rows = (
        await session.execute(
            select(AuditVisitorLog.result, func.count(AuditVisitorLog.id))
            .where(*visitor_cond)
            .group_by(AuditVisitorLog.result)
        )
    ).all()
    visitor_channel_rows = (
        await session.execute(
            select(AuditVisitorLog.channel, func.count(AuditVisitorLog.id))
            .where(*visitor_cond)
            .group_by(AuditVisitorLog.channel)
        )
    ).all()
    visitor_app_rows = (
        await session.execute(
            select(
                AuditVisitorLog.app_code,
                AuditVisitorLog.app_name,
                func.count(AuditVisitorLog.id).label("count"),
            )
            .where(*visitor_cond)
            .group_by(AuditVisitorLog.app_code, AuditVisitorLog.app_name)
            .order_by(func.count(AuditVisitorLog.id).desc())
            .limit(12)
        )
    ).all()
    visitor_user_rows = (
        await session.execute(
            select(
                AuditVisitorLog.username,
                func.max(AuditVisitorLog.display_name),
                func.count(AuditVisitorLog.id).label("count"),
                func.max(AuditVisitorLog.occurred_at).label("last_at"),
            )
            .where(*visitor_cond, AuditVisitorLog.username.is_not(None))
            .group_by(AuditVisitorLog.username)
            .order_by(func.count(AuditVisitorLog.id).desc())
            .limit(1000)
        )
    ).all()
    visitor_users = [{
        "username": row[0],
        "display_name": row[1],
        "count": int(row[2] or 0),
        "last_at": _iso(row[3]),
    } for row in visitor_user_rows]

    operation_total, operation_users_count = (
        await session.execute(
            select(
                func.count(AuditOperationLog.id),
                func.count(func.distinct(AuditOperationLog.username)),
            ).where(*operation_cond)
        )
    ).one()
    operation_result_rows = (
        await session.execute(
            select(AuditOperationLog.result, func.count(AuditOperationLog.id))
            .where(*operation_cond)
            .group_by(AuditOperationLog.result)
        )
    ).all()
    operation_channel_rows = (
        await session.execute(
            select(AuditOperationLog.channel, func.count(AuditOperationLog.id))
            .where(*operation_cond)
            .group_by(AuditOperationLog.channel)
        )
    ).all()
    operation_module_rows = (
        await session.execute(
            select(
                AuditOperationLog.module_code,
                AuditOperationLog.module_name,
                func.count(AuditOperationLog.id).label("count"),
            )
            .where(*operation_cond)
            .group_by(AuditOperationLog.module_code, AuditOperationLog.module_name)
            .order_by(func.count(AuditOperationLog.id).desc())
            .limit(12)
        )
    ).all()
    operation_user_rows = (
        await session.execute(
            select(
                AuditOperationLog.username,
                func.max(AuditOperationLog.display_name),
                func.count(AuditOperationLog.id).label("count"),
                func.max(AuditOperationLog.occurred_at).label("last_at"),
            )
            .where(*operation_cond, AuditOperationLog.username.is_not(None))
            .group_by(AuditOperationLog.username)
            .order_by(func.count(AuditOperationLog.id).desc())
            .limit(1000)
        )
    ).all()
    operation_users = [{
        "username": row[0],
        "display_name": row[1],
        "count": int(row[2] or 0),
        "last_at": _iso(row[3]),
    } for row in operation_user_rows]

    robot_available = True
    robot_error: str | None = None
    robot_events: list[dict] = []
    token = access_token_from_request(request)
    if not token:
        robot_available = False
        robot_error = "登录已失效，无法查询主系统小汇审计"
    else:
        url = f"{settings.PORTAL_AUDIT_API_BASE_URL.rstrip('/')}/api/analytics/xiaohui-usage/events"
        try:
            robot_events = await _fetch_xiaohui_events_for_range(
                url, token, {}, resolved_start, resolved_end,
            )
        except HTTPException as exc:
            if exc.status_code == 401:
                raise
            robot_available = False
            robot_error = str(exc.detail)
    robot_summary = _summarize_robot_events(robot_events)
    robot_summary["available"] = robot_available
    robot_summary["error"] = robot_error
    personnel = _merge_personnel(
        visitor_users, operation_users, robot_summary["users"],
    )

    _record_audit_view(
        request, "summary_read",
        f"查看数据汇总，{_range_description(days, start_date, end_date)}",
    )
    return {
        "range": {
            "start_date": resolved_start.isoformat(),
            "end_date": resolved_end.isoformat(),
        },
        "visitors": {
            "total": int(visitor_total or 0),
            "unique_users": int(visitor_users_count or 0),
            "unique_ips": int(visitor_ips_count or 0),
            "events": {str(key or "unknown"): int(count) for key, count in visitor_event_rows},
            "results": {str(key or "unknown"): int(count) for key, count in visitor_result_rows},
            "channels": {str(key or "unknown"): int(count) for key, count in visitor_channel_rows},
            "top_apps": [{
                "app_code": row[0] or "unknown",
                "app_name": row[1] or row[0] or "未知应用",
                "count": int(row[2] or 0),
            } for row in visitor_app_rows],
            "top_users": visitor_users[:20],
        },
        "operations": {
            "total": int(operation_total or 0),
            "unique_users": int(operation_users_count or 0),
            "results": {str(key or "unknown"): int(count) for key, count in operation_result_rows},
            "channels": {str(key or "unknown"): int(count) for key, count in operation_channel_rows},
            "top_modules": [{
                "module_code": row[0] or "unknown",
                "module_name": row[1] or row[0] or "未知模块",
                "count": int(row[2] or 0),
            } for row in operation_module_rows],
            "top_users": operation_users[:20],
        },
        "robot": robot_summary,
        "personnel": personnel[:100],
    }


async def _export_rows(
    kind: str,
    start_at: datetime,
    end_at: datetime,
    session: AsyncSession,
    *,
    q: str | None = None,
    event_type: str | None = None,
    app_code: str | None = None,
    module_code: str | None = None,
    action_code: str | None = None,
    result: str | None = None,
    channel: str | None = None,
    mask_ip: bool = False,
) -> tuple[list[str], list[list[object]]]:
    if kind == "visitors":
        conditions = _visitor_conditions(
            start_at, end_at, q=q, event_type=event_type, app_code=app_code,
            result=result, channel=channel,
        )
        rows = (await session.execute(
            select(AuditVisitorLog).where(*conditions)
            .order_by(AuditVisitorLog.occurred_at.desc()).limit(100000)
        )).scalars().all()
        if mask_ip:
            return (
                ["访问时间", "用户", "类型", "访问路径/应用", "User-Agent", "结果"],
                [[_iso(r.occurred_at),
                  " / ".join(v for v in (r.username, r.display_name) if v),
                  r.event_type, f"{r.app_name or r.app_code or ''} {r.path}",
                  r.user_agent or "", _result_label(r.result)] for r in rows],
            )
        return (
            ["访问时间", "客户端IP", "用户", "类型", "访问路径/应用", "User-Agent", "结果"],
            [[_iso(r.occurred_at), r.client_ip or "",
              " / ".join(v for v in (r.username, r.display_name) if v),
              r.event_type, f"{r.app_name or r.app_code or ''} {r.path}",
              r.user_agent or "", _result_label(r.result)] for r in rows],
        )
    conditions = _operation_conditions(
        start_at, end_at, q=q, module_code=module_code, action_code=action_code,
        result=result, channel=channel,
    )
    rows = (await session.execute(
        select(AuditOperationLog).where(*conditions)
        .order_by(AuditOperationLog.occurred_at.desc()).limit(100000)
    )).scalars().all()
    return (
        ["时间", "操作人", "模块/动作", "操作说明", "资源", "结果"],
        [[_iso(r.occurred_at), r.username or "",
          f"{r.module_name or r.module_code or ''} / {r.action_name or r.action_code or ''}",
          r.description or "", r.resource_id or r.resource_name or "",
          _result_label(r.result)] for r in rows],
    )


@router.get("/export")
async def export_audit(
    request: Request,
    kind: str = Query("visitors", pattern="^(visitors|operations)$"),
    days: Optional[int] = Query(None, ge=1, le=MAX_AUDIT_RANGE_DAYS),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    q: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None),
    app_code: Optional[str] = Query(None),
    module_code: Optional[str] = Query(None),
    action_code: Optional[str] = Query(None),
    result: Optional[str] = Query(None),
    channel: Optional[str] = Query(None),
    mask_ip: bool = Query(False, description="为 true 时导出文件不包含客户端 IP"),
    session: AsyncSession = Depends(get_session),
) -> Response:
    start_at, end_at, _, _, _ = _resolve_time_range(days, start_date, end_date)
    headers, rows = await _export_rows(
        kind, start_at, end_at, session,
        q=q, event_type=event_type, app_code=app_code,
        module_code=module_code, action_code=action_code,
        result=result, channel=channel, mask_ip=mask_ip,
    )
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    writer.writerows([[_csv_safe(value) for value in row] for row in rows])
    audit_service.record_operation_event(
        request,
        {
            "module_code": "audit", "module_name": "审计日志",
            "action_code": "audit_log_export", "action_name": "导出审计日志",
            "description": (
                f"导出{'访客' if kind == 'visitors' else '操作'}审计，"
                f"{_range_description(days, start_date, end_date)}"
            ),
            "resource_type": "audit_log", "resource_id": kind, "result": "success",
        },
        status_code=200,
    )
    filename = f"audit-{kind}-{datetime.now():%Y%m%d-%H%M%S}.csv"
    return Response(
        content=buffer.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
