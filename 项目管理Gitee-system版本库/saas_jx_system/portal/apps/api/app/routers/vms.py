"""
虚拟机管理路由：
    [登录即可]
    GET  /api/vms              当前用户可访问的虚拟机列表

    [admin / gm]
    GET  /api/vms/all          全部虚拟机
    POST /api/vms              创建
    PUT  /api/vms/{id}         修改
    DELETE /api/vms/{id}       删除
    PUT  /api/vms/{id}/roles   设置可见角色
"""
from __future__ import annotations

import os
import secrets
import uuid
from datetime import datetime, time, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload

from app.database import get_db
from app.iam.models import IAMRole, IAMTenant
from app.iam.service import write_audit
from app.models.analytics import Favorite, VMConnectionSession
from app.models.feishu import FeishuBinding
from app.models.vm import VirtualMachine
from app.models.user import User
from app.schemas.vm import VMCreate, VMResponse, VMRolesUpdate, VMUpdate
from app.security import get_current_user
from app.iam.dependencies import require_permission
from app.services.access import client_ip_from_headers
from app.services.resource_grants import (
    can_access_resource,
    current_permissions,
    current_tenant_id,
    roles_for_resource,
    set_resource_grants,
    visible_resource_ids,
)
from app.services.resource_sharing import (
    purge_resource_sharing,
    resource_access_scope,
)
from app.services.feishu import send_text_to_open_id
from app.services.notifications import now_ms, upsert_notification
from app.services.vm_credentials import decrypt_password, encrypt_password

router = APIRouter(prefix="/vms", tags=["vms"])

try:
    PORTAL_TZ = ZoneInfo(os.getenv("PORTAL_TIMEZONE", "Asia/Shanghai"))
except Exception:
    PORTAL_TZ = timezone(timedelta(hours=8))

HEARTBEAT_TIMEOUT = timedelta(minutes=2)
PENDING_TIMEOUT = timedelta(seconds=60)


def _request_ip(request: Request) -> str:
    return client_ip_from_headers(
        request.headers.get("x-forwarded-for"),
        request.headers.get("x-real-ip"),
        request.client.host if request.client else None,
    )


def _today_start_utc() -> datetime:
    now = datetime.now(PORTAL_TZ)
    return datetime.combine(now.date(), time.min, tzinfo=PORTAL_TZ).astimezone(timezone.utc)


async def _tenant_names(
    db: AsyncSession, tenant_ids: set[int]
) -> dict[int, str]:
    if not tenant_ids:
        return {}
    rows = (
        await db.execute(
            select(IAMTenant.id, IAMTenant.name).where(
                IAMTenant.id.in_(tenant_ids),
                IAMTenant.deleted_at.is_(None),
            )
        )
    ).all()
    return {int(row.id): str(row.name) for row in rows}


def _vm_audit_snapshot(vm: VirtualMachine) -> dict:
    return {
        "id": int(vm.id),
        "owner_tenant_id": int(vm.tenant_id),
        "name": vm.name,
        "ip": vm.ip,
        "port": int(vm.port),
        "username": vm.username,
        "password_configured": bool(vm.password_cipher or vm.password),
        "description": vm.description,
        "sort_order": int(vm.sort_order or 0),
        "enabled": bool(vm.enabled),
    }


def _vm_role_audit_snapshot(roles: list[IAMRole]) -> list[dict]:
    return [
        {
            "id": int(role.id),
            "code": role.role_code,
            "name": role.role_name,
        }
        for role in roles
    ]


async def _expire_stale_connections(db: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    await db.execute(
        update(VMConnectionSession)
        .where(
            VMConnectionSession.ended_at.is_(None),
            VMConnectionSession.activated_at.is_(None),
            VMConnectionSession.last_heartbeat_at < now - PENDING_TIMEOUT,
        )
        .values(ended_at=now, end_reason="pending_timeout")
    )
    await db.execute(
        update(VMConnectionSession)
        .where(
            VMConnectionSession.ended_at.is_(None),
            VMConnectionSession.activated_at.is_not(None),
            VMConnectionSession.last_heartbeat_at < now - HEARTBEAT_TIMEOUT,
        )
        .values(ended_at=now, end_reason="heartbeat_timeout")
    )


def _pending_session_expired(
    session: VMConnectionSession,
    now: datetime | None = None,
) -> bool:
    if session.activated_at is not None:
        return False
    current = now or datetime.now(timezone.utc)
    heartbeat = session.last_heartbeat_at
    if heartbeat.tzinfo is None:
        heartbeat = heartbeat.replace(tzinfo=timezone.utc)
    else:
        heartbeat = heartbeat.astimezone(timezone.utc)
    return heartbeat < current - PENDING_TIMEOUT


def _connection_start_payload(session: VMConnectionSession) -> dict:
    return {
        "session_id": session.id,
        "session_token": session.session_token,
        "connected_at": session.connected_at,
        "heartbeat_timeout_seconds": int(HEARTBEAT_TIMEOUT.total_seconds()),
        "pending_timeout_seconds": int(PENDING_TIMEOUT.total_seconds()),
        "pending": session.activated_at is None,
        "rdp_config_url": f"/api/vms/sessions/{session.id}/rdp",
    }


async def _connection_metrics(
    db: AsyncSession,
    vms: list[VirtualMachine],
    current_user: User,
) -> dict[int, dict]:
    if not vms:
        return {}
    vm_ids = [vm.id for vm in vms]
    tenant_id = current_tenant_id(current_user)

    favorite_ids = set(
        (
            await db.execute(
                select(Favorite.resource_id).where(
                    Favorite.tenant_id == tenant_id,
                    Favorite.user_id == current_user.id,
                    Favorite.resource_type == "vm",
                    Favorite.resource_id.in_(vm_ids),
                )
            )
        ).scalars()
    )
    count_rows = (
        await db.execute(
            select(
                VMConnectionSession.vm_id,
                func.count(VMConnectionSession.id),
                func.count(VMConnectionSession.id).filter(
                    VMConnectionSession.activated_at >= _today_start_utc()
                ),
            )
            .where(
                VMConnectionSession.vm_id.in_(vm_ids),
                VMConnectionSession.activated_at.is_not(None),
            )
            .group_by(VMConnectionSession.vm_id)
        )
    ).all()
    counts = {
        row[0]: {"total": int(row[1] or 0), "today": int(row[2] or 0)}
        for row in count_rows
    }

    now = datetime.now(timezone.utc)
    active_rows = (
        await db.execute(
            select(VMConnectionSession)
            .where(
                VMConnectionSession.vm_id.in_(vm_ids),
                VMConnectionSession.ended_at.is_(None),
                VMConnectionSession.activated_at.is_not(None),
                VMConnectionSession.last_heartbeat_at >= now - HEARTBEAT_TIMEOUT,
            )
            .order_by(VMConnectionSession.last_heartbeat_at.desc())
        )
    ).scalars()
    active_by_vm: dict[int, VMConnectionSession] = {}
    for session in active_rows:
        active_by_vm.setdefault(session.vm_id, session)

    pending_rows = (
        await db.execute(
            select(VMConnectionSession)
            .where(
                VMConnectionSession.vm_id.in_(vm_ids),
                VMConnectionSession.ended_at.is_(None),
                VMConnectionSession.activated_at.is_(None),
                VMConnectionSession.last_heartbeat_at >= now - PENDING_TIMEOUT,
            )
            .order_by(VMConnectionSession.last_heartbeat_at.desc())
        )
    ).scalars()
    pending_by_vm: dict[int, VMConnectionSession] = {}
    for session in pending_rows:
        pending_by_vm.setdefault(session.vm_id, session)

    result: dict[int, dict] = {}
    for vm in vms:
        active = active_by_vm.get(vm.id)
        pending = pending_by_vm.get(vm.id) if active is None else None
        result[vm.id] = {
            "is_favorite": vm.id in favorite_ids,
            "total_connections": counts.get(vm.id, {}).get("total", 0),
            "today_connections": counts.get(vm.id, {}).get("today", 0),
            "is_in_use": active is not None,
            "current_user_id": active.user_id if active else None,
            "current_user_name": (active.display_name or active.username) if active else None,
            "current_user_ip": active.client_ip if active else None,
            "current_session_id": active.id if active else None,
            "connected_at": active.activated_at if active else None,
            "active_owned_by_me": bool(active and active.user_id == current_user.id),
            "is_pending": pending is not None,
            "pending_session_id": pending.id if pending else None,
            "pending_user_name": (
                (pending.display_name or pending.username) if pending else None
            ),
            "pending_since": pending.connected_at if pending else None,
            "pending_owned_by_me": bool(
                pending and pending.user_id == current_user.id
            ),
        }
    return result


async def _accessible_vm(
    vm_id: int,
    current_user: User,
    db: AsyncSession,
) -> VirtualMachine:
    vm = (
        await db.execute(select(VirtualMachine).where(VirtualMachine.id == vm_id))
    ).scalar_one_or_none()
    if vm is None or not await can_access_resource(db, current_user, vm):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "虚拟机不存在或无权访问")
    return vm


@router.get("", response_model=list[VMResponse])
async def list_my_vms(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: object = Depends(require_permission("portal:vm:read")),
) -> list[dict]:
    """当前用户可访问的虚拟机列表。"""
    visible_ids = await visible_resource_ids(db, current_user, "vm")
    visible = list(
        (
            await db.execute(
                select(VirtualMachine).options(noload(VirtualMachine.roles)).where(
                    VirtualMachine.enabled.is_(True),
                    (
                        VirtualMachine.id.in_(visible_ids)
                        if visible_ids
                        else False
                    ),
                )
            )
        ).scalars().unique().all()
    )

    visible.sort(key=lambda v: (v.sort_order or 0, v.id))
    metrics = await _connection_metrics(db, visible, current_user)
    tenant_names = await _tenant_names(db, {int(vm.tenant_id) for vm in visible})
    tenant_id = current_tenant_id(current_user)
    return [
        _vm_to_dict(
            v,
            metrics.get(v.id),
            tenant_name=tenant_names.get(int(v.tenant_id)),
            access_scope=(
                "owned" if int(v.tenant_id) == tenant_id else "shared"
            ),
        )
        for v in visible
    ]


@router.post("/{vm_id}/connect")
async def connect_vm(
    vm_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _: object = Depends(require_permission("portal:vm:connect")),
) -> dict:
    """创建连接会话；同一虚拟机有活跃会话时拒绝并发占用。"""
    await _accessible_vm(vm_id, current_user, db)
    # 串行化同一虚拟机的连接请求，避免并发点击创建两个活跃会话。
    await db.execute(select(func.pg_advisory_xact_lock(900_000 + vm_id)))
    await _expire_stale_connections(db)
    now = datetime.now(timezone.utc)
    active = (
        await db.execute(
            select(VMConnectionSession)
            .where(
                VMConnectionSession.vm_id == vm_id,
                VMConnectionSession.ended_at.is_(None),
                VMConnectionSession.activated_at.is_not(None),
                VMConnectionSession.last_heartbeat_at >= now - HEARTBEAT_TIMEOUT,
            )
            .order_by(VMConnectionSession.last_heartbeat_at.desc())
        )
    ).scalars().first()
    if active is not None:
        await db.commit()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"虚拟机当前由 {active.display_name or active.username or '其他用户'} 使用",
        )

    pending = (
        await db.execute(
            select(VMConnectionSession)
            .where(
                VMConnectionSession.vm_id == vm_id,
                VMConnectionSession.ended_at.is_(None),
                VMConnectionSession.activated_at.is_(None),
                VMConnectionSession.last_heartbeat_at >= now - PENDING_TIMEOUT,
            )
            .order_by(VMConnectionSession.last_heartbeat_at.desc())
        )
    ).scalars().first()
    if pending is not None:
        if pending.user_id == current_user.id:
            # 浏览器协议确认被忽略后，同一用户可以重新唤起协议而不重复创建会话。
            pending.last_heartbeat_at = now
            await db.commit()
            return _connection_start_payload(pending)
        await db.commit()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"虚拟机正在由 {pending.display_name or pending.username or '其他用户'} 准备连接",
        )

    session = VMConnectionSession(
        tenant_id=current_tenant_id(current_user),
        vm_id=vm_id,
        user_id=current_user.id,
        username=current_user.username,
        display_name=current_user.display_name,
        client_ip=_request_ip(request),
        session_token=secrets.token_urlsafe(32),
        connected_at=now,
        last_heartbeat_at=now,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return _connection_start_payload(session)


@router.post("/{vm_id}/remind")
async def remind_active_vm_user(
    vm_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _: object = Depends(require_permission("portal:vm:read")),
) -> dict:
    """提醒当前使用人；站内通知必发，飞书仅在已绑定 open_id 时发送。"""
    vm = await _accessible_vm(vm_id, current_user, db)
    await _expire_stale_connections(db)
    now = datetime.now(timezone.utc)
    session = (
        await db.execute(
            select(VMConnectionSession)
            .where(
                VMConnectionSession.vm_id == vm_id,
                VMConnectionSession.ended_at.is_(None),
                VMConnectionSession.activated_at.is_not(None),
                VMConnectionSession.last_heartbeat_at >= now - HEARTBEAT_TIMEOUT,
            )
            .order_by(VMConnectionSession.last_heartbeat_at.desc())
        )
    ).scalars().first()
    if session is None:
        await db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "虚拟机当前无人使用，无需提醒")
    if session.user_id == current_user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "无需提醒自己")

    target_user = (
        await db.execute(select(User).where(User.id == session.user_id))
    ).scalar_one_or_none()
    if target_user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "虚拟机使用人账号不存在")

    requester_name = current_user.display_name or current_user.username
    target_name = target_user.display_name or target_user.username
    station_message = (
        f"{requester_name}用户：我需要使用虚拟机「{vm.name}」，"
        "请问什么时候虚拟机使用完？具体请在飞书继续协商。"
    )
    notification_id = f"vm-use-request-{vm.id}-{uuid.uuid4().hex}"
    await upsert_notification(
        db,
        int(session.tenant_id),
        target_user.username,
        {
            "id": notification_id,
            "type": "warning",
            "title": "虚拟机使用请求",
            "description": station_message,
            "href": "/app-center/vms",
            "createdAt": now_ms(),
        },
        reset_state=True,
    )
    await db.commit()

    binding = (
        await db.execute(
            select(FeishuBinding).where(FeishuBinding.user_id == target_user.id)
        )
    ).scalar_one_or_none()
    feishu_result = None
    if binding is not None and binding.open_id:
        feishu_text = (
            f"小汇机器人提醒你：{requester_name}请求使用「{vm.name}」虚拟机。"
            "具体请在飞书继续协商。"
        )
        feishu_result = await send_text_to_open_id(binding.open_id, feishu_text)

    return {
        "ok": True,
        "target_user": target_name,
        "notification_id": notification_id,
        "feishu_sent": bool(feishu_result and feishu_result.ok),
        "feishu_status": (
            "sent"
            if feishu_result and feishu_result.ok
            else "no_binding"
            if binding is None
            else "send_failed"
        ),
        "feishu_message": feishu_result.message if feishu_result else "使用人未绑定飞书 open_id",
    }


@router.post("/{vm_id}/disconnect")
async def disconnect_vm(
    vm_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _: object = Depends(require_permission("portal:vm:read")),
) -> dict:
    """当前用户主动结束自己的虚拟机会话。"""
    await _accessible_vm(vm_id, current_user, db)
    active = (
        await db.execute(
            select(VMConnectionSession)
            .where(
                VMConnectionSession.vm_id == vm_id,
                VMConnectionSession.user_id == current_user.id,
                VMConnectionSession.ended_at.is_(None),
            )
            .order_by(VMConnectionSession.last_heartbeat_at.desc())
        )
    ).scalars().first()
    if active is not None:
        active.ended_at = datetime.now(timezone.utc)
        active.end_reason = "manual"
        await db.commit()
    return {"ok": True}


@router.post("/sessions/{session_id}/heartbeat")
async def heartbeat_vm_session(
    session_id: int,
    token: Optional[str] = Header(None, alias="X-Session-Token"),
    legacy_token: Optional[str] = Query(None, alias="token"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """连接脚本心跳，使用会话随机令牌，不接受用户 JWT。"""
    session_token = token or legacy_token or ""
    session = (
        await db.execute(
            select(VMConnectionSession).where(
                VMConnectionSession.id == session_id,
                VMConnectionSession.session_token == session_token,
            )
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "连接会话不存在")
    if session.ended_at is not None:
        raise HTTPException(status.HTTP_410_GONE, "连接会话已结束")
    now = datetime.now(timezone.utc)
    if _pending_session_expired(session, now):
        session.ended_at = now
        session.end_reason = "pending_timeout"
        await db.commit()
        raise HTTPException(status.HTTP_410_GONE, "连接票据已过期，请重新发起连接")
    activated = session.activated_at is None
    if activated:
        session.activated_at = now
    session.last_heartbeat_at = now
    await db.commit()
    return {
        "ok": True,
        "activated": activated,
        "last_heartbeat_at": session.last_heartbeat_at,
    }


@router.post("/sessions/{session_id}/end")
async def end_vm_session(
    session_id: int,
    token: Optional[str] = Header(None, alias="X-Session-Token"),
    legacy_token: Optional[str] = Query(None, alias="token"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """连接脚本检测到 mstsc 退出后回报结束。"""
    session_token = token or legacy_token or ""
    session = (
        await db.execute(
            select(VMConnectionSession).where(
                VMConnectionSession.id == session_id,
                VMConnectionSession.session_token == session_token,
            )
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "连接会话不存在")
    if session.ended_at is None:
        session.ended_at = datetime.now(timezone.utc)
        session.end_reason = "remote_exit"
        await db.commit()
    return {"ok": True, "ended_at": session.ended_at}


@router.post("/sessions/{session_id}/rdp")
async def rdp_session_credentials(
    session_id: int,
    response: Response,
    token: Optional[str] = Header(None, alias="X-Session-Token"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """仅供连接脚本按一次性会话令牌读取 RDP 凭据。"""
    response.headers["Cache-Control"] = "no-store"
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "缺少会话令牌")
    session = (
        await db.execute(
            select(VMConnectionSession).where(
                VMConnectionSession.id == session_id,
                VMConnectionSession.session_token == token,
            )
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "连接会话不存在")
    if session.ended_at is not None:
        raise HTTPException(status.HTTP_410_GONE, "连接会话已结束")
    now = datetime.now(timezone.utc)
    if _pending_session_expired(session, now):
        session.ended_at = now
        session.end_reason = "pending_timeout"
        await db.commit()
        raise HTTPException(status.HTTP_410_GONE, "连接票据已过期，请重新发起连接")
    if session.activated_at is None:
        # 用户已经确认 PowerShell；刷新待启动票据，等待 mstsc 启动后的首次心跳。
        session.last_heartbeat_at = now
        await db.commit()
    vm = (
        await db.execute(
            select(VirtualMachine).where(VirtualMachine.id == session.vm_id)
        )
    ).scalar_one_or_none()
    if vm is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "虚拟机不存在")
    return {
        "name": vm.name,
        "ip": vm.ip,
        "port": vm.port,
        "username": vm.username,
        "password": decrypt_password(vm.password_cipher or vm.password),
    }


# admin/gm router
admin_router = APIRouter(
    prefix="/vms",
    tags=["vms-admin"],
)


async def _resolve_vm_roles(
    db: AsyncSession,
    *,
    tenant_id: int,
    iam_role_ids: list[int] | None,
    legacy_role_ids: list[int] | None,
) -> list[IAMRole]:
    if iam_role_ids is not None:
        ids = set(iam_role_ids)
        if not ids:
            return []
        rows = (
            await db.execute(
                select(IAMRole).where(
                    IAMRole.id.in_(ids),
                    IAMRole.tenant_id == tenant_id,
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        if len(rows) != len(ids):
            raise HTTPException(400, "部分 IAM 角色不存在或不属于当前租户")
        return list(rows)
    legacy_ids = set(legacy_role_ids or [])
    if not legacy_ids:
        return []
    rows = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.legacy_role_id.in_(legacy_ids),
                IAMRole.tenant_id == tenant_id,
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    if len(rows) != len(legacy_ids):
        raise HTTPException(400, "部分旧角色不存在或无法映射到 IAM 角色")
    return list(rows)


@admin_router.get(
    "/all",
    response_model=list[VMResponse],
    dependencies=[Depends(require_permission("portal:vm:manage"))],
)
async def list_all_vms(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    tenant_id = current_tenant_id(current_user)
    result = await db.execute(
        select(VirtualMachine)
        .options(noload(VirtualMachine.roles))
        .where(VirtualMachine.tenant_id == tenant_id)
        .order_by(VirtualMachine.sort_order.asc(), VirtualMachine.id.asc())
    )
    vms = list(result.scalars().unique().all())
    tenant_names = await _tenant_names(db, {int(vm.tenant_id) for vm in vms})
    return [
        _vm_to_dict(
            v,
            roles=await roles_for_resource(db, tenant_id, "vm", v.id),
            tenant_name=tenant_names.get(int(v.tenant_id)),
            access_scope="owned",
        )
        for v in vms
    ]


@admin_router.post(
    "",
    response_model=VMResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("portal:vm:manage"))],
)
async def create_vm(
    req: VMCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tenant_id = current_tenant_id(current_user)
    dup = await db.execute(
        select(VirtualMachine).where(
            func.lower(VirtualMachine.name) == req.name.lower(),
            VirtualMachine.ip == req.ip,
            VirtualMachine.port == (req.port or 3389),
        )
    )
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"虚拟机 '{req.name}' 已存在")
    vm = VirtualMachine(
        tenant_id=tenant_id,
        name=req.name, ip=req.ip, port=req.port or 3389,
        username=req.username,
        password=None,
        password_cipher=encrypt_password(req.password or "") or None,
        password_key_version=os.getenv("VM_CREDENTIAL_KEY_VERSION", "v1"),
        password_updated_at=datetime.now(timezone.utc),
        description=req.description,
        sort_order=req.sort_order or 0, enabled=req.enabled,
    )
    db.add(vm)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"虚拟机 '{req.name}' 已存在",
        ) from exc
    await db.refresh(vm)
    roles = await _resolve_vm_roles(
        db,
        tenant_id=tenant_id,
        iam_role_ids=req.iam_role_ids,
        legacy_role_ids=req.role_ids,
    )
    await set_resource_grants(
        db,
        tenant_id=tenant_id,
        resource_type="vm",
        resource_id=vm.id,
        iam_role_ids=[int(role.id) for role in roles],
        created_by=int(current_user.iam_user_id),
    )
    await write_audit(
        db,
        current_user,
        "portal",
        "vm_create",
        "vm",
        str(vm.id),
        after={
            "vm": _vm_audit_snapshot(vm),
            "roles": _vm_role_audit_snapshot(roles),
        },
    )
    await db.commit()
    return _vm_to_dict(
        vm,
        roles=roles,
        tenant_name=(await _tenant_names(db, {tenant_id})).get(tenant_id),
    )


@admin_router.put(
    "/{vm_id}",
    response_model=VMResponse,
    dependencies=[Depends(require_permission("portal:vm:manage"))],
)
async def update_vm(
    vm_id: int,
    req: VMUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tenant_id = current_tenant_id(current_user)
    result = await db.execute(select(VirtualMachine).where(VirtualMachine.id == vm_id))
    vm = result.scalar_one_or_none()
    if vm is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "虚拟机不存在")
    if int(vm.tenant_id) != tenant_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "共享虚拟机只能查看，不能在当前租户修改")
    before = _vm_audit_snapshot(vm)
    data = req.model_dump(exclude_unset=True)
    candidate_name = str(data.get("name", vm.name))
    candidate_ip = str(data.get("ip", vm.ip))
    candidate_port = int(data.get("port", vm.port))
    duplicate = (
        await db.execute(
            select(VirtualMachine.id).where(
                VirtualMachine.id != vm.id,
                func.lower(VirtualMachine.name) == candidate_name.lower(),
                VirtualMachine.ip == candidate_ip,
                VirtualMachine.port == candidate_port,
            )
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "虚拟机名称、IP 和端口组合已存在")
    for k, v in data.items():
        if k == "password":
            if v:
                vm.password = None
                vm.password_cipher = encrypt_password(str(v))
                vm.password_key_version = os.getenv("VM_CREDENTIAL_KEY_VERSION", "v1")
                vm.password_updated_at = datetime.now(timezone.utc)
            continue
        if v is not None:
            setattr(vm, k, v)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "虚拟机名称、IP 和端口组合已存在",
        ) from exc
    await db.refresh(vm)
    roles = await roles_for_resource(db, tenant_id, "vm", vm.id)
    await write_audit(
        db,
        current_user,
        "portal",
        "vm_update",
        "vm",
        str(vm.id),
        before=before,
        after=_vm_audit_snapshot(vm),
    )
    await db.commit()
    return _vm_to_dict(
        vm,
        roles=roles,
        tenant_name=(await _tenant_names(db, {int(vm.tenant_id)})).get(int(vm.tenant_id)),
    )


@admin_router.put("/{vm_id}/roles", response_model=VMResponse)
async def set_vm_roles(
    vm_id: int,
    req: VMRolesUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tenant_id = current_tenant_id(current_user)
    result = await db.execute(select(VirtualMachine).where(VirtualMachine.id == vm_id))
    vm = result.scalar_one_or_none()
    if vm is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "虚拟机不存在")
    scope = await resource_access_scope(
        db,
        tenant_id=tenant_id,
        resource_type="vm",
        resource_id=int(vm.id),
        owner_tenant_id=int(vm.tenant_id),
    )
    if scope is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "虚拟机不存在或未共享给当前租户")
    required = "portal:vm:manage" if scope == "owned" else "portal:vm:grant"
    permissions = current_permissions(current_user)
    if "*" not in permissions and required not in permissions:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"权限不足：需要 {required}")
    before_roles = await roles_for_resource(db, tenant_id, "vm", vm.id)
    roles = await _resolve_vm_roles(
        db,
        tenant_id=tenant_id,
        iam_role_ids=req.iam_role_ids,
        legacy_role_ids=req.role_ids,
    )
    await set_resource_grants(
        db,
        tenant_id=tenant_id,
        resource_type="vm",
        resource_id=vm.id,
        iam_role_ids=[int(role.id) for role in roles],
        created_by=int(current_user.iam_user_id),
    )
    await write_audit(
        db,
        current_user,
        "portal",
        "vm_roles_update",
        "vm",
        str(vm.id),
        before={
            "access_scope": str(scope),
            "roles": _vm_role_audit_snapshot(before_roles),
        },
        after={
            "access_scope": str(scope),
            "roles": _vm_role_audit_snapshot(roles),
        },
    )
    await db.commit()
    return _vm_to_dict(
        vm,
        roles=roles,
        tenant_name=(await _tenant_names(db, {int(vm.tenant_id)})).get(int(vm.tenant_id)),
        access_scope=str(scope),
    )


@admin_router.delete(
    "/{vm_id}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_permission("portal:vm:manage"))],
)
async def delete_vm(
    vm_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    tenant_id = current_tenant_id(current_user)
    result = await db.execute(select(VirtualMachine).where(VirtualMachine.id == vm_id))
    vm = result.scalar_one_or_none()
    if vm is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "虚拟机不存在")
    if int(vm.tenant_id) != tenant_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "共享虚拟机不能在当前租户删除")
    await purge_resource_sharing(
        db,
        current_tenant_id=tenant_id,
        resource_type="vm",
        resource_id=int(vm.id),
    )
    await write_audit(
        db,
        current_user,
        "portal",
        "vm_delete",
        "vm",
        str(vm.id),
        before=_vm_audit_snapshot(vm),
    )
    await db.execute(
        delete(Favorite).where(
            Favorite.resource_type == "vm",
            Favorite.resource_id == vm.id,
        )
    )
    await db.delete(vm)
    await db.commit()


def _vm_to_dict(
    vm: VirtualMachine,
    metrics: dict | None = None,
    roles: list[IAMRole] | None = None,
    tenant_name: str | None = None,
    access_scope: str = "owned",
) -> dict:
    data = {
        "id": vm.id, "tenant_id": int(vm.tenant_id),
        "tenant_name": tenant_name,
        "owner_tenant_id": int(vm.tenant_id),
        "owner_tenant_name": tenant_name,
        "access_scope": access_scope,
        "name": vm.name, "ip": vm.ip, "port": vm.port,
        "username": vm.username, "password_configured": bool(vm.password_cipher or vm.password),
        "description": vm.description,
        "sort_order": vm.sort_order, "enabled": vm.enabled,
        "created_at": vm.created_at, "updated_at": vm.updated_at,
        "roles": [
            {
                "id": int(role.id),
                "name": role.role_name,
                "role_code": role.role_code,
            }
            for role in (roles or [])
        ],
        "iam_role_ids": [int(role.id) for role in (roles or [])],
        "legacy_role_ids": [
            int(role.legacy_role_id)
            for role in (roles or [])
            if role.legacy_role_id
        ],
    }
    data.update(metrics or {})
    return data


for route in admin_router.routes:
    router.routes.append(route)  # type: ignore[attr-defined]
