# -*- coding: utf-8 -*-
"""
登录态看门狗 — 定时检测领星账号登录态（auth-token / cookie）是否有效

背景：
  领星 auth-token 会过期（接口返回 code=8003 / 登录过期提示）。
  此前只在 /api/proxy 调用时被动发现（8003 → 浏览器重捕重试），
  平时无法知道账号什么时候失效。本模块按固定周期（默认每小时）
  主动探测所有已登录的领星账号，并在失效时自动尝试恢复：
    1. 浏览器 cookie 重捕（若账号浏览器内会话仍有效，秒级恢复）
    2. 用绑定过该账号的代理用户保存的账号密码自动重登
       （触发二次验证则标记 needs_2fa，等待人工提交验证码）

状态存储：
  lx:gacct_status:{username} → JSON
    {status, checked_at, next_check_at, message, recovery,
     company_id, uid, token_prefix, probe_url}

对外：
  login_watchdog.start()          # 后台定时线程（proxy_service 启动时调用）
  login_watchdog.check_one()      # 手动检测单个账号
  login_watchdog.check_all()      # 全量检测（可后台触发）
  login_watchdog.get_statuses()   # 状态列表（/api/auth/status）
"""
import logging
import threading
import time

import requests

from . import config, storage, token_manager

logger = logging.getLogger(__name__)

_STATUS_KEY = "lx:gacct_status:{username}"

_thread = None
_stop = threading.Event()
_run_lock = threading.Lock()
_account_locks = {}
_account_locks_guard = threading.Lock()
_next_round_at = None


def _get_account_lock(username: str) -> threading.Lock:
    with _account_locks_guard:
        lock = _account_locks.get(username)
        if lock is None:
            lock = threading.Lock()
            _account_locks[username] = lock
        return lock


def _save_status(username: str, result: dict) -> dict:
    """合并账号信息并持久化检测结果"""
    rec = storage.get_json(_STATUS_KEY.format(username=username)) or {}
    now = time.time()
    rec.update({
        "status": result.get("status", "unknown"),
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "next_check_at": time.strftime("%Y-%m-%dT%H:%M:%S",
                                       time.localtime(now + config.LOGIN_CHECK_INTERVAL)),
        "message": result.get("message", ""),
        "recovery": result.get("recovery", ""),
        "probe_url": result.get("probe_url", ""),
    })
    g = token_manager.get_global_account(username)
    if g:
        rec["company_id"] = g.get("company_id", rec.get("company_id", ""))
        rec["uid"] = g.get("uid", rec.get("uid", ""))
        rec["token_prefix"] = (g.get("token", "") or rec.get("token_prefix", ""))[:8]
    storage.set_json(_STATUS_KEY.format(username=username), rec)
    return rec


def _probe_account(username: str, acct: dict) -> dict:
    """用账号登录态做一次轻量探测。

    判定规则：
      - 任一探测接口返回「非过期」的业务响应（code==1 或业务错误）→ 登录态有效
      - 所有探测接口都返回过期（code=8003 / 鉴权提示）→ 失效
      - 网络异常/无法判断 → error（不误判为过期）
    """
    try:
        headers = token_manager.get_account_headers(username)
    except ValueError as e:
        return {"status": "no_token", "message": str(e)}

    expired_hits = []
    last_error = ""
    for url in config.LOGIN_CHECK_PROBE_URLS:
        try:
            resp = requests.post(url, headers=headers,
                                 json=config.LOGIN_CHECK_PROBE_BODY,
                                 timeout=config.LOGIN_CHECK_PROBE_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            last_error = f"{url}: {e}"
            continue

        code = str(data.get("code", ""))
        msg = str(data.get("msg", ""))
        from .proxy_engine import TOKEN_EXPIRED_CODES, TOKEN_EXPIRED_HINTS
        if code in TOKEN_EXPIRED_CODES or any(h in msg for h in TOKEN_EXPIRED_HINTS):
            expired_hits.append(url)
            continue
        return {"status": "ok", "message": f"探测有效（{url}，code={code}）",
                "probe_url": url}

    if expired_hits:
        return {"status": "expired",
                "message": f"{len(expired_hits)} 个探测接口返回登录过期",
                "probe_url": expired_hits[0]}
    return {"status": "error", "message": f"探测失败: {last_error or '未知错误'}"}


def _try_recover(username: str) -> dict:
    """登录态失效后的自动恢复，返回最终状态"""
    # 1) 浏览器 cookie 重捕（无需密码，最快）
    try:
        from . import browser_auth
        state = browser_auth.capture_account_token(username)
        if state and state.get("token"):
            logger.info(f"账号 {username} 已从浏览器 cookie 重捕登录态")
            return {"status": "ok", "message": "已从浏览器 cookie 重捕登录态",
                    "recovery": "capture"}
    except Exception as e:
        logger.warning(f"账号 {username} 浏览器重捕失败: {e}")

    if config.LOGIN_RECOVERY_SKIP_WITHOUT_TOTP:
        try:
            from . import browser_auth
            if not browser_auth.get_mfa_status(username).get("configured"):
                logger.info(
                    f"账号 {username} 未配置自动 TOTP，跳过密码重登，"
                    "请打开可见浏览器人工完成 MFA"
                )
                return {
                    "status": "needs_2fa",
                    "message": "未配置自动TOTP，已跳过自动重登；请打开浏览器人工提交验证码",
                    "recovery": "manual_required",
                }
        except Exception as e:
            logger.warning(f"账号 {username} 读取 TOTP 状态失败: {e}")

    # 2) 在所有代理用户的多账号快照中查找该账号的保存凭证并自动重登。
    #    不能只读取当前用户的 lx:cred，因为它只对应一个“当前账号”。
    last_err = ""
    try:
        cred = token_manager.find_credentials_for_account(username)
    except Exception as e:
        cred = None
        last_err = str(e)
    if cred:
        try:
            from . import browser_auth
            user_id = cred["user_id"]
            state = browser_auth.auto_login(user_id, username, cred["password"])
            if state and state.get("token"):
                logger.info(f"账号 {username} 已用保存凭证自动重登（用户 {user_id}）")
                return {"status": "ok", "message": "已用保存的账号密码自动重登",
                        "recovery": "relogin"}
            if state and state.get("two_factor_required"):
                masked = state.get("masked_contact", "绑定手机/邮箱")
                return {"status": "needs_2fa",
                        "message": f"重登触发二次验证（验证码发送至 {masked}），需人工提交",
                        "recovery": "relogin_2fa"}
        except Exception as e:
            last_err = str(e)
            logger.warning(f"账号 {username} 自动重登失败: {e}")

    return {"status": "expired",
            "message": f"自动恢复失败: {last_err or '未找到可用凭证，需重新绑定登录'}"}


def check_one(username: str, with_recovery: bool = None) -> dict:
    """检测单个账号登录态；with_recovery 默认跟随配置 LOGIN_CHECK_RECOVERY"""
    username = (username or "").strip()
    if not username:
        raise ValueError("请提供领星账号 username")
    acct = token_manager.get_global_account(username)
    if not acct or not acct.get("token"):
        raise ValueError(f"账号 {username} 尚未登录，请先绑定登录")

    recovery = config.LOGIN_CHECK_RECOVERY if with_recovery is None else with_recovery
    lock = _get_account_lock(username)
    with lock:
        result = _probe_account(username, acct)
        if result.get("status") == "expired" and recovery:
            result.update(_try_recover(username))
        return _save_status(username, result)


def check_all(with_recovery: bool = None) -> list:
    """全量检测所有已登录的领星账号（防并发重复执行）"""
    if not config.LOGIN_CHECK_ENABLED:
        return []
    if not _run_lock.acquire(blocking=False):
        logger.info("登录态全量检测已在执行，跳过本次")
        return []
    global _next_round_at
    _next_round_at = time.strftime(
        "%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + config.LOGIN_CHECK_INTERVAL))
    try:
        accounts = token_manager.list_all_accounts()
        results = []
        for acct in accounts:
            username = acct.get("username", "")
            if not username:
                continue
            try:
                results.append(check_one(username, with_recovery=with_recovery))
            except Exception as e:
                logger.error(f"账号 {username} 检测异常: {e}")
                results.append(_save_status(username, {
                    "status": "error", "message": str(e)[:200]}))
            time.sleep(config.LOGIN_CHECK_ACCOUNT_DELAY)
        logger.info(f"登录态检测完成: 共 {len(accounts)} 个账号")
        return results
    finally:
        _run_lock.release()


def get_statuses() -> list:
    """返回所有已登录账号的登录态状态（含未检测过的默认值）"""
    out = []
    for acct in token_manager.list_all_accounts():
        username = acct.get("username", "")
        if not username:
            continue
        st = storage.get_json(_STATUS_KEY.format(username=username)) or {}
        out.append({
            "username": username,
            "company_id": acct.get("company_id", st.get("company_id", "")),
            "uid": acct.get("uid", st.get("uid", "")),
            "has_token": bool(acct.get("has_token", acct.get("token"))),
            "status": st.get("status", "unchecked"),
            "checked_at": st.get("checked_at", ""),
            "next_check_at": st.get("next_check_at", ""),
            "message": st.get("message", ""),
            "recovery": st.get("recovery", ""),
        })
    return out


def get_next_check_at() -> str:
    return _next_round_at or ""


def _loop():
    """后台循环：先按启动延迟执行首检，之后每周期执行一次"""
    delay = config.LOGIN_CHECK_STARTUP_DELAY
    while not _stop.wait(delay):
        try:
            check_all()
        except Exception as e:
            logger.error(f"登录态定时检测异常: {e}")
        delay = config.LOGIN_CHECK_INTERVAL


def start():
    """启动看门狗后台线程（幂等）"""
    global _thread
    if not config.LOGIN_CHECK_ENABLED:
        logger.info("登录态看门狗未启用（LOGIN_CHECK_ENABLED=false）")
        return
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="login-watchdog", daemon=True)
    _thread.start()
    logger.info(
        f"登录态看门狗已启动：每 {config.LOGIN_CHECK_INTERVAL} 秒检测一次，"
        f"首次检测延迟 {config.LOGIN_CHECK_STARTUP_DELAY} 秒")


def stop():
    """停止看门狗（测试用）"""
    _stop.set()
