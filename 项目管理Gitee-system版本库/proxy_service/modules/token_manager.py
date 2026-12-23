import time
import logging
from typing import Optional

from . import storage, config

logger = logging.getLogger(__name__)

_INVALID_TOKEN_LITERALS = {"null", "undefined", "none", "nan", "false", "0", ""}


def is_valid_token(token) -> bool:
    """领星 auth-token 基本合法性校验（排除前端空值字面量与过短占位）"""
    if not isinstance(token, str):
        return False
    s = token.strip()
    return len(s) > 20 and s.lower() not in _INVALID_TOKEN_LITERALS

_LX_TOKEN_KEY = "lx:lingxing_token:{user_id}"
_USER_PROFILE_KEY = "lx:user:{user_id}"
# ── 多领星账号管理 ──
# 账号快照按「领星登录用户名」隔离（同一公司下多个领星账号 company_id 相同，不能用 company_id 作 key）
_ACCT_KEY = "lx:acct:{user_id}:{acct_key}"     # 单账号登录态快照（acct_key=领星用户名，缺失时回退 company_id）
_ACCT_INDEX_KEY = "lx:acct_index:{user_id}"    # 已绑定账号 key 列表
_ACCT_CURRENT_KEY = "lx:acct_current:{user_id}"  # 当前选中账号 key


def _acct_key_of(company_id: str, username: str) -> str:
    """账号隔离 key：优先领星登录用户名（同公司多账号 company_id 相同会互相覆盖）"""
    return (username or "").strip() or company_id


def set_lingxing_token(user_id: str, token: str, expire_time: int = 0) -> bool:
    if expire_time <= 0:
        expire_time = config.TOKEN_EXPIRE_TIME
    storage.set_key(_LX_TOKEN_KEY.format(user_id=user_id), token, ttl=expire_time)
    logger.info(f"Lingxing token set for user: {user_id}, expires in {expire_time}s")
    return True


def get_lingxing_token(user_id: str) -> Optional[str]:
    return storage.get_key(_LX_TOKEN_KEY.format(user_id=user_id))


def has_lingxing_token(user_id: str) -> bool:
    if get_lingxing_token(user_id) is not None:
        return True
    # 兼容 key 过期（24h TTL）但账号快照仍有效时，按已登录处理
    acct = _get_current_account_snapshot(user_id)
    return bool(acct and acct.get("token"))


def clear_lingxing_token(user_id: str) -> bool:
    storage.delete_key(_LX_TOKEN_KEY.format(user_id=user_id))
    logger.info(f"Lingxing token cleared for user: {user_id}")
    return True


def update_user_identity(user_id: str, company_id: str = None, uid: str = None, zid: str = None) -> dict:
    """更新用户身份信息（company_id / uid / zid，自动登录捕获后写入）"""
    user_data = storage.get_json(_USER_PROFILE_KEY.format(user_id=user_id))
    if user_data is None:
        user_data = {"user_id": user_id, "status": "active"}
    if company_id is not None:
        user_data["company_id"] = company_id
    if uid is not None:
        user_data["uid"] = uid
    if zid is not None:
        user_data["zid"] = zid
    storage.set_json(_USER_PROFILE_KEY.format(user_id=user_id), user_data)
    logger.info(f"User identity updated: {user_id} company_id={company_id}, uid={uid}, zid={zid}")
    return user_data


def get_user_identity(user_id: str) -> dict:
    """获取用户身份信息（含领星 company_id/uid）"""
    user_data = storage.get_json(_USER_PROFILE_KEY.format(user_id=user_id))
    return user_data or {"user_id": user_id}


# ═══════════════════════ 多领星账号管理 ═══════════════════════

def save_account(user_id: str, company_id: str, token: str, uid: str = "",
                 username: str = "", password: str = "", zid: str = "") -> dict:
    """保存/更新一个领星账号的登录态，并设为当前账号。

    兼容层同步更新旧 key（lx:user / lx:lingxing_token / lx:cred），
    使 proxy_engine 与 data_store 无需改动即可工作。
    """
    if not company_id:
        raise ValueError("company_id 缺失，无法保存账号")
    if not is_valid_token(token):
        raise ValueError("领星 auth-token 无效或为空（登录态采集失败），无法保存账号，请重新登录")
    from . import browser_auth
    acct_key = _acct_key_of(company_id, username)
    acct = {
        "user_id": user_id,
        "company_id": company_id,
        "uid": uid,
        "zid": zid or "1",
        "username": username,
        "acct_key": acct_key,
        "token": token,
        "bound_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    if password:
        # 混淆密码存入快照，供切换账号时恢复凭证
        acct["_pw"] = browser_auth._obfuscate(password)
    storage.set_json(_ACCT_KEY.format(user_id=user_id, acct_key=acct_key), acct)
    # 加入索引（去重，保持绑定顺序）
    idx = storage.get_list(_ACCT_INDEX_KEY.format(user_id=user_id)) or []
    if acct_key not in idx:
        idx.append(acct_key)
        storage.set_list(_ACCT_INDEX_KEY.format(user_id=user_id), idx)
    # 设为当前账号
    set_current_account(user_id, acct_key)
    # 兼容旧 key
    storage.set_key(_LX_TOKEN_KEY.format(user_id=user_id), token, ttl=config.TOKEN_EXPIRE_TIME)
    update_user_identity(user_id, company_id=company_id, uid=uid, zid=acct.get("zid", "1"))
    if username and password:
        browser_auth.save_credentials(user_id, username, password)
    # 同步写入全局账号库（供任意用户 /api/proxy 直连调用）
    save_global_account(username, token, company_id=company_id, uid=uid, zid=acct.get("zid", "1"))
    logger.info(f"用户 {user_id} 已保存领星账号 {acct_key} 并设为当前")
    return {k: v for k, v in acct.items() if k not in ("token", "_pw")}


def get_current_account(user_id: str) -> str:
    """当前选中的领星账号 key（领星用户名；旧数据可能为 company_id）"""
    cur = storage.get_key(_ACCT_CURRENT_KEY.format(user_id=user_id))
    if cur:
        return cur
    return (get_user_identity(user_id) or {}).get("company_id", "")


def set_current_account(user_id: str, acct_key: str) -> bool:
    storage.set_key(_ACCT_CURRENT_KEY.format(user_id=user_id), acct_key)
    return True


def list_accounts(user_id: str) -> list:
    """列出已绑定领星账号（含当前账号标记）"""
    idx = storage.get_list(_ACCT_INDEX_KEY.format(user_id=user_id)) or []
    current = get_current_account(user_id)
    accounts = []
    for acct_key in idx:
        acct = storage.get_json(_ACCT_KEY.format(user_id=user_id, acct_key=acct_key)) or {}
        accounts.append({
            "company_id": acct.get("company_id", ""),
            "username": acct.get("username", acct_key),
            "uid": acct.get("uid", ""),
            "bound_at": acct.get("bound_at", ""),
            "has_token": bool(acct.get("token")),
            "is_current": acct_key == current,
        })
    return accounts


def _do_switch(user_id: str, acct_key: str) -> dict:
    """执行切换到指定账号 key（同步 token/身份/凭证到兼容 key）"""
    from . import browser_auth
    acct = storage.get_json(_ACCT_KEY.format(user_id=user_id, acct_key=acct_key))
    if acct is None:
        raise ValueError(f"账号 {acct_key} 尚未绑定，请先 /api/auth/login 登录该账号")
    set_current_account(user_id, acct_key)
    # 同步兼容 key：token + 身份 + 凭证
    storage.set_key(_LX_TOKEN_KEY.format(user_id=user_id), acct.get("token", ""),
                    ttl=config.TOKEN_EXPIRE_TIME)
    update_user_identity(user_id, company_id=acct.get("company_id", ""),
                         uid=acct.get("uid", ""), zid=acct.get("zid", "1"))
    if acct.get("username") and acct.get("_pw"):
        # 直接写兼容凭证 key（_pw 已是混淆值，避免二次混淆）
        storage.set_json(f"lx:cred:{user_id}",
                         {"username": browser_auth._obfuscate(acct["username"]),
                          "password": acct["_pw"]})
    logger.info(f"用户 {user_id} 已切换到领星账号 {acct_key}")
    return {k: v for k, v in acct.items() if k not in ("token", "_pw")}


def switch_account(user_id: str, account_ref: str) -> dict:
    """切换当前领星账号。

    account_ref 可为「领星登录用户名」或「company_id」；
    当 company_id 同时对应多个账号（同公司多账号）时，必须用用户名精确指定。
    """
    idx = storage.get_list(_ACCT_INDEX_KEY.format(user_id=user_id)) or []
    # 1) 精确匹配用户名
    if account_ref in idx:
        return _do_switch(user_id, account_ref)
    # 2) 按 company_id 匹配（需唯一）
    matched = []
    for acct_key in idx:
        acct = storage.get_json(_ACCT_KEY.format(user_id=user_id, acct_key=acct_key)) or {}
        if acct.get("company_id") == account_ref:
            matched.append(acct_key)
    if len(matched) == 1:
        return _do_switch(user_id, matched[0])
    if len(matched) > 1:
        raise ValueError(f"company_id {account_ref} 对应多个领星账号（{'、'.join(matched)}），请用 username 精确指定")
    raise ValueError(f"账号 {account_ref} 尚未绑定，请先 /api/auth/login 登录该账号")


def _build_lx_headers(token: str, company_id: str, uid: str, zid: str) -> dict:
    """构建领星请求头（固定头 + 账号登录态动态头，等价 scrape_lingxing.load_config）"""
    headers = {
        "accept": "application/json, text/plain, */*",
        "ak-client-type": "web",
        "ak-origin": config.LX_ORIGIN,
        "content-type": "application/json;charset=UTF-8",
        "origin": config.LX_ORIGIN,
        "referer": config.LX_REFERER,
        "user-agent": config.LX_USER_AGENT,
        "x-ak-env-key": config.LX_ENV_KEY,
        "x-ak-language": "zh",
        "x-ak-platform": "1",
        "x-ak-request-source": "erp",
        "x-ak-version": config.LX_VERSION,
        "x-ak-zid": zid or "1",
    }
    if token:
        headers["auth-token"] = token
    if company_id:
        headers["x-ak-company-id"] = company_id
    if uid:
        headers["x-ak-uid"] = uid
    return headers


def get_user_headers(user_id: str) -> dict:
    user_data = storage.get_json(_USER_PROFILE_KEY.format(user_id=user_id))
    if user_data is None:
        user_data = {}

    token = get_lingxing_token(user_id)
    if not token:
        # 兼容层 key（lx:lingxing_token）有 24h TTL，过期但账号快照仍有效时回退到当前账号快照
        acct = _get_current_account_snapshot(user_id)
        if acct and acct.get("token"):
            token = acct["token"]
            # 顺带补回兼容 key，避免每次请求都走回退
            storage.set_key(_LX_TOKEN_KEY.format(user_id=user_id), token,
                            ttl=config.TOKEN_EXPIRE_TIME)
            if not user_data.get("company_id"):
                update_user_identity(user_id, company_id=acct.get("company_id", ""),
                                     uid=acct.get("uid", ""), zid=acct.get("zid", "1"))
    return _build_lx_headers(token, user_data.get("company_id", ""),
                             user_data.get("uid", ""), user_data.get("zid") or "1")


def _get_current_account_snapshot(user_id: str) -> Optional[dict]:
    """读取当前账号快照（无 TTL，最可靠的登录态来源）"""
    acct_key = get_current_account(user_id)
    if not acct_key:
        return None
    return storage.get_json(_ACCT_KEY.format(user_id=user_id, acct_key=acct_key)) or {}


def find_credentials_for_account(username: str) -> Optional[dict]:
    """查找指定领星账号保存的登录凭据。

    多账号快照会为每个账号保存混淆后的 _pw，不能只依赖 lx:cred:{user_id}；
    后者只能表示该代理用户“当前选中”的一个账号，不适合全量登录态恢复。
    也不能只遍历 lx:user_index：历史上直接创建的领星账号代理用户或系统用户
    可能没有写入该索引，但对应快照和凭据仍然存在于 Redis。
    """
    username = (username or "").strip()
    if not username:
        return None

    from . import browser_auth

    snapshot_candidates = []
    try:
        account_keys = storage.scan_keys("lx:acct:*") or []
    except Exception:
        account_keys = []
    for key in account_keys:
        acct = storage.get_json(key) or {}
        if acct.get("username") != username or not acct.get("_pw"):
            continue
        try:
            password = browser_auth._deobfuscate(acct.get("_pw", ""))
        except Exception:
            password = ""
        if not password:
            continue
        user_id = str(acct.get("user_id") or "")
        if not user_id:
            parts = str(key).split(":", 3)
            user_id = parts[2] if len(parts) > 2 else ""
        snapshot_candidates.append({
            "user_id": user_id,
            "username": username,
            "password": password,
            "source": "account_snapshot",
            "bound_at": str(acct.get("bound_at") or ""),
            "acct_key": str(acct.get("acct_key") or ""),
        })
    if snapshot_candidates:
        snapshot_candidates.sort(
            key=lambda item: (
                item.get("bound_at", ""),
                1 if item.get("user_id") == username else 0,
                1 if item.get("acct_key") == username else 0,
            ),
            reverse=True,
        )
        chosen = dict(snapshot_candidates[0])
        chosen.pop("bound_at", None)
        chosen.pop("acct_key", None)
        return chosen

    # 兼容旧数据：没有任何带 _pw 的账号快照时，再回退单账号 lx:cred。
    try:
        credential_keys = storage.scan_keys("lx:cred:*") or []
    except Exception:
        credential_keys = []
    legacy_candidates = []
    for key in credential_keys:
        user_id = str(key).split("lx:cred:", 1)[-1]
        try:
            cred = browser_auth.get_credentials(user_id)
        except Exception:
            cred = None
        if cred and cred.get("username") == username and cred.get("password"):
            legacy_candidates.append({
                "user_id": user_id,
                "username": username,
                "password": cred["password"],
                "source": "legacy_credential",
            })
    if legacy_candidates:
        legacy_candidates.sort(
            key=lambda item: 1 if item.get("user_id") == username else 0,
            reverse=True,
        )
        return legacy_candidates[0]
    return None


# ═══════════════════════ 全局账号库（按领星用户名共享，任意用户可直接调用） ═══════════════════════
_GACCT_KEY = "lx:gacct:{username}"
_GACCT_INDEX = "lx:gacct_index"


def save_global_account(username: str, token: str, company_id: str = "",
                        uid: str = "", zid: str = "") -> dict:
    """写入全局账号登录态（按领星用户名），供任意用户 /api/proxy 直连调用"""
    if not username:
        return {}
    if not is_valid_token(token):
        raise ValueError(f"账号 {username} 的领星 auth-token 无效或为空，拒绝写入全局账号库")
    # 缺字段时保留已有值：company_id/uid 对同一领星账号是稳定的，
    # 若因登录态捕获不全传了空串，不应把已知值覆盖成空（否则直连调用会报 companyId 为空）
    existing = get_global_account(username) or {}
    if not company_id:
        company_id = existing.get("company_id", "")
    if not uid:
        uid = existing.get("uid", "")
    if not zid:
        zid = existing.get("zid", "")
    acct = {
        "username": username,
        "token": token,
        "company_id": company_id,
        "uid": uid,
        "zid": zid or "1",
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    storage.set_json(_GACCT_KEY.format(username=username), acct)
    idx = storage.get_list(_GACCT_INDEX) or []
    if username not in idx:
        idx.append(username)
        storage.set_list(_GACCT_INDEX, idx)
    logger.info(f"全局账号库已更新: {username}")
    return acct


def get_global_account(username: str) -> dict:
    return storage.get_json(_GACCT_KEY.format(username=username)) or {}


def _backfill_global_accounts():
    """从各用户已绑定的账号快照回填全局账号库（兼容旧数据/跨版本）"""
    try:
        for user_id in storage.get_list("lx:user_index") or []:
            idx = storage.get_list(_ACCT_INDEX_KEY.format(user_id=user_id)) or []
            for acct_key in idx:
                acct = storage.get_json(_ACCT_KEY.format(user_id=user_id, acct_key=acct_key)) or {}
                un = acct.get("username", "")
                if not un or not acct.get("token"):
                    continue
                if not is_valid_token(acct.get("token")):
                    continue
                existing = get_global_account(un)
                if existing and existing.get("token") and existing.get("company_id"):
                    continue  # 已有完整登录态（含 company_id），无需回填
                save_global_account(un, acct["token"], company_id=acct.get("company_id", ""),
                                    uid=acct.get("uid", ""), zid=acct.get("zid", ""))
    except Exception:
        pass


def find_known_company_id(username: str) -> str:
    """按领星登录用户名查找已知 company_id（全局账号库 → 各用户账号快照）。

    用于浏览器捕获不到 company_id 时兜底：账号隔离维度是领星用户名，
    同一用户名对应的 company_id 稳定不变（登录态捕获不全会导致 company_id 为空）。
    """
    username = (username or "").strip()
    if not username:
        return ""
    try:
        gacct = get_global_account(username)
        if gacct.get("company_id"):
            return gacct["company_id"]
    except Exception:
        pass
    try:
        for user_id in storage.get_list("lx:user_index") or []:
            idx = storage.get_list(_ACCT_INDEX_KEY.format(user_id=user_id)) or []
            for acct_key in idx:
                acct = storage.get_json(_ACCT_KEY.format(user_id=user_id, acct_key=acct_key)) or {}
                if acct.get("username") == username and acct.get("company_id"):
                    return acct["company_id"]
    except Exception:
        pass
    return ""


def list_all_accounts() -> list:
    """所有已登录的领星账号（全局共享，用于调用面板选择）"""
    _backfill_global_accounts()
    out = []
    for un in storage.get_list(_GACCT_INDEX) or []:
        a = get_global_account(un)
        if a and a.get("token"):
            out.append({
                "username": un,
                "company_id": a.get("company_id", ""),
                "uid": a.get("uid", ""),
                "has_token": bool(a.get("token")),
            })
    return out


def get_account_headers(account_ref: str) -> dict:
    """按领星账号构建请求头（等价 scrape_lingxing：直接用账号登录态）。

    account_ref 可为领星用户名；同名公司多账号场景 company_id 不唯一，要求用用户名。
    """
    _backfill_global_accounts()
    acct = {}
    if account_ref in (storage.get_list(_GACCT_INDEX) or []):
        acct = get_global_account(account_ref)
    else:
        for un in storage.get_list(_GACCT_INDEX) or []:
            a = get_global_account(un)
            if a.get("company_id") == account_ref:
                acct = a
                break
    if not acct or not acct.get("token"):
        raise ValueError(f"账号 {account_ref} 尚未登录，请先在「领星账号」页绑定登录")
    return _build_lx_headers(acct.get("token", ""), acct.get("company_id", ""),
                             acct.get("uid", ""), acct.get("zid", "") or "1")
