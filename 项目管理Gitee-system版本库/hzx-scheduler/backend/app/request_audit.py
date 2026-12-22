"""飞书关键 API 请求审计。

审计只记录请求元数据，供同机监控代理读取并上报。不会记录消息正文、
App Secret、Access Token、Authorization 或目标会话 ID。
"""
import json
import logging
import os
import socket
import threading
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

from .config import settings
from .machine_info import get_instance_name, get_machine_ip

logger = logging.getLogger("request_audit")

AUDIT_FILENAME = "feishu-request-audit.jsonl"
MAX_AUDIT_BYTES = 5 * 1024 * 1024
_audit_lock = threading.Lock()
_request_context: ContextVar[dict[str, Any]] = ContextVar(
    "feishu_request_context", default={}
)


def set_request_context(
    *,
    task_id: str,
    task_name: str,
    trigger: str,
    operator_name: str = "",
    ip_address: str = "",
    machine_ip: str = "",
    instance: str = "",
    action: str = "task.run",
):
    """绑定当前任务上下文，供发送线程内的审计记录使用。"""
    return _request_context.set(
        {
            "task_id": str(task_id or "")[:64],
            "task_name": str(task_name or "")[:255],
            "trigger": str(trigger or "")[:32],
            "operator_name": str(operator_name or "")[:128],
            "ip_address": str(ip_address or "")[:64],
            "machine_ip": str(machine_ip or "")[:64],
            "instance": str(instance or "")[:128],
            "action": str(action or "")[:64],
        }
    )


def reset_request_context(token) -> None:
    try:
        _request_context.reset(token)
    except (RuntimeError, ValueError):
        pass


def _audit_path() -> str:
    return os.path.join(settings.data_dir, AUDIT_FILENAME)


def _rotate_if_needed(path: str) -> None:
    try:
        if os.path.getsize(path) <= MAX_AUDIT_BYTES:
            return
    except OSError:
        return
    backup = path + ".1"
    try:
        os.replace(path, backup)
    except OSError:
        logger.warning("无法轮转飞书请求审计日志: %s", path)


def record_request(
    *,
    endpoint: str,
    app_id: str = "",
    receive_id_type: str = "",
    ok: bool = False,
    status_code: int | None = None,
    response_code: Any = None,
    error: str = "",
    started_at: float | None = None,
) -> None:
    """追加一条不会影响实际发送结果的请求审计。"""
    context = dict(_request_context.get() or {})
    called = (
        datetime.fromtimestamp(started_at, tz=timezone.utc)
        if started_at
        else datetime.now(timezone.utc)
    )
    event = {
        "id": uuid.uuid4().hex,
        "type": "feishu_request",
        "called_at": called.isoformat(timespec="milliseconds"),
        "endpoint": str(endpoint or "")[:512],
        "method": "POST",
        "ok": bool(ok),
        "status_code": int(status_code) if status_code is not None else None,
        "response_code": response_code,
        "error": str(error or "")[:500],
        "app_id": str(app_id or "")[:128],
        "receive_id_type": str(receive_id_type or "")[:32],
        "task_id": context.get("task_id", ""),
        "task_name": context.get("task_name", ""),
        "trigger": context.get("trigger", ""),
        "action": context.get("action", "task.run"),
        "operator_name": context.get("operator_name", ""),
        "ip_address": context.get("ip_address", ""),
        "machine_ip": context.get("machine_ip", "") or get_machine_ip(),
        "instance": context.get("instance", "") or get_instance_name(),
        "pid": os.getpid(),
        "thread": threading.current_thread().name[:64],
    }
    path = _audit_path()
    try:
        with _audit_lock:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            _rotate_if_needed(path)
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")))
                fh.write("\n")
    except OSError:
        logger.exception("写入飞书请求审计失败")
