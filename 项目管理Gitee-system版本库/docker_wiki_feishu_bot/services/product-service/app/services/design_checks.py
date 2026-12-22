"""设计任务承接确认：批次、回复和统计。"""
from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from feishu_api_bot import send_card

from ..db import SessionLocal, init_db
from ..models import (
    DesignCheckBatch,
    DesignCheckRecipient,
    DesignCheckResponseEvent,
    DesignCheckSummaryDelivery,
    DesignPerson,
    GroupBotMapping,
    GroupChat,
)
from .bots import get_bot_by_app_id, get_default_bot
from .product_settings import (
    get_design_check_bot_app_id,
    get_design_check_chat_id,
)

LOCAL_TZ = ZoneInfo("Asia/Shanghai")
DEFAULT_CHAT_ID = "oc_573f1235277381b02df28ba6c2f01609"
SUPERVISOR_NAME = os.getenv("DESIGN_CHECK_SUPERVISOR_NAME", "孙玥").strip()
SUPERVISOR_OPEN_ID = os.getenv(
    "DESIGN_CHECK_SUPERVISOR_OPEN_ID", "ou_1c950f7c90ec19e8f8758c00cf76ff51"
).strip()
SUMMARY_PRIVATE_TARGET = (
    os.getenv("DESIGN_CHECK_SUMMARY_PRIVATE_TARGET", "").strip()
    or SUPERVISOR_OPEN_ID
)
CHECK_DEADLINE = time(9, 30)
ANSWER_LABELS = {"no_change": "不需要修改", "updated": "已修改"}
SUMMARY_CHANNEL_GROUP = "group"
SUMMARY_CHANNEL_SUPERVISOR = "supervisor_private"
SUMMARY_CHANNEL_SUPERVISOR_TEST = "supervisor_test"


def _now() -> datetime:
    return datetime.now(LOCAL_TZ).replace(tzinfo=None)


def _parse_day(value: str | None) -> date:
    return date.fromisoformat(value) if value else date.today()


def _at(open_id: str, fallback: str = "") -> str:
    return f"<at id={open_id}>{fallback}</at>" if open_id else fallback


def _get_group(db, chat_id: str | None = None) -> GroupChat:
    wanted_chat_id = str(chat_id or get_design_check_chat_id()).strip()
    group = (
        db.query(GroupChat)
        .filter(GroupChat.chat_id == wanted_chat_id)
        .first()
    )
    if not group:
        raise RuntimeError(f"群聊未配置: {wanted_chat_id}")
    return group


def _get_bot_app_id(db, group: GroupChat) -> str:
    mapping = (
        db.query(GroupBotMapping)
        .filter(GroupBotMapping.group_id == group.id)
        .first()
    )
    app_id = mapping.bot_app_id if mapping else ""
    if not app_id:
        app_id = get_design_check_bot_app_id()
    if not app_id:
        default_bot = get_default_bot(include_secrets=False)
        app_id = default_bot["app_id"] if default_bot else ""
    if not app_id:
        raise RuntimeError("未配置可用于发送设计确认卡片的机器人")
    return app_id


def ensure_design_batch(
    *,
    check_date: date | None = None,
    is_test: bool = False,
    deadline_minutes: int = 30,
    trigger_source: str = "schedule",
    chat_id: str | None = None,
) -> dict[str, Any]:
    """创建或取得当天批次。正式批次与新员工名单均在此刻冻结。"""
    init_db()
    check_date = check_date or date.today()
    db = SessionLocal()
    try:
        group = _get_group(db, chat_id)
        batch = (
            db.query(DesignCheckBatch)
            .filter(
                DesignCheckBatch.check_date == check_date.isoformat(),
                DesignCheckBatch.chat_id == group.chat_id,
                DesignCheckBatch.is_test == is_test,
            )
            .first()
        )
        if batch:
            return {"batch_id": batch.id, "created": False, "message_id": batch.message_id}

        people = (
            db.query(DesignPerson)
            .filter(DesignPerson.enabled == True)  # noqa: E712
            .order_by(DesignPerson.sort_order, DesignPerson.name)
            .all()
        )
        if not people:
            raise RuntimeError("没有参与每日统计的设计人员")

        now = _now()
        deadline = (
            now + timedelta(minutes=max(1, deadline_minutes))
            if is_test
            else datetime.combine(check_date, CHECK_DEADLINE)
        )
        batch = DesignCheckBatch(
            check_date=check_date.isoformat(),
            chat_id=group.chat_id,
            chat_name=group.name,
            bot_app_id=_get_bot_app_id(db, group),
            deadline_at=deadline,
            status="open",
            is_test=is_test,
            trigger_source=trigger_source,
        )
        db.add(batch)
        db.flush()
        for person in people:
            person_id = getattr(person, "id", None)
            name = person["name"] if isinstance(person, dict) else person.name
            open_id = (
                person["open_id"] if isinstance(person, dict) else person.open_id
            )
            db.add(
                DesignCheckRecipient(
                    batch_id=batch.id,
                    person_id=person_id,
                    name=name,
                    open_id=open_id,
                )
            )
        db.commit()
        return {"batch_id": batch.id, "created": True, "message_id": ""}
    finally:
        db.close()


def send_design_check(
    *,
    check_date: date | None = None,
    is_test: bool = False,
    deadline_minutes: int = 30,
    trigger_source: str = "schedule",
    chat_id: str | None = None,
) -> dict[str, Any]:
    """发送或补发当天卡片。已有 message_id 时直接跳过，避免重复发送。"""
    check_date = check_date or date.today()
    batch_result = ensure_design_batch(
        check_date=check_date,
        is_test=is_test,
        deadline_minutes=deadline_minutes,
        trigger_source=trigger_source,
        chat_id=chat_id,
    )
    db = SessionLocal()
    try:
        batch = db.get(DesignCheckBatch, batch_result["batch_id"])
        if not batch:
            raise RuntimeError("设计确认批次不存在")
        if batch.message_id:
            return {
                "status": "skipped",
                "batch_id": batch.id,
                "message_id": batch.message_id,
                "reason": "当天卡片已发送",
            }

        recipients = (
            db.query(DesignCheckRecipient)
            .filter(DesignCheckRecipient.batch_id == batch.id)
            .order_by(DesignCheckRecipient.name)
            .all()
        )
        bot = get_bot_by_app_id(batch.bot_app_id, include_secrets=True)
        if not bot:
            raise RuntimeError(f"机器人未配置: {batch.bot_app_id}")

        mentions = " ".join(_at(item.open_id, item.name) for item in recipients)
        deadline_text = batch.deadline_at.strftime("%H:%M")
        elements = [
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": (
                        f"**{batch.check_date} 设计任务承接确认**\n"
                        f"请以下设计确认：今天可接任务的时间是否需要修改？\n\n{mentions}"
                    ),
                },
            },
            {"tag": "hr"},
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"请在 **{deadline_text} 前**选择回复：",
                },
            },
            {
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "不需要修改"},
                        "type": "default",
                        "value": {
                            "batch_id": str(batch.id),
                            "answer": "no_change",
                            "label": "不需要修改",
                        },
                    },
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "已修改"},
                        "type": "primary",
                        "value": {
                            "batch_id": str(batch.id),
                            "answer": "updated",
                            "label": "已修改",
                        },
                    },
                ],
            },
            {
                "tag": "note",
                "elements": [
                    {
                        "tag": "plain_text",
                        "content": (
                            f"批次 ID：{batch.id}"
                            + ("（测试批次）" if batch.is_test else "")
                        ),
                    }
                ],
            },
        ]
        title = f"📋 设计可接任务时间确认（{batch.check_date}）"
        ok, result = send_card(
            chat_id=batch.chat_id,
            header_title=title,
            elements=elements,
            footer_text="如按钮无法使用，请引用本消息回复“不需要修改”或“已修改”。",
            header_color="blue",
            app_id=bot["app_id"],
            app_secret=bot["app_secret"],
        )
        if ok:
            batch.message_id = result
            batch.error = ""
            batch.status = "open"
            db.commit()
            return {
                "status": "success",
                "batch_id": batch.id,
                "message_id": result,
                "recipient_count": len(recipients),
            }

        batch.status = "failed"
        batch.error = str(result)
        db.commit()
        return {"status": "failed", "batch_id": batch.id, "error": result}
    finally:
        db.close()


def _find_batch(
    db,
    *,
    batch_id: int | None,
    parent_message_id: str,
    root_message_id: str,
) -> DesignCheckBatch | None:
    if batch_id:
        return db.get(DesignCheckBatch, batch_id)
    for message_id in (parent_message_id, root_message_id):
        if not message_id:
            continue
        batch = (
            db.query(DesignCheckBatch)
            .filter(DesignCheckBatch.message_id == message_id)
            .first()
        )
        if batch:
            return batch
    return None


def record_design_response(
    *,
    open_id: str,
    answer: str,
    source: str,
    batch_id: int | None = None,
    response_message_id: str = "",
    parent_message_id: str = "",
    root_message_id: str = "",
    raw_text: str = "",
) -> dict[str, Any]:
    """按操作人 open_id 写回复；非名单、非本批次和重复回复均幂等处理。"""
    init_db()
    normalized_answer = str(answer or "").strip()
    if normalized_answer not in ANSWER_LABELS:
        return {"status": "invalid_answer", "message": "回复选项无效"}

    db = SessionLocal()
    try:
        batch = _find_batch(
            db,
            batch_id=batch_id,
            parent_message_id=parent_message_id,
            root_message_id=root_message_id,
        )
        if not batch:
            return {"status": "batch_not_found", "message": "未找到对应的提醒批次"}
        if batch.check_date != date.today().isoformat():
            return {"status": "expired", "message": "该提醒批次已过期"}
        if (
            str(source or "") == "button"
            and response_message_id
            and batch.message_id
            and response_message_id != batch.message_id
        ):
            return {
                "status": "stale_card",
                "message": "该卡片已被新测试卡片替代，请使用最新卡片",
            }

        received_at = _now()
        edit_lock_at = batch.deadline_at - timedelta(minutes=5)
        if received_at >= batch.deadline_at:
            return {
                "status": "closed",
                "message": "已超过 09:30，回复已关闭",
            }

        recipient = (
            db.query(DesignCheckRecipient)
            .filter(
                DesignCheckRecipient.batch_id == batch.id,
                DesignCheckRecipient.open_id == str(open_id or "").strip(),
            )
            .with_for_update()
            .first()
        )
        if not recipient:
            return {"status": "not_in_roster", "message": "你不在本次设计确认名单内"}

        previous_answer = str(recipient.answer or "")
        if received_at >= edit_lock_at and previous_answer:
            db.add(
                DesignCheckResponseEvent(
                    batch_id=batch.id,
                    recipient_id=recipient.id,
                    person_name=recipient.name,
                    open_id=recipient.open_id,
                    previous_answer=previous_answer,
                    answer=normalized_answer,
                    answer_label=ANSWER_LABELS[normalized_answer],
                    source=str(source or "button"),
                    message_id=str(response_message_id or "")[:100],
                    raw_text=str(raw_text or "")[:2000],
                    result="locked",
                    accepted=False,
                    attempted_at=received_at,
                )
            )
            db.commit()
            return {
                "status": "locked",
                "message": f"已记录：{recipient.answer_label}",
                "person": recipient.name,
                "answer_label": recipient.answer_label,
            }

        is_update = bool(previous_answer)
        recipient.answer = normalized_answer
        recipient.answer_label = ANSWER_LABELS[normalized_answer]
        recipient.response_source = str(source or "button")
        recipient.response_message_id = str(response_message_id or "")[:100]
        recipient.response_text = str(raw_text or "")[:2000]
        recipient.responded_at = received_at
        recipient.is_late = False
        db.add(
            DesignCheckResponseEvent(
                batch_id=batch.id,
                recipient_id=recipient.id,
                person_name=recipient.name,
                open_id=recipient.open_id,
                previous_answer=previous_answer,
                answer=normalized_answer,
                answer_label=ANSWER_LABELS[normalized_answer],
                source=str(source or "button"),
                message_id=str(response_message_id or "")[:100],
                raw_text=str(raw_text or "")[:2000],
                result="updated" if is_update else "accepted",
                accepted=True,
                attempted_at=received_at,
            )
        )

        recipients = (
            db.query(DesignCheckRecipient)
            .filter(DesignCheckRecipient.batch_id == batch.id)
            .all()
        )
        responded = sum(1 for item in recipients if item.answer)
        if responded == len(recipients):
            batch.status = "completed"
        else:
            batch.status = "open"
        db.commit()
        return {
            "status": "accepted",
            "message": (
                f"已更新：{recipient.answer_label}"
                if is_update
                else f"已记录：{recipient.answer_label}"
            ),
            "person": recipient.name,
            "answer_label": recipient.answer_label,
            "changed": is_update,
            "single_response_window": received_at >= edit_lock_at,
            "is_late": recipient.is_late,
            "responded": responded,
            "total": len(recipients),
        }
    finally:
        db.close()


def _build_finalize_elements(
    batch: DesignCheckBatch,
    recipients: list[DesignCheckRecipient],
    missing: list[DesignCheckRecipient],
    on_time: list[DesignCheckRecipient],
    late: list[DesignCheckRecipient],
) -> list[dict[str, Any]]:
    if missing:
        missing_mentions = " ".join(_at(item.open_id, item.name) for item in missing)
        summary_content = (
            f"截至 {batch.deadline_at.strftime('%H:%M')}，仍有 "
            f"**{len(missing)} 人**未完成可接任务时间确认：\n\n"
            f"{missing_mentions}\n\n"
            f"请 {_at(SUPERVISOR_OPEN_ID, SUPERVISOR_NAME)} 跟进。"
        )
    else:
        summary_content = (
            f"截至 {batch.deadline_at.strftime('%H:%M')}，"
            "名单内设计人员已全部完成确认。"
        )

    return [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": summary_content,
            },
        },
        {"tag": "hr"},
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": (
                    f"**统计**：应回复 {len(recipients)} 人，"
                    f"按时回复 {len(on_time)} 人，"
                    f"逾期回复 {len(late)} 人，"
                    f"未回复 {len(missing)} 人。"
                ),
            },
        },
    ]


def _build_supervisor_elements(
    batch: DesignCheckBatch,
    recipients: list[DesignCheckRecipient],
    missing: list[DesignCheckRecipient],
    on_time: list[DesignCheckRecipient],
    late: list[DesignCheckRecipient],
) -> list[dict[str, Any]]:
    """孙玥私聊卡片：保留统计，并逐人列出选择结果。"""
    result_lines = []
    for item in recipients:
        if not item.answer:
            choice = "未回复"
            timing = ""
        else:
            choice = item.answer_label or ANSWER_LABELS.get(item.answer, item.answer)
            timing = "逾期" if item.is_late else "按时"
            if item.responded_at:
                timing = f"{timing} {item.responded_at.strftime('%H:%M')}"
        suffix = f"（{timing}）" if timing else ""
        result_lines.append(f"- {item.name}：{choice}{suffix}")

    if missing:
        overview = (
            f"截至 {batch.deadline_at.strftime('%H:%M')}，仍有 "
            f"**{len(missing)} 人**未完成确认，请跟进。"
        )
    else:
        overview = (
            f"截至 {batch.deadline_at.strftime('%H:%M')}，"
            "名单内设计人员已全部完成确认。"
        )

    return [
        {
            "tag": "div",
            "text": {"tag": "lark_md", "content": overview},
        },
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": (
                    f"**统计**：应回复 {len(recipients)} 人，"
                    f"按时回复 {len(on_time)} 人，"
                    f"逾期回复 {len(late)} 人，"
                    f"未回复 {len(missing)} 人。"
                ),
            },
        },
        {"tag": "hr"},
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": (
                    f"**逐人选择结果（{len(recipients)} 人）**\n"
                    + "\n".join(result_lines)
                ),
            },
        },
    ]


def _summary_delivery(
    db,
    batch: DesignCheckBatch,
    channel: str,
    target: str,
) -> DesignCheckSummaryDelivery:
    delivery = (
        db.query(DesignCheckSummaryDelivery)
        .filter(
            DesignCheckSummaryDelivery.batch_id == batch.id,
            DesignCheckSummaryDelivery.channel == channel,
        )
        .first()
    )
    if delivery:
        if delivery.status != "sent" and delivery.target != target:
            delivery.target = target
        return delivery

    delivery = DesignCheckSummaryDelivery(
        batch_id=batch.id,
        channel=channel,
        target=target,
        status="pending",
    )
    # 兼容升级前已经成功群发、但尚无分通道投递记录的批次。
    if (
        channel == SUMMARY_CHANNEL_GROUP
        and batch.summary_sent_at
    ):
        delivery.status = "sent"
        delivery.message_id = batch.summary_message_id
        delivery.sent_at = batch.summary_sent_at
    db.add(delivery)
    db.flush()
    return delivery


def _supervisor_summary_channel(target: str) -> str:
    if target.startswith("oc_"):
        return SUMMARY_CHANNEL_SUPERVISOR_TEST
    return SUMMARY_CHANNEL_SUPERVISOR


def _send_summary_delivery(
    batch: DesignCheckBatch,
    delivery: DesignCheckSummaryDelivery,
    elements: list[dict[str, Any]],
    bot: dict[str, Any],
    has_missing: bool,
) -> dict[str, Any]:
    if delivery.channel == SUMMARY_CHANNEL_GROUP:
        label = "群聊汇总"
    elif delivery.channel == SUMMARY_CHANNEL_SUPERVISOR_TEST:
        label = "负责人汇总测试群"
    else:
        label = "负责人私聊"
    if delivery.status == "sent":
        return {
            "channel": delivery.channel,
            "label": label,
            "target": delivery.target,
            "status": "duplicate",
            "message_id": delivery.message_id,
        }
    if not delivery.target:
        delivery.status = "failed"
        delivery.error = "发送目标未配置"
        return {
            "channel": delivery.channel,
            "label": label,
            "target": "",
            "status": "failed",
            "error": "发送目标未配置",
        }

    ok, result = send_card(
        chat_id=delivery.target,
        header_title=f"⏰ 设计确认未回复汇总（{batch.check_date}）",
        elements=elements,
        footer_text="来源：产品部设计任务承接确认",
        header_color="orange" if has_missing else "green",
        app_id=bot["app_id"],
        app_secret=bot["app_secret"],
    )
    if ok:
        delivery.status = "sent"
        delivery.message_id = str(result)
        delivery.error = ""
        delivery.sent_at = _now()
        return {
            "channel": delivery.channel,
            "label": label,
            "target": delivery.target,
            "status": "success",
            "message_id": delivery.message_id,
        }

    delivery.status = "failed"
    delivery.error = str(result)
    return {
        "channel": delivery.channel,
        "label": label,
        "target": delivery.target,
        "status": "failed",
        "error": str(result),
    }


def finalize_design_check(
    *,
    check_date: date | None = None,
    batch_id: int | None = None,
) -> dict[str, Any]:
    """发送 09:30 未回复汇总，并通过 summary_sent_at 防重复。"""
    init_db()
    db = SessionLocal()
    try:
        if batch_id:
            batch = (
                db.query(DesignCheckBatch)
                .filter(DesignCheckBatch.id == batch_id)
                .with_for_update()
                .first()
            )
        else:
            check_date = check_date or date.today()
            batch = (
                db.query(DesignCheckBatch)
                .filter(
                    DesignCheckBatch.check_date == check_date.isoformat(),
                    DesignCheckBatch.chat_id == get_design_check_chat_id(),
                    DesignCheckBatch.is_test == False,  # noqa: E712
                )
                .with_for_update()
                .first()
            )
        if not batch:
            return {"status": "skipped", "reason": "未找到当天正式批次"}
        if not batch.message_id:
            return {"status": "skipped", "reason": "当天提醒卡片尚未发送"}

        recipients = (
            db.query(DesignCheckRecipient)
            .filter(DesignCheckRecipient.batch_id == batch.id)
            .order_by(DesignCheckRecipient.name)
            .all()
        )
        missing = [item for item in recipients if not item.answer]
        late = [
            item for item in recipients if item.answer and item.is_late
        ]
        on_time = [
            item for item in recipients if item.answer and not item.is_late
        ]

        group_elements = _build_finalize_elements(
            batch,
            recipients,
            missing,
            on_time,
            late,
        )
        supervisor_elements = _build_supervisor_elements(
            batch,
            recipients,
            missing,
            on_time,
            late,
        )
        bot = get_bot_by_app_id(batch.bot_app_id, include_secrets=True)
        if not bot:
            return {"status": "failed", "error": "发送机器人未配置"}

        group_delivery = _summary_delivery(
            db,
            batch,
            SUMMARY_CHANNEL_GROUP,
            batch.chat_id,
        )
        supervisor_delivery = _summary_delivery(
            db,
            batch,
            _supervisor_summary_channel(SUMMARY_PRIVATE_TARGET),
            SUMMARY_PRIVATE_TARGET,
        )
        already_complete = (
            group_delivery.status == "sent"
            and supervisor_delivery.status == "sent"
        )

        group_result = _send_summary_delivery(
            batch, group_delivery, group_elements, bot, bool(missing)
        )
        supervisor_result = _send_summary_delivery(
            batch, supervisor_delivery, supervisor_elements, bot, bool(missing)
        )

        if group_result["status"] in {"success", "duplicate"}:
            batch.summary_message_id = group_delivery.message_id
            batch.summary_sent_at = group_delivery.sent_at or batch.summary_sent_at

        failures = []
        if group_result["status"] == "failed":
            failures.append(f"群聊汇总: {group_result.get('error', '发送失败')}")
        if supervisor_result["status"] == "failed":
            failures.append(
                f"负责人私聊: {supervisor_result.get('error', '发送失败')}"
            )
        batch.error = "; ".join(failures)

        batch.status = "incomplete" if missing else "completed"
        db.commit()
        group_sent = group_delivery.status == "sent"
        supervisor_sent = supervisor_delivery.status == "sent"
        if group_sent and supervisor_sent:
            overall_status = "duplicate" if already_complete else "success"
        elif group_sent or supervisor_sent:
            overall_status = "partial"
        else:
            overall_status = "failed"
        return {
            "status": overall_status,
            "batch_id": batch.id,
            "summary_message_id": group_delivery.message_id,
            "supervisor_message_id": supervisor_delivery.message_id,
            "deliveries": [group_result, supervisor_result],
            "missing": [item.name for item in missing],
            "late": [item.name for item in late],
        }
    finally:
        db.close()


def _batch_summary(batch: DesignCheckBatch, recipients: list[DesignCheckRecipient]) -> dict[str, Any]:
    now = _now()
    items = []
    for recipient in recipients:
        if recipient.answer and recipient.is_late:
            status = "late"
            status_label = "逾期回复"
        elif recipient.answer:
            status = "responded"
            status_label = "按时回复"
        elif now < batch.deadline_at:
            status = "pending"
            status_label = "待回复"
        else:
            status = "missing"
            status_label = "未回复"
        items.append(
            {
                "id": recipient.id,
                "name": recipient.name,
                "open_id": recipient.open_id,
                "answer": recipient.answer,
                "answer_label": recipient.answer_label,
                "status": status,
                "status_label": status_label,
                "response_source": recipient.response_source,
                "response_message_id": recipient.response_message_id,
                "responded_at": recipient.responded_at.isoformat() if recipient.responded_at else None,
                "is_late": recipient.is_late,
            }
        )
    responded = sum(1 for item in items if item["answer"])
    late = sum(1 for item in items if item["status"] == "late")
    missing = sum(1 for item in items if item["status"] == "missing")
    pending = sum(1 for item in items if item["status"] == "pending")
    return {
        "id": batch.id,
        "check_date": batch.check_date,
        "chat_id": batch.chat_id,
        "chat_name": batch.chat_name,
        "message_id": batch.message_id,
        "deadline_at": batch.deadline_at.isoformat(),
        "status": batch.status,
        "is_test": batch.is_test,
        "summary_sent_at": batch.summary_sent_at.isoformat() if batch.summary_sent_at else None,
        "error": batch.error,
        "counts": {
            "total": len(items),
            "responded": responded,
            "on_time": responded - late,
            "late": late,
            "missing": missing,
            "pending": pending,
        },
        "recipients": items,
        "now": now.isoformat(),
    }


def get_design_check_stats(check_date: date | None = None) -> dict[str, Any]:
    init_db()
    check_date = check_date or date.today()
    db = SessionLocal()
    try:
        batches = (
            db.query(DesignCheckBatch)
            .filter(DesignCheckBatch.check_date == check_date.isoformat())
            .order_by(DesignCheckBatch.is_test, DesignCheckBatch.created_at.desc())
            .all()
        )
        result = []
        for batch in batches:
            recipients = (
                db.query(DesignCheckRecipient)
                .filter(DesignCheckRecipient.batch_id == batch.id)
                .order_by(DesignCheckRecipient.name)
                .all()
            )
            summary = _batch_summary(batch, recipients)
            deliveries = (
                db.query(DesignCheckSummaryDelivery)
                .filter(DesignCheckSummaryDelivery.batch_id == batch.id)
                .order_by(DesignCheckSummaryDelivery.channel)
                .all()
            )
            summary["summary_deliveries"] = [
                {
                    "channel": item.channel,
                    "target": item.target,
                    "status": item.status,
                    "message_id": item.message_id,
                    "error": item.error,
                    "sent_at": item.sent_at.isoformat() if item.sent_at else None,
                }
                for item in deliveries
            ]
            result.append(summary)
        return {"date": check_date.isoformat(), "batches": result}
    finally:
        db.close()
