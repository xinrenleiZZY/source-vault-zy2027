# -*- coding: utf-8 -*-
"""
账号独立浏览器管理器 — 每个领星账号一个独立 Chromium 实例 + CDP 端口

设计（按领星账号隔离浏览器，替代单一 CDP 多 context）：
  - 每个领星账号分配一个独立 CDP 端口（端口池 CDP_PORT_BASE 起），
    启动独立 headless Chromium，互不干扰
  - 端口映射持久化到 Redis：lx:browser_port:{account_key} → port
  - 支持：释放端口（关闭浏览器回收）、异常重建（端口不可用自动重启）
  - 同一账号多用户共享该账号的浏览器实例

线程模型（关键）：
  - Playwright Sync API 绑定创建它的线程，跨线程使用会崩溃
    （cannot switch to a different thread）
  - 因此所有浏览器操作提交到【单一专用线程】顺序执行（线程池 max_workers=1）
  - call_browser() 线程感知：若已在浏览器线程则直接执行（防嵌套死锁），
    否则提交并等待结果
  - 高频的 /api/proxy 请求不走浏览器，不受影响；浏览器操作本身低频（登录/刷新）

端口分配：
  - 端口范围 [CDP_PORT_BASE, CDP_PORT_BASE + MAX_ACCOUNT_BROWSERS)
  - 释放后端口回到空闲池，可被其他账号复用
"""
import logging
import os
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import storage, config

logger = logging.getLogger(__name__)

_BROWSER_THREAD_NAME = "lx-browser-worker"

_BROWSERS = {}        # account_key -> {pw, browser, port, started_at}
_IN_USE_PORTS = set()  # 当前已分配端口

_pw = None
_pw_lock = threading.Lock()
_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix=_BROWSER_THREAD_NAME)
_PROFILE_LOCK_NAMES = ("SingletonLock", "SingletonCookie", "SingletonSocket")
_STATE_LOCK = threading.RLock()
_REAPER_GUARD = threading.Lock()
_reaper_thread = None
_reaper_pending = False


def _port_key(account_key: str) -> str:
    return f"lx:browser_port:{account_key}"


def _port_in_use(port: int) -> bool:
    if port in _IN_USE_PORTS:
        return True
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.3)
        r = s.connect_ex(("127.0.0.1", port))
        s.close()
        return r == 0
    except Exception:
        return True


def call_browser(fn, *args, timeout: int = 600, **kwargs):
    """线程感知地执行浏览器操作。

    若已在浏览器专用线程中 → 直接执行（防嵌套提交死锁）；
    否则提交到浏览器线程并阻塞等待结果。
    """
    cur = threading.current_thread()
    if cur.name.startswith(_BROWSER_THREAD_NAME):
        return fn(*args, **kwargs)
    fut = _EXECUTOR.submit(fn, *args, **kwargs)
    try:
        return fut.result(timeout=timeout)
    except Exception as e:
        # 超时或异常统一抛出
        raise RuntimeError(f"浏览器操作失败: {e}") from e


# ═══════════ 浏览器线程内实现（勿跨线程调用 _ 前缀函数） ═══════════

def _get_pw():
    """获取全局 Playwright 实例（单例，懒启动）"""
    global _pw
    with _pw_lock:
        if _pw is None:
            from playwright.sync_api import sync_playwright
            _pw = sync_playwright().start()
        return _pw


def _alloc_port(account_key: str) -> int:
    """为账号分配端口：优先复用已持久化的，否则从池中取空闲"""
    max_browsers = max(1, int(config.MAX_ACCOUNT_BROWSERS))
    # 给即将启动的账号预留 1 个位置，先回收空闲/超额浏览器。
    _cleanup_idle_browsers(keep={account_key}, max_browsers=max_browsers - 1)
    pool_end = config.CDP_PORT_BASE + max_browsers
    saved = storage.get_key(_port_key(account_key))
    if saved and saved.isdigit():
        p = int(saved)
        if (
            config.CDP_PORT_BASE <= p < pool_end
            and (not _port_in_use(p) or account_key in _BROWSERS)
        ):
            return p
    for p in range(config.CDP_PORT_BASE, pool_end):
        if not _port_in_use(p):
            _IN_USE_PORTS.add(p)
            storage.set_key(_port_key(account_key), str(p))
            return p
    raise RuntimeError("端口池已满，请释放部分账号浏览器后重试")


def _cleanup_idle_browsers(now=None, keep=None, max_browsers=None):
    """回收超时/超额的浏览器；仅由浏览器专用线程调用。"""
    now = time.time() if now is None else float(now)
    keep = set(keep or ())
    ttl = max(0, int(config.BROWSER_IDLE_TTL_SECONDS))
    limit = (
        max(1, int(config.MAX_ACCOUNT_BROWSERS))
        if max_browsers is None
        else max(0, int(max_browsers))
    )
    with _STATE_LOCK:
        snapshot = list(_BROWSERS.items())

    def _is_protected(entry):
        return float(entry.get("protected_until") or 0) > now

    for account_key, entry in sorted(
        snapshot, key=lambda item: float(item[1].get("last_used_at") or 0)
    ):
        if account_key in keep or _is_protected(entry):
            continue
        raw_last_used = entry.get("last_used_at")
        if raw_last_used is None:
            raw_last_used = entry.get("started_epoch")
        last_used = float(raw_last_used) if raw_last_used is not None else now
        if ttl > 0 and now - last_used >= ttl:
            logger.info(
                f"账号 {account_key} 浏览器空闲 {now - last_used:.0f}s，自动回收"
            )
            _cleanup_entry(account_key)

    with _STATE_LOCK:
        remaining = list(_BROWSERS.items())
    excess = len(remaining) - limit
    if excess > 0:
        for account_key, entry in sorted(
            remaining, key=lambda item: float(item[1].get("last_used_at") or 0)
        ):
            if excess <= 0:
                break
            if account_key in keep or _is_protected(entry):
                continue
            logger.info(f"浏览器池超过上限 {limit}，回收最旧账号 {account_key}")
            _cleanup_entry(account_key)
            excess -= 1


def _reaper_job():
    global _reaper_pending
    try:
        _cleanup_idle_browsers()
    except Exception:
        logger.exception("账号浏览器空闲回收失败")
    finally:
        with _REAPER_GUARD:
            _reaper_pending = False


def _reaper_loop():
    interval = max(10, int(config.BROWSER_REAPER_INTERVAL_SECONDS))
    while True:
        time.sleep(interval)
        global _reaper_pending
        with _REAPER_GUARD:
            if _reaper_pending:
                continue
            _reaper_pending = True
        try:
            _EXECUTOR.submit(_reaper_job)
        except Exception:
            with _REAPER_GUARD:
                _reaper_pending = False
            logger.exception("提交浏览器空闲回收任务失败")


def _ensure_reaper():
    global _reaper_thread
    if int(config.BROWSER_IDLE_TTL_SECONDS) <= 0:
        return
    with _REAPER_GUARD:
        if _reaper_thread is not None and _reaper_thread.is_alive():
            return
        _reaper_thread = threading.Thread(
            target=_reaper_loop,
            name="lx-browser-reaper",
            daemon=True,
        )
        _reaper_thread.start()


def _profile_lock_owner(profile_dir: str) -> tuple:
    """读取 Chromium profile 锁的 host/pid，无法解析时返回 ('', None)。"""
    lock_path = os.path.join(profile_dir, "SingletonLock")
    try:
        target = os.readlink(lock_path)
    except (FileNotFoundError, OSError):
        return "", None
    host, sep, pid_text = target.rpartition("-")
    if not sep or not host:
        return "", None
    try:
        return host, int(pid_text)
    except ValueError:
        return host, None


def _clear_stale_profile_locks(profile_dir: str) -> bool:
    """清理跨主机或已退出进程遗留的 Chromium profile 锁。

    Chromium 在容器重启、迁移虚拟机或异常退出后会留下
    SingletonLock/SingletonCookie/SingletonSocket。锁中记录的 hostname
    与当前容器不同，或者记录的 PID 已不存在时，可以安全清理这些运行时
    锁；不会删除 Cookie、Local Storage、IndexedDB 等登录态数据。
    """
    owner_host, owner_pid = _profile_lock_owner(profile_dir)
    if not owner_host:
        return False

    stale = owner_host != socket.gethostname()
    if not stale and owner_pid is not None:
        try:
            os.kill(owner_pid, 0)
        except OSError:
            stale = True
    if not stale:
        return False

    removed = []
    for name in _PROFILE_LOCK_NAMES:
        path = os.path.join(profile_dir, name)
        try:
            os.unlink(path)
            removed.append(name)
        except FileNotFoundError:
            pass
        except OSError as exc:
            logger.warning(f"无法清理账号浏览器锁 {path}: {exc}")
    if removed:
        logger.warning(
            f"检测到过期 Chromium profile 锁（owner={owner_host}/{owner_pid}），"
            f"已清理: {', '.join(removed)}"
        )
    return bool(removed)


def _ensure_browser(account_key: str, headless=None) -> dict:
    """确保账号浏览器运行，返回 {pw, browser, port}"""
    _ensure_reaper()
    entry = _BROWSERS.get(account_key)
    if entry and _alive(entry):
        if headless is None or bool(entry.get("headless")) == bool(headless):
            entry["last_used_at"] = time.time()
            return entry
    _cleanup_entry(account_key)
    return _launch(account_key, headless=headless)


def _launch(account_key: str, headless=None) -> dict:
    """启动账号独立 Chromium（持久化用户数据目录，登录态/设备信任 cookie 落盘复用）"""
    pw = _get_pw()
    port = _alloc_port(account_key)
    desired_headless = config.BROWSER_HEADLESS if headless is None else bool(headless)
    try:
        profile_dir = os.path.join(config.BROWSER_PROFILE_DIR, account_key.replace(":", "_"))
        os.makedirs(profile_dir, exist_ok=True)
        _clear_stale_profile_locks(profile_dir)
        # 使用持久化 context：登录态、二次验证"信任设备"cookie 随 profile 落盘，
        # 首次人工验证通过后，后续自动登录/刷新可免验证码
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=profile_dir,
            channel=config.BROWSER_CHANNEL or None,  # 留空用 playwright Chromium；可填 chrome/msedge
            headless=desired_headless,
            locale="zh-CN",
            args=[
                "--no-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
                f"--remote-debugging-port={port}",
                f"--remote-debugging-address=0.0.0.0",
            ],
        )
        now = time.time()
        entry = {
            "pw": pw,
            "browser": ctx,
            "port": port,
            "headless": desired_headless,
            "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "started_epoch": now,
            "last_used_at": now,
            "protected_until": 0.0,
            "account": account_key,
        }
        with _STATE_LOCK:
            _BROWSERS[account_key] = entry
        storage.set_key(_port_key(account_key), str(port))
        logger.info(f"账号 {account_key} 独立浏览器已启动(持久化): CDP 端口 {port}")
        return entry
    except Exception as e:
        _IN_USE_PORTS.discard(port)
        raise RuntimeError(f"账号 {account_key} 浏览器启动失败: {e}")


def _alive(entry: dict) -> bool:
    """判断账号浏览器是否存活。

    注意：持久化 context（launch_persistent_context）的 .browser 恒为 None，
    不能用它判断存活；改用轻量的 pages 访问（会与浏览器通信，已退出则抛异常）。
    """
    try:
        ctx = entry.get("browser")
        if ctx is not None:
            ctx.pages  # 触发一次 CDP 通信，浏览器已退出会抛异常
            return True
    except Exception:
        pass
    return False


def _cleanup_entry(account_key: str):
    with _STATE_LOCK:
        entry = _BROWSERS.pop(account_key, None)
    if entry:
        try:
            entry["browser"].close()
        except Exception:
            pass
        _IN_USE_PORTS.discard(entry["port"])
        logger.info(f"账号 {account_key} 浏览器已清理，端口 {entry['port']} 回收")


def _release_browser(account_key: str) -> bool:
    existed = account_key in _BROWSERS
    _cleanup_entry(account_key)
    storage.delete_key(_port_key(account_key))
    logger.info(f"账号 {account_key} 浏览器端口已释放")
    return existed or True


def _restart_browser(account_key: str, headless=None) -> dict:
    _release_browser(account_key)
    return _ensure_browser(account_key, headless=headless)


def _protect_browser(account_key: str, seconds: int = 960) -> bool:
    """保护正在等待人工 2FA 的浏览器，避免被空闲回收关闭。"""
    with _STATE_LOCK:
        entry = _BROWSERS.get(account_key)
        if not entry:
            return False
        now = time.time()
        entry["last_used_at"] = now
        entry["protected_until"] = max(
            float(entry.get("protected_until") or 0),
            now + max(60, int(seconds or 0)),
        )
        return True


def _open_visible_browser(account_key: str, target_url: str = "") -> dict:
    """Open the account profile in a non-headless window for manual MFA/login."""
    target = target_url or config.LX_LISTING_URL
    last_error = None
    # 旧 Chromium 被容器重建、窗口被手工关闭或 profile 锁残留时，
    # 第一次操作可能拿到已关闭的 context。释放这个条目后重建一次，
    # 避免把 TargetClosedError 直接暴露给前端。
    for attempt in range(2):
        try:
            entry = _ensure_browser(account_key, headless=False)
            context = entry["browser"]
            pages = context.pages
            page = pages[0] if pages else context.new_page()
            try:
                page.goto(target, wait_until="domcontentloaded", timeout=30000)
            except Exception as exc:
                logger.warning(f"账号 {account_key} 可见浏览器导航失败: {exc}")
            try:
                page.bring_to_front()
            except Exception:
                pass
            return {
                "account_key": account_key,
                "port": entry["port"],
                "headless": False,
                "url": page.url,
            }
        except Exception as exc:
            last_error = exc
            logger.warning(
                f"账号 {account_key} 可见浏览器第 {attempt + 1} 次打开失败: {exc}"
            )
            _cleanup_entry(account_key)
            if attempt == 0:
                time.sleep(1)
                continue
            raise RuntimeError(f"浏览器操作失败: {exc}") from exc
    raise RuntimeError(f"浏览器操作失败: {last_error}")


def _browser_status() -> dict:
    accounts = {}
    with _STATE_LOCK:
        snapshot = list(_BROWSERS.items())
    now = time.time()
    for key, entry in snapshot:
        accounts[key] = {
            "port": entry["port"],
            "alive": _alive(entry),
            "started_at": entry["started_at"],
            "headless": entry.get("headless"),
            "idle_seconds": round(max(0, now - float(entry.get("last_used_at") or now)), 1),
            "protected_seconds": round(
                max(0, float(entry.get("protected_until") or 0) - now), 1
            ),
        }
    return {
        "accounts": accounts,
        "count": len(accounts),
        "max": config.MAX_ACCOUNT_BROWSERS,
        "port_base": config.CDP_PORT_BASE,
        "headless": config.BROWSER_HEADLESS,
    }


def _check_health() -> bool:
    with _STATE_LOCK:
        entries = list(_BROWSERS.values())
    if not entries:
        return False
    return any(_alive(e) for e in entries)


def _describe_account(account_key: str) -> dict:
    """Return browser state without starting a browser for this account."""
    with _STATE_LOCK:
        entry = _BROWSERS.get(account_key)
    online = bool(entry and _alive(entry))
    saved = storage.get_key(_port_key(account_key))
    port = entry.get("port") if entry else None
    if port is None and saved and str(saved).isdigit():
        port = int(saved)
    return {
        "account_key": account_key,
        "port": port,
        "online": online,
        "headless": entry.get("headless") if entry else None,
        "started_at": entry.get("started_at", "") if entry else "",
    }


def _describe_account_fast(account_key: str) -> dict:
    """Best-effort account state without entering the browser worker queue."""
    with _STATE_LOCK:
        entry = _BROWSERS.get(account_key)
    saved = storage.get_key(_port_key(account_key))
    port = entry.get("port") if entry else None
    if port is None and saved and str(saved).isdigit():
        port = int(saved)
    return {
        "account_key": account_key,
        "port": port,
        "online": bool(entry),
        "headless": entry.get("headless") if entry else None,
        "started_at": entry.get("started_at", "") if entry else "",
    }


def _get_context(account_key: str):
    """返回账号的持久化 context（登录态/设备信任随 profile 落盘，重复登录免验证码）"""
    entry = _ensure_browser(account_key)
    return entry["browser"]


# ═══════════ 公开接口（线程安全包装） ═══════════

def ensure_browser(account_key: str, headless=None) -> dict:
    return call_browser(_ensure_browser, account_key, headless, timeout=300)


def release_browser(account_key: str) -> bool:
    return call_browser(_release_browser, account_key, timeout=60)


def restart_browser(account_key: str, headless=None) -> dict:
    return call_browser(_restart_browser, account_key, headless, timeout=300)


def protect_browser(account_key: str, seconds: int = 960) -> bool:
    return call_browser(_protect_browser, account_key, seconds, timeout=30)


def open_visible_browser(account_key: str, target_url: str = "") -> dict:
    return call_browser(_open_visible_browser, account_key, target_url, timeout=300)


def browser_status() -> dict:
    return call_browser(_browser_status, timeout=60)


def describe_account(account_key: str) -> dict:
    return call_browser(_describe_account, account_key, timeout=30)


def describe_account_fast(account_key: str) -> dict:
    return _describe_account_fast(account_key)


def browser_status_fast() -> dict:
    with _STATE_LOCK:
        snapshot = list(_BROWSERS.items())
    accounts = {
        key: {
            "port": entry.get("port"),
            "alive": True,
            "started_at": entry.get("started_at", ""),
            "headless": entry.get("headless"),
        }
        for key, entry in snapshot
    }
    return {
        "accounts": accounts,
        "count": len(accounts),
        "max": config.MAX_ACCOUNT_BROWSERS,
        "port_base": config.CDP_PORT_BASE,
        "headless": config.BROWSER_HEADLESS,
    }


def check_browser_health() -> bool:
    # Health checks must never queue behind a long CDP login operation. Return
    # the process-level state immediately; per-account status still performs
    # the deeper Playwright liveness check.
    with _STATE_LOCK:
        return bool(_BROWSERS)


def get_context(account_key: str):
    return call_browser(_get_context, account_key, timeout=300)


def get_browser_port(account_key: str) -> int:
    entry = ensure_browser(account_key)
    return entry["port"]
