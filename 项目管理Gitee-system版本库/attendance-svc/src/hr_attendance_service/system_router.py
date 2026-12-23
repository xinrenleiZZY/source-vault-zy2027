from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from .auth import Principal, get_principal

router = APIRouter(prefix="/api/hr/v1")

NAVIGATION = {
    "direct_links": [
        {
            "key": "workbench",
            "href": "/hr/workbench",
            "label": "工作台",
            "icon": "workbench",
            "permission": "attendance:overview:read",
        }
    ],
    "groups": [
        {
            "id": "employees",
            "label": "员工中心",
            "icon": "employees",
            "links": [
                {
                    "key": "employee.info",
                    "href": "/hr/employees",
                    "label": "员工信息",
                    "icon": "employee",
                    "permission": "attendance:employee:read",
                },
                {
                    "key": "employee.attendance-table",
                    "href": "/hr/employee-attendance",
                    "label": "员工考勤表",
                    "icon": "calendar",
                    "permission": "attendance:employee-attendance:read",
                },
            ],
        },
        {
            "id": "attendance",
            "label": "考勤中心",
            "icon": "attendance",
            "links": [
                {"key": "schedule.calendar", "href": "/hr/attendance/scheduling/calendar", "label": "排班日历", "icon": "calendar", "permission": "attendance:schedule:read"},
                {"key": "settings.schedule", "href": "/hr/attendance/settings/schedule", "label": "排班设置", "icon": "rule", "permission": "attendance:rule:read"},
                {"key": "settings.attendance-shifts", "href": "/hr/attendance/settings/attendance-shifts", "label": "考勤与班次", "icon": "group", "permission": "attendance:rule:read"},
                {"key": "worktime.monthly", "href": "/hr/attendance/worktime/monthly", "label": "月度工时", "icon": "worktime", "permission": "attendance:worktime:view"},
                {"key": "settings.calendar", "href": "/hr/attendance/settings/calendar", "label": "节假日与特殊日期", "icon": "calendar", "permission": "attendance:calendar:read"},
                {"key": "attendance.logs", "href": "/hr/attendance/logs", "label": "考勤日志", "icon": "upload", "permission": "attendance:schedule:read"},
            ],
        },
        {
            "id": "recruitment",
            "label": "招聘中心",
            "icon": "recruitment",
            "links": [
                {"key": "recruitment.demands", "href": "/hr/recruitment/demands", "label": "招聘需求", "icon": "document", "permission": "hr:recruitment:view", "disabled": True},
                {"key": "recruitment.jobs", "href": "/hr/recruitment/jobs", "label": "招聘职位", "icon": "briefcase", "permission": "hr:recruitment:view", "disabled": True},
                {"key": "recruitment.candidates", "href": "/hr/recruitment/candidates", "label": "候选人管理", "icon": "people", "permission": "hr:recruitment:view", "disabled": True},
                {"key": "recruitment.interviews", "href": "/hr/recruitment/interviews", "label": "面试管理", "icon": "message", "permission": "hr:recruitment:view", "disabled": True},
                {"key": "recruitment.offers", "href": "/hr/recruitment/offers", "label": "Offer管理", "icon": "award", "permission": "hr:recruitment:view", "disabled": True},
                {"key": "recruitment.onboarding", "href": "/hr/recruitment/onboarding", "label": "入职办理", "icon": "check", "permission": "hr:recruitment:view", "disabled": True},
            ],
        },
        {
            "id": "reports",
            "label": "报表中心",
            "icon": "reports",
            "links": [
                {"key": "reports.employees", "href": "/hr/reports/employees", "label": "人事报表", "icon": "employees", "permission": "attendance:overview:read"},
                {"key": "reports.scheduling", "href": "/hr/reports/scheduling", "label": "排班报表", "icon": "calendar", "permission": "attendance:schedule:read"},
                {"key": "reports.worktime", "href": "/hr/reports/worktime", "label": "工时报表", "icon": "worktime", "permission": "attendance:worktime:view"},
                {"key": "reports.recruitment", "href": "/hr/reports/recruitment", "label": "招聘报表", "icon": "recruitment", "permission": "hr:recruitment:view", "disabled": True},
                {"key": "reports.exports", "href": "/hr/reports/exports", "label": "导出记录", "icon": "download", "permission": "attendance:worktime:export"},
            ],
        },
        {
            "id": "system",
            "label": "系统管理",
            "icon": "settings",
            "links": [
                {"key": "system.companies", "href": "/hr/system/companies", "label": "公司管理", "icon": "company", "permission": "attendance:company:read"},
                {"key": "system.connectors", "href": "/hr/integration/connectors", "label": "飞书连接", "icon": "sync", "permission": "attendance:connector:read"},
                {"key": "system.parameters", "href": "/hr/system/settings", "label": "系统参数", "icon": "settings", "permission": "attendance:settings:manage"},
                {"key": "security.scope", "href": "/hr/system/access-scope", "label": "授权范围", "icon": "shield", "permission": "attendance:settings:manage"},
                {"key": "security.audit", "href": "/hr/system/audit", "label": "审计日志", "icon": "logs", "permission": "attendance:audit:read"},
                {"key": "security.api-logs", "href": "/hr/integration/api-logs", "label": "接口日志", "icon": "logs", "permission": "attendance:settings:manage"},
            ],
        },
    ],
}


def _principal(principal: Principal = Depends(get_principal)) -> Principal:
    return principal


def _can_view(principal: Principal, permission: str) -> bool:
    return principal.has_permission("*") or principal.has_permission(permission)


def _filter_link(link: dict[str, Any], principal: Principal) -> dict[str, Any] | None:
    if not _can_view(principal, str(link["permission"])):
        return None
    return {key: value for key, value in link.items() if key != "permission"}


@router.get("/navigation")
def navigation(principal: Principal = Depends(_principal)) -> dict[str, Any]:
    direct_links = [
        item
        for source in NAVIGATION["direct_links"]
        if (item := _filter_link(source, principal)) is not None
    ]
    groups = []
    for source in NAVIGATION["groups"]:
        links = [
            item
            for raw in source.get("links", [])
            if (item := _filter_link(raw, principal)) is not None
        ]
        sections = []
        for section in source.get("sections", []):
            section_links = [
                item
                for raw in section["links"]
                if (item := _filter_link(raw, principal)) is not None
            ]
            if section_links:
                sections.append({**section, "links": section_links})
        if links or sections:
            groups.append(
                {
                    key: value
                    for key, value in source.items()
                    if key not in {"links", "sections"}
                }
                | {"links": links, "sections": sections}
            )
    return {"direct_links": direct_links, "groups": groups}


@router.get("/meta/modules")
def module_catalog(principal: Principal = Depends(_principal)) -> dict[str, Any]:
    return {
        "product_name": "人事系统",
        "version": "1.0.3",
        "modules": [
            {"id": "workbench", "name": "工作台", "enabled": True},
            {"id": "employees", "name": "员工中心", "enabled": True},
            {"id": "attendance", "name": "考勤中心", "enabled": True},
            {"id": "recruitment", "name": "招聘中心", "enabled": False},
            {"id": "reports", "name": "报表中心", "enabled": True},
            {"id": "system", "name": "系统管理", "enabled": True},
        ],
        "principal": principal.portal_uid,
    }


@router.get("/recruitment/status")
def recruitment_status(
    principal: Principal = Depends(_principal),
) -> dict[str, Any]:
    if not (
        principal.has_permission("*")
        or principal.has_permission("hr:recruitment:view")
    ):
        raise HTTPException(status_code=403, detail="missing permission: hr:recruitment:view")
    return {
        "enabled": False,
        "code": "MODULE_NOT_ENABLED",
        "message": "招聘管理已预留，尚未启用",
        "reserved_features": [
            "招聘需求",
            "招聘职位",
            "候选人管理",
            "面试管理",
            "Offer管理",
            "入职办理",
        ],
    }
