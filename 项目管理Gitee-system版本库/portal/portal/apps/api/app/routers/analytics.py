"""仪表盘统计、在线心跳、访客审计和应用访问排行。"""
from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import distinct, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.analytics import UserPresence, VisitorEvent, VMConnectionSession
from app.models.app import App
from app.models.user import User
from app.schemas.analytics import AppAccessRequest, PresenceRequest
from app.security import get_current_user
from app.iam.dependencies import require_permission
from app.services.access import client_ip_from_headers
from app.services.cache import get_json, set_json
from app.services.resource_grants import can_access_resource, current_tenant_id
from app.services.xiaohui_usage import (
    usage_events as xiaohui_usage_events,
    usage_stats as xiaohui_usage_stats,
)

router = APIRouter(
    prefix="/analytics",
    tags=["analytics"],
    dependencies=[Depends(require_permission("portal:analytics:read"))],
)

try:
    PORTAL_TZ = ZoneInfo(os.getenv("PORTAL_TIMEZONE", "Asia/Shanghai"))
except Exception:
    PORTAL_TZ = timezone(timedelta(hours=8))

# 前端每 10 分钟发送一次心跳，额外保留 5 分钟容错窗口，避免边界时刻误判离线。
ONLINE_WINDOW = timedelta(minutes=15)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _day_bounds(day: Optional[date] = None) -> tuple[datetime, datetime]:
    local_day = day or datetime.now(PORTAL_TZ).date()
    local_start = datetime.combine(local_day, time.min, tzinfo=PORTAL_TZ)
    local_end = local_start + timedelta(days=1)
    return local_start.astimezone(timezone.utc), local_end.astimezone(timezone.utc)


def _request_ip(request: Request) -> str:
    return client_ip_from_headers(
        request.headers.get("x-forwarded-for"),
        request.headers.get("x-real-ip"),
        request.client.host if request.client else None,
    )


def _safe_path(raw: str, fallback: str = "/dashboard") -> str:
    value = (raw or fallback).strip()[:500]
    return value if value.startswith("/") else fallback


@router.post("/presence")
async def presence(
    req: PresenceRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """页面心跳。首次进入或切换路径时记录一条访客事件。"""
    now = _now()
    tenant_id = current_tenant_id(current_user)
    ip = _request_ip(request)
    user_agent = (request.headers.get("user-agent") or "")[:500] or None
    await db.execute(
        pg_insert(UserPresence)
        .values(
            tenant_id=tenant_id,
            user_id=current_user.id,
            session_id=req.session_id,
            ip=ip,
            user_agent=user_agent,
            first_seen=now,
            last_seen=now,
        )
        .on_conflict_do_update(
            index_elements=[UserPresence.tenant_id, UserPresence.session_id],
            set_={
                "tenant_id": tenant_id,
                "user_id": current_user.id,
                "ip": ip,
                "user_agent": user_agent,
                "last_seen": now,
            },
        )
    )

    if req.record_visit:
        db.add(
            VisitorEvent(
                tenant_id=tenant_id,
                user_id=current_user.id,
                username=current_user.username,
                display_name=current_user.display_name,
                ip=ip,
                path=_safe_path(req.path),
                user_agent=user_agent,
                event_type="page",
                created_at=now,
            )
        )
    await db.commit()
    return {"online_window_seconds": int(ONLINE_WINDOW.total_seconds())}


@router.post("/app-access")
async def record_app_access(
    req: AppAccessRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """记录一次应用点击，用于今日排行。"""
    app = (await db.execute(select(App).where(App.id == req.app_id))).scalar_one_or_none()
    if app is None or not await can_access_resource(db, current_user, app):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "应用不存在或无权访问")
    now = _now()
    tenant_id = current_tenant_id(current_user)
    db.add(
        VisitorEvent(
            tenant_id=tenant_id,
            user_id=current_user.id,
            app_id=app.id,
            username=current_user.username,
            display_name=current_user.display_name,
            ip=_request_ip(request),
            path=_safe_path(req.path, "/app-center/apps"),
            user_agent=(request.headers.get("user-agent") or "")[:500] or None,
            event_type="app",
            created_at=now,
        )
    )
    await db.commit()
    return {"ok": True}


@router.get("/xiaohui-usage")
async def xiaohui_usage(
    days: int = Query(30, ge=1, le=180),
    source: Optional[str] = Query(
        None,
        pattern="^(web|feishu|api)$",
        description="按渠道筛选：web / feishu / api",
    ),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """小汇总请求量、人员排行和补货系统侧使用占比。"""
    return await xiaohui_usage_stats(
        db,
        tenant_id=current_tenant_id(current_user),
        days=days,
        source=source,
    )


@router.get("/xiaohui-usage/events")
async def xiaohui_usage_event_list(
    days: int = Query(30, ge=1, le=180),
    source: Optional[str] = Query(
        None,
        pattern="^(web|feishu|api)$",
    ),
    category: Optional[str] = Query(
        None,
        pattern=(
            "^(replenishment|profit|lingxing_api|portal|monitor|"
            "knowledge|other)$"
        ),
        description="按工具分类筛选",
    ),
    status: Optional[str] = Query(
        None,
        pattern="^(success|failed|cancelled)$",
    ),
    q: Optional[str] = Query(
        None,
        max_length=100,
        description="按人员姓名、门户用户名、内部身份标识或机器人名称搜索",
    ),
    tool: Optional[str] = Query(
        None,
        max_length=160,
        description="按工具名或子工具名筛选，如 query_profit / calc_detail",
    ),
    replenishment: Optional[bool] = Query(
        None,
        description="true=仅补货系统侧，false=仅非补货系统侧",
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    include_ids: bool = Query(
        False,
        description="是否返回完整 openID、聊天ID、消息ID、机器人 App ID",
    ),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """小汇逐条使用明细（分页）；不返回问题和回答正文。"""
    return await xiaohui_usage_events(
        db,
        tenant_id=current_tenant_id(current_user),
        days=days,
        source=source,
        category=category,
        status=status,
        q=q,
        tool=tool,
        replenishment=replenishment,
        page=page,
        page_size=page_size,
        include_ids=include_ids,
    )


@router.get("/dashboard")
async def dashboard_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """可视化大屏聚合数据。"""
    tenant_id = current_tenant_id(current_user)
    cache_key = f"portal:dashboard:v2:{tenant_id}:{datetime.now(PORTAL_TZ).date().isoformat()}"
    if cached := await get_json(cache_key):
        return cached
    now = _now()
    start_today, end_today = _day_bounds()
    week_start, _ = _day_bounds(datetime.now(PORTAL_TZ).date() - timedelta(days=6))
    online_since = now - ONLINE_WINDOW

    visitor_kpis = (
        await db.execute(
            select(
                func.count(distinct(VisitorEvent.ip)).label("visitors"),
                func.count(VisitorEvent.id)
                .filter(VisitorEvent.event_type == "page")
                .label("page_views"),
                func.count(VisitorEvent.id)
                .filter(VisitorEvent.event_type == "app")
                .label("app_accesses"),
            ).where(
                VisitorEvent.tenant_id == tenant_id,
                VisitorEvent.created_at >= start_today,
                VisitorEvent.created_at < end_today,
            )
        )
    ).one()
    online_users = (
        await db.execute(
            select(func.count(distinct(UserPresence.user_id))).where(
                UserPresence.tenant_id == tenant_id,
                UserPresence.last_seen >= online_since
            )
        )
    ).scalar_one()
    active_vms = (
        await db.execute(
            select(func.count(distinct(VMConnectionSession.vm_id))).where(
                VMConnectionSession.ended_at.is_(None),
                VMConnectionSession.activated_at.is_not(None),
                VMConnectionSession.last_heartbeat_at >= online_since,
            )
        )
    ).scalar_one()

    ranking_rows = (
        await db.execute(
            select(
                App.id,
                App.name,
                App.icon,
                func.count(VisitorEvent.id).label("access_count"),
            )
            .join(VisitorEvent, VisitorEvent.app_id == App.id)
            .where(
                VisitorEvent.tenant_id == tenant_id,
                App.tenant_id == tenant_id,
                VisitorEvent.created_at >= start_today,
                VisitorEvent.created_at < end_today,
                VisitorEvent.event_type == "app",
            )
            .group_by(App.id, App.name, App.icon)
            .order_by(func.count(VisitorEvent.id).desc(), App.name.asc())
            .limit(6)
        )
    ).all()

    today_local = datetime.now(PORTAL_TZ).date()
    local_day = func.date(
        func.timezone(str(PORTAL_TZ), VisitorEvent.created_at)
    ).label("local_day")
    trend_rows = (
        await db.execute(
            select(
                local_day,
                func.count(distinct(VisitorEvent.ip)).label("visitors"),
                func.count(VisitorEvent.id)
                .filter(VisitorEvent.event_type == "app")
                .label("accesses"),
            )
            .where(
                VisitorEvent.tenant_id == tenant_id,
                VisitorEvent.created_at >= week_start,
                VisitorEvent.created_at < end_today,
            )
            .group_by(local_day)
            .order_by(local_day.asc())
        )
    ).all()
    trend_map: dict[str, dict] = {}
    for offset in range(6, -1, -1):
        day = today_local - timedelta(days=offset)
        trend_map[day.isoformat()] = {
            "date": day.isoformat(),
            "visitors": 0,
            "accesses": 0,
        }
    for row in trend_rows:
        key = row.local_day.isoformat()
        if key in trend_map:
            trend_map[key]["visitors"] = int(row.visitors or 0)
            trend_map[key]["accesses"] = int(row.accesses or 0)
    trend = [
        {
            "date": item["date"],
            "visitors": item["visitors"],
            "accesses": item["accesses"],
        }
        for item in trend_map.values()
    ]

    local_hour = func.date_trunc(
        "hour",
        func.timezone(str(PORTAL_TZ), VisitorEvent.created_at),
    ).label("local_hour")
    hour_rows = (
        await db.execute(
            select(local_hour, func.count(VisitorEvent.id).label("count"))
            .where(
                VisitorEvent.tenant_id == tenant_id,
                VisitorEvent.created_at >= start_today,
                VisitorEvent.created_at < end_today,
            )
            .group_by(local_hour)
        )
    ).all()
    hour_counter = {int(row.local_hour.hour): int(row.count or 0) for row in hour_rows}
    hourly = [
        {"hour": f"{hour:02d}:00", "count": hour_counter.get(hour, 0)}
        for hour in range(24)
    ]

    payload = {
        "today_visitors": int(visitor_kpis.visitors or 0),
        "online_users": int(online_users or 0),
        "active_vms": int(active_vms or 0),
        "today_page_views": int(visitor_kpis.page_views or 0),
        "today_app_accesses": int(visitor_kpis.app_accesses or 0),
        "app_ranking": [
            {
                "app_id": row.id,
                "name": row.name,
                "icon": row.icon,
                "count": int(row.access_count),
            }
            for row in ranking_rows
        ],
        "hourly": hourly,
        "trend": trend,
        "timezone": str(PORTAL_TZ),
        "generated_at": now.isoformat(),
    }
    await set_json(cache_key, payload, 15)
    return payload


@router.get("/visitors")
async def visitor_records(
    day: Optional[date] = Query(None, description="默认今天"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    q: str = Query("", max_length=100),
    event_type: Optional[str] = Query(None, pattern="^(page|app)$"),
    deduplicate: bool = Query(False, description="按 IP 去重，仅返回每个 IP 最近一次记录"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """管理员查看指定日期的 IP 访问明细。"""
    tenant_id = current_tenant_id(current_user)
    start, end = _day_bounds(day)
    filters = [
        VisitorEvent.tenant_id == tenant_id,
        VisitorEvent.created_at >= start,
        VisitorEvent.created_at < end,
    ]
    keyword = q.strip()
    if keyword:
        like = f"%{keyword}%"
        filters.append(
            or_(
                VisitorEvent.ip.ilike(like),
                VisitorEvent.username.ilike(like),
                VisitorEvent.display_name.ilike(like),
                VisitorEvent.path.ilike(like),
            )
        )
    if event_type:
        filters.append(VisitorEvent.event_type == event_type)

    total = (
        await db.execute(select(func.count(VisitorEvent.id)).where(*filters))
    ).scalar_one()
    distinct_ips = (
        await db.execute(
            select(func.count(distinct(VisitorEvent.ip))).where(*filters)
        )
    ).scalar_one()
    app_accesses = (
        await db.execute(
            select(func.count(VisitorEvent.id)).where(
                *filters,
                VisitorEvent.event_type == "app",
            )
        )
    ).scalar_one()
    if deduplicate:
        ranked = (
            select(
                VisitorEvent.id.label("event_id"),
                VisitorEvent.ip.label("ip"),
                VisitorEvent.user_id.label("user_id"),
                VisitorEvent.username.label("username"),
                VisitorEvent.display_name.label("display_name"),
                VisitorEvent.path.label("path"),
                VisitorEvent.user_agent.label("user_agent"),
                VisitorEvent.event_type.label("event_type"),
                VisitorEvent.app_id.label("app_id"),
                VisitorEvent.created_at.label("created_at"),
                func.row_number()
                .over(
                    partition_by=VisitorEvent.ip,
                    order_by=(VisitorEvent.created_at.desc(), VisitorEvent.id.desc()),
                )
                .label("row_number"),
            )
            .where(*filters)
            .subquery()
        )
        visit_counts = (
            select(
                VisitorEvent.ip.label("ip"),
                func.count(VisitorEvent.id).label("visit_count"),
            )
            .where(*filters)
            .group_by(VisitorEvent.ip)
            .subquery()
        )
        rows = (
            await db.execute(
                select(ranked, App.name.label("app_name"), visit_counts.c.visit_count)
                .join(visit_counts, ranked.c.ip == visit_counts.c.ip)
                .outerjoin(App, ranked.c.app_id == App.id)
                .where(ranked.c.row_number == 1)
                .order_by(ranked.c.created_at.desc(), ranked.c.event_id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        items = [
            {
                "id": row.event_id,
                "user_id": row.user_id,
                "username": row.username,
                "display_name": row.display_name,
                "ip": row.ip,
                "path": row.path,
                "user_agent": row.user_agent,
                "event_type": row.event_type,
                "app_id": row.app_id,
                "app_name": row.app_name,
                "created_at": row.created_at,
                "visit_count": int(row.visit_count or 0),
            }
            for row in rows
        ]
        result_total = int(distinct_ips or 0)
    else:
        rows = (
            await db.execute(
                select(VisitorEvent, App.name)
                .outerjoin(App, VisitorEvent.app_id == App.id)
                .where(*filters)
                .order_by(VisitorEvent.created_at.desc(), VisitorEvent.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        items = [
            {
                "id": event.id,
                "user_id": event.user_id,
                "username": event.username,
                "display_name": event.display_name,
                "ip": event.ip,
                "path": event.path,
                "user_agent": event.user_agent,
                "event_type": event.event_type,
                "app_id": event.app_id,
                "app_name": app_name,
                "created_at": event.created_at,
                "visit_count": 1,
            }
            for event, app_name in rows
        ]
        result_total = int(total or 0)
    online_users = (
        await db.execute(
            select(func.count(distinct(UserPresence.user_id))).where(
                UserPresence.tenant_id == tenant_id,
                UserPresence.last_seen >= _now() - ONLINE_WINDOW,
            )
        )
    ).scalar_one()

    return {
        "day": (day or datetime.now(PORTAL_TZ).date()).isoformat(),
        "timezone": str(PORTAL_TZ),
        "deduplicate": deduplicate,
        "summary": {
            "distinct_ips": int(distinct_ips or 0),
            "visits": int(total or 0),
            "app_accesses": int(app_accesses or 0),
            "online_users": int(online_users or 0),
        },
        "items": items,
        "total": result_total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (result_total + page_size - 1) // page_size),
    }
