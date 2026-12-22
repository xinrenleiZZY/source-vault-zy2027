"""飞书比价结果的可恢复投递。

每次发送先写入持久化记录，卡片与文件分别记录成功状态。临时网络/限流错误
按退避时间自动重试；永久错误或部分成功保留明细，供任务页人工补发。
"""

import time
from typing import Any

from . import store
from .feishu import notifier
from .report import push_price_report_to_feishu


RETRY_DELAYS_MS = (5_000, 30_000, 120_000)


def enqueue_report(
    campaign_id: int,
    *,
    chat_id: str = "",
    app_id: str = "",
    send_file: bool = True,
    only_failed: bool = False,
    requested_by: str = "",
) -> dict[str, Any]:
    """建立一次投递。only_failed 用于人工补发时避开已经成功的部分。"""
    cfg = store.get_campaign_feishu(campaign_id)
    target_chat = str(chat_id or cfg.get("feishu_chat_id") or "").strip()
    target_app = str(app_id or cfg.get("feishu_app_id") or "").strip()
    send_card = True
    retry_targets: set[str] | None = None
    if only_failed:
        recent = store.list_feishu_deliveries(campaign_id, limit=100)
        if recent:
            newest = max(int(row.get("created_at") or 0) for row in recent)
            latest_batch = [
                row for row in recent if int(row.get("created_at") or 0) == newest
            ]
            incomplete = [
                row for row in latest_batch
                if row.get("status") in {"retry", "partial", "failed"}
            ]
            if incomplete:
                send_card = any(
                    bool(row.get("send_card")) and not bool(row.get("card_sent"))
                    for row in incomplete
                )
                send_file = any(
                    bool(row.get("send_file")) and row.get("file_sent") is not True
                    for row in incomplete
                )
                retry_targets = {
                    str(row.get("chat_id") or "")
                    for row in incomplete
                    if (
                        (bool(row.get("send_card")) and not bool(row.get("card_sent")))
                        or (bool(row.get("send_file")) and row.get("file_sent") is not True)
                    )
                }
                if not send_card and not send_file:
                    send_card = True
    # 未指定任务群时，把全局白名单展开成独立投递。某个群失败不会拖累
    # 已成功的群，也不会在重试时向成功群重复发消息。
    targets = [target_chat] if target_chat else (
        list(notifier.chat_ids) if notifier.app_mode else [""]
    )
    if retry_targets is not None and retry_targets:
        targets = [target for target in targets if str(target or "") in retry_targets]
    if not targets:
        targets = [""]
    rows = [
        store.create_feishu_delivery(
            campaign_id=campaign_id,
            chat_id=target,
            app_id=target_app,
            send_card=send_card,
            send_file=send_file,
            requested_by=requested_by,
        )
        for target in targets
    ]
    primary = dict(rows[0])
    primary["batch_ids"] = [str(row.get("id") or "") for row in rows]
    return primary


async def deliver_claim(claim: dict[str, Any]) -> dict[str, Any]:
    """发送一条已 claim 的投递，并回写可重试状态。"""
    delivery_id = str(claim.get("id") or "")
    campaign_id = int(claim.get("campaign_id") or 0)
    want_card = bool(claim.get("send_card")) and not bool(claim.get("card_sent"))
    want_file = bool(claim.get("send_file")) and claim.get("file_sent") is not True
    try:
        result = await push_price_report_to_feishu(
            campaign_id,
            str(claim.get("chat_id") or ""),
            want_file,
            str(claim.get("app_id") or ""),
            send_card=want_card,
        )
    except Exception as exc:  # noqa: BLE001
        result = {
            "ok": False,
            "card_sent": False,
            "file_sent": False if want_file else None,
            "error": str(exc),
            "retryable": True,
            "provider_code": "unexpected_error",
        }

    card_sent = bool(claim.get("card_sent")) or (
        want_card and bool(result.get("card_sent"))
    )
    old_file_sent = claim.get("file_sent")
    if not bool(claim.get("send_file")):
        file_sent = None
    elif old_file_sent is True:
        file_sent = True
    elif want_file:
        file_sent = bool(result.get("file_sent"))
    else:
        file_sent = False if old_file_sent is False else None

    succeeded = (
        (not bool(claim.get("send_card")) or card_sent)
        and (not bool(claim.get("send_file")) or file_sent is True)
    )
    attempts = int(claim.get("attempts") or 0)
    max_attempts = max(1, int(claim.get("max_attempts") or 3))
    retryable = bool(result.get("retryable"))
    retry_scheduled = bool(not succeeded and retryable and attempts < max_attempts)
    next_attempt_at = 0
    if retry_scheduled:
        delay = RETRY_DELAYS_MS[min(max(0, attempts - 1), len(RETRY_DELAYS_MS) - 1)]
        next_attempt_at = int(time.time() * 1000) + delay
        status = "retry"
    elif succeeded:
        status = "success"
    elif card_sent or file_sent is True:
        status = "partial"
    else:
        status = "failed"

    result = {
        **result,
        "delivery_status": status,
        "attempt": attempts,
        "max_attempts": max_attempts,
        "retry_scheduled": retry_scheduled,
    }
    finished = store.finish_feishu_delivery(
        delivery_id,
        status=status,
        card_sent=card_sent,
        file_sent=file_sent,
        result=result,
        retryable=retryable,
        next_attempt_at=next_attempt_at,
    ) or {**claim, **result, "status": status}
    if status in {"retry", "partial", "failed"}:
        store.add_log(
            "warn" if status != "failed" else "error",
            "feishu",
            f"任务 {campaign_id} 飞书投递 {delivery_id[:8]} "
            f"{status}（第 {attempts}/{max_attempts} 次）："
            f"{result.get('error') or status}",
        )
    return finished


async def deliver_now(delivery_id: str) -> dict[str, Any] | None:
    claim = store.claim_feishu_delivery(delivery_id)
    if not claim:
        return store.get_feishu_delivery(delivery_id)
    return await deliver_claim(claim)


async def process_due(limit: int = 10) -> int:
    store.recover_stale_feishu_deliveries()
    processed = 0
    for due in store.due_feishu_deliveries(limit=limit):
        claim = store.claim_feishu_delivery(str(due.get("id") or ""))
        if not claim:
            continue
        await deliver_claim(claim)
        processed += 1
    return processed
