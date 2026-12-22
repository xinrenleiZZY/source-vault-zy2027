"""表格读写接口（ACL：飞书表格 JSON → 领域对象 / 二维值矩阵）。

注意：列位置一律由调用方**按表头文本**算好（见 `models.ColumnPlan`），
本层只负责"给定 A1 区间读 / 写"，不猜任何业务列。
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from exceptions import FeishuError, SheetReadError, SheetWriteError
from models import SheetMeta

from .base import FeishuClient

META_PATH = "/sheets/v3/spreadsheets/{token}/sheets/query"
VALUES_PATH = "/sheets/v2/spreadsheets/{token}/values/{cell_range}"
BATCH_UPDATE_PATH = "/sheets/v2/spreadsheets/{token}/values_batch_update"


class SheetClient:
    """某个 spreadsheet 的读写客户端。

    Attributes:
        token: spreadsheet token。
    """

    def __init__(
        self, base: FeishuClient, spreadsheet_token: str, logger: logging.Logger
    ) -> None:
        self._base = base
        self._log = logger
        self.token = spreadsheet_token

    def list_sheets(self) -> list[SheetMeta]:
        """列出全部页签（含行数 / 列数）。

        Returns:
            页签元信息列表。

        Raises:
            FeishuError: 接口失败。
        """
        data = self._base.get(META_PATH.format(token=self.token))
        metas = []
        for item in data.get("sheets") or []:
            grid = item.get("grid_properties") or {}
            metas.append(
                SheetMeta(
                    sheet_id=str(item.get("sheet_id", "")),
                    title=str(item.get("title") or ""),
                    row_count=int(grid.get("row_count") or 0),
                    column_count=int(grid.get("column_count") or 0),
                )
            )
        return metas

    def read(self, sheet_id: str, a1: str) -> list[list[Any]]:
        """读一段区域的文本值。

        Args:
            sheet_id: 页签 ID。
            a1: A1 记法区域（如 `A1:AZ200`，不含页签前缀）。

        Returns:
            二维值数组；空区域返回空列表。

        Raises:
            SheetReadError: 读表失败。
        """
        try:
            data = self._base.get(
                VALUES_PATH.format(token=self.token, cell_range=f"{sheet_id}!{a1}"),
                {"valueRenderOption": "ToString", "dateTimeRenderOption": "FormattedString"},
            )
        except FeishuError as exc:
            raise SheetReadError(f"读取 {sheet_id}!{a1} 失败：{exc}") from exc
        return (data.get("valueRange") or {}).get("values") or []

    def write(self, cell_range: str, values: list[list[Any]]) -> None:
        """批量写一段区域（一次请求提交，避免半成品状态）。

        Args:
            cell_range: 含页签前缀的 A1 区间（如 `PTLscI!A6:N9`）。
            values: 与区间同形的二维值。

        Raises:
            SheetWriteError: 写入失败。
        """
        try:
            self._base.post(
                BATCH_UPDATE_PATH.format(token=self.token),
                {"valueRanges": [{"range": cell_range, "values": values}]},
            )
        except FeishuError as exc:
            raise SheetWriteError(f"写入 {cell_range} 失败：{exc}") from exc
        self._log.info("已写入 %s（%d 行）", cell_range, len(values))

    def write_ranges(self, ranges: Sequence[tuple[str, list[list[Any]]]]) -> None:
        """一次提交**多个不连续区间**的写入。

        用于「同一列上零散若干单元格」这类改写：调用方先把相邻行合并成若干区间，
        再由本方法一次请求提交，避免逐格发请求。

        Args:
            ranges: `[(含页签前缀的 A1 区间, 与该区间同形的二维值)]`；空列表直接返回。

        Raises:
            SheetWriteError: 写入失败。
        """
        if not ranges:
            return
        try:
            self._base.post(
                BATCH_UPDATE_PATH.format(token=self.token),
                {
                    "valueRanges": [
                        {"range": cell_range, "values": values}
                        for cell_range, values in ranges
                    ]
                },
            )
        except FeishuError as exc:
            raise SheetWriteError(f"写入 {len(ranges)} 个区间失败：{exc}") from exc
        self._log.info(
            "已写入 %d 个区间：%s",
            len(ranges),
            "、".join(cell_range for cell_range, _ in ranges),
        )
