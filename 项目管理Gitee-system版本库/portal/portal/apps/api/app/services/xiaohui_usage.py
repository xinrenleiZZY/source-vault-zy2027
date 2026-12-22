"""小汇问答使用统计：记录身份、来源、工具命中与补货系统侧占比。"""
from __future__ import annotations

import hashlib
import logging
import os
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Text, and_, cast, distinct, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal, set_tenant_context
from app.models.analytics import XiaohuiUsageEvent
from app.models.feishu import FeishuBinding
from app.models.user import User

log = logging.getLogger("portal-api.xiaohui-usage")

try:
    PORTAL_TZ = ZoneInfo(os.getenv("PORTAL_TIMEZONE", "Asia/Shanghai"))
except Exception:
    PORTAL_TZ = timezone(timedelta(hours=8))


def _clean(value: Any, limit: int) -> str:
    return str(value or "").strip()[:limit]


def build_usage_context(
    payload: Any,
    current_user: Any,
    tenant_id: int,
) -> dict[str, Any]:
    """将请求中的渠道信息与已认证账号合并成可信的统计身份。"""
    client = getattr(payload, "client", None)
    requested_source = _clean(getattr(client, "source", "api"), 24) or "api"
    service_username = os.getenv("BOT_PORTAL_USERNAME", "xiaohui-bot").strip()
    caller_username = _clean(getattr(current_user, "username", ""), 100)
    is_bot_service = bool(
        service_username and caller_username == service_username
    )

    if is_bot_service and requested_source == "feishu":
        open_id = _clean(getattr(client, "actor_open_id", ""), 128)
        actor_name = _clean(getattr(client, "actor_name", ""), 200)
        if not open_id:
            open_id = f"service-{getattr(current_user, 'id', 0)}"
            actor_name = actor_name or "飞书服务账号"
        return {
            "source": "feishu",
            "actor_type": "feishu_user",
            "actor_id": f"feishu:{open_id}",
            "actor_name": actor_name or None,
            "actor_username": None,
            "principal_user_id": int(getattr(current_user, "id", 0) or 0) or None,
            "chat_id": _clean(getattr(client, "chat_id", ""), 128) or None,
            "bot_name": _clean(getattr(client, "bot_name", ""), 120) or None,
            "bot_app_id": _clean(getattr(client, "bot_app_id", ""), 100) or None,
            "message_id": _clean(getattr(client, "message_id", ""), 128) or None,
        }

    # 普通门户用户即使伪造 client.actor_*，也只记录其真实登录账号。
    source = "web" if requested_source == "web" else "api"
    user_id = int(getattr(current_user, "id", 0) or 0)
    actor_id = f"portal:{user_id or caller_username}"
    return {
        "source": source,
        "actor_type": "portal_user",
        "actor_id": actor_id,
        "actor_name": (
            _clean(getattr(current_user, "display_name", ""), 200)
            or caller_username
            or None
        ),
        "actor_username": caller_username or None,
        "principal_user_id": user_id or None,
        "chat_id": None,
        "bot_name": None,
        "bot_app_id": None,
        "message_id": None,
    }


def trace_tools(trace: list[dict[str, Any]] | None) -> list[str]:
    return sorted({
        _clean(item.get("tool"), 64)
        for item in (trace or [])
        if isinstance(item, dict) and _clean(item.get("tool"), 64)
    })


_TOOL_CATEGORIES = {
    "query_business": "replenishment",
    "system_overview": "replenishment",
    "query_profit": "profit",
    "call_lingxing_api": "lingxing_api",
    "search_lingxing_api": "lingxing_api",
    "search_portal": "portal",
    "query_monitor": "monitor",
    "search_feishu_knowledge": "knowledge",
}


def trace_tool_details(
    trace: list[dict[str, Any]] | None,
) -> list[dict[str, str]]:
    """提取顶层工具和可安全统计的子接口名，不保存调用参数值。"""
    details: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for item in trace or []:
        if not isinstance(item, dict):
            continue
        tool = _clean(item.get("tool"), 64)
        if not tool:
            continue
        args = item.get("args") if isinstance(item.get("args"), dict) else {}
        detail = ""
        if tool == "query_business":
            detail = _clean(args.get("tool"), 80)
        elif tool == "call_lingxing_api":
            detail = _clean(args.get("api_name"), 160)
        elif tool == "query_monitor":
            detail = _clean(args.get("system"), 80)
        elif tool == "query_profit":
            detail = "period_profit"
        elif tool == "system_overview":
            detail = "system_overview"
        category = _TOOL_CATEGORIES.get(tool, "other")
        key = (category, tool, detail)
        if key in seen:
            continue
        seen.add(key)
        details.append({
            "category": category,
            "tool": tool,
            "detail": detail,
        })
        result = item.get("result") if isinstance(item.get("result"), dict) else {}
        executed = result.get("usage_tools")
        if isinstance(executed, list):
            for used in executed:
                if not isinstance(used, dict):
                    continue
                used_tool = _clean(used.get("tool"), 64) or tool
                used_detail = _clean(used.get("detail"), 160)
                used_category = (
                    _clean(used.get("category"), 40)
                    or _TOOL_CATEGORIES.get(used_tool, "other")
                )
                used_key = (used_category, used_tool, used_detail)
                if used_key in seen:
                    continue
                seen.add(used_key)
                details.append({
                    "category": used_category,
                    "tool": used_tool,
                    "detail": used_detail,
                })
    return details


async def safe_record(
    *,
    tenant_id: int,
    context: dict[str, Any],
    query: str,
    trace: list[dict[str, Any]] | None,
    replenishment_asins: list[str] | None = None,
    answer_mode: str | None = None,
    image_count: int = 0,
    status: str = "success",
    duration_ms: int | None = None,
) -> None:
    """用独立会话落库，统计失败不能影响问答主链路。"""
    try:
        tools = trace_tools(trace)
        tool_details = trace_tool_details(trace)
        asins = sorted({
            _clean(value, 32).upper()
            for value in (replenishment_asins or [])
            if _clean(value, 32)
        })
        replenishment_used = (
            "query_business" in tools
            or "system_overview" in tools
            or bool(asins)
        )
        async with AsyncSessionLocal() as db:
            await set_tenant_context(db, tenant_id)
            db.add(
                XiaohuiUsageEvent(
                    tenant_id=int(tenant_id),
                    source=str(context["source"])[:24],
                    actor_type=str(context["actor_type"])[:24],
                    actor_id=str(context["actor_id"])[:128],
                    actor_name=context.get("actor_name"),
                    actor_username=context.get("actor_username"),
                    principal_user_id=context.get("principal_user_id"),
                    chat_id=context.get("chat_id"),
                    bot_name=context.get("bot_name"),
                    bot_app_id=context.get("bot_app_id"),
                    message_id=context.get("message_id"),
                    query_hash=hashlib.sha256(
                        (query or "").encode("utf-8")
                    ).hexdigest(),
                    answer_mode=_clean(answer_mode, 64) or None,
                    tool_names=tools,
                    tool_details=tool_details,
                    replenishment_used=replenishment_used,
                    replenishment_asins=asins,
                    image_count=max(0, min(int(image_count or 0), 99)),
                    status=(
                        status
                        if status in {"success", "failed", "cancelled"}
                        else "failed"
                    ),
                    duration_ms=(
                        max(0, min(int(duration_ms), 2_147_483_647))
                        if duration_ms is not None
                        else None
                    ),
                    created_at=datetime.now(timezone.utc),
                )
            )
            await db.commit()
    except Exception:
        log.exception("记录小汇使用事件失败")


def _day_bounds(days: int) -> tuple[date, date, datetime, datetime]:
    today = datetime.now(PORTAL_TZ).date()
    first_day = today - timedelta(days=max(1, days) - 1)
    start_local = datetime.combine(first_day, time.min, tzinfo=PORTAL_TZ)
    end_local = datetime.combine(
        today + timedelta(days=1),
        time.min,
        tzinfo=PORTAL_TZ,
    )
    return (
        first_day,
        today,
        start_local.astimezone(timezone.utc),
        end_local.astimezone(timezone.utc),
    )


def _mask_actor_id(value: str) -> str:
    raw = value or ""
    if len(raw) <= 10:
        return raw
    return f"{raw[:7]}…{raw[-4:]}"


def _rate(part: int, total: int) -> float:
    return round(part * 100 / total, 1) if total else 0.0


async def _account_maps(
    db: AsyncSession,
    rows,
) -> tuple[dict[str, dict[str, Any]], dict[int, dict[str, Any]]]:
    feishu_open_ids = [
        row.actor_id.removeprefix("feishu:")
        for row in rows
        if row.source == "feishu" and row.actor_id.startswith("feishu:")
    ]
    feishu_accounts: dict[str, dict[str, Any]] = {}
    if feishu_open_ids:
        binding_rows = (
            await db.execute(
                select(
                    FeishuBinding.open_id,
                    User.id.label("user_id"),
                    User.username,
                    User.display_name,
                )
                .join(User, User.id == FeishuBinding.user_id)
                .where(FeishuBinding.open_id.in_(set(feishu_open_ids)))
            )
        ).all()
        feishu_accounts = {
            row.open_id: {
                "id": int(row.user_id),
                "username": row.username,
                "display_name": row.display_name,
            }
            for row in binding_rows
        }

    portal_user_ids = {
        int(row.actor_id.removeprefix("portal:"))
        for row in rows
        if row.source != "feishu"
        and row.actor_id.startswith("portal:")
        and row.actor_id.removeprefix("portal:").isdigit()
    }
    portal_accounts: dict[int, dict[str, Any]] = {}
    if portal_user_ids:
        account_rows = (
            await db.execute(
                select(
                    User.id,
                    User.username,
                    User.display_name,
                ).where(User.id.in_(portal_user_ids))
            )
        ).all()
        portal_accounts = {
            int(row.id): {
                "id": int(row.id),
                "username": row.username,
                "display_name": row.display_name,
            }
            for row in account_rows
        }
    return feishu_accounts, portal_accounts


def _account_fields(
    row,
    feishu_accounts: dict[str, dict[str, Any]],
    portal_accounts: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    account: dict[str, Any] | None = None
    if row.source == "feishu" and row.actor_id.startswith("feishu:"):
        account = feishu_accounts.get(row.actor_id.removeprefix("feishu:"))
    elif (
        row.actor_id.startswith("portal:")
        and row.actor_id.removeprefix("portal:").isdigit()
    ):
        account = portal_accounts.get(
            int(row.actor_id.removeprefix("portal:"))
        )
    return {
        "account_matched": account is not None,
        "portal_user_id": account["id"] if account else None,
        "portal_username": account["username"] if account else None,
        "portal_display_name": (
            account["display_name"] if account else None
        ),
    }


async def usage_stats(
    db: AsyncSession,
    *,
    tenant_id: int,
    days: int = 30,
    source: str | None = None,
) -> dict[str, Any]:
    days = max(1, min(int(days), 180))
    first_day, today, start, end = _day_bounds(days)
    filters = [
        XiaohuiUsageEvent.tenant_id == tenant_id,
        XiaohuiUsageEvent.created_at >= start,
        XiaohuiUsageEvent.created_at < end,
    ]
    if source:
        filters.append(XiaohuiUsageEvent.source == source)

    totals = (
        await db.execute(
            select(
                func.count(XiaohuiUsageEvent.id).label("requests"),
                func.count(distinct(XiaohuiUsageEvent.actor_id)).label("users"),
                func.count(XiaohuiUsageEvent.id)
                .filter(XiaohuiUsageEvent.replenishment_used.is_(True))
                .label("replenishment_requests"),
                func.count(XiaohuiUsageEvent.id)
                .filter(XiaohuiUsageEvent.status == "success")
                .label("successful_requests"),
                func.avg(XiaohuiUsageEvent.duration_ms).label("avg_duration_ms"),
                func.min(XiaohuiUsageEvent.created_at).label("first_recorded_at"),
                func.max(XiaohuiUsageEvent.created_at).label("latest_recorded_at"),
            ).where(*filters)
        )
    ).one()

    local_day = func.date(
        func.timezone(str(PORTAL_TZ), XiaohuiUsageEvent.created_at)
    ).label("local_day")
    day_rows = (
        await db.execute(
            select(
                local_day,
                func.count(XiaohuiUsageEvent.id).label("requests"),
                func.count(distinct(XiaohuiUsageEvent.actor_id)).label("users"),
                func.count(XiaohuiUsageEvent.id)
                .filter(XiaohuiUsageEvent.replenishment_used.is_(True))
                .label("replenishment_requests"),
            )
            .where(*filters)
            .group_by(local_day)
            .order_by(local_day)
        )
    ).all()
    day_map = {
        row.local_day.isoformat(): {
            "date": row.local_day.isoformat(),
            "requests": int(row.requests or 0),
            "users": int(row.users or 0),
            "replenishment_requests": int(row.replenishment_requests or 0),
        }
        for row in day_rows
    }
    trend = []
    current_day = first_day
    while current_day <= today:
        key = current_day.isoformat()
        trend.append(day_map.get(key, {
            "date": key,
            "requests": 0,
            "users": 0,
            "replenishment_requests": 0,
        }))
        current_day += timedelta(days=1)

    user_rows = (
        await db.execute(
            select(
                XiaohuiUsageEvent.source,
                XiaohuiUsageEvent.actor_id,
                XiaohuiUsageEvent.actor_name,
                XiaohuiUsageEvent.actor_username,
                func.count(XiaohuiUsageEvent.id).label("requests"),
                func.count(XiaohuiUsageEvent.id)
                .filter(XiaohuiUsageEvent.replenishment_used.is_(True))
                .label("replenishment_requests"),
                func.max(XiaohuiUsageEvent.created_at).label("last_used_at"),
            )
            .where(*filters)
            .group_by(
                XiaohuiUsageEvent.source,
                XiaohuiUsageEvent.actor_id,
                XiaohuiUsageEvent.actor_name,
                XiaohuiUsageEvent.actor_username,
            )
            .order_by(
                func.count(XiaohuiUsageEvent.id).desc(),
                func.max(XiaohuiUsageEvent.created_at).desc(),
            )
            .limit(100)
        )
    ).all()

    feishu_accounts, portal_accounts = await _account_maps(db, user_rows)

    source_rows = (
        await db.execute(
            select(
                XiaohuiUsageEvent.source,
                func.count(XiaohuiUsageEvent.id).label("requests"),
                func.count(distinct(XiaohuiUsageEvent.actor_id)).label("users"),
                func.count(XiaohuiUsageEvent.id)
                .filter(XiaohuiUsageEvent.replenishment_used.is_(True))
                .label("replenishment_requests"),
            )
            .where(*filters)
            .group_by(XiaohuiUsageEvent.source)
            .order_by(func.count(XiaohuiUsageEvent.id).desc())
        )
    ).all()

    tool_rows = (
        await db.execute(
            select(
                XiaohuiUsageEvent.tool_names,
                XiaohuiUsageEvent.tool_details,
                XiaohuiUsageEvent.replenishment_used,
            ).where(*filters)
        )
    ).all()
    tool_counts: dict[str, int] = {}
    detail_counts: dict[tuple[str, str, str], int] = {}
    category_counts: dict[str, int] = {}
    for values, details, replenishment_used in tool_rows:
        for tool in values or []:
            name = _clean(tool, 64)
            if name:
                tool_counts[name] = tool_counts.get(name, 0) + 1
        row_categories: set[str] = set()
        if details:
            for detail in details:
                if not isinstance(detail, dict):
                    continue
                tool = _clean(detail.get("tool"), 64)
                if not tool:
                    continue
                category = _clean(detail.get("category"), 40) or "other"
                row_categories.add(category)
                key = (
                    category,
                    tool,
                    _clean(detail.get("detail"), 160),
                )
                detail_counts[key] = detail_counts.get(key, 0) + 1
        else:
            # 兼容 0041 之前已经写入的历史事件。
            for tool in values or []:
                name = _clean(tool, 64)
                if not name:
                    continue
                category = _TOOL_CATEGORIES.get(name, "other")
                row_categories.add(category)
                key = (category, name, "")
                detail_counts[key] = detail_counts.get(key, 0) + 1
        if replenishment_used:
            row_categories.add("replenishment")
        for category in row_categories:
            category_counts[category] = category_counts.get(category, 0) + 1

    total_requests = int(totals.requests or 0)
    replenishment_requests = int(totals.replenishment_requests or 0)
    successful_requests = int(totals.successful_requests or 0)
    return {
        "days": days,
        "source": source,
        "start_date": first_day.isoformat(),
        "end_date": today.isoformat(),
        "timezone": str(PORTAL_TZ),
        "totals": {
            "requests": total_requests,
            "users": int(totals.users or 0),
            "replenishment_requests": replenishment_requests,
            "replenishment_rate": _rate(
                replenishment_requests,
                total_requests,
            ),
            "successful_requests": successful_requests,
            "success_rate": _rate(successful_requests, total_requests),
            "avg_duration_ms": (
                round(float(totals.avg_duration_ms), 1)
                if totals.avg_duration_ms is not None
                else 0
            ),
            "first_recorded_at": totals.first_recorded_at,
            "latest_recorded_at": totals.latest_recorded_at,
        },
        "by_day": trend,
        "by_source": [
            {
                "source": row.source,
                "requests": int(row.requests or 0),
                "users": int(row.users or 0),
                "replenishment_requests": int(
                    row.replenishment_requests or 0
                ),
            }
            for row in source_rows
        ],
        "by_user": [
            {
                "source": row.source,
                "actor_ref": _mask_actor_id(row.actor_id),
                "name": (
                    row.actor_name
                    or row.actor_username
                    or _mask_actor_id(row.actor_id)
                ),
                "username": row.actor_username,
                **_account_fields(row, feishu_accounts, portal_accounts),
                "requests": int(row.requests or 0),
                "replenishment_requests": int(
                    row.replenishment_requests or 0
                ),
                "replenishment_rate": _rate(
                    int(row.replenishment_requests or 0),
                    int(row.requests or 0),
                ),
                "last_used_at": row.last_used_at,
            }
            for row in user_rows
        ],
        "by_tool": [
            {"tool": name, "requests": count}
            for name, count in sorted(
                tool_counts.items(),
                key=lambda item: (-item[1], item[0]),
            )
        ],
        "by_category": [
            {
                "category": category,
                "requests": count,
                "rate": _rate(count, total_requests),
            }
            for category, count in sorted(
                category_counts.items(),
                key=lambda item: (-item[1], item[0]),
            )
        ],
        "by_tool_detail": [
            {
                "category": category,
                "tool": tool,
                "detail": detail or None,
                "requests": count,
            }
            for (category, tool, detail), count in sorted(
                detail_counts.items(),
                key=lambda item: (-item[1], item[0]),
            )
        ],
        "note": "统计从小汇使用事件表启用后开始，未回填旧 Docker 文本日志。",
    }


async def usage_events(
    db: AsyncSession,
    *,
    tenant_id: int,
    days: int = 30,
    source: str | None = None,
    category: str | None = None,
    status: str | None = None,
    q: str | None = None,
    tool: str | None = None,
    replenishment: bool | None = None,
    page: int = 1,
    page_size: int = 50,
    include_ids: bool = False,
) -> dict[str, Any]:
    """分页返回逐次小汇问答明细；不返回问题和回答正文。"""
    days = max(1, min(int(days), 180))
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 200))
    first_day, today, start, end = _day_bounds(days)
    filters = [
        XiaohuiUsageEvent.tenant_id == tenant_id,
        XiaohuiUsageEvent.created_at >= start,
        XiaohuiUsageEvent.created_at < end,
    ]
    if source:
        filters.append(XiaohuiUsageEvent.source == source)
    if category:
        if category == "replenishment":
            filters.append(
                XiaohuiUsageEvent.replenishment_used.is_(True)
            )
        else:
            detail_match = XiaohuiUsageEvent.tool_details.contains(
                [{"category": category}]
            )
            legacy_names = [
                name
                for name, mapped in _TOOL_CATEGORIES.items()
                if mapped == category
            ]
            legacy_match = and_(False)
            if legacy_names:
                legacy_match = and_(
                    func.jsonb_array_length(
                        XiaohuiUsageEvent.tool_details
                    ) == 0,
                    or_(*[
                        XiaohuiUsageEvent.tool_names.contains([name])
                        for name in legacy_names
                    ]),
                )
            filters.append(or_(detail_match, legacy_match))
    if status:
        filters.append(XiaohuiUsageEvent.status == status)
    if replenishment is not None:
        filters.append(
            XiaohuiUsageEvent.replenishment_used.is_(bool(replenishment))
        )

    keyword = _clean(q, 100)
    if keyword:
        like = f"%{keyword}%"
        feishu_account_match = exists(
            select(User.id)
            .select_from(FeishuBinding)
            .join(User, User.id == FeishuBinding.user_id)
            .where(
                XiaohuiUsageEvent.source == "feishu",
                XiaohuiUsageEvent.actor_id
                == func.concat("feishu:", FeishuBinding.open_id),
                or_(
                    User.username.ilike(like),
                    User.display_name.ilike(like),
                ),
            )
        )
        portal_account_match = exists(
            select(User.id).where(
                XiaohuiUsageEvent.source != "feishu",
                XiaohuiUsageEvent.actor_id
                == func.concat("portal:", cast(User.id, Text)),
                or_(
                    User.username.ilike(like),
                    User.display_name.ilike(like),
                ),
            )
        )
        filters.append(
            or_(
                XiaohuiUsageEvent.actor_name.ilike(like),
                XiaohuiUsageEvent.actor_username.ilike(like),
                XiaohuiUsageEvent.actor_id.ilike(like),
                XiaohuiUsageEvent.bot_name.ilike(like),
                feishu_account_match,
                portal_account_match,
            )
        )
    tool_name = _clean(tool, 160)
    if tool_name:
        like = f'%"{tool_name}"%'
        filters.append(
            or_(
                cast(XiaohuiUsageEvent.tool_names, Text).ilike(like),
                cast(XiaohuiUsageEvent.tool_details, Text).ilike(like),
            )
        )

    total = int((
        await db.execute(
            select(func.count(XiaohuiUsageEvent.id)).where(*filters)
        )
    ).scalar_one() or 0)
    rows = (
        await db.execute(
            select(XiaohuiUsageEvent)
            .where(*filters)
            .order_by(
                XiaohuiUsageEvent.created_at.desc(),
                XiaohuiUsageEvent.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    feishu_accounts, portal_accounts = await _account_maps(db, rows)

    items = []
    for row in rows:
        account = _account_fields(row, feishu_accounts, portal_accounts)
        details = list(row.tool_details or [])
        if not details:
            details = [
                {
                    "category": _TOOL_CATEGORIES.get(name, "other"),
                    "tool": name,
                    "detail": None,
                }
                for name in (row.tool_names or [])
            ]
        items.append({
            "id": int(row.id),
            "created_at": row.created_at,
            "source": row.source,
            "actor": {
                "type": row.actor_type,
                "name": row.actor_name,
                "ref": _mask_actor_id(row.actor_id),
                **(
                    {"id": row.actor_id}
                    if include_ids
                    else {}
                ),
                **account,
            },
            "bot": {
                "name": row.bot_name,
                "app_id": row.bot_app_id if include_ids else (
                    _mask_actor_id(row.bot_app_id) if row.bot_app_id else None
                ),
            },
            "session": {
                "chat_id": (
                    row.chat_id
                    if include_ids
                    else (_mask_actor_id(row.chat_id) if row.chat_id else None)
                ),
                "message_id": (
                    row.message_id
                    if include_ids
                    else (_mask_actor_id(row.message_id) if row.message_id else None)
                ),
            },
            "query_hash": row.query_hash,
            "answer_mode": row.answer_mode,
            "tools": details,
            "replenishment_used": bool(row.replenishment_used),
            "replenishment_asins": list(row.replenishment_asins or []),
            "image_count": int(row.image_count or 0),
            "status": row.status,
            "duration_ms": row.duration_ms,
        })

    return {
        "filters": {
            "days": days,
            "source": source,
            "category": category,
            "status": status,
            "q": keyword or None,
            "tool": tool_name or None,
            "replenishment": replenishment,
            "include_ids": include_ids,
        },
        "start_date": first_day.isoformat(),
        "end_date": today.isoformat(),
        "timezone": str(PORTAL_TZ),
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "items": items,
    }
