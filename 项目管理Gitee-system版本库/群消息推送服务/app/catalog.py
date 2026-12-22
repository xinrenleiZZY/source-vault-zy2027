"""服务、飞书机器人与人员名单的持久化配置。

环境变量只负责首次初始化和兜底；页面保存后的运行配置以 SQLite 为准。
所有机器人密钥只返回“是否已配置”，不会通过查询接口回显明文。
"""

from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app import db
from app.config import settings
from app.mentions import resolve_mentions
from app.ports import FeishuBot
from app.secret_store import decrypt_secret, encrypt_secret


class CatalogError(ValueError):
    """配置不存在、重名或仍被服务引用。"""


DEFAULT_ROBOT_NAME = "默认应用机器人"
SHOP_SERVICE_KEY = "shop-performance"
COUPON_SERVICE_KEY = "coupon-monitor"

COUPON_TITLE = "=🌸=亚马逊 Coupon 预算监控与过期提醒=🌸="
COUPON_LINK_TEXT = "亚马逊Coupon预算监控与过期提醒"
COUPON_LINK_URL = (
    "https://acn2rcrjqm27.feishu.cn/base/"
    "WNMhbmRDgaRpBxsQe0tcInICnCh?table=tblPkf7XN59X51Td&view=vew6jKiuI8"
)


def _json_list(value: Any) -> List[Any]:
    if isinstance(value, list):
        return value
    try:
        parsed = json.loads(str(value or "[]"))
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


def _json_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    try:
        parsed = json.loads(str(value or "{}"))
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _clean_groups(groups: Iterable[Any]) -> List[Dict[str, str]]:
    cleaned: List[Dict[str, str]] = []
    seen: set[str] = set()
    for item in groups:
        if not isinstance(item, dict):
            continue
        chat_id = str(item.get("chat_id") or item.get("id") or "").strip()
        if not chat_id or chat_id in seen:
            continue
        seen.add(chat_id)
        name = str(item.get("name") or item.get("group") or chat_id).strip()
        cleaned.append({"name": name or chat_id, "chat_id": chat_id})
    return cleaned


def _service_defaults() -> List[Dict[str, Any]]:
    return [
        {
            "service_key": SHOP_SERVICE_KEY,
            "name": "店铺绩效群消息推送服务",
            "description": "接收店铺绩效缺陷列表，渲染为飞书富文本或卡片并发送。",
            "implementation": "shop_performance",
            "default_chat_id": settings.feishu_default_chat_id,
            "groups": _clean_groups(settings.groups),
            "config": {
                "title": settings.default_title,
                "mode": settings.default_mode,
                "at": True,
                "only_issues": False,
            },
        },
        {
            "service_key": COUPON_SERVICE_KEY,
            "name": "亚马逊 Coupon 预算监控与过期提醒",
            "description": "根据指定人员与警告店铺列表生成 Coupon 提醒群消息。",
            "implementation": "coupon_monitor",
            "default_chat_id": settings.feishu_default_chat_id,
            "groups": _clean_groups(settings.groups),
            "config": {
                "title": COUPON_TITLE,
                "link_text": COUPON_LINK_TEXT,
                "link_url": COUPON_LINK_URL,
                "mode": "post",
            },
        },
    ]


def ensure_catalog() -> None:
    """初始化默认机器人、原有人员名单和两个内置推送服务（幂等）。"""
    robot = db.fetchone("SELECT id FROM robots ORDER BY id LIMIT 1")
    if not robot:
        now = db.now_text()
        robot_id = db.execute(
            "INSERT INTO robots "
            "(name, app_id, app_secret_enc, webhook_url_enc, channel, inherit_env, enabled, created_at, updated_at) "
            "VALUES (?, '', '', '', ?, 1, 1, ?, ?)",
            [DEFAULT_ROBOT_NAME, settings.channel, now, now],
        )
        existing_people = db.fetchone(
            "SELECT COUNT(*) AS c FROM personnel WHERE robot_id = ?", [robot_id]
        )
        if existing_people and int(existing_people["c"]) == 0:
            for name, user_id in settings.at_map.items():
                db.execute(
                    "INSERT OR IGNORE INTO personnel "
                    "(robot_id, name, user_id, aliases_json, enabled, created_at, updated_at) "
                    "VALUES (?, ?, ?, '[]', 1, ?, ?)",
                    [robot_id, name, user_id, now, now],
                )
    else:
        robot_id = int(robot["id"])

    now = db.now_text()
    for service in _service_defaults():
        db.execute(
            "INSERT OR IGNORE INTO push_services "
            "(service_key, name, description, implementation, bot_id, default_chat_id, "
            "groups_json, config_json, enabled, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
            [
                service["service_key"],
                service["name"],
                service["description"],
                service["implementation"],
                robot_id,
                service["default_chat_id"],
                json.dumps(service["groups"], ensure_ascii=False),
                json.dumps(service["config"], ensure_ascii=False),
                now,
                now,
            ],
        )


def _safe_robot(row: Any) -> Dict[str, Any]:
    inherit = bool(row["inherit_env"])
    app_id = str(row["app_id"] or "").strip()
    has_secret = bool(str(row["app_secret_enc"] or "").strip())
    has_webhook = bool(str(row["webhook_url_enc"] or "").strip())
    if inherit:
        app_id = app_id or settings.feishu_app_id
        has_secret = has_secret or settings.app_ready
        has_webhook = has_webhook or settings.webhook_ready
    return {
        "id": int(row["id"]),
        "name": str(row["name"] or ""),
        "app_id": app_id,
        "has_app_secret": has_secret,
        "has_webhook": has_webhook,
        "channel": str(row["channel"] or "auto"),
        "inherit_env": inherit,
        "enabled": bool(row["enabled"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_robots(*, include_disabled: bool = True) -> List[Dict[str, Any]]:
    clause = "" if include_disabled else " WHERE enabled = 1"
    rows = db.fetchall(f"SELECT * FROM robots{clause} ORDER BY id")
    return [_safe_robot(row) for row in rows]


def get_robot(robot_id: int) -> Optional[Dict[str, Any]]:
    row = db.fetchone("SELECT * FROM robots WHERE id = ?", [robot_id])
    return _safe_robot(row) if row else None


def runtime_bot(robot_id: Optional[int]) -> Optional[FeishuBot]:
    """取指定机器人的发送运行配置；环境继承机器人从当前 settings 取值。"""
    if robot_id is None:
        return None
    row = db.fetchone("SELECT * FROM robots WHERE id = ? AND enabled = 1", [robot_id])
    if not row:
        raise CatalogError(f"机器人不存在或已停用: {robot_id}")
    inherit = bool(row["inherit_env"])
    app_id = settings.feishu_app_id if inherit else str(row["app_id"] or "").strip()
    app_secret = (
        settings.feishu_app_secret.get_secret_value()
        if inherit
        else decrypt_secret(str(row["app_secret_enc"] or ""))
    )
    webhook_url = (
        settings.feishu_webhook_url.get_secret_value()
        if inherit
        else decrypt_secret(str(row["webhook_url_enc"] or ""))
    )
    return FeishuBot(
        id=int(row["id"]),
        name=str(row["name"]),
        app_id=app_id.strip(),
        app_secret=app_secret.strip(),
        webhook_url=webhook_url.strip(),
        channel=str(row["channel"] or "auto").strip().lower(),
    )


def create_robot(payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        raise CatalogError("机器人名称不能为空")
    now = db.now_text()
    robot_id = db.execute(
        "INSERT INTO robots "
        "(name, app_id, app_secret_enc, webhook_url_enc, channel, inherit_env, enabled, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            name,
            str(payload.get("app_id") or "").strip(),
            encrypt_secret(str(payload.get("app_secret") or "")),
            encrypt_secret(str(payload.get("webhook_url") or "")),
            str(payload.get("channel") or "auto").strip().lower(),
            1 if payload.get("inherit_env") else 0,
            0 if payload.get("enabled") is False else 1,
            now,
            now,
        ],
    )
    result = get_robot(robot_id)
    if not result:
        raise CatalogError("机器人创建失败")
    return result


def update_robot(robot_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    row = db.fetchone("SELECT * FROM robots WHERE id = ?", [robot_id])
    if not row:
        raise CatalogError("机器人不存在")
    name = str(payload.get("name", row["name"]) or "").strip()
    if not name:
        raise CatalogError("机器人名称不能为空")
    app_secret_enc = str(row["app_secret_enc"] or "")
    webhook_url_enc = str(row["webhook_url_enc"] or "")
    if "app_secret" in payload and str(payload.get("app_secret") or "").strip():
        app_secret_enc = encrypt_secret(str(payload["app_secret"]))
    if payload.get("clear_app_secret"):
        app_secret_enc = ""
    if "webhook_url" in payload and str(payload.get("webhook_url") or "").strip():
        webhook_url_enc = encrypt_secret(str(payload["webhook_url"]))
    if payload.get("clear_webhook"):
        webhook_url_enc = ""
    db.execute(
        "UPDATE robots SET name = ?, app_id = ?, app_secret_enc = ?, webhook_url_enc = ?, "
        "channel = ?, inherit_env = ?, enabled = ?, updated_at = ? WHERE id = ?",
        [
            name,
            str(payload.get("app_id", row["app_id"]) or "").strip(),
            app_secret_enc,
            webhook_url_enc,
            str(payload.get("channel", row["channel"]) or "auto").strip().lower(),
            1 if payload.get("inherit_env", bool(row["inherit_env"])) else 0,
            1 if payload.get("enabled", bool(row["enabled"])) else 0,
            db.now_text(),
            robot_id,
        ],
    )
    result = get_robot(robot_id)
    if not result:
        raise CatalogError("机器人更新失败")
    return result


def delete_robot(robot_id: int) -> None:
    used = db.fetchone("SELECT COUNT(*) AS c FROM push_services WHERE bot_id = ?", [robot_id])
    if used and int(used["c"]):
        raise CatalogError("机器人仍被推送服务引用，请先切换服务配置")
    total = db.fetchone("SELECT COUNT(*) AS c FROM robots")
    if total and int(total["c"]) <= 1:
        raise CatalogError("至少需要保留一个应用机器人")
    with db.transaction() as conn:
        conn.execute("DELETE FROM personnel WHERE robot_id = ?", [robot_id])
        conn.execute("DELETE FROM robots WHERE id = ?", [robot_id])


def list_personnel(robot_id: int, *, include_disabled: bool = True) -> List[Dict[str, Any]]:
    if not get_robot(robot_id):
        raise CatalogError("机器人不存在")
    clause = "" if include_disabled else " AND enabled = 1"
    rows = db.fetchall(
        f"SELECT * FROM personnel WHERE robot_id = ?{clause} ORDER BY name, id",
        [robot_id],
    )
    return [
        {
            "id": int(row["id"]),
            "robot_id": int(row["robot_id"]),
            "name": str(row["name"]),
            "user_id": str(row["user_id"]),
            "aliases": [str(v) for v in _json_list(row["aliases_json"])],
            "enabled": bool(row["enabled"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


def create_personnel(robot_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    if not get_robot(robot_id):
        raise CatalogError("机器人不存在")
    name = str(payload.get("name") or "").strip()
    user_id = str(payload.get("user_id") or "").strip()
    if not name or not user_id:
        raise CatalogError("人员名称和用户 ID 不能为空")
    aliases = sorted({str(v).strip() for v in payload.get("aliases", []) if str(v).strip()})
    now = db.now_text()
    try:
        person_id = db.execute(
            "INSERT INTO personnel "
            "(robot_id, name, user_id, aliases_json, enabled, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                robot_id,
                name,
                user_id,
                json.dumps(aliases, ensure_ascii=False),
                0 if payload.get("enabled") is False else 1,
                now,
                now,
            ],
        )
    except Exception as exc:
        if "UNIQUE" in str(exc).upper():
            raise CatalogError("该机器人下已存在同名人员") from exc
        raise
    return _get_personnel(person_id)


def _get_personnel(person_id: int) -> Dict[str, Any]:
    row = db.fetchone("SELECT * FROM personnel WHERE id = ?", [person_id])
    if not row:
        raise CatalogError("人员不存在")
    return {
        "id": int(row["id"]),
        "robot_id": int(row["robot_id"]),
        "name": str(row["name"]),
        "user_id": str(row["user_id"]),
        "aliases": [str(v) for v in _json_list(row["aliases_json"])],
        "enabled": bool(row["enabled"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def update_personnel(person_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    row = db.fetchone("SELECT * FROM personnel WHERE id = ?", [person_id])
    if not row:
        raise CatalogError("人员不存在")
    name = str(payload.get("name", row["name"]) or "").strip()
    user_id = str(payload.get("user_id", row["user_id"]) or "").strip()
    if not name or not user_id:
        raise CatalogError("人员名称和用户 ID 不能为空")
    aliases = sorted(
        {
            str(v).strip()
            for v in payload.get("aliases", _json_list(row["aliases_json"]))
            if str(v).strip()
        }
    )
    try:
        db.execute(
            "UPDATE personnel SET name = ?, user_id = ?, aliases_json = ?, enabled = ?, "
            "updated_at = ? WHERE id = ?",
            [
                name,
                user_id,
                json.dumps(aliases, ensure_ascii=False),
                1 if payload.get("enabled", bool(row["enabled"])) else 0,
                db.now_text(),
                person_id,
            ],
        )
    except Exception as exc:
        if "UNIQUE" in str(exc).upper():
            raise CatalogError("该机器人下已存在同名人员") from exc
        raise
    return _get_personnel(person_id)


def delete_personnel(person_id: int) -> None:
    if not db.fetchone("SELECT id FROM personnel WHERE id = ?", [person_id]):
        raise CatalogError("人员不存在")
    db.execute("DELETE FROM personnel WHERE id = ?", [person_id])


def import_personnel(robot_id: int, mapping: Dict[str, str]) -> Dict[str, int]:
    """按机器人批量导入“姓名 -> 飞书用户 ID”，同名人员更新，其余新增。"""
    if not get_robot(robot_id):
        raise CatalogError("机器人不存在")
    if not isinstance(mapping, dict) or not mapping:
        raise CatalogError("导入内容必须是非空 JSON 对象")
    cleaned: Dict[str, str] = {}
    for raw_name, raw_user_id in mapping.items():
        name = str(raw_name or "").strip()
        user_id = str(raw_user_id or "").strip()
        if not name or not user_id:
            raise CatalogError("人员名称和飞书用户 ID 不能为空")
        cleaned[name] = user_id

    now = db.now_text()
    created = 0
    updated = 0
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT id, name FROM personnel WHERE robot_id = ?", [robot_id]
        ).fetchall()
        existing = {str(row["name"]): int(row["id"]) for row in rows}
        for name, user_id in cleaned.items():
            if name in existing:
                conn.execute(
                    "UPDATE personnel SET user_id = ?, updated_at = ? WHERE id = ?",
                    [user_id, now, existing[name]],
                )
                updated += 1
            else:
                conn.execute(
                    "INSERT INTO personnel "
                    "(robot_id, name, user_id, aliases_json, enabled, created_at, updated_at) "
                    "VALUES (?, ?, ?, '[]', 1, ?, ?)",
                    [robot_id, name, user_id, now, now],
                )
                created += 1
    return {
        "created": created,
        "updated": updated,
        "total": len(cleaned),
    }


def personnel_at_map(robot_id: int) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for person in list_personnel(robot_id, include_disabled=False):
        mapping[person["name"]] = person["user_id"]
        for alias in person["aliases"]:
            mapping[alias] = person["user_id"]
    return mapping


def resolve_robot_personnel(
    robot_id: int, names: Iterable[str]
) -> Tuple[Dict[str, str], List[str], List[str]]:
    return resolve_mentions(names, personnel_at_map(robot_id))


def _service_public(row: Any) -> Dict[str, Any]:
    robot = get_robot(int(row["bot_id"])) if row["bot_id"] is not None else None
    return {
        "service_key": str(row["service_key"]),
        "name": str(row["name"]),
        "description": str(row["description"] or ""),
        "implementation": str(row["implementation"]),
        "bot_id": int(row["bot_id"]) if row["bot_id"] is not None else None,
        "bot_name": robot["name"] if robot else "",
        "default_chat_id": str(row["default_chat_id"] or ""),
        "groups": _clean_groups(_json_list(row["groups_json"])),
        "config": _json_dict(row["config_json"]),
        "enabled": bool(row["enabled"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_services(*, include_disabled: bool = True) -> List[Dict[str, Any]]:
    clause = "" if include_disabled else " WHERE enabled = 1"
    rows = db.fetchall(f"SELECT * FROM push_services{clause} ORDER BY id")
    return [_service_public(row) for row in rows]


def get_service(service_key: str) -> Optional[Dict[str, Any]]:
    row = db.fetchone(
        "SELECT * FROM push_services WHERE service_key = ?", [service_key]
    )
    return _service_public(row) if row else None


def update_service(service_key: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    row = db.fetchone(
        "SELECT * FROM push_services WHERE service_key = ?", [service_key]
    )
    if not row:
        raise CatalogError("推送服务不存在")
    bot_id = payload.get("bot_id", row["bot_id"])
    if bot_id is not None:
        bot_id = int(bot_id)
        if not get_robot(bot_id):
            raise CatalogError("所选应用机器人不存在")
    groups = _clean_groups(payload.get("groups", _json_list(row["groups_json"])))
    default_chat_id = str(
        payload.get("default_chat_id", row["default_chat_id"]) or ""
    ).strip()
    if default_chat_id and groups and not any(
        group["chat_id"] == default_chat_id for group in groups
    ):
        raise CatalogError("默认群必须是当前服务群列表中的一个群")
    config = _json_dict(row["config_json"])
    if "config" in payload:
        if not isinstance(payload["config"], dict):
            raise CatalogError("服务配置必须是 JSON 对象")
        config.update(payload["config"])
    name = str(payload.get("name", row["name"]) or "").strip()
    if not name:
        raise CatalogError("服务名称不能为空")
    db.execute(
        "UPDATE push_services SET name = ?, description = ?, bot_id = ?, "
        "default_chat_id = ?, groups_json = ?, config_json = ?, enabled = ?, updated_at = ? "
        "WHERE service_key = ?",
        [
            name,
            str(payload.get("description", row["description"]) or "").strip(),
            bot_id,
            default_chat_id,
            json.dumps(groups, ensure_ascii=False),
            json.dumps(config, ensure_ascii=False),
            1 if payload.get("enabled", bool(row["enabled"])) else 0,
            db.now_text(),
            service_key,
        ],
    )
    result = get_service(service_key)
    if not result:
        raise CatalogError("推送服务更新失败")
    return result


def describe_runtime() -> Dict[str, Any]:
    return {
        "app_name": settings.app_name,
        "port": settings.app_port,
        "channel": settings.channel,
        "app_configured": settings.app_ready,
        "webhook_configured": settings.webhook_ready,
        "robots": list_robots(),
        "services": list_services(),
        "max_rows": settings.max_rows,
        "api_token_required": bool(settings.api_token.get_secret_value()),
        "log_payload": settings.log_payload,
        "cors_allow_origins": settings.cors_origins,
    }


__all__ = [
    "COUPON_SERVICE_KEY",
    "CatalogError",
    "SHOP_SERVICE_KEY",
    "create_personnel",
    "create_robot",
    "delete_personnel",
    "delete_robot",
    "describe_runtime",
    "ensure_catalog",
    "get_robot",
    "get_service",
    "import_personnel",
    "list_personnel",
    "list_robots",
    "list_services",
    "personnel_at_map",
    "resolve_robot_personnel",
    "runtime_bot",
    "update_personnel",
    "update_robot",
    "update_service",
]
