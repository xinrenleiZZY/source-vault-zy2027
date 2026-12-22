# -*- coding: utf-8 -*-
"""
MCP 客户端 — JSON-RPC 2.0 / streamable-http，用于调用领星 MCP 与 SIF MCP 工具。

参考《自动补货系统需求接口及其参数.md》服务器配置：
  - LingXing-MCP: https://openmcp.lingxing.com/mcp-servers/lingxing-mcp   Header: X-Mcp-Key
  - sif-mcp:      https://mcp.sif.com/mcp                                 Header: secret-key

流程（标准 MCP streamable-http）：
  1. initialize 握手（捕获 Mcp-Session-Id，按服务器缓存复用客户端）
  2. notifications/initialized 通知（无状态服务端可能拒绝，忽略）
  3. tools/call 调用工具

响应兼容 application/json 与 text/event-stream 两种格式；
工具返回优先取 structuredContent，否则取 content 文本（JSON 则解析为对象/数组）。
"""
import json
import logging
import threading

import requests

logger = logging.getLogger(__name__)

PROTOCOL_VERSION = "2025-03-26"
DEFAULT_TIMEOUT = 120
USER_AGENT = "LingXing-API-Proxy/1.0"

_sessions = {}
_sessions_lock = threading.Lock()
_seq = [0]


def _next_id() -> str:
    with _sessions_lock:
        _seq[0] += 1
        return str(_seq[0])


class _Session:
    __slots__ = ("server", "auth_header", "auth_value", "session_id", "ready")

    def __init__(self, server, auth_header, auth_value):
        self.server = server
        self.auth_header = auth_header
        self.auth_value = auth_value
        self.session_id = None
        self.ready = False


def _get_session(server, auth_header, auth_value):
    with _sessions_lock:
        sess = _sessions.get(server)
        if sess is None:
            sess = _Session(server, auth_header, auth_value)
            _sessions[server] = sess
        return sess


def _reset_session(sess):
    sess.session_id = None
    sess.ready = False


def _post(sess, payload, timeout):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "User-Agent": USER_AGENT,
    }
    if sess.auth_header and sess.auth_value:
        headers[sess.auth_header] = sess.auth_value
    if sess.session_id:
        headers["Mcp-Session-Id"] = sess.session_id
    resp = requests.post(sess.server, json=payload, headers=headers,
                         timeout=timeout or DEFAULT_TIMEOUT)
    resp.raise_for_status()
    sid = resp.headers.get("Mcp-Session-Id")
    if sid:
        sess.session_id = sid
    ctype = resp.headers.get("Content-Type", "")
    text = resp.text or ""
    if "text/event-stream" in ctype:
        return _parse_sse(text)
    try:
        return resp.json()
    except ValueError:
        return _parse_sse(text)


def _parse_sse(text):
    """解析 text/event-stream：取所有 data: 行合并后按 JSON 解析。"""
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            lines.append(line[len("data:"):].strip())
    if not lines:
        raise RuntimeError(f"MCP 响应非 JSON/SSE: {text[:200]}")
    raw = "\n".join(lines)
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {"jsonrpc": "2.0", "result": {"content": [{"type": "text", "text": raw}]}}


def _check_error(resp):
    if not isinstance(resp, dict):
        raise RuntimeError(f"MCP 响应格式异常: {str(resp)[:200]}")
    err = resp.get("error")
    if err:
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise RuntimeError(f"MCP 错误: {msg or err}")


def _ensure_initialized(sess, timeout):
    if sess.ready:
        return
    payload = {
        "jsonrpc": "2.0",
        "id": _next_id(),
        "method": "initialize",
        "params": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "lingxing-api-proxy", "version": "1.0"},
        },
    }
    resp = _post(sess, payload, timeout)
    _check_error(resp)
    sess.ready = True
    # initialized 通知（无状态服务端会忽略/拒绝，忽略失败）
    try:
        _post(sess, {"jsonrpc": "2.0", "method": "notifications/initialized"}, timeout)
    except Exception as e:
        logger.debug(f"MCP initialized 通知失败(忽略): {e}")


def _extract_text(result):
    chunks = []
    for item in result.get("content") or []:
        if isinstance(item, dict):
            text = item.get("text")
            if text is not None:
                chunks.append(str(text))
    return "\n".join(chunks)


def _decode(text):
    if not text:
        return None
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text


def _session_error(e):
    msg = str(e).lower()
    return any(k in msg for k in ("session", "会话", "invalid", "过期", "expired"))


def mcp_call(server, tool, arguments=None, auth_header="", auth_value="", timeout=None):
    """调用 MCP 工具，返回 {"data": ..., "raw": ..., "text": ...}。

    - data: 优先 structuredContent；否则 content 文本（若是 JSON 则解析为对象/数组）
    - raw: 原始 result
    - text: 原始文本内容
    会话异常时自动重置会话重试一次。
    """
    if not server or not tool:
        raise ValueError("MCP server 与 tool 必填")
    sess = _get_session(server, auth_header, auth_value)
    last_err = None
    for attempt in (1, 2):
        try:
            _ensure_initialized(sess, timeout)
            payload = {
                "jsonrpc": "2.0",
                "id": _next_id(),
                "method": "tools/call",
                "params": {"name": tool, "arguments": arguments or {}},
            }
            resp = _post(sess, payload, timeout)
            _check_error(resp)
            result = resp.get("result") or {}
            if result.get("isError"):
                raise RuntimeError(f"MCP 工具 {tool} 执行失败: {_extract_text(result) or result}")
            structured = result.get("structuredContent")
            if structured is not None:
                return {"data": structured, "raw": result}
            text = _extract_text(result)
            return {"data": _decode(text), "raw": result, "text": text}
        except (requests.RequestException, RuntimeError) as e:
            last_err = e
            if attempt == 1 and _session_error(e):
                logger.warning(f"MCP 会话异常，重置会话重试: {server}#{tool}: {e}")
                _reset_session(sess)
                continue
            break
    raise RuntimeError(f"MCP 调用失败 {server}#{tool}: {last_err}")
