"""领星MCP旧直调下线与月度回填停用测试。"""

import pytest

from app.services.mcp_client import mcp_call
from app.tasks.sync_sequence import daily_sync_steps, full_sync_steps
from scripts.backfill_monthly_history import run_backfill


def test_monthly_lingxing_is_disabled_and_not_in_full_sync():
    step = next(s for s in daily_sync_steps() if s.key == "monthly_lingxing")

    assert step.auto_enabled is False
    assert step.interval_minutes is None
    assert step.include_in_full is False
    assert "monthly_lingxing" not in {s.key for s in full_sync_steps()}


def test_legacy_lingxing_mcp_tool_fails_without_network_call():
    with pytest.raises(RuntimeError, match="领星MCP旧直调工具已停用"):
        mcp_call("lingxing", "query_order_profit_list", {})


@pytest.mark.asyncio
async def test_monthly_backfill_is_noop_when_deprecated_mcp_is_disabled():
    result = await run_backfill()

    assert result["lingxing"] == 0
    assert result["disabled"] is True
