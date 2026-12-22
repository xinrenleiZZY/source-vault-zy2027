"""反例：静默空结果 —— 上游字段缺失被当作 0，程序报成功并写入 0 行（违反 CR-5 / N-7 / TS-4）。

真实缺陷形态：某采集工具解析上游 total 时用 `int(value or 0)`；上游一旦改字段名，
翻页逻辑在第一页就 return，最终"success=true、写入 0 行、无任何告警"。
这是数据管道里最危险的一类问题：不报错，但数据全丢。
"""
from __future__ import annotations

from typing import Any


def parse_total(body: dict[str, Any]) -> int:
    """❌ total 缺失 → 0：把"不知道"当成"没有数据"。"""
    return int(body.get("total") or 0)


def parse_page(body: dict[str, Any]) -> tuple[list[dict], int]:
    """❌ 结构不符时返回空值对象，而不是报错。"""
    node = body.get("data")
    if not isinstance(node, dict):
        return [], 0
    return node.get("list") or [], parse_total(node)


def collect_all(client: "FakeClient", page_size: int = 100) -> list[dict]:
    """❌ total<=0 直接结束：字段改名后立即返回空结果。"""
    collected: list[dict] = []
    offset = 0
    for _ in range(200):
        page, total = client.fetch_page(offset, page_size)
        if total <= 0 or not page:
            return collected
        collected.extend(page)
        offset += page_size
        if offset >= total:
            return collected
    return collected


class FakeClient:
    """模拟"上游把 total 改名成 count"的情形。"""

    def fetch_page(self, offset: int, length: int) -> tuple[list[dict], int]:
        raw = {"code": 0, "data": {"list": [{"id": "B0TEST0001"}], "count": 500}}
        return parse_page(raw)


def run() -> None:
    rows = collect_all(FakeClient())
    print(f"采集完成：success=True，写入 {len(rows)} 行")


# 正确做法：
# 1) 用 "total: int | None" 表达"未知"，与 0 区分；
# 2) 未知时翻到空页为止，而不是立即返回；
# 3) 结构不符（缺 data/list、类型错）必须抛领域异常并在日志给出实际 keys；
# 4) 契约测试：把 fixture 字段改名 → 测试必须变红；
# 5) 查询窗口内本应有数据却产出 0 行时必须告警，而不是静默成功。
