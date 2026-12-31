"""读新品分配表（飞书多维表格）：全量分页拉记录 → `AssignRecord`。

坑（2026-12-29 实测）：
- `records/search` 的 `page_token` 必须放 **query 参数**，放 body 会反复返回同一页（死循环）。
- 一页最多 500 条，总条数看 `total`；视图顺序由 body 里的 `view_id` 决定。
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import parse_qs, urlparse

from automation_portal_common.errors import FeishuError

from ..models.name_check import AssignRecord

__all__ = ["AssignTableReader", "parse_assign_link"]

_BASE_RE = re.compile(r"/base/([A-Za-z0-9]+)")
_SEARCH_PATH = "bitable/v1/apps/%s/tables/%s/records/search"


def parse_assign_link(url: str) -> tuple[str, str, str]:
    """从多维表格链接里取 `(app_token, table_id, view_id)`。

    Args:
        url: 形如 `https://<租户>.feishu.cn/base/<app>?table=tbl…&view=vew…`。

    Returns:
        `(app_token, table_id, view_id)`；没带 view 时 view_id 为空串。

    Raises:
        ValueError: 链接里缺 app_token 或 table。
    """
    text = str(url or "").strip()
    match = _BASE_RE.search(text)
    app_token = match.group(1) if match else ""
    query = parse_qs(urlparse(text).query)
    table_id = (query.get("table") or [""])[0]
    view_id = (query.get("view") or [""])[0]
    if not app_token or not table_id:
        raise ValueError(f"新品分配表链接缺少 app_token / table：{url!r}")
    return app_token, table_id, view_id


def _text(value: Any) -> str:
    """多维表格字段值（文本 / 多选 / 富文本数组）→ 去空白字符串。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, Mapping):
        return str(value.get("text") or value.get("name") or "").strip()
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return "".join(_text(item) for item in value).strip()
    return str(value).strip()


class AssignTableReader:
    """新品分配表读取器（只读，不写表）。"""

    def __init__(self, api: Any, *, logger: Any = None) -> None:
        """初始化。

        Args:
            api: `FeishuApiClient`（提供 `post(path, params=, body=)`）。
            logger: 日志器；None 时不记。
        """
        self._api = api
        self._log = logger

    def records(
        self, url: str, *, name_field: str = "新品品名", dev_field: str = "开发"
    ) -> tuple[AssignRecord, ...]:
        """读全表并转成 `AssignRecord`（序号 1 基，按视图顺序）。

        Args:
            url: 多维表格链接（含 `table=`，可选 `view=`）。
            name_field: 品名字段名。
            dev_field: 开发人员字段名。

        Returns:
            记录元组；品名为空的记录也会返回（上层按序号 / 空品名过滤）。

        Raises:
            FeishuError: 飞书接口失败（已记日志）。
        """
        app_token, table_id, view_id = parse_assign_link(url)
        path = _SEARCH_PATH % (app_token, table_id)
        body: dict[str, Any] = {"view_id": view_id} if view_id else {}
        out: list[AssignRecord] = []
        token = ""
        try:
            while True:
                params = {"page_token": token} if token else None
                data = self._api.post(path, params=params, body=body)
                for item in data.get("items") or ():
                    record_id = str(item.get("record_id") or "").strip()
                    if not record_id:
                        continue
                    fields = item.get("fields") or {}
                    out.append(
                        AssignRecord(
                            record_id=record_id,
                            index=len(out) + 1,
                            product_name=_text(fields.get(name_field)),
                            developer=_text(fields.get(dev_field)),
                        )
                    )
                token = str(data.get("page_token") or "")
                if not data.get("has_more") or not token:
                    break
        except FeishuError as exc:
            if self._log is not None:
                self._log.error(f"读新品分配表失败：{exc}", exc_info=True)
            raise
        return tuple(out)
