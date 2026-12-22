"""统一功能目录、搜索索引和第三方模块注册表。"""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Callable, TypeVar
from urllib.parse import quote, urlparse

try:
    import jxspace_storage
except ImportError:  # 本地直接从 jxspace-api 目录启动时仍可使用本地文件
    jxspace_storage = None

MODULE_ID_PATTERN = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
TOKEN_ENV_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]*$")
REGISTRY_NAMESPACE = "framework"
REGISTRY_PATH = "module_registry.json"
REGISTRY_LOCK = threading.RLock()
_RegistryResult = TypeVar("_RegistryResult")


BUILTIN_MODULES: list[dict[str, Any]] = [
    {
        "id": "purchase-monitor",
        "legacy_ids": ["purchase-monitor"],
        "name": "采购群监控",
        "department": "采购部",
        "description": "监控采购群消息、产品信息和运行日志。",
        "version": "1.0.0",
        "api_version": "v1",
        "backend_env": "MONITOR_BACKEND",
        "url_env": "MONITOR_SERVICE_URL",
        "token_env": "MONITOR_SERVICE_TOKEN",
        "default_url": "http://monitor-service:8000",
        "kind": "event",
        "keywords": ["采购群", "群监控", "消息", "日志", "产品"],
        "pages": [
            {
                "id": "monitor",
                "label": "群监控面板",
                "path": "/monitor",
                "icon": "📡",
                "description": "查看群监控运行状态和近期消息。",
                "keywords": ["群监控", "状态", "消息"],
            },
            {
                "id": "products",
                "label": "产品列表",
                "path": "/procurement/products",
                "icon": "📦",
                "description": "查看监控产品及其缓存信息。",
                "keywords": ["产品", "列表"],
            },
            {
                "id": "config",
                "label": "采购部配置",
                "path": "/procurement/config",
                "icon": "⚙️",
                "description": "配置群监控账号、接收人和领星查询参数。",
                "keywords": ["配置", "群监控", "领星"],
            },
        ],
        "tasks": [
            {
                "id": "message-worker",
                "name": "群消息持续监控",
                "trigger_type": "event",
                "description": "持续接收并处理采购群消息。",
                "page_path": "/monitor",
            }
        ],
        "ui": {"mode": "platform"},
    },
    {
        "id": "product-purchase-progress",
        "legacy_ids": ["purchase-progress"],
        "name": "产品采购进度提醒",
        "department": "产品部",
        "description": "按时间节点检查并提醒产品采购填表、寄样和下单进度。",
        "version": "1.1.0",
        "api_version": "v1",
        "backend_env": "PURCHASE_BACKEND",
        "url_env": "PURCHASE_SERVICE_URL",
        "token_env": "PURCHASE_SERVICE_TOKEN",
        "default_url": "http://purchase-service:8000",
        "kind": "reminder",
        "keywords": ["采购进度", "产品采购", "填表", "寄样", "下单"],
        "pages": [
            {
                "id": "overview",
                "label": "产品采购进度",
                "path": "/purchase",
                "icon": "📊",
                "description": "查看产品采购进度和人员状态。",
                "keywords": ["采购进度", "概览"],
            },
            {
                "id": "tasks",
                "label": "任务中心",
                "path": "/purchase/tasks",
                "icon": "⏱",
                "description": "启停采购提醒任务并触发单次执行。",
                "keywords": ["任务", "定时", "触发"],
            },
            {
                "id": "persons",
                "label": "采购人员管理",
                "path": "/purchase/persons",
                "icon": "👥",
                "description": "管理采购提醒接收人员。",
                "keywords": ["人员", "提醒"],
            },
            {
                "id": "logs",
                "label": "执行日志",
                "path": "/purchase/logs",
                "icon": "📜",
                "description": "查看采购提醒执行记录和错误。",
                "keywords": ["日志", "执行", "错误"],
            },
        ],
        "tasks": [
            {
                "id": "fill-check",
                "name": "填表检查",
                "trigger_type": "cron",
                "cron": "0 9 * * *",
                "description": "检查产品采购填表完成情况。",
                "page_path": "/purchase/tasks",
            },
            {
                "id": "due-reminder",
                "name": "到期提醒",
                "trigger_type": "cron",
                "cron": "30 9 * * *",
                "description": "提醒寄样与下单到期事项。",
                "page_path": "/purchase/tasks",
            },
            {
                "id": "closing-check",
                "name": "收尾检查",
                "trigger_type": "cron",
                "cron": "0 17 * * *",
                "description": "汇总当天采购进度并触发收尾提醒。",
                "page_path": "/purchase/tasks",
            },
        ],
        "ui": {"mode": "platform"},
    },
    {
        "id": "product-design-reminder",
        "legacy_ids": ["product-reminder"],
        "name": "产品部设计跟进提醒",
        "department": "产品部",
        "description": "管理设计任务进度、异常清单和每日可接任务时间确认。",
        "version": "1.0.0",
        "api_version": "v1",
        "backend_env": "PRODUCT_BACKEND",
        "url_env": "PRODUCT_SERVICE_URL",
        "token_env": "PRODUCT_SERVICE_TOKEN",
        "default_url": "http://product-service:8000",
        "kind": "reminder",
        "keywords": ["设计", "跟进", "设计确认", "可接任务", "异常"],
        "pages": [
            {
                "id": "overview",
                "label": "提醒概览",
                "path": "/product",
                "icon": "📢",
                "description": "设计跟进提醒概览。",
                "keywords": ["提醒", "概览"],
            },
            {
                "id": "logs",
                "label": "任务日志",
                "path": "/product/logs",
                "icon": "📜",
                "description": "查看设计提醒执行日志。",
                "keywords": ["日志", "执行"],
            },
            {
                "id": "schedules",
                "label": "定时设置",
                "path": "/product/schedules",
                "icon": "⏰",
                "description": "管理设计提醒定时规则。",
                "keywords": ["定时", "调度", "提醒"],
            },
            {
                "id": "persons",
                "label": "人员管理",
                "path": "/product/persons",
                "icon": "👥",
                "description": "管理设计提醒人员和设计确认参与开关。",
                "keywords": ["设计人员", "接收提醒", "设计确认"],
            },
            {
                "id": "group-chats",
                "label": "群聊管理",
                "path": "/product/group-chats",
                "icon": "💬",
                "description": "管理设计提醒群和绑定机器人。",
                "keywords": ["群聊", "机器人", "设计"],
            },
            {
                "id": "design-checks",
                "label": "设计确认统计",
                "path": "/product/design-checks",
                "icon": "✅",
                "description": "按日期查看设计确认回复、未回复和逾期情况。",
                "keywords": ["设计确认", "已修改", "未修改", "未回复", "统计"],
            },
            {
                "id": "abnormal",
                "label": "异常任务清单",
                "path": "/product/abnormal",
                "icon": "📋",
                "description": "查看设计异常任务和每周清单。",
                "keywords": ["异常", "逾期", "设计"],
            },
            {
                "id": "data",
                "label": "数据中心",
                "path": "/product/data",
                "icon": "📈",
                "description": "查看设计提醒和任务数据。",
                "keywords": ["数据", "统计"],
            },
            {
                "id": "config",
                "label": "配置中心",
                "path": "/product/config",
                "icon": "⚙️",
                "description": "配置产品部模块参数。",
                "keywords": ["配置", "设置"],
            },
        ],
        "tasks": [
            {
                "id": "design-check-send",
                "name": "每日设计确认发卡",
                "trigger_type": "cron",
                "cron": "0 9 * * 1-5",
                "description": "工作日发送设计可接任务时间确认卡片。",
                "page_path": "/product/design-checks",
            },
            {
                "id": "design-check-summary",
                "name": "设计确认未回复汇总",
                "trigger_type": "cron",
                "cron": "30 9 * * 1-5",
                "description": "汇总未回复人员并关闭确认回复。",
                "page_path": "/product/design-checks",
            },
            {
                "id": "abnormal-report",
                "name": "设计异常任务清单",
                "trigger_type": "cron",
                "cron": "0 8 * * 4",
                "description": "每周四发送设计异常任务清单。",
                "page_path": "/product/abnormal",
            },
        ],
        "ui": {"mode": "platform"},
    },
    {
        "id": "product-dev-issues",
        "legacy_ids": ["kfw"],
        "name": "开发部日常问题记录",
        "department": "产品部",
        "description": "开发部日常问题记录表的填写提醒、检查和周汇总。",
        "version": "1.0.0",
        "api_version": "v1",
        "backend_env": "KFW_BACKEND",
        "url_env": "KFW_SERVICE_URL",
        "token_env": "KFW_SERVICE_TOKEN",
        "default_url": "http://kfw-service:6200",
        "kind": "reminder",
        "keywords": ["开发部", "日常问题", "填写提醒", "周汇总"],
        "pages": [
            {
                "id": "tasks",
                "label": "任务面板",
                "path": "/development",
                "icon": "🧾",
                "description": "查看和触发日常问题记录任务。",
                "keywords": ["任务", "问题记录"],
            },
            {
                "id": "config",
                "label": "配置中心",
                "path": "/development/config",
                "icon": "⚙️",
                "description": "管理开发部问题记录任务的飞书配置。",
                "keywords": ["配置", "飞书"],
            },
            {
                "id": "schedules",
                "label": "调度设置",
                "path": "/development/schedules",
                "icon": "⏰",
                "description": "管理提醒、检查和汇总的调度。",
                "keywords": ["定时", "调度"],
            },
            {
                "id": "logs",
                "label": "运行日志",
                "path": "/development/logs",
                "icon": "📜",
                "description": "查看开发部问题记录任务日志。",
                "keywords": ["日志", "执行"],
            },
        ],
        "tasks": [
            {
                "id": "remind",
                "name": "填写提醒",
                "trigger_type": "cron",
                "cron": "0 17 * * 1-6",
                "description": "每周一至周六提醒填写开发部日常问题记录表。",
                "page_path": "/development",
            },
            {
                "id": "check",
                "name": "填写检查",
                "trigger_type": "cron",
                "cron": "30 17 * * 1-6",
                "description": "检查当天填写情况并提醒有问题的人员。",
                "page_path": "/development",
            },
            {
                "id": "missing",
                "name": "未填通报",
                "trigger_type": "cron",
                "cron": "0 0 * * *",
                "description": "每天通报前一天未填写人员。",
                "page_path": "/development",
            },
            {
                "id": "weekly",
                "name": "周汇总",
                "trigger_type": "cron",
                "cron": "0 8 * * 1",
                "description": "汇总上一周的问题记录。",
                "page_path": "/development",
            },
        ],
        "ui": {"mode": "platform"},
    },
]

DEPARTMENT_ORDER = ["采购部", "产品部", "开发部", "运营部", "人事部"]
BUILTIN_BY_ID = {module["id"]: module for module in BUILTIN_MODULES}
ALIAS_TO_ID = {
    alias: module["id"]
    for module in BUILTIN_MODULES
    for alias in module.get("legacy_ids", [module["id"]])
}


def _registry_local_path() -> Path:
    data_dir = Path(os.getenv("JXSPACE_DATA_DIR", Path(__file__).resolve().parents[3] / "jxspace-framework"))
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / REGISTRY_PATH


def _load_registry_document() -> dict[str, Any]:
    if jxspace_storage is not None and jxspace_storage.database_enabled():
        try:
            raw = jxspace_storage.read_text(REGISTRY_NAMESPACE, REGISTRY_PATH)
            document = json.loads(raw)
            return _normalize_registry_document(document)
        except FileNotFoundError:
            return _normalize_registry_document({})
    path = _registry_local_path()
    if not path.exists():
        return {"modules": []}
    try:
        return _normalize_registry_document(
            json.loads(path.read_text(encoding="utf-8"))
        )
    except (OSError, ValueError):
        return _normalize_registry_document({})


def _normalize_registry_document(document: object) -> dict[str, Any]:
    """兼容旧注册表，并为版本化插件发布保留扩展字段。"""
    normalized = dict(document) if isinstance(document, dict) else {}
    normalized.setdefault("modules", [])
    normalized.setdefault("releases", {})
    normalized.setdefault("active_releases", {})
    normalized.setdefault("metadata_overrides", {})
    return normalized


def mutate_registry_document(
    mutator: Callable[[dict[str, Any]], _RegistryResult],
) -> _RegistryResult:
    """在进程内串行执行一次注册表读改写，避免发布与注册互相覆盖。"""
    with REGISTRY_LOCK:
        document = _load_registry_document()
        result = mutator(document)
        _save_registry_document(document)
        return result


def read_registry_document() -> dict[str, Any]:
    with REGISTRY_LOCK:
        return _load_registry_document()


def _save_registry_document(document: dict[str, Any]) -> None:
    text = json.dumps(document, ensure_ascii=False, indent=2)
    if jxspace_storage is not None and jxspace_storage.database_enabled():
        jxspace_storage.write_text(REGISTRY_NAMESPACE, REGISTRY_PATH, text)
        return
    path = _registry_local_path()
    temp = path.with_suffix(".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def _external_modules() -> list[dict[str, Any]]:
    result = []
    for item in _load_registry_document().get("modules", []):
        if not isinstance(item, dict):
            continue
        normalized = dict(item)
        normalized["external"] = True
        normalized.setdefault("pages", [])
        normalized.setdefault("tasks", [])
        normalized.setdefault("keywords", [])
        normalized.setdefault("ui", {"mode": "platform"})
        result.append(normalized)
    return result


def all_modules() -> list[dict[str, Any]]:
    overrides = _load_registry_document().get("metadata_overrides", {})
    builtins = []
    for module in BUILTIN_MODULES:
        item = dict(module)
        override = overrides.get(module.get("id"))
        if isinstance(override, dict):
            item.update(override)
        builtins.append(item)
    return builtins + _external_modules()


def plugin_access_rules() -> list[dict[str, str]]:
    """由已注册插件生成路径权限，避免门户维护第二份静态路由表。"""
    rules: list[dict[str, str]] = []
    for module in _external_modules():
        plugin_id = str(module.get("id") or "")
        permission = str(
            module.get("permission") or f"jxspace:plugin:{plugin_id}"
        )
        prefix = f"/api/{plugin_id}"
        rules.append(
            {
                "prefix": prefix,
                "permission": permission,
                "kind": "api",
                "plugin_id": plugin_id,
            }
        )
        if (module.get("ui") or {}).get("mode") == "iframe":
            rules.append(
                {
                    "prefix": f"/functions/{plugin_id}",
                    "permission": permission,
                    "kind": "page",
                    "plugin_id": plugin_id,
                }
            )
        for page in module.get("pages") or []:
            path = str(page.get("path") or "").strip()
            if not path.startswith("/"):
                continue
            rules.append(
                {
                    "prefix": path.rstrip("/") or "/",
                    "permission": permission,
                    "kind": "page",
                    "plugin_id": plugin_id,
                }
            )
    return sorted(rules, key=lambda item: len(item["prefix"]), reverse=True)


def resolve_module_id(module_id: str) -> str:
    return ALIAS_TO_ID.get(module_id, module_id)


def get_catalog_module(module_id: str) -> dict[str, Any] | None:
    canonical = resolve_module_id(module_id)
    return next((item for item in all_modules() if item.get("id") == canonical), None)


def grouped_catalog() -> dict[str, Any]:
    departments: dict[str, list[dict[str, Any]]] = {}
    for module in all_modules():
        department = str(module.get("department") or "其他")
        pages = module.get("pages") or []
        departments.setdefault(department, []).append(
            {
                "id": module.get("id"),
                "name": module.get("name"),
                "department": department,
                "description": module.get("description", ""),
                "icon": module.get("icon") or "🧩",
                "category": module.get("category") or department,
                "tags": module.get("tags") or module.get("keywords", []),
                "author": module.get("author", ""),
                "homepage": module.get("homepage", ""),
                "version": module.get("version"),
                "api_version": module.get("api_version"),
                "kind": module.get("kind", ""),
                "plugin_type": module.get("plugin_type", "service"),
                "permission": module.get(
                    "permission",
                    f"jxspace:plugin:{module.get('id')}",
                ),
                "release_id": module.get("release_id"),
                "artifact_digest": module.get("artifact_digest"),
                "keywords": module.get("keywords", []),
                "pages": pages,
                "menu": [
                    {
                        "path": page.get("path", ""),
                        "label": page.get("label", ""),
                        "icon": page.get("icon", "🧩"),
                        "description": page.get("description", ""),
                        "keywords": page.get("keywords", []),
                    }
                    for page in pages
                ],
                "tasks": module.get("tasks", []),
                "ui": module.get("ui", {"mode": "platform"}),
                "external": bool(module.get("external")),
            }
        )
    order = {name: index for index, name in enumerate(DEPARTMENT_ORDER)}
    for department in DEPARTMENT_ORDER:
        departments.setdefault(department, [])
    return {
        "departments": [
            {
                "name": department,
                "modules": sorted(
                    items,
                    key=lambda item: (item.get("external", False), item.get("name", "")),
                ),
            }
            for department, items in sorted(
                departments.items(),
                key=lambda item: order.get(item[0], 999),
            )
        ],
        "total": sum(len(items) for items in departments.values()),
    }


def search_catalog(query: str, limit: int = 30) -> list[dict[str, Any]]:
    clean = query.strip().casefold()
    results: list[dict[str, Any]] = []
    for module in all_modules():
        department = str(module.get("department") or "")
        module_words = [
            module.get("name", ""),
            module.get("description", ""),
            department,
            *module.get("keywords", []),
        ]
        module_text = " ".join(str(item) for item in module_words).casefold()
        first_page = module.get("pages", [{}])[0] if module.get("pages") else {}
        entry = _portal_path(module, first_page)
        score = _score(clean, str(module.get("name", "")), module_text)
        if score:
            results.append(
                {
                    "type": "module",
                    "title": module.get("name"),
                    "subtitle": module.get("description"),
                    "department": department,
                    "module_id": module.get("id"),
                    "path": entry or (f"/functions/{module.get('id')}" if module.get("external") else "/functions"),
                    "icon": module.get("pages", [{}])[0].get("icon", "🧩"),
                    "score": score + 5,
                }
            )
        for page in module.get("pages", []):
            page_text = " ".join(
                str(item)
                for item in (
                    page.get("label", ""),
                    page.get("description", ""),
                    department,
                    *page.get("keywords", []),
                    *module.get("keywords", []),
                )
            ).casefold()
            page_score = _score(clean, str(page.get("label", "")), page_text)
            if page_score:
                results.append(
                    {
                        "type": "page",
                        "title": page.get("label"),
                        "subtitle": page.get("description") or module.get("description"),
                        "department": department,
                        "module_id": module.get("id"),
                    "path": _portal_path(module, page),
                        "icon": page.get("icon", "📄"),
                        "score": page_score,
                    }
                )
        for task in module.get("tasks", []):
            task_text = " ".join(
                str(item)
                for item in (
                    task.get("name", ""),
                    task.get("description", ""),
                    task.get("cron", ""),
                    department,
                    *module.get("keywords", []),
                )
            ).casefold()
            task_score = _score(clean, str(task.get("name", "")), task_text)
            if task_score:
                results.append(
                    {
                        "type": "task",
                        "title": task.get("name"),
                        "subtitle": (
                            f"{module.get('name')} · {task.get('description') or ''}"
                        ).strip(" ·"),
                        "department": department,
                        "module_id": module.get("id"),
                        "path": entry or "/functions",
                        "icon": "⏰",
                        "score": task_score - 1,
                    }
                )

    results.sort(key=lambda item: (-int(item["score"]), item["title"]))
    deduped: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for item in results:
        key = (str(item["type"]), str(item["path"]))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
        if len(deduped) >= limit:
            break
    return deduped


def _portal_path(module: dict[str, Any], page: dict[str, Any]) -> str:
    ui = module.get("ui") or {}
    if module.get("external") and ui.get("mode") == "external":
        return str(ui.get("external_url") or f"/functions/{module.get('id')}")
    if module.get("external") and ui.get("mode") == "iframe":
        base = f"/functions/{module.get('id')}"
        page_id = str(page.get("id") or "").strip()
        return f"{base}?page={quote(page_id)}" if page_id else base
    return str(page.get("path") or f"/functions/{module.get('id')}")


def _score(query: str, title: str, body: str) -> int:
    if not query:
        return 1
    folded_title = title.casefold()
    if folded_title == query:
        return 100
    if folded_title.startswith(query):
        return 80
    if query in folded_title:
        return 60
    if query in body:
        return 30
    clock = re.fullmatch(r"(\d{1,2}):(\d{2})", query)
    if clock:
        hour, minute = int(clock.group(1)), int(clock.group(2))
        if re.search(rf"(?<!\d){minute}\s+{hour}(?!\d)", body):
            return 25
    tokens = [token for token in re.split(r"\s+", query) if token]
    return 10 * sum(1 for token in tokens if token in body)


def validate_external_manifest(
    manifest: dict[str, Any],
    *,
    allow_managed_service: bool = False,
) -> dict[str, Any]:
    module_id = str(manifest.get("id") or "").strip()
    if not MODULE_ID_PATTERN.fullmatch(module_id):
        raise ValueError("模块 ID 必须为小写中划线格式")
    if module_id in BUILTIN_BY_ID:
        raise ValueError("不能覆盖内置模块")
    service_url = str(manifest.get("service_url") or "").strip().rstrip("/")
    parsed = urlparse(service_url)
    expected_host = f"{module_id}-service"
    managed_host = bool(
        parsed.hostname
        and re.fullmatch(
            rf"jxspace-plugin-{re.escape(module_id)}-[a-z0-9][a-z0-9-]*",
            parsed.hostname,
        )
    )
    host_allowed = parsed.hostname == expected_host or (
        allow_managed_service and managed_host
    )
    if parsed.scheme != "http" or not host_allowed or not parsed.port:
        raise ValueError(
            f"service_url 必须为 http://{expected_host}:<端口>，"
            "受管版本容器还必须使用 jxspace-plugin-<id>-<release> 主机名，"
            "以限制 Docker 内网访问范围"
        )
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ValueError("service_url 不能包含路径、查询参数或片段")

    name = str(manifest.get("name") or "").strip()
    department = str(manifest.get("department") or "").strip()
    if not name or not department:
        raise ValueError("name 和 department 不能为空")
    token_env = str(
        manifest.get("token_env")
        or f"{module_id.upper().replace('-', '_')}_SERVICE_TOKEN"
    )
    if not TOKEN_ENV_PATTERN.fullmatch(token_env):
        raise ValueError("token_env 必须为大写环境变量名")

    pages = []
    for page in manifest.get("pages") or []:
        path = str(page.get("path") or "").strip()
        label = str(page.get("label") or "").strip()
        if not path.startswith("/") or not label:
            raise ValueError("每个页面必须包含以 / 开头的 path 和 label")
        pages.append(
            {
                "id": str(page.get("id") or path.strip("/").replace("/", "-")),
                "label": label,
                "path": path,
                "icon": str(page.get("icon") or "🧩"),
                "description": str(page.get("description") or ""),
                "keywords": [str(item) for item in page.get("keywords") or []],
            }
        )

    ui = {
        "mode": str((manifest.get("ui") or {}).get("mode") or "platform"),
        "entry": str((manifest.get("ui") or {}).get("entry") or "/ui/"),
    }
    if ui["mode"] not in {"iframe", "external", "platform"}:
        raise ValueError("ui.mode 只支持 iframe、external、platform")
    if ui["mode"] == "external":
        external_url = str((manifest.get("ui") or {}).get("external_url") or "").strip()
        if not external_url.startswith(("https://", "http://")):
            raise ValueError("external 模式必须提供 ui.external_url")
        ui["external_url"] = external_url

    if not pages:
        pages = [
            {
                "id": "overview",
                "label": name,
                "path": f"/functions/{module_id}",
                "icon": "🧩",
                "description": str(manifest.get("description") or ""),
                "keywords": [],
            }
        ]
    if ui["mode"] == "platform" and any(
        page["path"] == f"/functions/{module_id}" for page in pages
    ):
        raise ValueError(
            "platform 模式的页面 path 必须指向 jxspace-web 原生路由，"
            "不能使用 /functions/<module-id> 通用承载地址"
        )

    normalized = {
        "id": module_id,
        "name": name,
        "department": department,
        "description": str(manifest.get("description") or ""),
        "icon": str(
            manifest.get("icon")
            or (pages[0].get("icon") if pages else "")
            or "🧩"
        ),
        "category": str(manifest.get("category") or department),
        "tags": [
            str(item)
            for item in (
                manifest.get("tags")
                or manifest.get("keywords")
                or []
            )
        ],
        "author": str(manifest.get("author") or ""),
        "homepage": str(manifest.get("homepage") or ""),
        "version": str(manifest.get("version") or "1.0.0"),
        "api_version": str(manifest.get("api_version") or "v1"),
        "service_url": service_url,
        "token_env": token_env,
        "kind": str(manifest.get("kind") or "reminder"),
        "keywords": [str(item) for item in manifest.get("keywords") or []],
        "pages": pages,
        "tasks": [
            {
                "id": str(task.get("id") or "").strip(),
                "name": str(task.get("name") or "").strip(),
                "trigger_type": str(task.get("trigger_type") or "manual"),
                "cron": str(task.get("cron") or ""),
                "description": str(task.get("description") or ""),
                "page_path": str(task.get("page_path") or f"/functions/{module_id}"),
            }
            for task in manifest.get("tasks") or []
            if task.get("id") and task.get("name")
        ],
        "ui": ui,
        "capabilities": [str(item) for item in manifest.get("capabilities") or []],
        "plugin_type": str(manifest.get("plugin_type") or "service"),
        "permission": str(
            manifest.get("permission") or f"jxspace:plugin:{module_id}"
        ),
        "external": True,
    }
    return normalized


def register_external_module(
    manifest: dict[str, Any],
    *,
    replace: bool = False,
) -> dict[str, Any]:
    normalized = validate_external_manifest(manifest)

    def update(document: dict[str, Any]) -> None:
        existing = any(
            item.get("id") == normalized["id"]
            for item in document.get("modules", [])
        )
        if existing and not replace:
            raise ValueError("模块 ID 已注册")
        document["modules"] = [
            item
            for item in document.get("modules", [])
            if item.get("id") != normalized["id"]
        ]
        document["modules"].append(normalized)

    mutate_registry_document(update)
    return normalized


def unregister_external_module(module_id: str) -> bool:
    if module_id in BUILTIN_BY_ID:
        raise ValueError("内置模块不能通过注册接口删除")

    def update(document: dict[str, Any]) -> bool:
        modules = document.get("modules", [])
        remaining = [item for item in modules if item.get("id") != module_id]
        if len(remaining) == len(modules):
            return False
        document["modules"] = remaining
        return True

    return mutate_registry_document(update)
