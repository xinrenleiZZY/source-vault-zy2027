# -*- coding: utf-8 -*-
"""
核心代理引擎 — 领星 Web API 请求转发

职责：
  1. 按用户动态构建 headers（auth-token / x-ak-company-id / x-ak-uid 全部从 Redis 注入）
  2. 请求转发（POST/GET），超时/异常处理
  3. token 过期（code=8003）时自动通过浏览器刷新并重试一次
  4. 自动翻页（offset/length、page/pageSize 两种模式）
  5. 统一响应解析（兼容 showOnline / product/lists / getRelationTagList 等多种返回结构）

多用户隔离：
  - 每个请求只使用当前用户自己的 token 与身份信息，用户间数据天然隔离
  - token 缺失/过期均按用户维度处理
"""
import json
import logging
import os
import tempfile
import threading
import time

import requests

from . import config, token_manager, quota_manager, log_manager

logger = logging.getLogger(__name__)


class TaskCancelled(RuntimeError):
    """Raised when a task owner explicitly requests termination."""


class PaginationLimitError(RuntimeError):
    """Raised when an auto-pagination result exceeds configured safety limits."""


def _check_cancel(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise TaskCancelled("task_cancelled: 任务已被主动终止")


def _wait_or_cancel(cancel_event, seconds):
    if cancel_event is not None:
        if cancel_event.wait(seconds):
            raise TaskCancelled("task_cancelled: 任务已被主动终止")
    else:
        time.sleep(seconds)


def _progress(callback, message, level="info"):
    if callback is None:
        return
    try:
        callback(message, level)
    except Exception:
        logger.debug("任务进度回调失败", exc_info=True)


# 领星 Web API 鉴权失败错误码（8003=鉴权失败；-999=登录已过期 / auth-token 格式不正确或已过期）
TOKEN_EXPIRED_CODES = ("8003", "-999")
TOKEN_EXPIRED_HINTS = ("鉴权", "token", "登录过期", "登录已过期", "已过期", "未登录")

# 登录态刷新合并：同一账号/用户并发遇到登录态失效时只重新登录一次，
# 其余请求复用新 token 重试，避免「各自重登 -> 互相顶号 -> 8003 刷屏」。
_refresh_locks = {}
_refresh_locks_guard = threading.Lock()
_last_refresh_at = {}
_PROXY_SLOTS = threading.BoundedSemaphore(max(1, config.MAX_CONCURRENT_PROXY_TASKS))
_PAGINATION_SLOTS = threading.BoundedSemaphore(
    max(1, config.MAX_CONCURRENT_AUTO_PAGINATIONS)
)
_pagination_account_locks = {}
_pagination_account_locks_guard = threading.Lock()


def _get_refresh_lock(key: str) -> threading.Lock:
    with _refresh_locks_guard:
        lock = _refresh_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _refresh_locks[key] = lock
        return lock


def _get_pagination_account_lock(key: str) -> threading.Lock:
    with _pagination_account_locks_guard:
        lock = _pagination_account_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _pagination_account_locks[key] = lock
        return lock


def _acquire_proxy_slot(cancel_event):
    timeout = max(0.0, float(config.TASK_SLOT_WAIT_SECONDS))
    deadline = time.monotonic() + timeout
    while True:
        _check_cancel(cancel_event)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return _PROXY_SLOTS.acquire(blocking=False)
        if _PROXY_SLOTS.acquire(timeout=min(0.5, remaining)):
            return True

# 常见数据列表字段 / 总数字段（兼容不同接口的返回结构）
LIST_KEYS = ("list", "rows", "records", "items", "dataList", "listData")
TOTAL_KEYS = ("total", "totalCount", "total_count", "count", "pageTotal", "page_total")

DEFAULT_HEADERS_EXTRA = {
    "accept": "application/json, text/plain, */*",
}


# ═══════════════════════ 响应解析（兼容多种返回结构） ═══════════════════════

def _pick_total(obj: dict):
    """从响应 dict 中提取总数（多个候选字段，取第一个非空）"""
    if not isinstance(obj, dict):
        return None
    for key in TOTAL_KEYS:
        val = obj.get(key)
        if val is not None:
            return val
    return None


def _find_list(obj: dict) -> tuple:
    """从响应 dict 中找数据列表，返回 (list, total)"""
    if not isinstance(obj, dict):
        return None, None
    for key in LIST_KEYS:
        val = obj.get(key)
        if isinstance(val, list):
            return val, _pick_total(obj)
    return None, None


def parse_lx_response(resp_json: dict) -> tuple:
    """统一解析领星响应。

    Returns:
        (success, data, total, message)
        - success: 是否业务成功（code==1）
        - data: 提取出的有效数据（list 或 dict）
        - total: 总数（若响应包含）；否则 None
        - message: 原始 msg / 错误描述
    """
    if not isinstance(resp_json, dict):
        return False, None, None, f"响应非 JSON 对象: {str(resp_json)[:200]}"

    code = resp_json.get("code")
    msg = resp_json.get("msg", "")
    if code != 1:
        return False, None, None, msg or f"API error: code={code}"

    raw = resp_json.get("data", resp_json)  # 部分接口数据字段在顶层（如 product/lists）

    # 情况1: data 为 dict 且含 list（分页接口）
    if isinstance(raw, dict):
        lst, total = _find_list(raw)
        if lst is not None:
            return True, lst, total, msg
        # 情况2: data 内嵌 data
        inner = raw.get("data")
        if isinstance(inner, dict):
            lst, inner_total = _find_list(inner)
            if lst is not None:
                return True, lst, inner_total if inner_total is not None else total, msg
        # 情况2b: data 内嵌 data 为纯 list（listing-publish-api 等结构: {total, data:[...]}）
        if isinstance(inner, list):
            return True, inner, _pick_total(raw), msg
        # 情况3: data 为普通 dict（单对象）
        return True, raw, None, msg
    # 情况4: data 为 list
    if isinstance(raw, list):
        return True, raw, len(raw), msg
    # 情况5: 标量
    return True, raw, None, msg


# ═══════════════════════ 分页模式检测 ═══════════════════════

def detect_pagination(body: dict) -> tuple:
    """检测分页模式，返回 (mode, offset_key, size_key, page_key)；无分页返回 (None,)*4"""
    body = body or {}
    if "offset" in body and "length" in body:
        return "offset_length", "offset", "length", None
    if "page" in body:
        for size_key in ("pageSize", "page_size", "size"):
            if size_key in body:
                return "page", "page", size_key, "page"
    if "page_num" in body:
        for size_key in ("pageSize", "page_size", "size"):
            if size_key in body:
                return "page", "page_num", size_key, "page_num"
    if "current_page" in body:
        for size_key in ("pageSize", "page_size", "size"):
            if size_key in body:
                return "page", "current_page", size_key, "current_page"
    return None, None, None, None


# ═══════════════════════ 单次请求 ═══════════════════════

def _do_call(user_id: str, url: str, body: dict, method: str = "POST",
             timeout: int = None, allow_refresh: bool = True, account: str = "",
             cancel_event=None, progress=None) -> dict:
    """执行一次领星 Web API 请求（8003 时自动刷新 token 重试一次）。

    account 非空时按「领星账号」直连（用全局账号库登录态，不依赖用户绑定）；
    否则用用户的当前账号登录态。
    """
    _check_cancel(cancel_event)
    if account:
        try:
            headers = token_manager.get_account_headers(account)
        except ValueError as e:
            raise RuntimeError(str(e))
    else:
        headers = token_manager.get_user_headers(user_id)
    headers.update(DEFAULT_HEADERS_EXTRA)
    _progress(progress, f"使用{'账号 ' + account if account else '用户 ' + user_id}登录态发起请求")
    if not token_manager.is_valid_token(headers.get("auth-token")):
        raise RuntimeError(
            "lingxing_login_expired: 领星登录态无效或已过期（浏览器会话已失效），"
            "请重新调用 /api/auth/login 登录该账号")

    def _request_once(hdrs: dict):
        """执行一次 HTTP 请求并返回响应"""
        _check_cancel(cancel_event)
        if method.upper() == "GET":
            return requests.get(url, headers=hdrs, params=body, timeout=timeout or config.REQUEST_TIMEOUT)
        return requests.post(url, headers=hdrs, json=body, timeout=timeout or config.REQUEST_TIMEOUT)

    def _request_with_retry(hdrs: dict, stage: str = "") -> dict:
        """网络层异常（SSL/超时/连接断开等偶发问题）自动重试，业务错误不重试"""
        last_exc = None
        for attempt in range(1, config.MAX_NETWORK_RETRIES + 1):
            _check_cancel(cancel_event)
            try:
                _progress(progress, f"网络请求第 {attempt}/{config.MAX_NETWORK_RETRIES} 次")
                resp = _request_once(hdrs)
                _check_cancel(cancel_event)
                resp.raise_for_status()
                return resp.json()
            except requests.RequestException as e:
                last_exc = e
                if attempt < config.MAX_NETWORK_RETRIES:
                    _progress(progress, f"网络异常，{config.NETWORK_RETRY_DELAY}s 后重试: {e}", "warning")
                    logger.warning(f"{stage}{'账号 ' + account if account else '用户 ' + user_id} "
                                   f"网络异常(第{attempt}/{config.MAX_NETWORK_RETRIES}次): {e}，"
                                   f"{config.NETWORK_RETRY_DELAY}s 后重试")
                    _wait_or_cancel(cancel_event, config.NETWORK_RETRY_DELAY)
        if isinstance(last_exc, requests.HTTPError):
            raise RuntimeError(f"HTTP请求失败: {last_exc}")
        raise RuntimeError(f"网络请求异常: {last_exc}")

    data = _request_with_retry(headers)
    _check_cancel(cancel_event)

    # 鉴权失败 → 自动刷新 token 重试一次
    code = str(data.get("code", ""))
    msg = str(data.get("msg", ""))
    expired = code in TOKEN_EXPIRED_CODES or any(h in msg for h in TOKEN_EXPIRED_HINTS)
    if expired and allow_refresh:
        label = f"账号 {account}" if account else f"用户 {user_id}"
        key = f"acct:{account}" if account else f"user:{user_id}"
        with _get_refresh_lock(key):
            _check_cancel(cancel_event)
            since = time.time() - _last_refresh_at.get(key, 0)
            if since < config.REFRESH_COALESCE_WINDOW:
                # 窗口内已有请求完成重新登录：直接复用新登录态重试，避免重复重登互相顶号
                logger.info(f"{label} 检测到 token 过期(code={code})，"
                            f"{since:.1f}s 前已刷新登录态，复用新 token 重试")
                headers = (token_manager.get_account_headers(account) if account
                           else token_manager.get_user_headers(user_id))
                headers.update(DEFAULT_HEADERS_EXTRA)
                return _request_with_retry(headers, stage="复用刷新后")
            logger.info(f"{label} 检测到 token 过期(code={code})，自动刷新并重试...")
            _progress(progress, f"检测到 Token 过期(code={code})，开始恢复登录态", "warning")
            from . import browser_auth
            _check_cancel(cancel_event)
            if account:
                refreshed = browser_auth.capture_account_token(account)  # 打开账号浏览器 cookie 重捕
                headers = token_manager.get_account_headers(account)
            else:
                refreshed = browser_auth.refresh_token(user_id)
                headers = token_manager.get_user_headers(user_id)
            headers.update(DEFAULT_HEADERS_EXTRA)
            if refreshed:
                _last_refresh_at[key] = time.time()
                _check_cancel(cancel_event)
                _progress(progress, "登录态恢复成功，重试原请求")
                return _request_with_retry(headers, stage="刷新后")
            raise RuntimeError("token_expired: 领星Token过期且自动刷新失败，请重新登录")

    return data


# ═══════════════════════ 对外调用入口 ═══════════════════════

def call_api(user_id: str, url: str, body: dict, auto_pagination: bool = False,
             method: str = "POST", account: str = "", cancel_event=None,
             progress=None) -> dict:
    """代理调用入口。

    account 非空时按「领星账号」直连（用全局账号库登录态，不依赖用户绑定/切换）。

    Returns:
        {success, data, total, message} 统一格式
        auto_pagination 时额外返回 pages
    """
    start = time.time()
    proxy_acquired = False
    pagination_acquired = False
    account_lock = None
    result = None
    try:
        _check_cancel(cancel_event)
        if not _acquire_proxy_slot(cancel_event):
            return {
                "success": False,
                "error": "server_busy",
                "message": "服务站繁忙，请稍后重试",
                "duration": round(time.time() - start, 3),
            }
        proxy_acquired = True

        if auto_pagination:
            if not _PAGINATION_SLOTS.acquire(blocking=False):
                return {
                    "success": False,
                    "error": "pagination_busy",
                    "message": "当前已有自动分页任务运行，请稍后重试",
                    "duration": round(time.time() - start, 3),
                }
            pagination_acquired = True
            account_key = f"account:{account}" if account else f"user:{user_id}"
            account_lock = _get_pagination_account_lock(account_key)
            if not account_lock.acquire(blocking=False):
                return {
                    "success": False,
                    "error": "account_busy",
                    "message": "该账号已有自动分页任务运行，请稍后重试",
                    "duration": round(time.time() - start, 3),
                }

        ok, quota_error = quota_manager.check_and_record(user_id)
        if not ok:
            log_manager.record_log(user_id, url, False, time.time() - start, error=quota_error)
            return {"success": False, "error": "quota_exceeded", "message": quota_error,
                    "duration": round(time.time() - start, 3)}

        if auto_pagination:
            result = _call_with_pagination(
                user_id, url, body, method, account=account,
                cancel_event=cancel_event, progress=progress,
            )
        else:
            resp_json = _do_call(
                user_id, url, body, method, account=account,
                cancel_event=cancel_event, progress=progress,
            )
            success, data, total, message = parse_lx_response(resp_json)
            result = {
                "success": success,
                "data": data,
                "message": message or "success",
            }
            if total is not None:
                result["total"] = total
            if not success:
                result["error"] = "api_error"

        # 数据入库（按领星账号建表，表名带账号后缀）
        if result.get("success"):
            from . import data_store
            data_store.save_data(
                user_id, url, body,
                data=result.get("data"),
                data_source_path=result.get("_data_file"),
                data_size=result.get("_data_size"),
                total=result.get("total"),
                status="success",
                extra={"auto_pagination": auto_pagination, "pages": result.get("pages")},
            )

        result["duration"] = round(time.time() - start, 3)
        log_manager.record_log(user_id, url, result.get("success", False),
                               time.time() - start,
                               error="" if result.get("success") else result.get("message", ""))
        return result
    except TaskCancelled as e:
        if result and result.get("_data_file"):
            try:
                os.unlink(result["_data_file"])
            except OSError:
                pass
        log_manager.record_log(user_id, url, False, time.time() - start, error=str(e))
        return {"success": False, "error": "task_cancelled", "message": str(e)}
    except RuntimeError as e:
        if result and result.get("_data_file"):
            try:
                os.unlink(result["_data_file"])
            except OSError:
                pass
        err = str(e)
        log_manager.record_log(user_id, url, False, time.time() - start, error=err)
        return {"success": False, "error": _classify_error(err), "message": err,
                "duration": round(time.time() - start, 3)}
    finally:
        if account_lock is not None:
            try:
                account_lock.release()
            except RuntimeError:
                pass
        if pagination_acquired:
            _PAGINATION_SLOTS.release()
        if proxy_acquired:
            _PROXY_SLOTS.release()


def trial_call(user_id: str, url: str, body: dict, method: str = "POST",
               account: str = "") -> dict:
    """试调：解析结果入库前的验证调用。

    与 call_api 的区别：不占配额、不记日志、不入库，只验证接口与参数是否可用。
    """
    try:
        resp_json = _do_call(user_id, url, body, method, account=account)
        success, data, total, message = parse_lx_response(resp_json)
        result = {
            "success": success,
            "data": data,
            "message": message or "success",
        }
        if total is not None:
            result["total"] = total
        if not success:
            result["error"] = "api_error"
        return result
    except RuntimeError as e:
        err = str(e)
        return {"success": False, "error": _classify_error(err), "message": err}


def mcp_call(user_id: str, lib_api: dict, arguments: dict = None, account: str = "",
             cancel_event=None, progress=None) -> dict:
    """调用接口库中的 MCP 工具（JSON-RPC / streamable-http）。

    lib_api 需包含 kind="mcp"、url=MCP服务器地址、meta={tool, auth_header, auth_value}。
    account 对 MCP 无效（MCP 使用自身的鉴权 Header），仅用于接口签名一致性。
    """
    start = time.time()
    url = lib_api.get("url", "")
    meta = lib_api.get("meta") or {}
    tool = meta.get("tool") or ""
    log_key = f"mcp://{url}#{tool}"

    ok, quota_error = quota_manager.check_and_record(user_id)
    if not ok:
        log_manager.record_log(user_id, log_key, False, time.time() - start, error=quota_error)
        return {"success": False, "error": "quota_exceeded", "message": quota_error}

    if not url or not tool:
        log_manager.record_log(user_id, log_key, False, time.time() - start, error="MCP 接口缺少 server/tool")
        return {"success": False, "error": "invalid_params",
                "message": "MCP 接口缺少 server/tool（请检查接口库 meta 配置）"}

    try:
        _check_cancel(cancel_event)
        _progress(progress, f"调用 MCP 工具 {tool}")
        from . import mcp_client
        auth_args = {
            "auth_header": meta.get("auth_header") or "",
            "auth_value": meta.get("auth_value") or "",
        }
        # 领星 MCP 是网关式服务：真实调用必须走 action {toolId, params}
        # （help/search/action/approval_status 四个网关工具）。
        # SIF 等直连 MCP 仍然直接调用工具名。
        if meta.get("server_kind") == "lingxing":
            out = mcp_client.mcp_call(
                url,
                "action",
                {"toolId": tool, "params": arguments or {}},
                **auth_args,
            )
        else:
            out = mcp_client.mcp_call(url, tool, arguments or {}, **auth_args)
        _check_cancel(cancel_event)
        data = out.get("data")
        result = {"success": True, "data": data, "message": "success", "mcp": True}
        if isinstance(data, list):
            result["total"] = len(data)

        from . import data_store
        data_store.save_data(
            user_id, log_key, arguments or {},
            data=result.get("data"),
            total=result.get("total"),
            status="success",
            extra={"kind": "mcp", "tool": tool},
        )
        log_manager.record_log(user_id, log_key, True, time.time() - start)
        return result
    except TaskCancelled as e:
        log_manager.record_log(user_id, log_key, False, time.time() - start, error=str(e))
        return {"success": False, "error": "task_cancelled", "message": str(e)}
    except RuntimeError as e:
        err = str(e)
        log_manager.record_log(user_id, log_key, False, time.time() - start, error=err)
        return {"success": False, "error": "mcp_error", "message": err}
    except Exception as e:
        err = str(e)
        log_manager.record_log(user_id, log_key, False, time.time() - start, error=err)
        return {"success": False, "error": "internal_error", "message": err}


def _open_pagination_spool():
    spool_dir = str(config.AUTO_PAGINATION_SPOOL_DIR or "").strip()
    if not spool_dir:
        spool_dir = os.path.join(config.BASE_DIR, "data", "pagination_spool")
    os.makedirs(spool_dir, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix="lx_pagination_", suffix=".json", dir=spool_dir)
    os.close(fd)
    handle = open(path, "wb")
    handle.write(b"[")
    return path, handle


def _remove_file_quiet(path):
    if not path:
        return
    try:
        os.unlink(path)
    except OSError:
        pass


def cleanup_spool_files() -> int:
    """Remove abandoned pagination spool files from an interrupted process."""
    spool_dir = str(config.AUTO_PAGINATION_SPOOL_DIR or "").strip()
    if not spool_dir:
        spool_dir = os.path.join(config.BASE_DIR, "data", "pagination_spool")
    if not os.path.isdir(spool_dir):
        return 0
    removed = 0
    for name in os.listdir(spool_dir):
        if not (name.startswith("lx_pagination_") and name.endswith(".json")):
            continue
        path = os.path.join(spool_dir, name)
        if not os.path.isfile(path):
            continue
        try:
            os.unlink(path)
            removed += 1
        except OSError:
            pass
    return removed


def _call_with_pagination(user_id: str, url: str, body: dict, method: str = "POST",
                          account: str = "", cancel_event=None, progress=None) -> dict:
    """自动翻页并增量写临时 JSON 文件，避免把全量结果长期保存在内存。"""
    body = dict(body or {})
    mode, off_key, size_key, page_key = detect_pagination(body)
    if not mode:
        # 无分页参数但要求自动翻页 → 退化为单次调用
        resp_json = _do_call(
            user_id, url, body, method, account=account,
            cancel_event=cancel_event, progress=progress,
        )
        success, data, total, message = parse_lx_response(resp_json)
        result = {"success": success, "data": data, "message": message or "success", "pages": 1}
        if total is not None:
            result["total"] = total
        return result

    page_size = body.get(size_key, config.DEFAULT_PAGE_SIZE) or config.DEFAULT_PAGE_SIZE
    total_known = None
    pages = 0
    max_pages = config.MAX_AUTO_PAGINATION_PAGES
    max_items = max(0, int(config.MAX_AUTO_PAGINATION_ITEMS))
    max_bytes = max(0, int(config.MAX_AUTO_PAGINATION_BYTES))
    item_count = 0
    spool_path = None
    spool_file = None

    try:
        spool_path, spool_file = _open_pagination_spool()
        while pages < max_pages:
            _check_cancel(cancel_event)
            _progress(progress, f"正在获取自动分页第 {pages + 1} 页")
            resp_json = _do_call(
                user_id, url, body, method, account=account,
                cancel_event=cancel_event, progress=progress,
            )
            success, items, total, message = parse_lx_response(resp_json)
            if not success:
                spool_file.close()
                spool_file = None
                _remove_file_quiet(spool_path)
                spool_path = None
                return {
                    "success": False,
                    "error": "api_error",
                    "message": message,
                    "pages": pages,
                }

            if total_known is None and total is not None:
                try:
                    total_known = int(total)
                except (TypeError, ValueError):
                    total_known = None
            if not items:
                break

            page_items = items if isinstance(items, list) else [items]
            for item in page_items:
                encoded = json.dumps(
                    item, ensure_ascii=False, separators=(",", ":")
                ).encode("utf-8")
                separator = b"," if item_count else b""
                next_items = item_count + 1
                next_bytes = spool_file.tell() + len(separator) + len(encoded) + 1
                if max_items and next_items > max_items:
                    raise PaginationLimitError(
                        f"自动分页结果超过条数上限 {max_items}"
                    )
                if max_bytes and next_bytes > max_bytes:
                    raise PaginationLimitError(
                        f"自动分页结果超过大小上限 {max_bytes // (1024 * 1024)} MB"
                    )
                if separator:
                    spool_file.write(separator)
                spool_file.write(encoded)
                item_count = next_items

            pages += 1
            if total_known is not None and item_count >= total_known:
                break
            if total_known is None and len(page_items) < int(page_size):
                break

            if mode == "offset_length":
                body[off_key] = (body.get(off_key, 0) or 0) + len(page_items)
            else:
                body[page_key] = (body.get(page_key, 1) or 1) + 1
            _wait_or_cancel(cancel_event, config.AUTO_PAGINATION_INTERVAL)

        spool_file.write(b"]")
        spool_file.flush()
        spool_size = spool_file.tell()
        spool_file.close()
        spool_file = None
        return {
            "success": True,
            "total": item_count,
            "pages": pages,
            "message": f"成功获取 {item_count} 条数据",
            "_data_file": spool_path,
            "_data_size": spool_size,
        }
    except PaginationLimitError as exc:
        if spool_file is not None:
            spool_file.close()
        _remove_file_quiet(spool_path)
        return {
            "success": False,
            "error": "pagination_limit_exceeded",
            "message": str(exc),
            "pages": pages,
        }
    except Exception:
        if spool_file is not None:
            spool_file.close()
        _remove_file_quiet(spool_path)
        raise


def _classify_error(err: str) -> str:
    if "no_lingxing_token" in err:
        return "no_lingxing_token"
    if "token_expired" in err:
        return "token_expired"
    if "quota" in err:
        return "quota_exceeded"
    if "HTTP" in err or "网络" in err:
        return "request_failed"
    return "api_error"
