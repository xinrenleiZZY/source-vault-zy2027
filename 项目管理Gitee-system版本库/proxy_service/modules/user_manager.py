import hashlib
import time
import uuid
import logging
from datetime import datetime

from . import storage, config

logger = logging.getLogger(__name__)

_USER_KEY = "lx:user:{user_id}"
_USER_TOKEN_KEY = "lx:user_token:{user_id}"
_USER_INDEX = "lx:user_index"

# 系统预置账号（幂等，已存在则跳过）：
#  - auto_replenish      自动补货系统
#  - purchase_name_sync  采购品名同步系统
SYSTEM_USERS = [
    {"user_id": "auto_replenish", "password": "replenish123",
     "company_id": "", "uid": "", "note": "自动补货系统"},
    {"user_id": "purchase_name_sync", "password": "sync123456",
     "company_id": "", "uid": "", "note": "采购品名同步系统"},
]


def _hash_password(password: str) -> str:
    salt = config.LOGIN_PASSWORD_SALT
    raw = f"{salt}{password}{salt}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _user_exists(user_id: str) -> bool:
    return storage.get_key(_USER_KEY.format(user_id=user_id)) is not None


def create_user(user_id: str, password: str, company_id: str = "",
                uid: str = "", real_name: str = "") -> dict:
    if not user_id or not password:
        raise ValueError("user_id and password are required")
    if _user_exists(user_id):
        raise ValueError(f"user '{user_id}' already exists")

    user_data = {
        "user_id": user_id,
        "real_name": real_name,
        "password_hash": _hash_password(password),
        "company_id": company_id,
        "uid": uid,
        "created_at": datetime.now().isoformat(),
        "status": "active",
    }
    storage.set_json(_USER_KEY.format(user_id=user_id), user_data)
    storage.append_to_list(_USER_INDEX, user_id)
    logger.info(f"User created: {user_id}")
    return {k: v for k, v in user_data.items() if k != "password_hash"}


def authenticate_user(user_id: str, password: str) -> dict:
    raw = storage.get_key(_USER_KEY.format(user_id=user_id))
    if raw is None:
        raise ValueError("user not found")

    user_data = storage.get_json(_USER_KEY.format(user_id=user_id))
    stored_hash = user_data.get("password_hash", "")
    if _hash_password(password) != stored_hash:
        raise ValueError("invalid password")

    if user_data.get("status") != "active":
        raise ValueError("user is inactive")

    user_token = uuid.uuid4().hex
    storage.set_key(
        _USER_TOKEN_KEY.format(user_id=user_id),
        user_token,
        ttl=config.USER_TOKEN_EXPIRE,
    )
    logger.info(f"User authenticated: {user_id}")
    return {
        "user_id": user_id,
        "user_token": user_token,
        "expire_in": config.USER_TOKEN_EXPIRE,
    }


def validate_user_token(user_id: str, user_token: str) -> bool:
    stored = storage.get_key(_USER_TOKEN_KEY.format(user_id=user_id))
    if stored is None:
        return False
    return stored == user_token


def logout_user(user_id: str, user_token: str) -> bool:
    if not validate_user_token(user_id, user_token):
        return False
    storage.delete_key(_USER_TOKEN_KEY.format(user_id=user_id))
    logger.info(f"User logged out: {user_id}")
    return True


def get_user_info(user_id: str) -> dict:
    user_data = storage.get_json(_USER_KEY.format(user_id=user_id))
    if user_data is None:
        raise ValueError("user not found")

    from .token_manager import has_lingxing_token
    from .quota_manager import get_quota_info

    info = {
        "user_id": user_data["user_id"],
        "real_name": user_data.get("real_name", ""),
        "company_id": user_data.get("company_id", ""),
        "uid": user_data.get("uid", ""),
        "status": user_data.get("status", "active"),
        "has_lingxing_token": has_lingxing_token(user_id),
        "created_at": user_data.get("created_at", ""),
    }
    try:
        info["quota"] = get_quota_info(user_id)
    except Exception:
        info["quota"] = {"daily_used": 0, "daily_limit": config.DAILY_CALL_LIMIT,
                         "minute_used": 0, "minute_limit": config.RATE_LIMIT}
    return info


def update_user(user_id: str, **kwargs) -> dict:
    user_data = storage.get_json(_USER_KEY.format(user_id=user_id))
    if user_data is None:
        raise ValueError("user not found")

    if "password" in kwargs and kwargs["password"]:
        user_data["password_hash"] = _hash_password(kwargs["password"])
    for key in ("real_name", "company_id", "uid", "status"):
        if key in kwargs:
            user_data[key] = kwargs[key]

    storage.set_json(_USER_KEY.format(user_id=user_id), user_data)
    logger.info(f"User updated: {user_id}")
    return {k: v for k, v in user_data.items() if k != "password_hash"}


def list_users() -> list:
    """列出所有用户（含完整信息，无密码哈希）"""
    from .token_manager import has_lingxing_token
    users = []
    for user_id in storage.get_list(_USER_INDEX):
        if not user_id:
            continue
        user_data = storage.get_json(_USER_KEY.format(user_id=user_id)) or {}
        users.append({
            "user_id": user_data.get("user_id", user_id),
            "real_name": user_data.get("real_name", ""),
            "company_id": user_data.get("company_id", ""),
            "uid": user_data.get("uid", ""),
            "status": user_data.get("status", "active"),
            "has_lingxing_token": has_lingxing_token(user_id),
            "created_at": user_data.get("created_at", ""),
        })
    return users


def delete_user(user_id: str) -> bool:
    """删除用户（含其登录态/凭证/多领星账号快照数据）"""
    if not _user_exists(user_id):
        raise ValueError("user not found")
    storage.delete_key(_USER_KEY.format(user_id=user_id))
    storage.delete_key(_USER_TOKEN_KEY.format(user_id=user_id))
    storage.delete_key(f"lx:lingxing_token:{user_id}")
    storage.delete_key(f"lx:cred:{user_id}")
    storage.delete_key(f"lx:dedup:{user_id}")
    # 清理多领星账号快照（lx:acct / 索引 / 当前账号）
    account_keys = storage.get_list(f"lx:acct_index:{user_id}") or []
    for acct_key in account_keys:
        storage.delete_key(f"lx:acct:{user_id}:{acct_key}")
    storage.delete_key(f"lx:acct_index:{user_id}")
    storage.delete_key(f"lx:acct_current:{user_id}")
    # 从用户索引移除（索引存的是 user_id 字符串）
    ids = storage.get_list(_USER_INDEX) or []
    storage.set_list(_USER_INDEX, [u for u in ids if u != user_id])
    logger.info(f"User deleted: {user_id}")
    return True


def seed_system_users(users: list = None) -> dict:
    """预置系统账号（幂等：已存在则跳过，不覆盖已有密码/信息）。

    Returns: {"created": [...], "skipped": [...]}
    """
    users = users if users is not None else SYSTEM_USERS
    created, skipped = [], []
    for u in users:
        try:
            create_user(u["user_id"], u["password"],
                        u.get("company_id", ""), u.get("uid", ""),
                        u.get("real_name", ""))
            created.append(u["user_id"])
        except ValueError:
            skipped.append(u["user_id"])
    logger.info(f"系统账号预置完成: 新建 {len(created)}，跳过 {len(skipped)}")
    return {"created": created, "skipped": skipped}
