"""正例：领域异常 + 错误码 + 边界捕获 + 重试 + 区分"空"与"故障"（CR-5 / N-2 / N-7 / TS-4）。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import requests
from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    """错误码是对外契约的一部分。"""

    UPSTREAM_ERROR = "UPSTREAM_ERROR"
    UPSTREAM_AUTH = "UPSTREAM_AUTH"
    DATA_SHAPE_ERROR = "DATA_SHAPE_ERROR"


class ProjectError(Exception):
    """领域异常基类。"""

    code: ErrorCode = ErrorCode.UPSTREAM_ERROR

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class UpstreamError(ProjectError):
    """上游接口失败。"""


class UpstreamAuthError(ProjectError):
    """上游鉴权失败。"""

    code = ErrorCode.UPSTREAM_AUTH


class DataShapeError(ProjectError):
    """上游返回结构与预期不符——必须显式失败，不能当空数据。"""

    code = ErrorCode.DATA_SHAPE_ERROR


@dataclass(frozen=True)
class Page:
    """一页数据；total 用 int | None 表达"未知"，与"0 条"区分。"""

    products: tuple[dict[str, Any], ...]
    total: int | None


class ErpClient:
    """边界层：捕获第三方异常 → 转领域异常；只在可重试错误上重试。"""

    def __init__(self, base_url: str, timeout: float = 30.0, max_attempts: int = 3) -> None:
        self._base_url = base_url
        self._timeout = timeout
        self._session = requests.Session()
        self._retrying = Retrying(
            stop=stop_after_attempt(max_attempts),
            wait=wait_exponential(multiplier=0.5, max=8),
            retry=retry_if_exception(lambda exc: isinstance(exc, ProjectError) and exc.retryable),
            reraise=True,   # 重试耗尽后抛出真实异常，不吞
        )

    def fetch_page(self, offset: int, length: int) -> Page:
        try:
            return self._retrying(self._fetch_once, offset, length)
        except ProjectError:
            raise
        except Exception as exc:            # 兜底转换，随后立刻抛出，不静默
            logger.error("未预期的上游异常 offset=%s", offset, exc_info=True)
            raise UpstreamError(f"未知上游异常: {exc}") from exc

    # ── 单次请求（内部）───────────────────────────────────────────────
    def _fetch_once(self, offset: int, length: int) -> Page:
        try:
            response = self._session.post(
                f"{self._base_url}/api/product/lists",
                json={"offset": offset, "length": length},
                timeout=self._timeout,       # 必须设超时
            )
        except requests.Timeout as exc:
            raise UpstreamError(f"请求超时: {exc}", retryable=True) from exc
        except requests.ConnectionError as exc:
            raise UpstreamError(f"连接失败: {exc}", retryable=True) from exc

        if response.status_code in (401, 403):
            raise UpstreamAuthError(f"鉴权失败 HTTP {response.status_code}") from None
        if response.status_code >= 500:
            raise UpstreamError(f"上游 5xx: {response.status_code}", retryable=True)
        if response.status_code >= 400:
            raise UpstreamError(f"上游 4xx: {response.status_code}")   # 不可重试

        body = response.json()
        node = body.get("data")
        if not isinstance(node, dict):
            raise DataShapeError(f"响应缺少 data 对象，实际 keys={list(body)[:5]}")
        if "total" not in node:
            # 关键：total 缺失不等于 0；交给调用方决定"按页翻到底"还是报错
            logger.warning("上游未返回 total，按未知处理（将翻到底页）")
        raw_list = node.get("list")
        if not isinstance(raw_list, list):
            raise DataShapeError(f"list 字段不是数组: {type(raw_list).__name__}")
        return Page(products=tuple(raw_list), total=int(node["total"]) if "total" in node else None)


def paginate(client: ErpClient, page_size: int = 100, max_pages: int = 500) -> list[dict[str, Any]]:
    """翻页：total 未知时翻到空页为止；绝不因 total 缺失而静默返回空结果。"""
    collected: list[dict[str, Any]] = []
    offset = 0
    for _ in range(max_pages):
        page = client.fetch_page(offset, page_size)
        if not page.products:
            return collected
        collected.extend(page.products)
        offset += len(page.products)
        if page.total is not None and offset >= page.total:
            return collected
    logger.warning("达到翻页上限 %s，可能存在未采集数据", max_pages)
    return collected
