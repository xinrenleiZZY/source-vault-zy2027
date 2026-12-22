# -*- coding: utf-8 -*-
"""导出中心新增的 5 个列表面导出来源（2026-10-16）

- 纯函数：字段解析 load_keys / 单元格格式化 cell_value
- 集成（真实库）：5 个来源各生成一次 CSV，校验状态/表头/行数，跑完清理工单与文件
  （CI 用 -m "not integration" 跳过）
"""

import asyncio
import csv
import os

import pytest

from app.services import export_sources as es


# ────────────────────────── 纯函数 ──────────────────────────


def test_load_keys_order_dedup_and_whitelist():
    labels = {"b": "B", "a": "A", "c": "C"}
    # 按标签表顺序重排（b 在前）+ 去重 + 过滤非法字段
    assert es.load_keys(["c", "b", "c", "zzz"], labels) == ["b", "c"]
    assert es.load_keys("a,b", labels) == ["b", "a"]
    # 空/无效 → 全部字段（导出不做空表）
    assert es.load_keys(None, labels) == ["b", "a", "c"]
    assert es.load_keys(["zzz"], labels) == ["b", "a", "c"]


def test_cell_value_formatting():
    assert es.cell_value({"x": None}, "x") == ""
    assert es.cell_value({"x": True}, "x") == "是"
    assert es.cell_value({"x": False}, "x") == "否"
    assert es.cell_value({"calc_date": "2026-10-16"}, "calc_date") == "2026-10-16"
    assert es.cell_value({"updated_at": "2026-10-16 09:12:33"}, "updated_at") == "2026-10-16 09:12:33"
    assert es.cell_value({"n": 3}, "n") == 3


def test_all_sources_registered_with_fields():
    assert set(es.SOURCES) == {
        "semantic_classifications", "category_semantics", "asin_list",
        "category_leadtimes", "inventory_health",
    }
    for name, spec in es.SOURCES.items():
        assert spec.fields, f"{name} 字段表为空"
        assert all(isinstance(v, str) and v for v in spec.fields.values())


def test_frontend_column_keys_are_exportable():
    """前端各页面的列 key 必须都能在后端字段表里找到，否则导出时会静默丢列"""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "web" / "src" / "app"
    cases = {
        "semantic-classifications": "semantic_classifications",
        "category-semantics": "category_semantics",
        "asin-list": "asin_list",
        "category-leadtimes": "category_leadtimes",
        "inventory": "inventory_health",
    }
    for page, source in cases.items():
        src = (root / page / "page.tsx").read_text(encoding="utf-8")
        # 只看 COLUMNS 定义块，避免把 TABS 之类的 { key: ... } 也算进来
        block = re.search(r"const COLUMNS[^=]*=\s*\[(.*?)\n\];", src, re.S)
        assert block, f"{page} 未找到 COLUMNS 定义"
        keys = re.findall(r'key:\s*"([^"]+)"', block.group(1))
        assert keys, f"{page} 未解析到列定义"
        labels = es.SOURCES[source].fields
        unknown = [k for k in keys if k not in labels]
        assert not unknown, f"{page} 的列 {unknown} 不在后端 {source} 字段表里（导出会丢列）"


# ────────────────────────── 集成（真实库） ──────────────────────────


@pytest.mark.integration
def test_all_sources_generate_csv():
    from app.database import async_session_factory
    from app.services import export_center

    cases = [
        ("semantic_classifications", {}, 4),
        ("category_semantics", {"only_lantern": True}, 10),
        ("asin_list", {"tab": "available"}, 8),
        ("category_leadtimes", {}, 7),
        ("inventory_health", {"urgency": "危险"}, 17),
    ]
    created: list[str] = []
    files: list[str] = []

    async def _run():
        try:
            for source, params, expect_cols in cases:
                async with async_session_factory() as session:
                    job = await export_center.create_job(
                        session, source=source, params=params, fields=None,
                        summary=f"测试 {source}", source_path="/pytest",
                    )
                job_id = job["job_id"] if isinstance(job, dict) else job.job_id
                created.append(job_id)
                await export_center._run(job_id)
                async with async_session_factory() as session:
                    row = await export_center.get_job(session, job_id)
                status = row["status"] if isinstance(row, dict) else row.status
                path = row["file_path"] if isinstance(row, dict) else row.file_path
                assert status == "done", f"{source} 生成失败：{row}"
                files.append(path)
                with open(path, encoding="utf-8-sig", newline="") as f:
                    rows = list(csv.reader(f))
                assert len(rows[0]) == expect_cols, f"{source} 列数不符：{rows[0]}"
                assert rows[0] == list(es.SOURCES[source].fields.values()), f"{source} 表头顺序不符"
        finally:
            # 清理工单与落盘文件
            async with async_session_factory() as session:
                for job_id in created:
                    await export_center.delete_job(session, job_id)

    asyncio.run(_run())
    for path in files:
        if path and os.path.exists(path):
            os.remove(path)
