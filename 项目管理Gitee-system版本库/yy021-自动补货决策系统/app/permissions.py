"""本系统页面与功能权限目录。

这里既是权限 key 的唯一事实源，也是内置权限方案的默认值。
数据库只保存方案和账号覆盖，不再维护第二份 key 清单。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PermissionDef:
    key: str
    label: str
    group: str
    kind: str = "function"
    description: str = ""


PAGE_PERMISSIONS: tuple[PermissionDef, ...] = (
    PermissionDef("page.dashboard", "仪表盘", "补货工作台", "page", "/dashboard"),
    PermissionDef("page.board", "数据大屏", "补货工作台", "page", "/board"),
    PermissionDef("page.products", "产品列表与详情", "商品管理", "page", "/products"),
    PermissionDef("page.product_costs", "产品成本管理", "商品管理", "page", "/product-costs"),
    PermissionDef("page.advance_add", "老品提前加订", "商品管理", "page", "/advance-add"),
    PermissionDef("page.advance_add_manage", "提前加订管理", "商品管理", "page", "/advance-add/manage"),
    PermissionDef("page.asin_list", "ASIN 列表与名单", "商品管理", "page", "/asin-list"),
    PermissionDef("page.operators", "运营人员", "系统管理", "page", "/operators"),
    PermissionDef("page.lifecycle", "生命周期", "商品管理", "page", "/lifecycle"),
    PermissionDef("page.category_leadtimes", "分类工期", "规则与日历", "page", "/category-leadtimes"),
    PermissionDef("page.semantic_classifications", "缓存天数语义分类", "规则与日历", "page", "/semantic-classifications"),
    PermissionDef("page.category_semantics", "二级分类语义分析", "规则与日历", "page", "/category-semantics"),
    PermissionDef("page.calculation", "计算结果与详情", "补货工作台", "page", "/calculation"),
    PermissionDef("page.inventory", "库存健康", "补货工作台", "page", "/inventory"),
    PermissionDef("page.analysis", "分析报告", "补货工作台", "page", "/analysis"),
    PermissionDef("page.daily_report", "采购日报", "补货工作台", "page", "/daily-report"),
    PermissionDef("page.festival_calendar", "节日日历", "规则与日历", "page", "/festival-calendar"),
    PermissionDef("page.time_axis", "销售时间轴", "规则与日历", "page", "/time-axis"),
    PermissionDef("page.task_hall", "任务大厅", "补货工作台", "page", "/task-hall"),
    PermissionDef("page.plan_hall", "方案大厅", "补货工作台", "page", "/plans"),
    PermissionDef("page.export_center", "导出中心", "数据与导出", "page", "/export-center"),
    PermissionDef("page.sync_data", "今日同步数据", "数据与导出", "page", "/sync-data"),
    PermissionDef("page.sync_logs", "同步日志", "数据与导出", "page", "/sync-logs"),
    PermissionDef("page.data_source", "数据来源核验", "数据与导出", "page", "/data-source"),
    PermissionDef("page.parameters", "参数设置", "系统管理", "page", "/parameters"),
    PermissionDef("page.permissions", "权限管理", "系统管理", "page", "/permissions"),
    PermissionDef("page.settings", "设置", "系统管理", "page", "/settings"),
    PermissionDef("page.audit", "审计日志", "系统管理", "page", "/audit"),
    PermissionDef("page.docs", "开发指南", "支持", "page", "/docs"),
    PermissionDef("page.developer", "个人中心", "支持", "page", "/developer"),
)


FUNCTION_PERMISSIONS: tuple[PermissionDef, ...] = (
    PermissionDef("func.calc.single", "单 ASIN 计算", "计算与任务"),
    PermissionDef("func.calc.batch", "批量/到期/全量计算", "计算与任务"),
    PermissionDef("func.calc.task_hall", "任务创建、取消与按方案执行", "计算与任务"),
    PermissionDef("func.plan.manage", "方案创建、编辑与删除", "计算与任务"),
    PermissionDef("func.calc.timeline_reset", "时间轴重置", "计算与任务"),
    PermissionDef("func.result.feedback", "计算结果反馈", "计算与任务"),
    PermissionDef("func.result.adopt", "计算结果采纳", "计算与任务"),
    PermissionDef("func.result.notify", "计算结果私发", "计算与任务"),
    PermissionDef("func.product.edit", "产品基础信息编辑", "产品与成本"),
    PermissionDef("func.asin_list.edit", "ASIN 保留/排除名单维护", "产品与成本"),
    PermissionDef("func.product_cost.edit", "产品成本编辑与导入", "产品与成本"),
    PermissionDef("func.operator.manage", "运营人员维护", "产品与成本"),
    PermissionDef("func.parameters.edit", "参数值修改", "参数与业务配置"),
    PermissionDef("func.settings.toggle", "系统开关设置", "参数与业务配置"),
    PermissionDef("func.festival.edit", "节日与生命周期维护", "参数与业务配置"),
    PermissionDef("func.category_leadtime.edit", "分类工期维护", "参数与业务配置"),
    PermissionDef("func.data_source.edit", "数据来源字典维护", "参数与业务配置"),
    PermissionDef("func.sync.run", "手动同步与全量同步", "数据与运维"),
    PermissionDef("func.ai.evaluate", "AI 评估与 AI 日报", "数据与运维"),
    PermissionDef("func.daily_report.push", "日报推送", "数据与运维"),
    PermissionDef("func.purchase.sync", "采购数据同步", "数据与运维"),
    PermissionDef("func.logistics.sync", "物流数据同步", "数据与运维"),
    PermissionDef("func.export.create", "创建导出工单", "导出"),
    PermissionDef("func.export.download", "下载导出文件", "导出"),
    PermissionDef("func.export.delete", "删除导出工单", "导出"),
    PermissionDef("func.permissions.manage", "权限管理", "系统管理"),
    PermissionDef("func.audit.export", "导出审计日志", "系统管理"),
)

ALL_PERMISSIONS = frozenset(
    permission.key
    for permission in (*PAGE_PERMISSIONS, *FUNCTION_PERMISSIONS)
)
PERMISSION_MAP = {
    permission.key: permission
    for permission in (*PAGE_PERMISSIONS, *FUNCTION_PERMISSIONS)
}


def portal_permission_code(local_key: str) -> str:
    if local_key == "func.audit.export":
        return "aiar:page_audit:export"
    permission = PERMISSION_MAP[local_key]
    resource = permission.key.split(".", 1)[1].replace(".", "_")
    resource = f"{permission.kind}_{resource}"
    action = "read" if permission.kind == "page" else "execute"
    return f"aiar:{resource}:{action}"


PORTAL_PERMISSION_CODE_MAP = {
    key: portal_permission_code(key)
    for key in PERMISSION_MAP
}
PORTAL_PERMISSION_LOCAL_MAP = {
    code: key
    for key, code in PORTAL_PERMISSION_CODE_MAP.items()
}


def local_permissions_from_portal_codes(codes: object) -> frozenset[str]:
    if not isinstance(codes, (list, tuple, set, frozenset)):
        return frozenset()
    return frozenset(
        PORTAL_PERMISSION_LOCAL_MAP[code]
        for code in codes
        if isinstance(code, str) and code in PORTAL_PERMISSION_LOCAL_MAP
    )

BUILTIN_LEVELS = ("admin", "viewer", "data_ops", "operator", "guest")
LEVEL_LABELS = {
    "admin": "管理员",
    "viewer": "管理层只读",
    "data_ops": "数据运维",
    "operator": "运营",
    "guest": "访客",
    "denied": "无访问许可",
}

# 门户角色编码到本系统基础身份的锁定映射，按顺序取最高优先级。
PORTAL_ROLE_LEVEL_PRIORITY: tuple[tuple[str, str], ...] = (
    ("admin", "admin"),
    ("department_manager", "admin"),
    ("executive", "viewer"),
    ("gm", "viewer"),
    ("it", "data_ops"),
    ("position_amazon_operations", "operator"),
    ("employee", "guest"),
)


def system_level_from_portal_roles(roles: object) -> str:
    role_set = {
        role for role in roles
        if isinstance(role, str)
    } if isinstance(roles, (list, tuple, set, frozenset)) else set()
    for role_code, level in PORTAL_ROLE_LEVEL_PRIORITY:
        if role_code in role_set:
            return level
    return "denied"

_OPERATOR_PAGES = {
    "page.dashboard",
    "page.board",
    "page.products",
    "page.product_costs",
    "page.advance_add",
    "page.advance_add_manage",
    "page.asin_list",
    "page.lifecycle",
    "page.category_leadtimes",
    "page.calculation",
    "page.inventory",
    "page.analysis",
    "page.daily_report",
    "page.festival_calendar",
    "page.time_axis",
    "page.task_hall",
    "page.plan_hall",
    "page.export_center",
    "page.docs",
    "page.developer",
}
_OPERATOR_FUNCTIONS = {
    "func.calc.single",
    "func.calc.task_hall",
    "func.result.feedback",
    "func.result.adopt",
    "func.result.notify",
    "func.product.edit",
    "func.asin_list.edit",
    "func.ai.evaluate",
    "func.export.create",
    "func.export.download",
}

_ASSISTANT_PAGES = {
    "page.dashboard",
    "page.products",
    "page.calculation",
    "page.inventory",
    "page.daily_report",
    "page.plan_hall",
    "page.export_center",
    "page.docs",
    "page.developer",
}
_ASSISTANT_FUNCTIONS = {
    "func.result.feedback",
    "func.result.adopt",
    "func.export.download",
}

_DATA_OPS_PAGES = {
    "page.dashboard",
    "page.board",
    "page.sync_data",
    "page.sync_logs",
    "page.data_source",
    "page.export_center",
    "page.docs",
    "page.developer",
}
_DATA_OPS_FUNCTIONS = {
    "func.data_source.edit",
    "func.sync.run",
    "func.purchase.sync",
    "func.logistics.sync",
    "func.export.create",
    "func.export.download",
    "func.export.delete",
}

_VIEWER_PAGES = {
    "page.dashboard",
    "page.board",
    "page.products",
    "page.calculation",
    "page.inventory",
    "page.advance_add_manage",
    "page.analysis",
    "page.daily_report",
    "page.plan_hall",
    "page.export_center",
    "page.docs",
    "page.developer",
}
_VIEWER_FUNCTIONS = {
    "func.export.download",
}

_GUEST_PAGES = {
    "page.dashboard",
    "page.board",
}

DEFAULT_TEMPLATE_PERMISSIONS: dict[str, frozenset[str]] = {
    "admin": ALL_PERMISSIONS,
    "viewer": frozenset(_VIEWER_PAGES | _VIEWER_FUNCTIONS),
    "data_ops": frozenset(_DATA_OPS_PAGES | _DATA_OPS_FUNCTIONS),
    "operator": frozenset(_OPERATOR_PAGES | _OPERATOR_FUNCTIONS),
    "guest": frozenset(_GUEST_PAGES),
    "denied": frozenset(),
}


def normalize_permissions(values: object) -> frozenset[str]:
    if not isinstance(values, (list, tuple, set, frozenset)):
        return frozenset()
    return frozenset(
        value for value in values
        if isinstance(value, str) and value in PERMISSION_MAP
    )


def catalog_payload() -> dict:
    def serialize(permission: PermissionDef) -> dict:
        return {
            "key": permission.key,
            "label": permission.label,
            "group": permission.group,
            "kind": permission.kind,
            "description": permission.description,
        }

    return {
        "pages": [serialize(item) for item in PAGE_PERMISSIONS],
        "functions": [serialize(item) for item in FUNCTION_PERMISSIONS],
        "levels": [
            {"key": level, "label": LEVEL_LABELS[level]}
            for level in (*BUILTIN_LEVELS, "denied")
        ],
        "portal_role_priority": [
            {"role_code": role_code, "level": level}
            for role_code, level in PORTAL_ROLE_LEVEL_PRIORITY
        ],
        "defaults": {
            level: sorted(permissions)
            for level, permissions in DEFAULT_TEMPLATE_PERMISSIONS.items()
        },
    }
