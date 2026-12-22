"""飞书开放平台基础客户端。

职责（ACL 的下半截）：
- `tenant_access_token` 进程内缓存与续期；
- 网络重试（tenacity 指数退避）；
- 把飞书业务码与 HTTP 错误翻译成**领域异常**，上层不感知 `requests`。
"""

from __future__ import annotations

import logging
import time
from typing import Any

import requests
from exceptions import FeishuAuthError, FeishuError, FeishuPermissionError
from tenacity import (
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

OPEN_API_BASE = "https://open.feishu.cn/open-apis"
TOKEN_PATH = "/auth/v3/tenant_access_token/internal"
DEFAULT_PAGE_SIZE = 100

# 常见的「权限不足 / 未加协作者」业务码，单独映射便于给出可操作提示
PERMISSION_CODES = frozenset({99991663, 99991661, 99991664, 99991672})


def _http_error(method: str, path: str, response: requests.Response) -> FeishuError:
    """把 HTTP 4xx/5xx 翻成领域异常（**不能**让 `requests.HTTPError` 冒到上层）。

    飞书在 4xx 时通常也带 JSON 正文（`code` / `msg`）；拿不到就退回截断的原文。
    以前用 `raise_for_status()`，异常既绕过领域异常体系（消息发送失败无法写日志），
    又因为是 `RequestException` 而被 tenacity 无意义地重试多次。

    Args:
        method: HTTP 方法。
        path: 接口路径。
        response: 失败响应。

    Returns:
        待抛出的领域异常。
    """
    try:
        body = response.json()
    except ValueError:
        body = {}
    detail = (
        f"code={body.get('code')} msg={body.get('msg')}"
        if body
        else (response.text or "").strip()[:200]
    )
    return FeishuError(f"{method} {path} HTTP {response.status_code}：{detail}")


class FeishuClient:
    """飞书接口的统一出口。

    Attributes:
        app_id: 应用 ID。
        logger: 日志器（禁止打印 token）。
    """

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        logger: logging.Logger,
        *,
        timeout: float = 15.0,
        attempts: int = 3,
        wait_min: float = 1.0,
        wait_max: float = 8.0,
        token_margin: int = 300,
    ) -> None:
        self.app_id = app_id
        self.logger = logger
        self._secret = app_secret
        self._timeout = timeout
        self._token_margin = token_margin
        self._session = requests.Session()
        self._token = ""
        self._expire_at = 0.0
        self._retry = Retrying(
            stop=stop_after_attempt(attempts),
            wait=wait_exponential(multiplier=wait_min, max=wait_max),
            retry=retry_if_exception_type(requests.RequestException),
            reraise=True,
        )

    # ── token ──
    def token(self) -> str:
        """取 tenant_access_token（缓存，提前续期）。

        Returns:
            有效 token。

        Raises:
            FeishuAuthError: 应用凭证无效。
        """
        if self._token and time.monotonic() < self._expire_at:
            return self._token
        body = self._send(
            "POST",
            TOKEN_PATH,
            payload={"app_id": self.app_id, "app_secret": self._secret},
            authorized=False,
        )
        if body.get("code") != 0:
            raise FeishuAuthError(
                f"获取 token 失败：code={body.get('code')} msg={body.get('msg')}"
                "（检查 FEISHU_APP_ID / FEISHU_APP_SECRET）"
            )
        self._token = body["tenant_access_token"]
        expire = int(body.get("expire", 7200))
        self._expire_at = time.monotonic() + max(expire - self._token_margin, 60)
        self.logger.info("已获取 tenant_access_token（%s 秒后过期）", expire)
        return self._token

    # ── 通用请求 ──
    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """GET 并断言业务码为 0。

        Args:
            path: 以 `/` 开头的接口路径。
            params: 查询参数。

        Returns:
            响应体 `data` 段。

        Raises:
            FeishuError: 业务码非 0。
        """
        return self._data("GET", path, params=params)

    def post(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """POST 并断言业务码为 0。

        Args:
            path: 接口路径。
            payload: 请求体。
            params: 查询参数。

        Returns:
            响应体 `data` 段。

        Raises:
            FeishuError: 业务码非 0。
        """
        return self._data("POST", path, params=params, payload=payload)

    def page(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """翻页拉全量列表。

        Args:
            path: 列表接口路径。
            params: 附加查询参数（自动补 `page_size`）。

        Returns:
            所有分页 `items` 的拼接。
        """
        items: list[dict[str, Any]] = []
        query = dict(params or {})
        query["page_size"] = DEFAULT_PAGE_SIZE
        while True:
            data = self.get(path, query)
            items.extend(data.get("items") or [])
            if not data.get("has_more") or not data.get("page_token"):
                return items
            query["page_token"] = data["page_token"]

    # ── 内部 ──
    def _data(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """请求并校验业务码，返回 data 段。"""
        body = self._send(method, path, params=params, payload=payload)
        code = body.get("code", 0)
        if code == 0:
            return body.get("data") or {}
        message = f"{method} {path} 失败：code={code} msg={body.get('msg')}"
        if code in PERMISSION_CODES:
            raise FeishuPermissionError(
                f"{message}（应用未开通权限范围 / 未加为表格协作者 / 机器人不在群内）"
            )
        raise FeishuError(message)

    def _send(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
        authorized: bool = True,
    ) -> dict[str, Any]:
        """带重试的底层请求，返回响应 JSON。"""
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if authorized:
            headers["Authorization"] = f"Bearer {self.token()}"
        url = OPEN_API_BASE + path

        def _do() -> dict[str, Any]:
            response = self._session.request(
                method, url, params=params, json=payload, headers=headers,
                timeout=self._timeout,
            )
            if response.status_code >= 400:
                raise _http_error(method, path, response)
            return response.json()

        return self._retry(_do)
