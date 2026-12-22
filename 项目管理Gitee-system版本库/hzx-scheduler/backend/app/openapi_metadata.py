"""为 FastAPI OpenAPI 契约补齐中文分组、摘要和鉴权信息。"""
from __future__ import annotations

import re

from .config import settings

TAG_MAP = {
    "authentication": "认证与登录",
    "startup-animation": "系统设置",
    "dashboard": "仪表盘",
    "tasks": "任务管理",
    "bots": "飞书配置",
    "chats": "飞书配置",
    "users": "飞书配置",
    "logs": "日志审计",
    "settings": "系统设置",
    "backups": "备份恢复",
    "email": "系统设置",
    "health": "系统运维",
    "app-info": "系统运维",
}

SUMMARY_MAP = {
    ("get", "/api/auth/sso-redirect"): "跳转企业门户登录",
    ("get", "/api/auth/sso/callback"): "处理门户 SSO 回调",
    ("get", "/api/auth/me"): "获取当前登录用户",
    ("post", "/api/auth/logout"): "退出本系统",
    ("get", "/api/auth/logout/portal"): "退出企业门户",
    ("get", "/api/boot-config"): "读取启动动画配置",
    ("post", "/api/boot-config"): "更新启动动画配置",
    ("get", "/api/dashboard"): "获取仪表盘统计",
    ("get", "/api/tasks"): "查询任务列表",
    ("post", "/api/tasks"): "创建定时任务",
    ("get", "/api/tasks/{task_id}"): "查询任务详情",
    ("put", "/api/tasks/{task_id}"): "更新定时任务",
    ("delete", "/api/tasks/{task_id}"): "删除定时任务",
    ("post", "/api/tasks/{task_id}/toggle"): "启用或停用任务",
    ("post", "/api/tasks/{task_id}/pin"): "关注或取消关注任务",
    ("post", "/api/tasks/{task_id}/run"): "立即执行任务",
    ("get", "/api/tasks/{task_id}/logs"): "查询任务运行日志",
    ("delete", "/api/tasks/{task_id}/logs"): "清空任务运行日志",
    ("get", "/api/bots"): "查询应用机器人",
    ("post", "/api/bots"): "创建应用机器人",
    ("put", "/api/bots/{bot_id}"): "更新应用机器人",
    ("delete", "/api/bots/{bot_id}"): "删除应用机器人",
    ("get", "/api/chats"): "查询群聊配置",
    ("post", "/api/chats"): "创建群聊配置",
    ("put", "/api/chats/{chat_id}"): "更新群聊配置",
    ("delete", "/api/chats/{chat_id}"): "删除群聊配置",
    ("get", "/api/users"): "查询用户与机器人",
    ("post", "/api/users"): "创建用户或机器人",
    ("put", "/api/users/{user_id}"): "更新用户或机器人",
    ("delete", "/api/users/{user_id}"): "删除用户或机器人",
    ("get", "/api/logs/system"): "查询系统日志",
    ("delete", "/api/logs/system"): "清空系统日志",
    ("get", "/api/logs/tasks"): "查询任务日志概览",
    ("get", "/api/logs/audit"): "查询任务操作审计",
    ("get", "/api/settings"): "读取应用设置",
    ("put", "/api/settings"): "更新应用设置",
    ("get", "/api/backups"): "查询备份记录",
    ("post", "/api/backups"): "创建数据备份",
    ("get", "/api/backups/export"): "导出当前数据",
    ("post", "/api/backups/import"): "导入业务数据",
    ("get", "/api/backups/{backup_id}/download"): "下载备份文件",
    ("post", "/api/backups/{backup_id}/restore"): "恢复备份数据",
    ("delete", "/api/backups/{backup_id}"): "删除备份记录",
    ("post", "/api/email/send"): "发送邮件",
    ("get", "/api/health"): "健康检查",
    ("get", "/api/app-info"): "查询应用信息",
}

PUBLIC_PATHS = {
    "/api/health",
    "/api/auth/sso-redirect",
    "/api/auth/sso/callback",
    "/api/auth/logout",
    "/api/auth/logout/portal",
}

PATH_TAGS = {
    "/api/health": "系统运维",
    "/api/app-info": "系统运维",
}


def _operation_id(method: str, path: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", path).strip("_")
    return f"{method}_{clean}"


def install_openapi_metadata(app) -> None:
    original = app.openapi

    def openapi():
        if app.openapi_schema:
            return app.openapi_schema
        schema = original()
        schema["info"]["description"] = (
            "HZX 定时任务系统的企业门户 SSO 登录、任务调度、飞书推送、"
            "审计日志与备份恢复 API。除健康检查和认证入口外，业务接口均要求登录。"
        )
        schema["servers"] = [{"url": settings.app_public_base_url.rstrip("/")}]
        schema.setdefault("components", {}).setdefault("securitySchemes", {})["sessionCookie"] = {
            "type": "apiKey",
            "in": "cookie",
            "name": settings.app_session_cookie,
            "description": "企业门户 SSO 成功后由本系统写入的 HttpOnly 会话 Cookie",
        }
        for path, operations in schema.get("paths", {}).items():
            for method, operation in operations.items():
                if method not in {"get", "post", "put", "delete", "patch"}:
                    continue
                key = (method, path)
                raw_tags = operation.get("tags") or ["system"]
                operation["tags"] = [
                    PATH_TAGS.get(path, TAG_MAP.get(raw_tags[0], raw_tags[0]))
                ]
                operation["summary"] = SUMMARY_MAP.get(key, operation.get("summary") or path)
                operation["operationId"] = _operation_id(method, path)
                if path not in PUBLIC_PATHS:
                    operation["security"] = [{"sessionCookie": []}]
                    responses = operation.setdefault("responses", {})
                    responses.setdefault(
                        "401", {"description": "未登录或会话已过期"}
                    )
                    responses.setdefault(
                        "403", {"description": "当前用户无权访问"}
                    )
        app.openapi_schema = schema
        return schema

    app.openapi = openapi
