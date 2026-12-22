"""通知持久化与弱密码安全提醒。"""
from __future__ import annotations

import time

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import NotificationUpsert


PASSWORD_WARNING_ID = "account-password-security"
INITIAL_PASSWORD_WARNING_ID = "account-initial-password"
ONBOARDING_GUIDE_ID = "onboarding-guide-v1"


def now_ms() -> int:
    return int(time.time() * 1000)


def serialize_notification(item: Notification) -> dict:
    return {
        "id": item.id,
        "type": item.type,
        "title": item.title,
        "description": item.description,
        "href": item.href,
        "createdAt": item.created_at,
        "read": item.read_at is not None,
        "acknowledged": item.acknowledged_at is not None,
    }


async def upsert_notification(
    db: AsyncSession,
    tenant_id: int,
    username: str,
    data: NotificationUpsert | dict,
    *,
    reset_state: bool = False,
) -> Notification:
    payload = data.model_dump(exclude_none=True) if isinstance(data, NotificationUpsert) else data
    notification_id = str(payload["id"])
    item = (
        await db.execute(
            select(Notification).where(
                Notification.tenant_id == tenant_id,
                Notification.username == username,
                Notification.id == notification_id,
            )
        )
    ).scalar_one_or_none()
    timestamp = now_ms()
    if item is None:
        item = Notification(
            tenant_id=tenant_id,
            username=username,
            id=notification_id,
            type=str(payload.get("type") or "info"),
            title=str(payload.get("title") or ""),
            description=payload.get("description"),
            href=payload.get("href"),
            created_at=int(payload.get("createdAt") or timestamp),
            updated_at=timestamp,
        )
        db.add(item)
    else:
        item.type = str(payload.get("type") or item.type)
        item.title = str(payload.get("title") or item.title)
        item.description = payload.get("description", item.description)
        item.href = payload.get("href", item.href)
        item.updated_at = timestamp
        if reset_state:
            item.created_at = int(payload.get("createdAt") or timestamp)
            item.read_at = None
            item.acknowledged_at = None
    await db.flush()
    return item


async def create_password_warning(
    db: AsyncSession, user: User, tenant_id: int
) -> Notification:
    """成功登录且仍使用短密码时，每次登录重新置为未读提醒。"""
    return await upsert_notification(
        db,
        tenant_id,
        user.username,
        {
            "id": PASSWORD_WARNING_ID,
            "type": "warning",
            "title": "账号密码安全提醒",
            "description": "当前登录密码不足 8 位，不符合最新安全规则。请尽快前往“个人设置”修改为 8～24 位密码。",
            "href": "/settings",
            "createdAt": now_ms(),
        },
        reset_state=True,
    )


async def create_initial_password_warning(
    db: AsyncSession, user: User, tenant_id: int
) -> Notification:
    """Require password replacement before the account may use other systems."""
    return await upsert_notification(
        db,
        tenant_id,
        user.username,
        {
            "id": INITIAL_PASSWORD_WARNING_ID,
            "type": "error",
            "title": "必须修改初始密码",
            "description": (
                "当前账号仍使用初始密码。修改密码后才能访问门户业务功能和"
                "其他关联系统；修改成功后全部已登录设备将退出。"
            ),
            "href": "/system/settings?force_password=1",
            "createdAt": now_ms(),
        },
        reset_state=True,
    )


async def create_password_security_notification(
    db: AsyncSession,
    user: User,
    tenant_id: int,
    *,
    must_change_password: bool,
    password_is_weak: bool,
) -> Notification | None:
    if must_change_password:
        return await create_initial_password_warning(db, user, tenant_id)
    if password_is_weak:
        return await create_password_warning(db, user, tenant_id)
    return None


async def create_onboarding_guide(
    db: AsyncSession, tenant_id: int, username: str
) -> Notification:
    """Deliver the first-login guide to every newly created account."""
    return await upsert_notification(
        db,
        tenant_id,
        username,
        {
            "id": ONBOARDING_GUIDE_ID,
            "type": "info",
            "title": "新手指南：完成账号认证与组织加入",
            "description": (
                "欢迎使用企业应用门户。请按以下步骤完成账号配置：\n"
                "1. 账户认证：进入“审批中心”，提交员工认证或供应商认证申请；"
                "提交后由分配审批人审核通过。\n"
                "2. 加入组织：进入“组织管理 → 加入组织”，选择部门并提交申请；"
                "提交后由审批人审核通过。\n"
                "3. 每提交一步，都可以在“审批中心 → 我发起的”查看状态；"
                "审核完成前可点击“提醒审核”通知审批人。\n"
                "未审核通过前不会获得对应身份或组织权限。"
            ),
            "href": "/approval/initiated",
            "createdAt": now_ms(),
        },
        reset_state=True,
    )


async def acknowledge_password_warning(
    db: AsyncSession, username: str, tenant_id: int
) -> None:
    """密码已升级后，将全部密码安全提醒标记为已读并确认。"""
    timestamp = now_ms()
    await db.execute(
        update(Notification)
        .where(
            Notification.tenant_id == tenant_id,
            Notification.username == username,
            Notification.id.in_(
                (PASSWORD_WARNING_ID, INITIAL_PASSWORD_WARNING_ID)
            ),
        )
        .values(read_at=timestamp, acknowledged_at=timestamp, updated_at=timestamp)
    )
