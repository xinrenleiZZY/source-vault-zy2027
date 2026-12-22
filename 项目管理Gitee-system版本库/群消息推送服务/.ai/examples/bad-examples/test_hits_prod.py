"""反例：测试直连生产库 / 真实外部系统（违反 TS-2 / N-5）。

真实事件：某自动化项目单测直接使用项目 .env 里的 DATABASE_URL（生产 PostgreSQL），
运行 pytest 时对生产库发起真实查询（products、calculation_results 等表）。
后果：① 结果随生产数据波动，同一用例今天红明天绿；② 存在误写生产数据的风险。
该项目 95 个用例中的 6 个失败里，就有 1 个属于"数据依赖型"失败，无法判断是被测代码的问题。
"""
from __future__ import annotations

import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


def db_url() -> str:
    """❌ 直接读环境里的生产连接串：无测试库、无兜底。"""
    return os.environ["DATABASE_URL"]


@pytest.mark.asyncio
async def test_operator_filter() -> None:
    """❌ 断言依赖生产库当前数据：换个时间跑就红。"""
    engine = create_async_engine(db_url())
    async with engine.connect() as conn:
        rows = (await conn.execute(text("SELECT count(*) FROM products WHERE status = true"))).scalar()
    assert rows > 0


@pytest.mark.asyncio
async def test_write_side_effect() -> None:
    """❌ 更危险：测试会写生产数据（本例靠 rollback 兜住，但不是所有用例都有事务保护）。"""
    engine = create_async_engine(db_url())
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE products SET remark = 'test' WHERE asin = :a"), {"a": "B0TEST0001"})


# 正确做法：
# 1) conftest.py 提供独立测试库（testcontainers / 专用 schema / sqlite 内存库）；
# 2) 事务级 fixture：每个用例包在事务里，结束 rollback，绝不触碰生产；
# 3) 外部账号与 HTTP 一律用假服务或录制回放，禁止真实凭据；
# 4) 断言面向被测逻辑的输入输出，而不是"生产库里现在有多少行"；
# 5) CI 的测试环境变量与生产完全隔离，测试必须能离线运行。
