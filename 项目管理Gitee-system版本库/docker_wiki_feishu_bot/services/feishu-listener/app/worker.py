"""窗口内运行的飞书官方 SDK 长连接工作进程。"""
from __future__ import annotations

import json
import logging
import os
import signal
import sys
import threading
import time
from datetime import datetime
from typing import Any

import lark_oapi as lark
import requests
from lark_oapi.core.json import JSON
from lark_oapi.event.callback.model.p2_card_action_trigger import (
    P2CardActionTrigger,
    P2CardActionTriggerResponse,
)

from .config import RuntimeConfig, load_config
from .events import ANSWER_LABELS, append_event, classify_reply, parse_message_text

logger = logging.getLogger("feishu-listener.worker")


def _find_bot(config: RuntimeConfig) -> dict[str, Any]:
    with config.settings_file.open("r", encoding="utf-8") as file:
        settings = json.load(file)
    bots = settings.get("bot_accounts") or []
    for bot in bots:
        if str(bot.get("app_id", "")).strip() == config.bot_app_id:
            if not bot.get("app_secret"):
                break
            return bot
    raise RuntimeError(
        f"settings.json 中未找到可用机器人 {config.bot_app_id}，或缺少 app_secret"
    )


def _now(config: RuntimeConfig) -> str:
    return datetime.now(config.timezone).isoformat()


def _event_id(event: Any) -> str:
    header = getattr(event, "header", None)
    return str(getattr(header, "event_id", "") or "")


def _toast(message: str, kind: str = "success") -> P2CardActionTriggerResponse:
    return P2CardActionTriggerResponse(
        {"toast": {"type": kind, "content": message}}
    )


def _record_response(config: RuntimeConfig, record: dict[str, Any]) -> dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if config.product_service_token:
        headers["Authorization"] = f"Bearer {config.product_service_token}"
    try:
        response = requests.post(
            f"{config.product_service_url}/api/product/design-checks/responses",
            json=record,
            headers=headers,
            # 飞书要求卡片回调快速返回；总等待控制在 3 秒以内。
            timeout=(0.6, 1.8),
        )
        payload = response.json()
        if response.ok:
            return payload
        return {
            "status": "api_error",
            "message": payload.get("detail") or f"HTTP {response.status_code}",
        }
    except Exception as exc:  # 保留 JSONL 作为失败审计记录
        logger.exception("回复写入产品部服务失败")
        return {"status": "api_error", "message": str(exc)}


class ListenerWorker:
    def __init__(self, config: RuntimeConfig) -> None:
        self.config = config
        self._design_check_chat_id = ""
        self._design_check_checked_at = 0.0

    def _is_target_chat(
        self,
        chat_id: str,
        *,
        allow_private_card: bool = False,
    ) -> bool:
        if allow_private_card:
            return True
        if not self.config.target_chat_ids or chat_id in self.config.target_chat_ids:
            return True
        now = time.monotonic()
        if now - self._design_check_checked_at >= 30:
            self._design_check_checked_at = now
            headers = {"Content-Type": "application/json"}
            if self.config.product_service_token:
                headers["Authorization"] = f"Bearer {self.config.product_service_token}"
            try:
                response = requests.get(
                    f"{self.config.product_service_url}/api/product/group-chats/design-check-target",
                    headers=headers,
                    timeout=2,
                )
                payload = response.json()
                if response.ok:
                    self._design_check_chat_id = str(payload.get("chat_id") or "")
            except Exception:
                logger.exception("读取设计确认群失败")
        return bool(self._design_check_chat_id and chat_id == self._design_check_chat_id)

    def _handle_identity_action(
        self,
        event: P2CardActionTrigger,
        value: dict[str, Any],
    ) -> P2CardActionTriggerResponse | None:
        if value.get("action") != "bind_employee_identity":
            return None
        if not self.config.identity_api_url or not self.config.identity_api_token:
            return _toast("身份采集服务未配置", "error")
        try:
            payload = json.loads(JSON.marshal(event))
            response = requests.post(
                f"{self.config.identity_api_url}/api/feishu/identity/events/card",
                json=payload,
                headers={"X-API-Token": self.config.identity_api_token},
                timeout=(0.6, 2.2),
            )
            data = response.json()
            if not response.ok:
                error = data.get("error") or {}
                return _toast(
                    str(error.get("message") or f"身份服务 HTTP {response.status_code}"),
                    "error",
                )
            toast = data.get("toast") or {}
            return _toast(
                str(toast.get("content") or "身份确认已处理"),
                str(toast.get("type") or "success"),
            )
        except Exception as exc:
            logger.exception("转发身份确认卡片事件失败")
            return _toast(f"身份确认失败：{exc}", "error")

    def handle_card_action(self, event: P2CardActionTrigger) -> P2CardActionTriggerResponse:
        data = getattr(event, "event", None)
        context = getattr(data, "context", None)
        operator = getattr(data, "operator", None)
        action = getattr(data, "action", None)
        chat_id = str(getattr(context, "open_chat_id", "") or "")

        value = getattr(action, "value", None) or {}
        identity_response = self._handle_identity_action(event, value)
        if identity_response is not None:
            return identity_response
        test_private_card = (
            value.get("is_test") is True
            and str(value.get("card_channel", "") or "") == "private"
        )
        if (
            not self.config.is_active(datetime.now(self.config.timezone))
            and not test_private_card
        ):
            return _toast("当前不在设计确认业务处理窗口", "warning")
        if (
            value.get("test_mention_check") is True
            and str(value.get("test_chat_id") or "") == chat_id
        ):
            record = {
                "kind": "test_mention_confirmation",
                "received_at": _now(self.config),
                "event_id": _event_id(event),
                "chat_id": chat_id,
                "message_id": str(getattr(context, "open_message_id", "") or ""),
                "operator_open_id": str(getattr(operator, "open_id", "") or ""),
            }
            append_event(self.config.data_dir, record)
            logger.info("设计人员 @ 测试确认成功: chat=%s operator=%s", chat_id, record["operator_open_id"])
            return _toast("@ 显示正确，测试确认成功")

        card_channel = str(value.get("card_channel", "") or "")
        if not self._is_target_chat(
            chat_id,
            allow_private_card=card_channel == "private",
        ):
            logger.warning("忽略非目标群按钮事件: chat_id=%s", chat_id or "-")
            return _toast("非指定测试群，未记录", "warning")

        answer = str(value.get("answer", "") or "")
        label = str(value.get("label", "") or ANSWER_LABELS.get(answer, answer or "已回复"))
        batch_value = str(value.get("batch_id", "") or "")
        batch_id = int(batch_value) if batch_value.isdigit() else None
        record = {
            "kind": "card_action",
            "received_at": _now(self.config),
            "event_id": _event_id(event),
            "chat_id": chat_id,
            "message_id": str(getattr(context, "open_message_id", "") or ""),
            "operator_open_id": str(getattr(operator, "open_id", "") or ""),
            "answer": answer,
            "label": label,
            "batch_id": batch_value,
            "card_channel": card_channel,
        }
        append_event(self.config.data_dir, record)
        db_result = _record_response(
            self.config,
            {
                "open_id": record["operator_open_id"],
                "answer": answer,
                "source": "button",
                "batch_id": batch_id,
                "response_message_id": record["message_id"],
                "raw_text": "",
            },
        )
        result_status = db_result.get("status")
        logger.info(
            "收到按钮回复: operator=%s answer=%s batch=%s result=%s",
            record["operator_open_id"] or "-",
            answer or label,
            record["batch_id"] or "-",
            result_status,
        )
        if result_status == "accepted":
            answer_label = str(db_result.get("answer_label") or label)
            if db_result.get("changed"):
                return _toast(f"已更新：{db_result.get('person', '')} · {answer_label}")
            if db_result.get("single_response_window"):
                return _toast(f"已记录（09:25 后不可修改）：{db_result.get('person', '')} · {answer_label}")
            return _toast(f"已记录：{db_result.get('person', '')} · {answer_label}")
        if result_status == "locked":
            return _toast(
                f"09:25 后仅允许回复一次，当前结果：{db_result.get('answer_label', '')}",
                "warning",
            )
        if result_status in {"closed", "expired"}:
            return _toast(str(db_result.get("message") or "回复已关闭"), "warning")
        if result_status == "not_in_roster":
            return _toast("你不在本次设计确认名单内", "warning")
        if result_status == "batch_not_found":
            return _toast(str(db_result.get("message") or "提醒已失效"), "warning")
        if result_status == "stale_card":
            return _toast(str(db_result.get("message") or "请使用最新卡片"), "warning")
        return _toast("系统暂时无法保存回复，请稍后重试", "error")

    def handle_message(self, event: Any) -> None:
        data = getattr(event, "event", None)
        message = getattr(data, "message", None)
        sender = getattr(data, "sender", None)
        sender_id = getattr(sender, "sender_id", None)
        chat_id = str(getattr(message, "chat_id", "") or "")
        chat_type = str(getattr(message, "chat_type", "") or "").lower()

        if not self.config.is_active(datetime.now(self.config.timezone)):
            return
        if not self._is_target_chat(chat_id) and chat_type not in {"p2p", "private"}:
            return
        if str(getattr(sender, "sender_type", "") or "") == "app":
            return

        text = parse_message_text(getattr(message, "content", None))
        record = {
            "kind": "message_reply",
            "received_at": _now(self.config),
            "event_id": _event_id(event),
            "chat_id": chat_id,
            "chat_type": chat_type,
            "message_id": str(getattr(message, "message_id", "") or ""),
            "parent_id": str(getattr(message, "parent_id", "") or ""),
            "root_id": str(getattr(message, "root_id", "") or ""),
            "sender_open_id": str(getattr(sender_id, "open_id", "") or ""),
            "message_type": str(getattr(message, "message_type", "") or ""),
            "text": text,
            "answer": classify_reply(text),
        }
        append_event(self.config.data_dir, record)
        if record["answer"]:
            db_result = _record_response(
                self.config,
                {
                    "open_id": record["sender_open_id"],
                    "answer": record["answer"],
                    "source": "message",
                    "response_message_id": record["message_id"],
                    "parent_message_id": record["parent_id"],
                    "root_message_id": record["root_id"],
                    "raw_text": text,
                },
            )
            logger.info(
                "收到文字回复: sender=%s answer=%s result=%s",
                record["sender_open_id"] or "-",
                record["answer"],
                db_result.get("status"),
            )

    def run(self) -> None:
        bot = _find_bot(self.config)
        handler = (
            lark.EventDispatcherHandler.builder("", "")
            .register_p2_card_action_trigger(self.handle_card_action)
            .register_p2_im_message_receive_v1(self.handle_message)
            .build()
        )
        client = lark.ws.Client(
            bot["app_id"],
            bot["app_secret"],
            event_handler=handler,
            # INFO 会输出包含临时 access_key 的完整连接地址，因此只保留告警。
            log_level=lark.LogLevel.WARNING,
            source="jxspace-feishu-listener",
        )
        logger.info(
            "启动长连接: app_id=%s target_chat=%s",
            self.config.bot_app_id,
            ",".join(sorted(self.config.target_chat_ids)),
        )
        client.start()


def _stop(_signum: int, _frame: Any) -> None:
    raise SystemExit(0)


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    config = load_config()

    if config.max_runtime_seconds:
        def watchdog() -> None:
            time.sleep(config.max_runtime_seconds)
            logger.warning(
                "临时长连接已达到运行上限 %s 秒，主动退出",
                config.max_runtime_seconds,
            )
            os._exit(0)

        threading.Thread(target=watchdog, daemon=True).start()
    try:
        ListenerWorker(config).run()
    except SystemExit:
        logger.info("长连接工作进程已停止")
        return 0
    except Exception:
        logger.exception("长连接工作进程异常退出")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
