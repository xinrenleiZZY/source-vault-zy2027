"""飞书开放平台多维表格客户端。

只依赖标准库，便于在现有 Windows 单机部署中直接运行。日志与异常不会输出
App Secret、Bearer Token 或完整上游响应。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.exceptions import UpstreamFailedError, UpstreamRejectedError
from app.logging_setup import get_logger
from app.models.entities import BitableField, BitableRecord

logger = get_logger("logistics.feishu")

FEISHU_BASE_URL = "https://open.feishu.cn/open-apis"
_RETRYABLE_HTTP = {408, 429, 500, 502, 503, 504}


@dataclass(frozen=True)
class BitableSnapshot:
    fields: list[BitableField]
    records: list[BitableRecord]


@dataclass(frozen=True)
class FeishuClientConfig:
    app_id: str
    app_secret: str
    app_token: str
    table_id: str
    view_id: str = ""
    page_size: int = 500
    timeout_seconds: int = 30
    transport: Callable[[urllib.request.Request, float], Any] | None = None


def _urlopen(request: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.urlopen(request, timeout=timeout)


class FeishuBitableClient:
    def __init__(self, config: FeishuClientConfig) -> None:
        self._config = config
        self._transport = config.transport or _urlopen

    def fetch_snapshot(self) -> BitableSnapshot:
        token = self._tenant_token()
        fields = self._fetch_fields(token)
        records = self._fetch_records(token)
        logger.info(
            "飞书成本表读取完成：字段=%d 记录=%d table_id=%s",
            len(fields),
            len(records),
            self._config.table_id,
        )
        return BitableSnapshot(fields=fields, records=records)

    def _tenant_token(self) -> str:
        payload = json.dumps(
            {"app_id": self._config.app_id, "app_secret": self._config.app_secret},
            ensure_ascii=False,
        ).encode("utf-8")
        result = self._request_json(
            "POST",
            f"{FEISHU_BASE_URL}/auth/v3/tenant_access_token/internal",
            payload=payload,
        )
        token = str(result.get("tenant_access_token") or "").strip()
        if not token:
            raise UpstreamRejectedError("飞书鉴权成功响应中缺少 tenant_access_token")
        return token

    def _fetch_fields(self, token: str) -> list[BitableField]:
        items: list[dict[str, Any]] = []
        page_token = ""
        while True:
            query = {"page_size": str(self._config.page_size)}
            if page_token:
                query["page_token"] = page_token
            url = (
                f"{FEISHU_BASE_URL}/bitable/v1/apps/{self._config.app_token}/tables/"
                f"{self._config.table_id}/fields?{urllib.parse.urlencode(query)}"
            )
            result = self._request_json("GET", url, token=token)
            data = self._result_data(result)
            items.extend(item for item in data.get("items", []) if isinstance(item, dict))
            page_token = str(data.get("page_token") or "")
            if not data.get("has_more") or not page_token:
                break

        fields: list[BitableField] = []
        for position, item in enumerate(items):
            name = str(item.get("field_name") or "").strip()
            if not name:
                continue
            prop = item.get("property")
            fields.append(
                BitableField(
                    field_name=name,
                    field_type=int(item.get("type") or 0),
                    ui_type=str(item.get("ui_type") or ""),
                    property=prop if isinstance(prop, dict) else {},
                    field_order=position,
                )
            )
        if not fields:
            raise UpstreamRejectedError("飞书成本表没有可用字段")
        return fields

    def _fetch_records(self, token: str) -> list[BitableRecord]:
        items: list[dict[str, Any]] = []
        page_token = ""
        while True:
            query: dict[str, str] = {"page_size": str(self._config.page_size)}
            if self._config.view_id:
                query["view_id"] = self._config.view_id
            if page_token:
                query["page_token"] = page_token
            url = (
                f"{FEISHU_BASE_URL}/bitable/v1/apps/{self._config.app_token}/tables/"
                f"{self._config.table_id}/records?{urllib.parse.urlencode(query)}"
            )
            result = self._request_json("GET", url, token=token)
            data = self._result_data(result)
            items.extend(item for item in data.get("items", []) if isinstance(item, dict))
            page_token = str(data.get("page_token") or "")
            if not data.get("has_more") or not page_token:
                break

        records: list[BitableRecord] = []
        for item in items:
            record_id = str(item.get("record_id") or item.get("id") or "").strip()
            fields = item.get("fields")
            if not record_id or not isinstance(fields, dict):
                logger.warning("跳过缺少 record_id 或 fields 的飞书记录")
                continue
            records.append(
                BitableRecord(record_id=record_id, fields=dict(fields), raw=dict(item))
            )
        return records

    def _request_json(
        self,
        method: str,
        url: str,
        *,
        token: str = "",
        payload: bytes | None = None,
    ) -> dict[str, Any]:
        headers = {
            "Accept": "application/json",
            "User-Agent": "logistics-realtime-feishu-sync/1.0",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json; charset=utf-8"
        if token:
            headers["Authorization"] = f"Bearer {token}"

        last_error = ""
        for attempt in range(3):
            request = urllib.request.Request(url, data=payload, method=method, headers=headers)
            try:
                with self._transport(request, self._config.timeout_seconds) as response:
                    raw = response.read()
                parsed = json.loads(raw.decode("utf-8"))
                if not isinstance(parsed, dict):
                    raise UpstreamFailedError("飞书接口返回了非对象 JSON")
                code = int(parsed.get("code") or 0)
                if code != 0:
                    message = str(parsed.get("msg") or "飞书接口拒绝请求")
                    raise UpstreamRejectedError(f"飞书接口错误（{code}）：{message}")
                return parsed
            except urllib.error.HTTPError as exc:
                last_error = f"HTTP {exc.code}"
                if exc.code not in _RETRYABLE_HTTP or attempt == 2:
                    raise (
                        UpstreamRejectedError(f"飞书接口拒绝请求（HTTP {exc.code}）")
                        if exc.code < 500
                        else UpstreamFailedError(f"飞书接口持续不可用（HTTP {exc.code}）")
                    ) from None
            except (TimeoutError, urllib.error.URLError, OSError) as exc:
                last_error = exc.__class__.__name__
                if attempt == 2:
                    raise UpstreamFailedError(
                        f"连接飞书接口失败（{last_error}），已重试 3 次"
                    ) from None
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise UpstreamFailedError("飞书接口返回了无法解析的 JSON") from exc

            delay = min(1.5 * (2**attempt), 6.0)
            logger.warning(
                "飞书接口请求失败，%.1f 秒后重试（%d/3）：%s",
                delay,
                attempt + 1,
                last_error,
            )
            time.sleep(delay)
        raise UpstreamFailedError("连接飞书接口失败")

    @staticmethod
    def _result_data(result: dict[str, Any]) -> dict[str, Any]:
        data = result.get("data")
        if not isinstance(data, dict):
            raise UpstreamFailedError("飞书接口响应缺少 data")
        return data


__all__ = ["BitableSnapshot", "FeishuBitableClient", "FeishuClientConfig"]
