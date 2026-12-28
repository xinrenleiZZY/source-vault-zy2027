# -*- coding: utf-8 -*-
"""领星数据通道客户端：优先「领星 API 服务站」，本地 auth-token 直连兜底

首选（服务站）：登录态由服务站以常驻领星账号注入请求头，客户端只带服务站自己的
  X-User-Id / X-User-Token，摆脱本地 auth-token 被顶号（-999/8003）的问题。
  POST /api/user/login {user_id, password} → {user_token, expire_in}（默认 7 天）
  POST /api/proxy {url | api_name, body, account, auto_pagination}
    → {success, total, pages, data:[...], message}

兜底（本地直连）：服务站未配置 / 网络不通 / 未绑定领星账号时，直接用 auth-token 加
  x-ak-* 头请求领星网页 API，并归一化成与服务站同款响应结构，调用方无需感知。
  鉴权失败（8003 / -999 顶号）时，接入本机 CDP 浏览器登录领星、重新捕获 auth-token
  后自动重试一次（需本机常驻浏览器: python -m browser_api.browser_starter --port 18800）。

配置（.env / app.config.Settings）：
  LX_STATION_P1_BASE_URL / USER_ID / PASSWORD / ACCOUNT / TIMEOUT / MAX_CONCURRENCY
  LX_STATION_P2_* ... LX_STATION_P21_*（每个档案独立配置地址和账号）
  LX_SYNC_STATION_*（逗号分隔的档案池，按请求轮询并在失败时切换）
  LX_STATION_BASE_URL 等旧全局配置仅兼容映射到默认档案
  LX_AUTH_TOKEN（或 LX_HEADER_AUTH_TOKEN）  本地直连 auth-token（静态种子，可留空）
  LX_HEADER_COMPANY_ID / LX_HEADER_UID / LX_HEADER_ENV_KEY  本地直连 x-ak-* 头
  LX_USERNAME / LX_PASSWORD / LX_CDP_HOST / LX_CDP_PORT  本地 CDP 刷新登录态
"""

import logging
import math
import threading
import time
from contextlib import contextmanager

import requests

from app.config import settings
from app.services.station_registry import (
    ROUTE_PRODUCT,
    StationProfile,
    default_profile_key,
    get_station_profile,
    route_profile,
    route_profiles,
)

logger = logging.getLogger(__name__)

_lock = threading.RLock()
_tokens: dict[str, str] = {}
_expire_at: dict[str, float] = {}
_login_locks: dict[str, threading.Lock] = {}
_station_semaphores: dict[tuple[str, int], threading.BoundedSemaphore] = {}
_thread_local = threading.local()
_profile_cooldown_until: dict[str, float] = {}
_profile_cooldown_checked_at: dict[str, float] = {}
_profile_transient_until: dict[tuple[str, str], float] = {}
_profile_transient_reason: dict[tuple[str, str], str] = {}
_route_rotation: dict[str, int] = {}

# ── 本地直连参数（Phase 0 / G-03：不再硬编码租户信息，必须由 .env 提供） ──
# 说明：原先此处硬编码 company-id / uid / env-key，属"配置进代码"；
#       现改为只读 settings，缺失时明确报错，而不是静默使用内置值。
_X_AK_VERSION = "3.8.9.3.0.185"   # 领星前端版本号（非敏感，仅用于请求头）
_MAX_PAGES = 2000  # 直连翻页上限（防死循环）
_OK_CODES = {0, 1, 200, "0", "1", "200", None}
_AUTH_FAIL_CODES = {8003, "8003"}  # 领星鉴权失败（含 -999 顶号）


class StationError(RuntimeError):
    """领星数据通道调用失败（服务站与本地直连均不可用/失败）"""


class StationRateLimitError(StationError):
    """领星账号命中 HTTP 429；携带账号级冷却信息。"""

    def __init__(
        self,
        message: str,
        *,
        profile_key: str,
        route: str | None,
        endpoint: str | None,
        retry_after_seconds: int | None,
        cooldown_until: float,
    ) -> None:
        super().__init__(message)
        self.profile_key = profile_key
        self.route = route
        self.endpoint = endpoint
        self.status_code = 429
        self.retry_after_seconds = retry_after_seconds
        self.cooldown_until = cooldown_until


class _DirectAuthError(StationError):
    """本地直连鉴权失败：可通过 CDP 刷新 auth-token 后重试"""


def is_station_rate_limit_error(exc: BaseException) -> bool:
    """沿异常链识别 429，供分批抓取循环立即止损。"""
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, StationRateLimitError):
            return True
        current = current.__cause__ or current.__context__
    return False


# ──────────────────────────── 服务站（首选） ────────────────────────────

def _session_for(profile: StationProfile) -> requests.Session:
    sessions = getattr(_thread_local, "sessions", None)
    if sessions is None:
        sessions = {}
        _thread_local.sessions = sessions
    session = sessions.get(profile.key)
    if session is None:
        session = requests.Session()
        sessions[profile.key] = session
    return session


def _semaphore_for(profile: StationProfile) -> threading.BoundedSemaphore:
    key = (profile.key, profile.max_concurrency)
    with _lock:
        sem = _station_semaphores.get(key)
        if sem is None:
            sem = threading.BoundedSemaphore(profile.max_concurrency)
            _station_semaphores[key] = sem
        return sem


def _login_lock(profile: StationProfile) -> threading.Lock:
    with _lock:
        lock = _login_locks.get(profile.key)
        if lock is None:
            lock = threading.Lock()
            _login_locks[profile.key] = lock
        return lock


def _mark_profile_transient(
    profile: StationProfile,
    station_route: str,
    error_code: str,
    seconds: int,
) -> None:
    key = (profile.key, station_route)
    until = time.time() + max(1, int(seconds))
    with _lock:
        previous = float(_profile_transient_until.get(key) or 0)
        _profile_transient_until[key] = max(previous, until)
        _profile_transient_reason[key] = error_code


def _clear_profile_transient(profile: StationProfile, station_route: str) -> None:
    key = (profile.key, station_route)
    with _lock:
        _profile_transient_until.pop(key, None)
        _profile_transient_reason.pop(key, None)


def _raise_if_profile_transient(profile: StationProfile, station_route: str) -> None:
    key = (profile.key, station_route)
    now = time.time()
    with _lock:
        until = float(_profile_transient_until.get(key) or 0)
        if until <= now:
            _profile_transient_until.pop(key, None)
            _profile_transient_reason.pop(key, None)
            return
        reason = _profile_transient_reason.get(key) or "transient_error"
    remaining = max(1, int(math.ceil(until - now)))
    raise StationError(
        f"服务站 {profile.key} 暂不可用（{reason}，剩余 {remaining}s），快速切换下一站点"
    )


def _transient_error_seconds(error_code: str) -> int:
    return {
        "token_expired": 300,
        "pagination_busy": 60,
        "server_busy": 45,
    }.get(error_code, 30)


def _extract_station_error_code(payload: object) -> str:
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("error") or "").strip().lower()


@contextmanager
def _station_slot(profile: StationProfile):
    """限制单个服务站同时在途请求数；等待时间不超过该站超时。"""
    sem = _semaphore_for(profile)
    if not sem.acquire(timeout=max(1.0, profile.timeout)):
        raise StationError(
            f"服务站 {profile.key} 并发已满（上限 {profile.max_concurrency}）"
        )
    try:
        yield
    finally:
        sem.release()


def _raise_if_profile_cooling(
    profile: StationProfile,
    *,
    route: str | None = None,
    endpoint: str | None = None,
) -> None:
    now = time.time()
    with _lock:
        until = float(_profile_cooldown_until.get(profile.key) or 0)
        if until <= now:
            _profile_cooldown_until.pop(profile.key, None)
        else:
            remaining = max(1, int(math.ceil(until - now)))
            raise StationRateLimitError(
                f"领星账号 {profile.key} 正在 429 风控冷却，剩余 {remaining} 秒",
                profile_key=profile.key,
                route=route,
                endpoint=endpoint,
                retry_after_seconds=remaining,
                cooldown_until=until,
            )
        last_check = float(_profile_cooldown_checked_at.get(profile.key) or 0)
        should_check_db = now - last_check >= 5
        if should_check_db:
            _profile_cooldown_checked_at[profile.key] = now

    if should_check_db:
        from app.services.station_risk import read_active_cooldown_sync

        remote = read_active_cooldown_sync(profile.key)
        if remote and remote.get("cooldown_until"):
            remote_until = float(remote["cooldown_until"].timestamp())
            with _lock:
                previous = float(_profile_cooldown_until.get(profile.key) or 0)
                _profile_cooldown_until[profile.key] = max(previous, remote_until)

    with _lock:
        until = float(_profile_cooldown_until.get(profile.key) or 0)
        if until <= time.time():
            _profile_cooldown_until.pop(profile.key, None)
            return
    remaining = max(1, int(math.ceil(until - now)))
    raise StationRateLimitError(
        f"领星账号 {profile.key} 正在 429 风控冷却，剩余 {remaining} 秒",
        profile_key=profile.key,
        route=route,
        endpoint=endpoint,
        retry_after_seconds=remaining,
        cooldown_until=until,
    )


def _activate_profile_cooldown(
    profile: StationProfile,
    *,
    route: str | None,
    endpoint: str | None,
    retry_after_raw: str | None,
) -> float:
    from app.services.station_risk import (
        effective_cooldown_seconds,
        parse_retry_after_seconds,
        persist_rate_limit_sync,
    )

    retry_after = parse_retry_after_seconds(retry_after_raw)
    info = persist_rate_limit_sync(
        profile.key,
        route=route,
        endpoint=endpoint,
        retry_after_seconds=retry_after,
        http_status=429,
        message=(
            f"领星账号 {profile.key} 命中 HTTP 429"
            + (f"（Retry-After: {retry_after_raw}）" if retry_after_raw else "")
        ),
    )
    seconds = int(info.get("seconds") or effective_cooldown_seconds(retry_after))
    until = time.time() + seconds
    with _lock:
        previous = float(_profile_cooldown_until.get(profile.key) or 0)
        _profile_cooldown_until[profile.key] = max(previous, until)
        until = _profile_cooldown_until[profile.key]
    return until


def station_enabled(station_route: str = ROUTE_PRODUCT) -> bool:
    """指定同步路由至少有一个等价服务站档案完整配置。"""
    try:
        return any(profile.configured for profile in route_profiles(station_route))
    except KeyError:
        return False


def direct_fallback_allowed(station_route: str) -> bool:
    """直连兜底只允许默认档案启用，避免 P2-P7 数据落到 P1 的租户身份。"""
    if not settings.LX_STATION_DIRECT_FALLBACK_ENABLED:
        return False
    try:
        return route_profile(station_route).key == default_profile_key()
    except KeyError:
        return False


def _url(profile: StationProfile, path: str) -> str:
    return profile.base_url.rstrip("/") + path


def _ordered_route_profiles(station_route: str) -> tuple[StationProfile, ...]:
    """按路由池轮询端点；每个档案对应一个独立服务站 VM 和登录 Token。"""
    profiles = route_profiles(station_route)
    if not profiles:
        return ()
    with _lock:
        start = _route_rotation.get(station_route, 0) % len(profiles)
        _route_rotation[station_route] = (start + 1) % len(profiles)
    return profiles[start:] + profiles[:start]


def _login(profile: StationProfile, force: bool = False, *,
           station_route: str | None = None, endpoint: str | None = None) -> str:
    """获取（并按需刷新）服务站 user_token；7 天有效，提前 60s 视为过期"""
    with _lock:
        token = _tokens.get(profile.key)
        expire_at = _expire_at.get(profile.key, 0.0)
        if not force and token and time.time() < expire_at - 60:
            return token
    if not profile.configured:
        raise StationError(
            f"服务站 {profile.key} 未配置，请在 .env 设置 "
            f"LX_STATION_{profile.key}_BASE_URL / USER_ID / PASSWORD"
        )

    # 同一服务站只允许一个登录请求，不同服务站可并行登录。
    with _login_lock(profile):
        with _lock:
            now = time.time()
            token = _tokens.get(profile.key)
            expire_at = _expire_at.get(profile.key, 0.0)
            if not force and token and now < expire_at - 60:
                return token
        creds = {"user_id": profile.user_id, "password": profile.password}
        timeout = profile.timeout
        session = _session_for(profile)

        def _do_login() -> dict:
            resp = session.post(_url(profile, "/api/user/login"), json=creds,
                                timeout=min(timeout, 60))
            if resp.status_code == 429:
                until = _activate_profile_cooldown(
                    profile,
                    route=station_route,
                    endpoint=endpoint or "/api/user/login",
                    retry_after_raw=resp.headers.get("Retry-After"),
                )
                raise StationRateLimitError(
                    f"领星服务站账号 {profile.key} 登录命中 HTTP 429",
                    profile_key=profile.key,
                    route=station_route,
                    endpoint=endpoint or "/api/user/login",
                    retry_after_seconds=None,
                    cooldown_until=until,
                )
            resp.raise_for_status()
            return resp.json()

        try:
            data = _do_login()
        except StationRateLimitError:
            raise
        except (requests.RequestException, ValueError) as e:
            raise StationError(f"服务站登录请求失败: {e}")
        # 账号不存在 → 先注册再登录（幂等：已存在时注册接口返回失败，忽略即可）
        if not data.get("success"):
            try:
                session.post(_url(profile, "/api/user/register"), json=creds,
                             timeout=min(timeout, 60))
            except requests.RequestException:
                pass
            try:
                data = _do_login()
            except (requests.RequestException, ValueError) as e:
                raise StationError(f"服务站登录请求失败: {e}")
        if not data.get("success") or not data.get("user_token"):
            raise StationError(f"服务站登录失败: {data}")
        token = data["user_token"]
        with _lock:
            _tokens[profile.key] = token
            _expire_at[profile.key] = time.time() + float(data.get("expire_in") or 604800)
        logger.info("领星服务站已登录: profile=%s user=%s", profile.key, profile.user_id)
        return token


def _station_call(profile: StationProfile, api_name: str | None, url: str | None, body: dict | None,
                  account: str | None, auto_pagination: bool, timeout: float,
                  station_route: str) -> dict:
    """调用服务站 POST /api/proxy，鉴权失败（401 / unauthorized）时自动重登一次。"""
    payload: dict = {}
    if api_name:
        payload["api_name"] = api_name
    if url:
        payload["url"] = url
    if body is not None:
        payload["body"] = body
    if account:
        payload["account"] = account
    if auto_pagination:
        payload["auto_pagination"] = True

    last_err = ""
    for attempt in (1, 2):
        _raise_if_profile_transient(profile, station_route)
        _raise_if_profile_cooling(profile, route=station_route, endpoint=url or api_name)
        token = _login(
            profile,
            force=(attempt == 2),
            station_route=station_route,
            endpoint=url or api_name,
        )
        headers = {"X-User-Id": profile.user_id, "X-User-Token": token}
        try:
            with _station_slot(profile):
                resp = _session_for(profile).post(
                    _url(profile, "/api/proxy"),
                    headers=headers,
                    json=payload,
                    timeout=timeout,
                )
        except requests.RequestException as e:
            raise StationError(f"服务站请求失败: {e}")
        if resp.status_code == 401:
            last_err = f"HTTP 401: {resp.text[:300]}"
            continue
        if resp.status_code == 429:
            retry_after_raw = resp.headers.get("Retry-After")
            until = _activate_profile_cooldown(
                profile,
                route=station_route,
                endpoint=url or api_name,
                retry_after_raw=retry_after_raw,
            )
            from app.services.station_risk import parse_retry_after_seconds

            raise StationRateLimitError(
                f"领星服务站账号 {profile.key} 返回 HTTP 429"
                + (f"（Retry-After: {retry_after_raw}）" if retry_after_raw else ""),
                profile_key=profile.key,
                route=station_route,
                endpoint=url or api_name,
                retry_after_seconds=parse_retry_after_seconds(retry_after_raw),
                cooldown_until=until,
            )
        if resp.status_code >= 400:
            error_payload = None
            try:
                error_payload = resp.json()
            except ValueError:
                pass
            error_code = _extract_station_error_code(error_payload)
            if error_code in {"token_expired", "pagination_busy", "server_busy"}:
                seconds = _transient_error_seconds(error_code)
                _mark_profile_transient(profile, station_route, error_code, seconds)
                raise StationError(
                    f"服务站返回 HTTP {resp.status_code} {error_code}，"
                    f"已熔断 {seconds}s 并切换下一站点"
                )
            raise StationError(f"服务站返回 HTTP {resp.status_code}: {resp.text[:500]}")
        try:
            data = resp.json()
        except ValueError:
            raise StationError(f"服务站返回非 JSON: {resp.text[:300]}")
        error_code = _extract_station_error_code(data)
        if error_code in {"token_expired", "pagination_busy", "server_busy"}:
            seconds = _transient_error_seconds(error_code)
            _mark_profile_transient(profile, station_route, error_code, seconds)
            raise StationError(
                f"服务站返回业务错误 {error_code}，已熔断 {seconds}s 并切换下一站点"
            )
        if isinstance(data, dict) and data.get("error") == "unauthorized":
            last_err = str(data)
            continue
        _clear_profile_transient(profile, station_route)
        return data
    raise StationError(f"服务站鉴权失败（已重登一次仍失败）: {last_err}")


# ──────────────────────────── 本地直连（兜底） ────────────────────────────

# CDP 刷新出的 token 缓存（优先于 .env 静态值；服务站不可用且本地 token 失效时刷新）
_direct_token_cache: str | None = None
_direct_lock = threading.Lock()


def _direct_token() -> str:
    return _direct_token_cache or settings.LX_HEADER_AUTH_TOKEN or settings.LX_AUTH_TOKEN


def _cdp_configured() -> bool:
    """是否具备本地 CDP 刷新条件（配了领星账号密码）"""
    return bool(settings.LX_USERNAME and settings.LX_PASSWORD)


def direct_enabled() -> bool:
    """本地直连兜底是否可用（有静态 token，或配了账号可经 CDP 刷新）"""
    return bool(_direct_token() or _cdp_configured())


def _refresh_direct_token() -> str | None:
    """接入本机 CDP 浏览器登录领星并捕获最新 auth-token，成功后缓存。

    仅当服务站不可用、本地直连鉴权失败时调用；失败返回 None。
    """
    global _direct_token_cache
    if not _cdp_configured():
        logger.warning("本地直连刷新跳过：.env 未配置 LX_USERNAME / LX_PASSWORD")
        return None
    with _direct_lock:
        try:
            from browser_api.lingxing_auth import LingxingAuth

            auth = LingxingAuth(cdp_port=settings.LX_CDP_PORT, cdp_host=settings.LX_CDP_HOST)
            token = auth.ensure_token()
        except Exception as e:  # noqa: BLE001
            logger.warning(
                "本地 CDP 刷新领星登录态失败（需先启动本机浏览器: "
                "python -m browser_api.browser_starter --port %s）: %s",
                settings.LX_CDP_PORT, e,
            )
            return None
        if token:
            _direct_token_cache = token
            logger.info("本地 CDP 已刷新领星 auth-token")
        return token


def _direct_headers() -> dict:
    # 与 scraper/lingxing_product_scraper.py 的可用请求头保持一致（origin/referer 固定 huizhixin）
    company_id = (settings.LX_HEADER_COMPANY_ID or "").strip()
    uid = (settings.LX_HEADER_UID or "").strip()
    env_key = (settings.LX_HEADER_ENV_KEY or "").strip() or "huizhixin"
    missing = [name for name, val in (
        ("LX_HEADER_COMPANY_ID", company_id),
        ("LX_HEADER_UID", uid),
    ) if not val]
    if missing:
        # 不再回退到硬编码租户，避免"配置缺失却仍能跑通"的隐性依赖
        raise StationError(
            "本地直连缺少配置: " + "、".join(missing) +
            "（请在 .env 配置，或改用领星 API 服务站通道）"
        )
    return {
        "accept": "application/json, text/plain, */*",
        "ak-client-type": "web",
        "ak-origin": "https://huizhixin.lingxing.com",
        "auth-token": _direct_token(),
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://huizhixin.lingxing.com",
        "referer": "https://huizhixin.lingxing.com/",
        "user-agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36"),
        "x-ak-company-id": company_id,
        "x-ak-env-key": env_key,
        "x-ak-language": "zh",
        "x-ak-platform": "1",
        "x-ak-request-source": "erp",
        "x-ak-uid": uid,
        "x-ak-version": _X_AK_VERSION,
        "x-ak-zid": "1",
    }


def _direct_post(url: str, body: dict | None, timeout: float) -> dict:
    resp = _session.post(url, headers=_direct_headers(), json=body or {}, timeout=timeout)
    resp.raise_for_status()
    try:
        return resp.json()
    except ValueError:
        raise StationError(f"本地直连返回非 JSON: {resp.text[:300]}")


def _extract_items(raw: dict) -> tuple[list, int | None]:
    """领星网页响应 → (列表, total)；鉴权/业务失败抛 StationError。

    兼容 {code, msg, data:{list, total}} / {code, data:[...]} 等结构。
    """
    if not isinstance(raw, dict):
        raise StationError(f"本地直连响应异常: {str(raw)[:200]}")
    code = raw.get("code")
    if code not in _OK_CODES:
        msg = str(raw.get("msg") or "")
        if code in _AUTH_FAIL_CODES or "鉴权失败" in msg or "-999" in msg:
            raise _DirectAuthError(f"本地直连鉴权失败: code={code} msg={msg}")
        raise StationError(f"本地直连业务失败: code={code} msg={msg}")
    data = raw.get("data")
    if data is None:
        items, total = [], raw.get("total")
    elif isinstance(data, list):
        items, total = data, raw.get("total")
    elif isinstance(data, dict):
        items = next((v for k in ("list", "data", "items", "rows", "records")
                      if isinstance(v := data.get(k), list)), [])
        total = data.get("total")
        if total is None:
            total = data.get("count")
    else:
        items, total = [], None
    if total is None:
        total = raw.get("total")
    try:
        total = int(total) if total is not None else None
    except (TypeError, ValueError):
        total = None
    return items, total


def _paginate(body: dict) -> tuple[str, int] | None:
    """识别分页方式 → ('offset'|'page', 每页条数)；未分页返回 None"""
    if "offset" in body and "length" in body:
        key, cur = "offset", "length"
    elif "page" in body and "pageSize" in body:
        key, cur = "page", "pageSize"
    elif "page" in body and "length" in body:
        # 新版广告网关（pb-newad-web）用 page + length 分页
        key, cur = "page", "length"
    else:
        return None
    try:
        size = int(body.get(cur) or 0)
    except (TypeError, ValueError):
        return None
    return (key, size) if size > 0 else None


def _bump_seq(payload: dict) -> None:
    """递增 req_time_sequence 末位序号，避免防重放字段写死导致后续页失败"""
    seq = payload.get("req_time_sequence")
    if not isinstance(seq, str) or "$" not in seq:
        return
    head, _, tail = seq.rpartition("$")
    try:
        payload["req_time_sequence"] = f"{head}${int(tail) + 1}"
    except ValueError:
        pass


def _direct_run(url: str, body: dict | None, pg: tuple[str, int] | None, timeout: float) -> dict:
    """执行一次本地直连抓取（可含翻页）；内部复制 body，避免翻页污染入参。"""
    payload = dict(body or {})
    if pg is None:
        raw = _direct_post(url, payload, timeout)
        items, total = _extract_items(raw)
        return {"success": True, "total": total if total is not None else len(items),
                "pages": 1, "data": items, "message": raw.get("msg") or ""}

    key, size = pg
    all_items: list = []
    total: int | None = None
    pages = 0
    while pages < _MAX_PAGES:
        raw = _direct_post(url, payload, timeout)
        items, tot = _extract_items(raw)
        pages += 1
        all_items.extend(items)
        if tot is not None:
            total = tot
        if not items:
            break
        if total is not None and len(all_items) >= total:
            break
        if len(items) < size:
            break
        if key == "offset":
            payload["offset"] = int(payload.get("offset") or 0) + size
        else:
            payload["page"] = int(payload.get("page") or 1) + 1
        _bump_seq(payload)
    return {"success": True, "total": total if total is not None else len(all_items),
            "pages": pages, "data": all_items, "message": ""}


def direct_fetch(url: str, body: dict | None = None, auto_pagination: bool = False,
                 timeout: float | None = None) -> dict:
    """本地 auth-token 直连领星网页 API，归一化为服务站同款响应。

    鉴权失败（8003/-999 顶号）时经本机 CDP 刷新 auth-token 后自动重试一次。
    返回 {success, total, pages, data:[...], message}，与 station_proxy 对齐。
    """
    if not direct_enabled():
        raise StationError("本地直连兜底未启用（.env 缺少 LX_AUTH_TOKEN，且未配置 CDP 账号）")
    timeout = timeout or settings.LX_STATION_TIMEOUT
    if not _direct_token() and not _refresh_direct_token():
        raise StationError("本地直连兜底无可用 auth-token（CDP 刷新失败）")
    pg = _paginate(body or {}) if auto_pagination else None
    try:
        return _direct_run(url, body, pg, timeout)
    except _DirectAuthError as e:
        logger.warning("本地直连鉴权失败，尝试 CDP 刷新 token 后重试: %s", e)
        if not _refresh_direct_token():
            raise
        return _direct_run(url, body, pg, timeout)


# ──────────────────────────── 统一入口 ────────────────────────────

def _station_metadata(profile: StationProfile, station_route: str, transport: str,
                      account: str | None) -> dict:
    return {
        "route": station_route,
        "profile": profile.key,
        "base_url": profile.base_url,
        "account": account,
        "transport": transport,
    }


def station_proxy(api_name: str | None = None, url: str | None = None,
                  body: dict | None = None, account: str | None = None,
                  auto_pagination: bool = False, timeout: float | None = None,
                  station_route: str | None = None,
                  profile_key: str | None = None) -> dict:
    """优先经服务站转发；服务站未配置/失败时回退本地 auth-token 直连。

    返回 {success,total,pages,data,message}；两条通道均不可用时抛 StationError。
    """
    if not station_route:
        raise StationError("station_proxy 必须提供 station_route（同步请求路由键）")
    if not api_name and not url:
        raise StationError("station_proxy 需提供 api_name 或 url")
    try:
        if profile_key:
            forced_key = profile_key.strip().upper()
            profiles = (get_station_profile(forced_key),)
        else:
            profiles = _ordered_route_profiles(station_route)
    except StationError:
        raise
    except (KeyError, ValueError) as e:
        raise StationError(str(e)) from e
    if not profiles:
        raise StationError(f"同步路由 {station_route} 没有可用的服务站档案")

    station_resp: dict | None = None
    station_err: Exception | None = None
    selected_profile: StationProfile | None = None
    effective_account: str | None = None
    for profile in profiles:
        if not profile.configured:
            station_err = StationError(
                f"同步路由 {station_route} 指向的服务站 {profile.key} 未配置，请在 .env 设置 "
                f"LX_STATION_{profile.key}_BASE_URL / USER_ID / PASSWORD"
            )
            logger.warning("%s", station_err)
            continue
        profile_account = account or profile.account or None
        try:
            response = _station_call(
                profile, api_name, url, body, profile_account, auto_pagination,
                timeout or profile.timeout, station_route,
            )
        except StationError as e:
            station_err = e
            logger.warning(
                "领星服务站调用失败: route=%s profile=%s error=%s",
                station_route,
                profile.key,
                e,
            )
            continue
        if isinstance(response, dict) and response.get("success"):
            response = dict(response)
            response["_station"] = _station_metadata(
                profile, station_route, "station", profile_account
            )
            return response
        if isinstance(response, dict):
            station_resp = response
            station_err = StationError(
                f"服务站 {profile.key} 返回失败: {str(response.get('message') or response)[:300]}"
            )
        selected_profile = profile
        effective_account = profile_account

    profile_for_meta = selected_profile or profiles[-1]
    effective_account = effective_account or account or profile_for_meta.account or None

    # 直连兜底默认关闭；只允许默认档案显式开启，防止跨服务站身份串用。
    if (
        not isinstance(station_err, StationRateLimitError)
        and url
        and direct_enabled()
        and direct_fallback_allowed(station_route)
    ):
        try:
            logger.info("本地 auth-token 直连: %s", url)
            direct_resp = direct_fetch(url, body, auto_pagination, timeout)
            if isinstance(direct_resp, dict):
                direct_resp = dict(direct_resp)
                direct_resp["_station"] = _station_metadata(
                    profile_for_meta, station_route, "direct", effective_account
                )
            return direct_resp
        except Exception as e:  # noqa: BLE001
            if isinstance(station_resp, dict):
                return station_resp  # 保留服务站原始失败响应，便于上层读取 message
            raise StationError(f"{station_err}；本地直连兜底失败: {e}") from e

    if isinstance(station_resp, dict):
        return station_resp
    raise station_err or StationError(f"同步路由 {station_route} 的所有服务站均不可用")


def station_data(api_name: str | None = None, url: str | None = None,
                 body: dict | None = None, account: str | None = None,
                 auto_pagination: bool = False, timeout: float | None = None,
                 station_route: str | None = None,
                 profile_key: str | None = None) -> list:
    """station_proxy 的便捷封装：校验 success 并返回归一化后的 data 列表。"""
    r = station_proxy(api_name=api_name, url=url, body=body, account=account,
                      auto_pagination=auto_pagination, timeout=timeout,
                      station_route=station_route, profile_key=profile_key)
    if not isinstance(r, dict) or not r.get("success"):
        raise StationError(f"领星数据通道调用失败: {str(r)[:500]}")
    data = r.get("data")
    if data is None:
        return []
    if isinstance(data, list):
        return data
    return [data]
