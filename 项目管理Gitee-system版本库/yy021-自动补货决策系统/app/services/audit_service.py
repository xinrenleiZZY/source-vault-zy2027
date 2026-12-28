"""系统审计采集：访客访问、业务操作与高频访问分钟聚合。"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
import uuid
from datetime import datetime
from urllib.parse import parse_qs

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.database import async_session_factory
from app.models.audit import AuditMinuteStat, AuditOperationLog, AuditVisitorLog
from app.models.task_job import TaskJob

logger = logging.getLogger(__name__)

BOT_USERNAMES = frozenset({"xiaohui-bot", "report-bot"})
NOISY_PATHS = {
    "/api/v1/notifications",
    "/api/v1/calculation/task-hall/jobs",
    "/api/v1/sync-logs/refresh-status",
    "/api/v1/sync-logs/types",
}
SKIP_ACCESS_PATHS = {
    "/api/v1/audit/page-view",
}
SKIP_OPERATION_PATHS = {
    "/api/v1/audit/page-view",
    "/api/v1/notifications/upsert",
    # 以下接口使用 POST 承载只读查询/预览，不属于业务操作。
    "/api/v1/analysis/period-profit",
    "/api/v1/plans/asin-candidates",
    "/api/v1/products/compare-asins",
}

PAGE_APPS: tuple[tuple[str, str, str], ...] = (
    ("/calculation/", "calculation_detail", "计算结果详情"),
    ("/calculation", "calculation", "计算结果"),
    ("/advance-add/manage", "advance_add_manage", "提前加订管理"),
    ("/advance-add", "advance_add", "老品提前加订"),
    ("/plans/", "plan_detail", "方案详情"),
    ("/plans", "plans", "方案大厅"),
    ("/task-hall", "task_hall", "任务大厅"),
    ("/sync-logs", "sync_logs", "同步日志"),
    ("/sync-data", "sync_data", "今日同步数据"),
    ("/products/", "product_detail", "产品详情"),
    ("/products", "products", "产品列表"),
    ("/product-costs", "product_costs", "产品成本管理"),
    ("/board", "board", "数据大屏"),
    ("/dashboard", "dashboard", "仪表盘"),
    ("/audit", "audit", "审计日志"),
)

_queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=10000)
_worker: asyncio.Task | None = None


def new_request_id() -> str:
    return uuid.uuid4().hex


def bind_job_to_request(request, job_id: str | None) -> None:
    """把本次请求创建的异步任务 ID 绑定到请求状态，供外层审计中间件读取。"""
    if job_id:
        request.state.audit_job_id = str(job_id)[:64]


def client_ip(request) -> str | None:
    forwarded = str(request.headers.get("x-forwarded-for") or "").split(",", 1)[0].strip()
    if forwarded:
        return forwarded[:64]
    real = str(request.headers.get("x-real-ip") or "").strip()
    if real:
        return real[:64]
    return request.client.host[:64] if request.client else None


def user_agent(request) -> str | None:
    value = str(request.headers.get("user-agent") or "").strip()
    return value[:300] or None


def _text_or_none(value: object, limit: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text[:limit] or None


def actor_from_request(request) -> dict:
    user = getattr(request.state, "user", None) or {}
    username = _text_or_none(user.get("sub"), 100)
    authorization = str(request.headers.get("authorization") or "").strip().lower()
    return {
        "user_id": user.get("user_id"),
        "username": username,
        "display_name": _text_or_none(user.get("display_name"), 100),
        "actor_type": "service" if user.get("token_type") == "service" else "user",
        "channel": "api" if authorization.startswith("bearer ") else "web",
        "session_ref": (
            hashlib.sha256(str(user.get("jti")).encode()).hexdigest()[:16]
            if user.get("jti") else None
        ),
    }


def is_bot_actor(username: str | None, actor_type: str = "user") -> bool:
    return actor_type == "service" or (username or "").lower() in BOT_USERNAMES


def app_for_path(path: str) -> tuple[str, str]:
    for prefix, code, name in PAGE_APPS:
        if path == prefix or path.startswith(prefix):
            return code, name
    if path.startswith("/api/"):
        return "api", "系统接口"
    return "system", "系统"


def route_path(request) -> str:
    route = request.scope.get("route")
    return str(getattr(route, "path", None) or request.url.path)[:300]


def result_for_status(status_code: int | None) -> str:
    if status_code is None:
        return "failed"
    if status_code < 300:
        return "success"
    if status_code in (401, 403):
        return "denied"
    return "failed"


def _put(item: dict) -> None:
    try:
        _queue.put_nowait(item)
    except asyncio.QueueFull:
        logger.warning("审计队列已满，丢弃事件 kind=%s", item.get("kind"))
    except RuntimeError:
        pass


def _is_noisy_path(path: str) -> bool:
    return path in NOISY_PATHS or path.startswith("/api/v1/notifications")


def record_visitor_event(
    request,
    *,
    event_type: str = "api_call",
    path: str | None = None,
    method: str | None = None,
    status_code: int | None = None,
    duration_ms: int | None = None,
    actor: dict | None = None,
    result: str | None = None,
    detail: dict | None = None,
) -> None:
    actor = actor or actor_from_request(request)
    username = actor.get("username")
    actor_type = actor.get("actor_type") or "user"
    if event_type not in ("login", "logout") and is_bot_actor(username, actor_type):
        return
    actual_path = (path or route_path(request))[:300]
    if actual_path in SKIP_ACCESS_PATHS:
        return
    actual_method = (method or request.method or "").upper()
    code = status_code
    result_code = result or result_for_status(code)
    app_code, app_name = app_for_path(actual_path)
    now = datetime.now()
    payload = {
        "kind": "visitor",
        "occurred_at": now,
        "request_id": getattr(request.state, "request_id", None),
        "actor_user_id": actor.get("user_id"),
        "username": _text_or_none(username, 100),
        "display_name": _text_or_none(actor.get("display_name"), 100),
        "actor_type": actor_type,
        "event_type": event_type,
        "channel": actor.get("channel") or "web",
        "app_code": app_code,
        "app_name": app_name,
        "method": actual_method,
        "path": actual_path,
        "client_ip": client_ip(request),
        "user_agent": user_agent(request),
        "status_code": code,
        "duration_ms": duration_ms,
        "result": result_code,
        "session_ref": actor.get("session_ref"),
        "detail_json": json.dumps(detail, ensure_ascii=False) if detail else None,
    }
    is_noise = _is_noisy_path(actual_path) and actual_method == "GET"
    _put({"kind": "minute", "payload": payload} if is_noise else payload)


def record_login_event(request, user: dict, *, event_type: str = "login") -> None:
    actor = {
        "user_id": user.get("user_id"),
        "username": user.get("sub") or user.get("username"),
        "display_name": user.get("display_name"),
        "actor_type": "user",
        "channel": "web",
        "session_ref": (
            hashlib.sha256(str(user.get("jti")).encode()).hexdigest()[:16]
            if user.get("jti") else None
        ),
    }
    record_visitor_event(
        request, event_type=event_type, path=f"/auth/{event_type}",
        method="POST", status_code=200, actor=actor, result="success",
    )


def _query_value(request, key: str) -> str | None:
    values = parse_qs(request.url.query).get(key)
    return str(values[0]) if values else None


def describe_operation(request, status_code: int, job_id: str | None = None) -> dict | None:
    method = request.method.upper()
    if method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return None
    path = request.url.path
    if path in SKIP_OPERATION_PATHS or path.startswith("/api/v1/notifications"):
        return None

    module_code, module_name = "system", "系统管理"
    action_code, action_name = method.lower(), {"POST": "新建", "PUT": "修改", "PATCH": "修改", "DELETE": "删除"}[method]
    description, resource_type, resource_id = "", None, None

    m = re.match(r"^/api/v1/calculation/analyze/([^/]+)$", path)
    if m:
        module_code, module_name = "calculation", "分析计算"
        action_code, action_name = "analyze_asin", "立即分析ASIN"
        resource_type, resource_id = "ASIN", m.group(1)
        description = f"立即分析 ASIN {resource_id}"
    elif (m := re.match(r"^/api/v1/calculation/trigger/([^/]+)$", path)) and m.group(1) not in {"batch", "due", "level"}:
        module_code, module_name = "calculation", "分析计算"
        action_code, action_name = "sync_analyze_asin", "同步并分析ASIN"
        resource_type, resource_id = "ASIN", m.group(1)
        description = f"同步外部数据并分析 ASIN {resource_id}"
    elif (m := re.match(r"^/api/v1/calculation/trigger/([^/]+)/notify$", path)):
        module_code, module_name = "calculation", "分析计算"
        action_code, action_name = "notify_asin_result", "私发分析报告"
        resource_type, resource_id = "ASIN", m.group(1)
        description = f"私发 ASIN {resource_id} 最新分析报告给负责人"
    elif path == "/api/v1/calculation/trigger/batch":
        module_code, module_name, action_code, action_name = "calculation", "分析计算", "batch_analyze", "批量分析"
        description = "触发批量计算"
    elif path == "/api/v1/calculation/trigger/due":
        module_code, module_name, action_code, action_name = "calculation", "分析计算", "due_analyze", "按频率到期分析"
        description = "触发按频率到期计算"
    elif path.startswith("/api/v1/calculation/trigger/level/"):
        module_code, module_name, action_code, action_name = "calculation", "分析计算", "level_analyze", "按等级分析"
        resource_type, resource_id = "产品等级", path.rsplit("/", 1)[-1]
        description = f"触发 {resource_id} 级产品分析"
    elif path == "/api/v1/calculation/task-hall/multi":
        module_code, module_name, action_code, action_name = "task_hall", "任务大厅", "create_multi", "创建多ASIN任务"
        description = f"创建多ASIN分析任务，等级={_query_value(request, 'levels') or '-'}"
    elif path == "/api/v1/calculation/task-hall/single":
        module_code, module_name, action_code, action_name = "task_hall", "任务大厅", "create_single", "创建单ASIN任务"
        resource_type, resource_id = "ASIN", _query_value(request, "asin")
        description = f"创建单ASIN分析私发任务：{resource_id or '-'}"
    elif re.match(r"^/api/v1/calculation/task-hall/single/[^/]+$", path) and method == "DELETE":
        module_code, module_name, action_code, action_name = "task_hall", "任务大厅", "cancel_task", "取消任务"
        resource_type, resource_id = "任务", path.rsplit("/", 1)[-1]
        description = f"取消任务 {resource_id}"
    elif path == "/api/v1/calculation/results/feedback":
        module_code, module_name, action_code, action_name = "calculation", "分析计算", "submit_feedback", "提交结果反馈"
        resource_type = "计算结果"
        description = "提交人工反馈用于 AI 评估参考"
    elif path == "/api/v1/calculation/results/adopt":
        module_code, module_name, action_code, action_name = "calculation", "分析计算", "adopt_result", "标记结果采纳"
        resource_type = "计算结果"
        description = "标记或取消采纳分析结果"
    elif (m := re.match(r"^/api/v1/calculation/results/([^/]+)/advance-add/refresh$", path)):
        module_code, module_name = "advance_add", "老品提前加订"
        action_code, action_name = "refresh_advance_add", "刷新提前加订"
        resource_type, resource_id = "ASIN", m.group(1)
        description = f"重新计算 ASIN {resource_id} 的老品提前加订结果"
    elif path == "/api/v1/calculation/advance-add/exclusions":
        module_code, module_name = "advance_add", "老品提前加订"
        action_code, action_name = "add_exclusion", "加入排除名单"
        resource_type = "ASIN"
        description = "批量将 ASIN 加入老品提前加订排除名单"
    elif (m := re.match(r"^/api/v1/calculation/advance-add/exclusions/([^/]+)$", path)) and method == "DELETE":
        module_code, module_name = "advance_add", "老品提前加订"
        action_code, action_name = "remove_exclusion", "移出排除名单"
        resource_type, resource_id = "ASIN", m.group(1)
        description = f"将 ASIN {resource_id} 移出老品提前加订排除名单"
    elif path == "/api/v1/calculation/timeline/reset":
        module_code, module_name = "calculation", "分析计算"
        action_code, action_name = (
            ("clear_timeline_resets", "清空排程重置")
            if method == "DELETE" else ("reset_timeline", "重置排程时间线")
        )
        description = "清空分析排程重置覆盖" if method == "DELETE" else "调整指定等级的分析到期时间"
    elif path == "/api/v1/calculation/refresh-foundation":
        module_code, module_name, action_code, action_name = "calculation", "分析计算", "refresh_foundation", "刷新基础数据"
        description = "刷新产品等级、节日、生命周期等基础派生数据"
    elif path == "/api/v1/calculation/full-analysis-report":
        module_code, module_name, action_code, action_name = "calculation", "分析计算", "full_analysis_report", "全量分析并推送日报"
        description = "触发全量分析并生成报告"
    elif path == "/api/v1/calculation/daily-report/push":
        module_code, module_name, action_code, action_name = "report", "采购日报", "push_daily_report", "手动推送日报"
        description = "手动生成并推送采购日报"
    elif (m := re.match(r"^/api/v1/plans/(\d+)/tasks$", path)):
        module_code, module_name, action_code, action_name = "plans", "方案大厅", "run_plan", "执行方案分析"
        resource_type, resource_id = "方案", m.group(1)
        description = f"执行方案 #{resource_id} 分析任务"
    elif (m := re.match(r"^/api/v1/plans/(\d+)/reports/([^/]+)/adopt$", path)):
        module_code, module_name = "plans", "方案大厅"
        action_code, action_name = "adopt_plan_report", "采纳方案报告"
        resource_type, resource_id = "方案报告", f"{m.group(1)}/{m.group(2)}"
        description = f"标记方案 #{m.group(1)} 的 {m.group(2)} 报告为已采纳/取消采纳"
    elif path == "/api/v1/plans" and method == "POST":
        module_code, module_name, action_code, action_name = "plans", "方案大厅", "create_plan", "创建方案"
        resource_type = "方案"
        description = "创建分析方案"
    elif (m := re.match(r"^/api/v1/plans/(\d+)$", path)):
        module_code, module_name = "plans", "方案大厅"
        action_code, action_name = (
            ("delete_plan", "删除方案") if method == "DELETE" else ("update_plan", "修改方案")
        )
        resource_type, resource_id = "方案", m.group(1)
        description = f"{action_name} #{resource_id}"
    elif path.startswith("/api/v1/plans"):
        module_code, module_name = "plans", "方案大厅"
        action_code, action_name = "change_plan", "维护方案"
        description = f"{action_name}：{path}"
        resource_type = "方案"
        parts = [p for p in path.split("/") if p]
        resource_id = parts[3] if len(parts) > 3 and parts[3].isdigit() else None
    elif path.startswith("/api/v1/sync-logs/run-all"):
        module_code, module_name, action_code, action_name = "sync", "同步中心", "run_all_sync", "一键全量同步"
        description = "手动触发一键全量同步"
    elif path.startswith("/api/v1/sync-logs/run"):
        module_code, module_name, action_code, action_name = "sync", "同步中心", "run_sync", "手动同步"
        resource_type, resource_id = "同步接口", _query_value(request, "sync_type")
        description = f"手动触发同步接口：{resource_id or '-'}"
    elif path == "/api/v1/sync-logs/automation":
        module_code, module_name, action_code, action_name = "sync", "同步中心", "update_automation", "修改自动同步控制"
        description = "修改自动同步总开关或每日运行窗口"
    elif path == "/api/v1/sync-logs/automation/start":
        module_code, module_name, action_code, action_name = "sync", "同步中心", "start_automation", "启动自动同步"
        description = "启动全局自动同步循环"
    elif path == "/api/v1/sync-logs/automation/stop":
        module_code, module_name, action_code, action_name = "sync", "同步中心", "stop_automation", "停止自动同步"
        description = "停止后续自动同步调度"
    elif (m := re.match(r"^/api/v1/sync-logs/schedules/([^/]+)$", path)):
        module_code, module_name = "sync", "同步中心"
        action_code, action_name = "update_schedule", "修改同步周期"
        resource_type, resource_id = "同步接口", m.group(1)
        description = f"修改同步接口 {resource_id} 的周期、开关或超时"
    elif path == "/api/v1/sync-logs/concurrency-check":
        module_code, module_name, action_code, action_name = "sync", "同步中心", "check_concurrency", "验证服务站并发"
        description = "验证各服务站档案的并发请求能力"
    elif (m := re.match(r"^/api/v1/sync-logs/risk-controls/([^/]+)/resume$", path)):
        module_code, module_name = "sync", "同步中心"
        action_code, action_name = "resume_station", "解除站点冷却"
        resource_type, resource_id = "服务站档案", m.group(1)
        description = f"提前解除服务站档案 {resource_id} 的风险冷却"
    elif (m := re.match(r"^/api/v1/product-costs/([^/]+)/cost$", path)):
        module_code, module_name = "product_costs", "产品成本"
        action_code, action_name = "update_product_cost", "修改产品成本"
        resource_type, resource_id = "ASIN", m.group(1)
        description = f"修改 ASIN {resource_id} 的成本数据"
    elif path == "/api/v1/product-costs/cost/import-task":
        module_code, module_name = "product_costs", "产品成本"
        action_code, action_name = "import_cost_async", "上传成本表导入任务"
        resource_type = "成本表"
        description = "上传成本表并创建后台导入任务"
    elif path == "/api/v1/product-costs/cost/import":
        module_code, module_name = "product_costs", "产品成本"
        action_code, action_name = "import_cost_sync", "同步导入成本表"
        resource_type = "成本表"
        description = "上传并同步导入成本表"
    elif path == "/api/v1/products/upload-asins":
        module_code, module_name = "products", "产品管理"
        action_code, action_name = "upload_asins", "上传 ASIN 名单"
        resource_type = "ASIN 名单"
        description = "上传 ASIN 文件并与库内产品比对"
    elif path == "/api/v1/products/exclude-asins":
        module_code, module_name = "products", "产品管理"
        action_code, action_name = "exclude_asins", "导入排除 ASIN"
        resource_type = "ASIN 名单"
        description = "批量导入不需要的 ASIN 排除名单"
    elif path == "/api/v1/products/keep-asins":
        module_code, module_name = "products", "产品管理"
        action_code, action_name = "keep_asins", "导入保留 ASIN"
        resource_type = "ASIN 名单"
        description = "批量导入需要保留的 ASIN 名单"
    elif path == "/api/v1/products/asin-lists/action":
        module_code, module_name = "products", "产品管理"
        action_code, action_name = "update_asin_list", "维护 ASIN 名单"
        resource_type = "ASIN 名单"
        description = "批量调整 ASIN 的保留/排除状态"
    elif re.match(r"^/api/v1/products/[^/]+$", path) and method in {"PUT", "PATCH"}:
        module_code, module_name = "products", "产品管理"
        action_code, action_name = "update_product", "修改产品"
        resource_type, resource_id = "ASIN", path.rsplit("/", 1)[-1]
        description = f"修改产品 {resource_id} 基础信息"
    elif path == "/api/v1/products" and method == "POST":
        module_code, module_name = "products", "产品管理"
        action_code, action_name = "create_product", "新增产品"
        resource_type = "产品"
        description = "新增产品记录"
    elif path.startswith("/api/v1/festival-calendar/import"):
        module_code, module_name = "festival", "节日日历"
        action_code, action_name = (
            ("validate_festival_import", "校验节日导入文件")
            if path.endswith("/validate") else ("import_festival_calendar", "导入节日生命周期")
        )
        resource_type = "节日日历"
        description = "校验节日生命周期导入文件" if path.endswith("/validate") else "导入节日生命周期数据"
    elif path == "/api/v1/festival-calendar/apply-lifecycle":
        module_code, module_name = "festival", "节日日历"
        action_code, action_name = "apply_lifecycle", "应用节日生命周期"
        resource_type = "节日日历"
        description = "将节日生命周期应用到产品"
    elif path == "/api/v1/export-center/jobs":
        module_code, module_name = "export", "导出中心"
        action_code, action_name = "create_export_job", "创建导出工单"
        resource_type = "导出工单"
        description = "创建数据导出工单"
    elif (m := re.match(r"^/api/v1/export-center/jobs/([^/]+)$", path)):
        module_code, module_name = "export", "导出中心"
        action_code, action_name = "delete_export_job", "删除导出工单"
        resource_type, resource_id = "导出工单", m.group(1)
        description = f"删除导出工单 {resource_id}"
    elif path.startswith("/api/v1/ai/evaluate/"):
        module_code, module_name = "ai", "AI评估"
        action_code, action_name = "evaluate_purchase", "执行AI采购评估"
        resource_type, resource_id = "ASIN", path.rsplit("/", 1)[-1]
        description = f"对 ASIN {resource_id} 执行 AI 采购评估"
    elif path == "/api/v1/ai/daily-report":
        module_code, module_name = "ai", "AI评估"
        action_code, action_name = "generate_ai_report", "生成AI日报总结"
        description = "生成采购日报 AI 总结与重点提醒"
    elif path == "/api/v1/analysis/period-profit":
        return None
    else:
        prefixes = (
            ("/api/v1/products", "products", "产品管理"),
            ("/api/v1/festival-calendar", "festival", "节日日历"),
            ("/api/v1/category-leadtimes", "category_leadtime", "分类工期"),
            ("/api/v1/data-source", "data_source", "数据来源核验"),
            ("/api/v1/operators", "operators", "运营人员"),
            ("/api/v1/purchase-orders", "purchase", "采购数据同步"),
            ("/api/v1/logistics-arrival", "logistics", "物流到货同步"),
            ("/api/v1/config", "config", "参数设置"),
            ("/api/v1/permissions", "permissions", "权限管理"),
            ("/api/v1/export-center", "export", "导出中心"),
            ("/api/v1/ai", "ai", "AI评估"),
        )
        for prefix, code, name in prefixes:
            if path.startswith(prefix):
                module_code, module_name = code, name
                description = f"{action_name}{name}（{path}）"
                break

    if status_code < 300:
        result = "submitted" if job_id or status_code == 202 else "success"
    elif status_code in (401, 403):
        result = "denied"
    else:
        result = "failed"
    return {
        "module_code": module_code, "module_name": module_name,
        "action_code": action_code, "action_name": action_name,
        "description": description, "resource_type": resource_type,
        "resource_id": resource_id, "resource_name": None,
        "job_id": job_id, "result": result,
    }


def record_operation_event(
    request,
    operation: dict,
    *,
    actor: dict | None = None,
    status_code: int | None = None,
    error: str | None = None,
    description: str | None = None,
) -> None:
    actor = actor or actor_from_request(request)
    code = status_code if status_code is not None else 200
    _put({
        "kind": "operation",
        "occurred_at": datetime.now(),
        "request_id": getattr(request.state, "request_id", None),
        "actor_user_id": actor.get("user_id"),
        "username": _text_or_none(actor.get("username"), 100),
        "display_name": _text_or_none(actor.get("display_name"), 100),
        "channel": _text_or_none(actor.get("channel") or "web", 20),
        "module_code": _text_or_none(operation.get("module_code"), 50),
        "module_name": _text_or_none(operation.get("module_name"), 100),
        "action_code": _text_or_none(operation.get("action_code"), 80),
        "action_name": _text_or_none(operation.get("action_name"), 100),
        "description": description or operation.get("description"),
        "resource_type": _text_or_none(operation.get("resource_type"), 50),
        "resource_id": _text_or_none(operation.get("resource_id"), 200),
        "resource_name": _text_or_none(operation.get("resource_name"), 300),
        "job_id": _text_or_none(operation.get("job_id"), 64),
        "result": operation.get("result") or result_for_status(code),
        "error_message": (str(error)[:2000] if error else None),
        "client_ip": client_ip(request),
        "user_agent": user_agent(request),
        "before_json": None,
        "after_json": None,
    })


def extract_job_id(response) -> str | None:
    try:
        ctype = str(response.headers.get("content-type") or "")
        body = getattr(response, "body", None)
        if "application/json" in ctype and body and len(body) <= 65536:
            data = json.loads(body)
            value = data.get("job_id") or data.get("task_id")
            if not value and isinstance(data.get("task"), dict):
                value = data["task"].get("id") or data["task"].get("task_id")
            return str(value)[:64] if value else None
    except Exception:
        pass
    return None


async def _flush(batch: list[dict]) -> None:
    async with async_session_factory() as session:
        for item in batch:
            kind = item.get("kind")
            if kind == "visitor":
                session.add(AuditVisitorLog(**{k: v for k, v in item.items() if k != "kind"}))
            elif kind == "operation":
                payload = {k: v for k, v in item.items() if k != "kind"}
                job_id = payload.get("job_id")
                if job_id and payload.get("result") == "submitted":
                    job_status = (
                        await session.execute(
                            select(TaskJob.status).where(TaskJob.job_id == job_id)
                        )
                    ).scalar_one_or_none()
                    terminal = {
                        "done": "success", "success": "success", "failed": "failed",
                        "cancelled": "cancelled", "interrupted": "interrupted",
                    }.get(str(job_status or ""))
                    if terminal:
                        payload["result"] = terminal
                session.add(AuditOperationLog(**payload))
            elif kind == "minute":
                p = item["payload"]
                bucket = p["occurred_at"].replace(second=0, microsecond=0)
                stmt = pg_insert(AuditMinuteStat).values(
                    bucket_at=bucket, username=p.get("username") or "anonymous",
                    channel=p.get("channel") or "web", path=p.get("path") or "",
                    method=p.get("method"), status_code=p.get("status_code"),
                    request_count=1, duration_sum_ms=int(p.get("duration_ms") or 0),
                    duration_max_ms=int(p.get("duration_ms") or 0),
                ).on_conflict_do_update(
                    constraint="uq_audit_minute_dimension",
                    set_={
                        "request_count": AuditMinuteStat.request_count + 1,
                        "duration_sum_ms": AuditMinuteStat.duration_sum_ms + int(p.get("duration_ms") or 0),
                        "duration_max_ms": func.greatest(
                            AuditMinuteStat.duration_max_ms, int(p.get("duration_ms") or 0)
                        ),
                    },
                )
                await session.execute(stmt)
        await session.commit()


async def _worker_loop() -> None:
    while True:
        item = await _queue.get()
        batch = [item]
        await asyncio.sleep(0.15)
        while len(batch) < 200:
            try:
                batch.append(_queue.get_nowait())
            except asyncio.QueueEmpty:
                break
        try:
            await _flush(batch)
        except Exception as exc:  # noqa: BLE001
            logger.warning("审计批量写入失败 count=%s: %s", len(batch), exc)
        finally:
            for _ in batch:
                _queue.task_done()


async def start_audit_worker() -> None:
    global _worker
    if _worker is None or _worker.done():
        _worker = asyncio.create_task(_worker_loop(), name="audit-writer")


async def stop_audit_worker() -> None:
    global _worker
    if _worker is None:
        return
    # 应用正常退出时给队列一个短暂落库窗口，避免最后一批访问/操作日志丢失。
    try:
        await asyncio.wait_for(_queue.join(), timeout=2.0)
    except (asyncio.TimeoutError, RuntimeError):
        pass
    _worker.cancel()
    try:
        await _worker
    except asyncio.CancelledError:
        pass
    _worker = None


async def update_operation_for_job(job_id: str, status: str, error: str | None = None) -> None:
    if not job_id:
        return
    result = {
        "done": "success", "success": "success", "failed": "failed",
        "cancelled": "cancelled", "interrupted": "interrupted",
    }.get(status, status)
    try:
        async with async_session_factory() as session:
            # 请求中间件通过异步队列落操作日志；极快结束的任务可能在日志入库前到达，
            # 短暂重试可避免“已提交”状态永久残留。
            for attempt in range(20):
                outcome = await session.execute(
                    update(AuditOperationLog)
                    .where(AuditOperationLog.job_id == job_id)
                    .values(
                        result=result,
                        error_message=(str(error)[:2000] if error else None),
                        updated_at=datetime.now(),
                    )
                )
                await session.commit()
                if (outcome.rowcount or 0) > 0:
                    return
                if attempt < 19:
                    await asyncio.sleep(0.1)
            logger.debug("未找到任务操作审计记录 job=%s status=%s", job_id, status)
    except Exception as exc:  # noqa: BLE001
        logger.debug("更新任务审计结果失败 job=%s: %s", job_id, exc)
