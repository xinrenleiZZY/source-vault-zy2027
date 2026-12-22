"""任务审计上下文与执行机器信息。"""
from urllib.parse import unquote

from .machine_info import get_instance_name, get_machine_ip
from .models import Task, TaskAudit

DEFAULT_WEB_OPERATOR = "Web 控制台"


def _decode_actor(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return DEFAULT_WEB_OPERATOR
    try:
        value = unquote(value)
    except ValueError:
        pass
    return value[:128] or DEFAULT_WEB_OPERATOR


def request_actor(request) -> tuple[str, str]:
    """返回请求操作者与来源 IP。

    系统当前没有登录模块，默认将浏览器操作归为“Web 控制台”。若接入统一认证
    网关，可通过 X-Operator 请求头传入已认证用户名。
    """
    headers = getattr(request, "headers", {}) if request is not None else {}
    payload = getattr(getattr(request, "state", None), "user", None)
    if payload:
        operator_name = (
            payload.get("display_name") or payload.get("sub") or f"门户用户 {payload.get('uid')}"
        )[:128]
    else:
        operator_name = _decode_actor(headers.get("x-operator", ""))
    forwarded = headers.get("x-forwarded-for", "")
    if forwarded:
        ip_address = forwarded.split(",", 1)[0].strip()
    else:
        ip_address = headers.get("x-real-ip", "").strip()
    if not ip_address and request is not None:
        client = getattr(request, "client", None)
        ip_address = getattr(client, "host", "") if client else ""
    ip_address = (ip_address or "").strip()
    if ip_address.startswith("::ffff:"):
        ip_address = ip_address[7:]
    return operator_name, ip_address[:64]


def add_task_audit(
    db,
    *,
    task: Task,
    action: str,
    status: str,
    operator_name: str,
    ip_address: str,
    details: str,
    trigger: str = "web",
) -> TaskAudit:
    """添加审计记录；调用方负责提交事务。"""
    record = TaskAudit(
        task_id=task.id,
        task_name=(task.name or "")[:255],
        action=(action or "")[:64],
        trigger=(trigger or "")[:32],
        status=(status or "")[:16],
        operator_name=(operator_name or DEFAULT_WEB_OPERATOR)[:128],
        ip_address=(ip_address or "")[:64],
        machine_ip=get_machine_ip(),
        instance=get_instance_name(),
        details=details or "",
    )
    db.add(record)
    return record
