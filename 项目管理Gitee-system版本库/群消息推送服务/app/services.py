"""业务编排：解析列表 → 渲染消息 → 发送群消息 → 落库 → 返回已发送响应。

分层（CR-2.2）：services 只依赖 models/ports，不直接 import 具体客户端；
具体发送实现由组合根 `app/bootstrap.py` 注入（端口 `app/ports.py`）。
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from app import catalog, db
from app.columns import columns_brief, normalize_columns, normalize_rows, summarize
from app.config import settings
from app.coupon import render_coupon
from app.exceptions import FeishuError, ServiceError
from app.mentions import resolve_mentions
from app.messages import (
    filter_visible,
    normalize_mode,
    regroup,
    render,
    render_markdown,
    visible_summary,
)
from app.observability import current_run_id
from app.ports import FeishuBot, FeishuSender

logger = logging.getLogger("app.services")

__all__ = [
    "ServiceError",
    "build_payload",
    "get_record",
    "list_records",
    "make_batch_no",
    "preview_message",
    "preview_coupon",
    "resolve_targets",
    "send_coupon_message",
    "send_message",
    "summary",
]


def make_batch_no(prefix: str = "SP") -> str:
    return prefix + datetime.now().strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:6]


# target 传这些关键字时，向 FEISHU_GROUPS 里配置的全部群群发
BROADCAST_ALIASES = ("all", "*", "全部", "所有", "群列表")


def resolve_targets(
    target: Optional[str],
    service: Optional[Dict[str, Any]] = None,
    *,
    webhook_ready: Optional[bool] = None,
) -> List[Tuple[str, str]]:
    """把"群名称 / chat_id / 群发关键字"解析为 [(receive_id, 显示名), ...]

    - target 传 all / 全部 / 所有 等：向 FEISHU_GROUPS 里的全部群各发一条
    - target 传群名或 chat_id：只发那一个群
    - 不传：发 FEISHU_DEFAULT_CHAT_ID；未配置时退回群机器人 Webhook
    """
    text = str(target or "").strip()
    groups = (service or {}).get("groups") or settings.groups
    if text.lower() in BROADCAST_ALIASES:
        groups: List[Tuple[str, str]] = []
        for group in (service or {}).get("groups") or settings.groups:
            chat_id = group["chat_id"]
            if any(chat_id == cid for cid, _ in groups):
                continue
            groups.append((chat_id, group.get("name") or chat_id))
        if groups:
            return groups
        text = ""  # 未配置群列表，退回默认群 / Webhook

    if text:
        group = next(
            (
                item
                for item in ((service or {}).get("groups") or settings.groups)
                if text in (item.get("name"), item.get("chat_id"))
            ),
            None,
        )
        if group:
            return [(group["chat_id"], group.get("name") or group["chat_id"])]
        return [(text, text)]
    default = (service or {}).get("default_chat_id") or settings.feishu_default_chat_id
    if default:
        group = next(
            (
                item
                for item in ((service or {}).get("groups") or settings.groups)
                if default in (item.get("name"), item.get("chat_id"))
            ),
            None,
        )
        return [(default, (group.get("name") if group else default))]
    can_use_webhook = settings.webhook_ready if webhook_ready is None else webhook_ready
    if can_use_webhook and settings.channel in ("webhook", "auto"):
        return [("", "群机器人 Webhook")]
    raise ServiceError(
        "未指定推送目标群：请在请求里传 target，或配置 FEISHU_DEFAULT_CHAT_ID / FEISHU_GROUPS"
    )


def _target_label(targets: List[Tuple[str, str]]) -> str:
    """落库用的目标展示名：单群用群名，多群用汇总标签。"""
    if not targets:
        return ""
    if len(targets) == 1:
        return targets[0][1]
    return f"全部群（{len(targets)} 个）"


def prepare(
    rows: Any,
    columns: Any = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """解析入参，返回 (条目, 分组, 列定义, 全量汇总)"""
    cols = normalize_columns(columns)
    items = normalize_rows(rows, cols, warn=settings.warn_pct, high=settings.high_pct)
    groups = regroup(items)
    summary = summarize(items, groups)
    summary["columns"] = columns_brief(cols)
    return items, groups, cols, summary


def _resolve_at_map(
    groups: List[Dict[str, Any]],
    *,
    enabled: bool,
    roster: Optional[Dict[str, str]] = None,
) -> Tuple[Dict[str, str], List[str]]:
    """把「运营」列匹配到 @ 名单，返回 (运营文本 -> 用户 ID, 未匹配列表)。

    未命中必须显式告警：名单键是人工维护的「班次-姓名」，改名/调岗后整串文本
    会对不上，静默不 @ 会让人以为已经提醒过了（CR-5.3）。
    """
    if not enabled:
        return {}, []

    roster = roster if roster is not None else settings.at_map
    if not roster:
        logger.warning(
            "请求要求 @ 运营，但未配置 @ 名单（FEISHU_AT_MAP / FEISHU_AT_MAP_FILE）"
        )
        return {}, []

    operators = [group.get("operator") for group in groups]
    resolved, unmatched, by_name = resolve_mentions(operators, roster)
    if by_name:
        logger.info("@ 名单按姓名兜底匹配：%s", "、".join(by_name))
    if unmatched:
        logger.warning(
            "@ 名单未匹配到以下运营，本次不会 @：%s（名单 %d 人：%s）",
            "、".join(unmatched),
            len(roster),
            "、".join(roster.keys()),
        )
    return resolved, unmatched


def build_payload(
    req: Any,
    *,
    service: Optional[Dict[str, Any]] = None,
    roster: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """把请求渲染成完整消息体 + 预览文本"""
    items, groups, cols, summary = prepare(req.rows, req.columns)

    visible = filter_visible(items, bool(req.only_issues))
    visible_groups = regroup(visible)
    sent_summary = visible_summary(visible, visible_groups)

    service_config = (service or {}).get("config") or {}
    default_mode = str(service_config.get("mode") or settings.default_mode)
    default_title = str(service_config.get("title") or settings.default_title)
    mode = normalize_mode(req.mode, default_mode)
    title = (req.title or "").strip() or default_title
    note = (req.note or "").strip()
    at_map, at_unmatched = _resolve_at_map(
        visible_groups, enabled=bool(req.at), roster=roster
    )

    rendered = render(
        mode,
        visible,
        visible_groups,
        cols,
        title=title,
        summary=sent_summary,
        at_map=at_map,
        note=note,
    )
    preview = render_markdown(
        visible,
        visible_groups,
        cols,
        title=title,
        summary=sent_summary,
        at_map=at_map,
        note=note,
    )

    return {
        "items": items,
        "groups": groups,
        "visible_items": visible,
        "visible_groups": visible_groups,
        "columns": cols,
        "summary": summary,
        "sent_summary": sent_summary,
        "mode": mode,
        "title": title,
        "msg_type": rendered["msg_type"],
        "content": rendered["content"],
        "preview": preview,
        "note": note,
        "at_unmatched": at_unmatched,
    }


def _base_record(
    req: Any,
    payload: Dict[str, Any],
    *,
    service: Dict[str, Any],
    batch_no: str,
    run_id: str,
    target: str,
    target_name: str,
    channel: str,
    status: str,
    error: str = "",
    message_id: str = "",
    feishu_response: Any = None,
    elapsed_ms: int = 0,
) -> Dict[str, Any]:
    """构造一条批次记录。

    一个批次（无论发给 1 个还是 N 个群）只落一条记录，各目标群结果放在
    `response_json.results` 中——既满足 batch_no 唯一约束，也保证审计不丢失。
    """
    sent = payload["sent_summary"]
    severity = sent.get("severity", {})
    return {
        "batch_no": batch_no,
        "run_id": run_id,
        "service_key": service["service_key"],
        "service_name": service["name"],
        "title": payload["title"],
        "channel": channel,
        "mode": payload["mode"],
        "target": target,
        "target_name": target_name,
        "source": str(getattr(req, "source", "") or "").strip(),
        "status": status,
        "error": error,
        "message_id": message_id,
        "row_count": sent.get("row_count", 0),
        "account_count": sent.get("account_count", 0),
        "operator_count": sent.get("operator_count", 0),
        "fee_total": sent.get("fee_total", 0),
        "outstanding_total": sent.get("outstanding_total", 0),
        "severity_high": severity.get("high", 0),
        "severity_warn": severity.get("warn", 0),
        "severity_good": severity.get("good", 0),
        "severity_unknown": severity.get("unknown", 0),
        "only_issues": bool(getattr(req, "only_issues", False)),
        "message_preview": payload["preview"]
        if settings.log_payload
        else payload["preview"][:2000],
        "payload_json": payload["content"] if settings.log_payload else None,
        "response_json": feishu_response,
        "elapsed_ms": elapsed_ms,
        "created_at": db.now_text(),
    }


def _insert_record(record: Dict[str, Any], *, batch_no: str, run_id: str) -> bool:
    """落库并在失败时显式告警（不静默吞异常，CR-5.3）。返回是否写入成功。"""
    try:
        db.insert_batch(record)
        return True
    except Exception as exc:  # noqa: BLE001 - 边界兜底，必须记录
        logger.error(
            "写入推送记录失败 batch_no=%s run_id=%s: %s",
            batch_no,
            run_id,
            exc,
            exc_info=True,
        )
        return False


def send_message(
    req: Any,
    sender: FeishuSender,
    *,
    service_key: str = catalog.SHOP_SERVICE_KEY,
) -> Dict[str, Any]:
    """核心流程：渲染 → 逐个目标群发送 → 落库（每批次一条）→ 返回已发送响应"""
    started = time.time()
    run_id = current_run_id()
    batch_no = make_batch_no()
    service = catalog.get_service(service_key)
    if not service or not service.get("enabled"):
        raise ServiceError(f"推送服务不存在或已停用: {service_key}")
    bot = catalog.runtime_bot(service.get("bot_id"))
    roster = catalog.personnel_at_map(bot.id) if bot else settings.at_map
    payload = build_payload(req, service=service, roster=roster)

    if not payload["items"]:
        raise ServiceError("rows 解析后没有有效数据，请检查列顺序或数据内容")

    webhook_ready = bool(bot.webhook_url) if bot else settings.webhook_ready
    targets = resolve_targets(
        req.target, service=service, webhook_ready=webhook_ready
    )
    if not webhook_ready and any(not cid for cid, _ in targets):
        raise ServiceError("目标群为空，且未配置群机器人 Webhook")

    base = {
        "batch_no": batch_no,
        "run_id": run_id,
        "service_key": service["service_key"],
        "service_name": service["name"],
        "target": {"chat_id": targets[0][0], "name": targets[0][1]},
        "targets": [{"chat_id": cid, "name": name} for cid, name in targets],
        "channel": None,
        "mode": payload["mode"],
        "title": payload["title"],
        "summary": payload["summary"],
        "sent_summary": payload["sent_summary"],
        "rows_received": len(req.rows),
        "only_issues": bool(req.only_issues),
        "at": bool(req.at),
        "at_unmatched": payload.get("at_unmatched", []),
        "created_at": db.now_text(),
        "message_preview": payload["preview"],
        "feishu_response": None,
        "elapsed_ms": 0,
    }

    if getattr(req, "dry_run", False):
        elapsed = int((time.time() - started) * 1000)
        saved = _insert_record(
            _base_record(
                req,
                payload,
                service=service,
                batch_no=batch_no,
                run_id=run_id,
                target=targets[0][0],
                target_name=_target_label(targets),
                channel="none",
                status="preview",
                elapsed_ms=elapsed,
            ),
            batch_no=batch_no,
            run_id=run_id,
        )
        return {
            **base,
            "status": "preview",
            "sent": False,
            "message": "预览模式，未实际发送",
            "msg_type": payload["msg_type"],
            "target_count": len(targets),
            "elapsed_ms": elapsed,
            "record_saved": saved,
        }

    # ── 逐个目标群发送 ──
    results: List[Dict[str, Any]] = []
    for cid, name in targets:
        target_started = time.time()
        try:
            used_channel, response = sender.send(
                cid,
                payload["msg_type"],
                payload["content"],
                channel=req.channel,
                bot=bot,
            )
        except FeishuError as exc:
            used_channel = str(req.channel or (bot.channel if bot else settings.channel))
            status, error, response, message_id = "failed", str(exc), None, ""
        except Exception as exc:  # noqa: BLE001 - 边界兜底，必须记录
            logger.exception("推送异常 batch_no=%s target=%s", batch_no, name)
            used_channel = str(req.channel or (bot.channel if bot else settings.channel))
            status, error, response, message_id = "failed", f"发送异常：{exc}", None, ""
        else:
            status, error = "sent", ""
            message_id = str((response or {}).get("message_id") or "")

        elapsed = int((time.time() - target_started) * 1000)
        results.append(
            {
                "chat_id": cid,
                "name": name,
                "channel": used_channel,
                "status": status,
                "error": error,
                "message_id": message_id,
                "elapsed_ms": elapsed,
            }
        )
        if status == "sent":
            logger.info(
                "推送成功 batch_no=%s channel=%s target=%s rows=%s",
                batch_no,
                used_channel,
                name,
                payload["sent_summary"].get("row_count"),
            )
        else:
            logger.error("推送失败 batch_no=%s target=%s: %s", batch_no, name, error)

    total_elapsed = int((time.time() - started) * 1000)
    sent_count = sum(1 for item in results if item["status"] == "sent")
    failed_count = len(results) - sent_count
    first_sent = next((item for item in results if item["status"] == "sent"), None)
    first_failed = next((item for item in results if item["status"] != "sent"), None)

    if failed_count == 0:
        status = "sent"
        message = "群消息已发送" if len(results) == 1 else f"群消息已发送（{sent_count} 个群）"
    elif sent_count:
        status = "partial"
        message = f"部分群发送成功：成功 {sent_count} 个，失败 {failed_count} 个"
    else:
        status = "failed"
        message = f"发送失败：{results[0]['error']}" if results else "发送失败"

    saved = _insert_record(
        _base_record(
            req,
            payload,
            service=service,
            batch_no=batch_no,
            run_id=run_id,
            target=targets[0][0],
            target_name=_target_label(targets),
            channel=results[0]["channel"] if results else "",
            status=status,
            error=str(first_failed.get("error") or "") if first_failed else "",
            message_id=str(first_sent.get("message_id") or "") if first_sent else "",
            feishu_response={"results": results},
            elapsed_ms=total_elapsed,
        ),
        batch_no=batch_no,
        run_id=run_id,
    )

    return {
        **base,
        "channel": results[0]["channel"] if results else None,
        "status": status,
        "sent": failed_count == 0 and sent_count > 0,
        "message": message,
        "message_id": first_sent["message_id"] if first_sent else "",
        "feishu_response": (first_sent or {}).get("feishu_response")
        or (results[0] if results else None),
        "results": results,
        "target_count": len(results),
        "sent_count": sent_count,
        "failed_count": failed_count,
        "elapsed_ms": total_elapsed,
        "msg_type": payload["msg_type"],
        "record_saved": saved,
    }


def preview_message(
    req: Any, *, service_key: str = catalog.SHOP_SERVICE_KEY
) -> Dict[str, Any]:
    """只渲染不发送"""
    from app.messages import worst_severity

    service = catalog.get_service(service_key)
    if not service or not service.get("enabled"):
        raise ServiceError(f"推送服务不存在或已停用: {service_key}")
    bot = catalog.runtime_bot(service.get("bot_id"))
    roster = catalog.personnel_at_map(bot.id) if bot else settings.at_map
    payload = build_payload(req, service=service, roster=roster)
    return {
        "run_id": current_run_id(),
        "service_key": service["service_key"],
        "service_name": service["name"],
        "title": payload["title"],
        "mode": payload["mode"],
        "msg_type": payload["msg_type"],
        "worst": worst_severity(payload["visible_items"]),
        "summary": payload["summary"],
        "sent_summary": payload["sent_summary"],
        "columns": columns_brief(payload["columns"]),
        "groups": [
            {
                "account": g.get("account", ""),
                "operator": g.get("operator", ""),
                "items": g["items"],
            }
            for g in payload["visible_groups"]
        ],
        "message_preview": payload["preview"],
        "content": payload["content"],
        "rows_received": len(req.rows),
        "only_issues": bool(req.only_issues),
        "at_unmatched": payload.get("at_unmatched", []),
    }


def _coupon_runtime(req: Any) -> Tuple[
    Dict[str, Any], Optional[FeishuBot], Dict[str, str]
]:
    service = catalog.get_service(catalog.COUPON_SERVICE_KEY)
    if not service or not service.get("enabled"):
        raise ServiceError("亚马逊 Coupon 推送服务不存在或已停用")
    bot = catalog.runtime_bot(service.get("bot_id"))
    if not bot:
        raise ServiceError("亚马逊 Coupon 服务未配置应用机器人")
    resolved, unmatched, _ = catalog.resolve_robot_personnel(bot.id, req.personnel)
    if unmatched:
        raise ServiceError(
            "当前机器人的人员名单未找到：" + "、".join(unmatched)
        )
    return service, bot, resolved


def _coupon_rendered(
    req: Any, service: Dict[str, Any], at_map: Dict[str, str]
) -> Dict[str, Any]:
    config = service.get("config") or {}
    mode = str(getattr(req, "mode", "") or config.get("mode") or "post")
    rendered = render_coupon(
        personnel_names=list(req.personnel),
        warning_stores=list(req.warning_stores),
        at_map=at_map,
        title=str(config.get("title") or catalog.COUPON_TITLE),
        link_text=str(config.get("link_text") or catalog.COUPON_LINK_TEXT),
        link_url=str(config.get("link_url") or catalog.COUPON_LINK_URL),
        mode=mode,
    )
    return {
        **rendered,
        "title": str(config.get("title") or catalog.COUPON_TITLE),
        "mode": rendered["mode"],
        "service": service,
        "at_map": at_map,
    }


def preview_coupon(req: Any) -> Dict[str, Any]:
    """Coupon 消息只渲染不发送。"""
    service, bot, at_map = _coupon_runtime(req)
    rendered = _coupon_rendered(req, service, at_map)
    return {
        "run_id": current_run_id(),
        "service_key": service["service_key"],
        "service_name": service["name"],
        "bot": {"id": bot.id, "name": bot.name} if bot else None,
        "title": rendered["title"],
        "mode": rendered["mode"],
        "msg_type": rendered["msg_type"],
        "personnel": list(req.personnel),
        "warning_stores": list(req.warning_stores),
        "query_time": rendered["query_time"],
        "link_text": (service.get("config") or {}).get("link_text"),
        "link_url": (service.get("config") or {}).get("link_url"),
        "message_preview": rendered["preview"],
        "content": rendered["content"],
    }


def send_coupon_message(req: Any, sender: FeishuSender) -> Dict[str, Any]:
    """发送 Coupon 提醒：两个业务参数解析后复用统一发送与审计链路。"""
    started = time.time()
    run_id = current_run_id()
    batch_no = make_batch_no("CP")
    service, bot, at_map = _coupon_runtime(req)
    rendered = _coupon_rendered(req, service, at_map)
    webhook_ready = bool(bot.webhook_url) if bot else False
    targets = resolve_targets(
        getattr(req, "target", None), service=service, webhook_ready=webhook_ready
    )
    if not webhook_ready and any(not cid for cid, _ in targets):
        raise ServiceError("目标群为空，且所选机器人未配置 Webhook")

    store_count = len(req.warning_stores)
    payload = {
        "title": rendered["title"],
        "mode": rendered["mode"],
        "content": rendered["content"],
        "msg_type": rendered["msg_type"],
        "preview": rendered["preview"],
        "summary": {
            "row_count": store_count,
            "account_count": store_count,
            "operator_count": len(req.personnel),
            "fee_total": 0,
            "outstanding_total": 0,
            "severity": {"high": 0, "warn": 0, "good": 0, "unknown": 0},
        },
        "sent_summary": {
            "row_count": store_count,
            "account_count": store_count,
            "operator_count": len(req.personnel),
            "fee_total": 0,
            "outstanding_total": 0,
            "severity": {"high": 0, "warn": 0, "good": 0, "unknown": 0},
        },
    }
    base = {
        "batch_no": batch_no,
        "run_id": run_id,
        "service_key": service["service_key"],
        "service_name": service["name"],
        "title": rendered["title"],
        "target": {"chat_id": targets[0][0], "name": targets[0][1]},
        "targets": [{"chat_id": cid, "name": name} for cid, name in targets],
        "channel": None,
        "mode": rendered["mode"],
        "summary": payload["summary"],
        "rows_received": store_count,
        "personnel": list(req.personnel),
        "warning_stores": list(req.warning_stores),
        "query_time": rendered["query_time"],
        "message_preview": rendered["preview"],
        "created_at": db.now_text(),
        "elapsed_ms": 0,
    }

    results: List[Dict[str, Any]] = []
    for cid, name in targets:
        target_started = time.time()
        try:
            used_channel, response = sender.send(
                cid,
                rendered["msg_type"],
                rendered["content"],
                channel=bot.channel if bot else None,
                bot=bot,
            )
        except FeishuError as exc:
            used_channel = bot.channel if bot else settings.channel
            status, error, message_id = "failed", str(exc), ""
        except Exception as exc:  # noqa: BLE001 - 边界兜底，必须记录
            logger.exception(
                "Coupon 推送异常 batch_no=%s target=%s", batch_no, name
            )
            used_channel = bot.channel if bot else settings.channel
            status, error, message_id = "failed", f"发送异常：{exc}", ""
        else:
            status, error = "sent", ""
            message_id = str((response or {}).get("message_id") or "")
        results.append(
            {
                "chat_id": cid,
                "name": name,
                "channel": used_channel,
                "status": status,
                "error": error,
                "message_id": message_id,
                "elapsed_ms": int((time.time() - target_started) * 1000),
            }
        )

    sent_count = sum(1 for item in results if item["status"] == "sent")
    failed_count = len(results) - sent_count
    first_sent = next((item for item in results if item["status"] == "sent"), None)
    first_failed = next((item for item in results if item["status"] != "sent"), None)
    if failed_count == 0:
        status = "sent"
        message = "Coupon 群消息已发送"
    elif sent_count:
        status = "partial"
        message = f"部分群发送成功：成功 {sent_count} 个，失败 {failed_count} 个"
    else:
        status = "failed"
        message = f"发送失败：{results[0]['error']}" if results else "发送失败"

    elapsed_ms = int((time.time() - started) * 1000)
    saved = _insert_record(
        _base_record(
            req,
            payload,
            service=service,
            batch_no=batch_no,
            run_id=run_id,
            target=targets[0][0],
            target_name=_target_label(targets),
            channel=results[0]["channel"] if results else "",
            status=status,
            error=str(first_failed.get("error") or "") if first_failed else "",
            message_id=str(first_sent.get("message_id") or "") if first_sent else "",
            feishu_response={"results": results},
            elapsed_ms=elapsed_ms,
        ),
        batch_no=batch_no,
        run_id=run_id,
    )
    return {
        **base,
        "status": status,
        "sent": failed_count == 0 and sent_count > 0,
        "message": message,
        "channel": results[0]["channel"] if results else None,
        "message_id": first_sent["message_id"] if first_sent else "",
        "results": results,
        "target_count": len(results),
        "sent_count": sent_count,
        "failed_count": failed_count,
        "elapsed_ms": elapsed_ms,
        "msg_type": rendered["msg_type"],
        "record_saved": saved,
    }


# ───────────────────────── 查询 ─────────────────────────


def list_records(
    *,
    limit: int = 50,
    offset: int = 0,
    status: str = "",
    keyword: str = "",
    service_key: str = "",
) -> Dict[str, Any]:
    where: List[str] = []
    params: List[Any] = []
    if status:
        where.append("status = ?")
        params.append(status)
    if service_key:
        where.append("service_key = ?")
        params.append(service_key)
    if keyword:
        where.append(
            "(batch_no LIKE ? OR run_id LIKE ? OR service_name LIKE ? OR title LIKE ? "
            "OR target_name LIKE ? OR source LIKE ?)"
        )
        like = f"%{keyword}%"
        params.extend([like, like, like, like, like, like])
    clause = f"WHERE {' AND '.join(where)}" if where else ""

    total_row = db.fetchone(f"SELECT COUNT(*) AS c FROM send_batches {clause}", params)
    total = int(total_row["c"]) if total_row else 0

    rows = db.fetchall(
        f"SELECT * FROM send_batches {clause} ORDER BY id DESC LIMIT ? OFFSET ?",
        [*params, max(1, min(limit, 500)), max(0, offset)],
    )
    return {"total": total, "items": [db.row_to_dict(r) for r in rows]}


def get_record(batch_no: str) -> Optional[Dict[str, Any]]:
    row = db.fetchone("SELECT * FROM send_batches WHERE batch_no = ?", [batch_no])
    return db.row_to_dict(row) if row else None


def summary(service_key: str = "") -> Dict[str, Any]:
    today = datetime.now().strftime("%Y-%m-%d")
    where = " WHERE service_key = ?" if service_key else ""
    params: List[Any] = [service_key] if service_key else []
    total_row = db.fetchone(f"SELECT COUNT(*) AS c FROM send_batches{where}", params)
    sent_row = db.fetchone(
        "SELECT COUNT(*) AS c FROM send_batches WHERE status = 'sent'"
        + (" AND service_key = ?" if service_key else ""),
        params,
    )
    failed_row = db.fetchone(
        "SELECT COUNT(*) AS c FROM send_batches WHERE status = 'failed'"
        + (" AND service_key = ?" if service_key else ""),
        params,
    )
    today_row = db.fetchone(
        "SELECT COUNT(*) AS c FROM send_batches WHERE created_at LIKE ?"
        + (" AND service_key = ?" if service_key else ""),
        [f"{today}%", *params],
    )
    rows_row = db.fetchone(
        "SELECT COALESCE(SUM(row_count), 0) AS rows, "
        "COALESCE(SUM(fee_total), 0) AS fee, "
        "COALESCE(SUM(outstanding_total), 0) AS outstanding "
        "FROM send_batches WHERE status = 'sent'"
        + (" AND service_key = ?" if service_key else ""),
        params,
    )
    recent = db.fetchall(
        "SELECT * FROM send_batches"
        + where
        + " ORDER BY id DESC LIMIT 10",
        params,
    )
    return {
        "total": int(total_row["c"]) if total_row else 0,
        "sent": int(sent_row["c"]) if sent_row else 0,
        "failed": int(failed_row["c"]) if failed_row else 0,
        "today": int(today_row["c"]) if today_row else 0,
        "rows_sent": int(rows_row["rows"]) if rows_row else 0,
        "fee_total": round(float(rows_row["fee"]) if rows_row else 0.0, 2),
        "outstanding_total": int(rows_row["outstanding"]) if rows_row else 0,
        "recent": [db.row_to_dict(r) for r in recent],
        "config": catalog.describe_runtime(),
    }
