# -*- coding: utf-8 -*-
"""日报大屏图生成的回归护栏（2026-10-15 错误页大屏图事故）

事故：`_render_board_screenshot` 里用 `el.remove()` 把 React 管理的启动动画
从 DOM 里删掉，导致 React 稍后 setState 时抛
"Failed to execute 'removeChild' ... not a child of this node"，
整页变成 Next.js 的 "Application error" 白屏；而截图只要"截到图"就算成功，
于是白屏错误页被当成大屏图发到了飞书（用户实际收到）。
"""

import asyncio
import inspect
from urllib.parse import parse_qs, urlsplit

from app.services import report_image as ri


def test_screenshot_must_not_mutate_react_dom():
    """回归护栏：截图脚本只能 CSS 隐藏，禁止删除/改动 React 管理的 DOM 节点"""
    src = inspect.getsource(ri._render_board_screenshot)
    # 只看可执行代码行：注释里会引述"当初的错误写法"，不能算违规
    code = "\n".join(ln for ln in src.splitlines() if not ln.strip().startswith("#"))
    assert ".remove()" not in code, "截图脚本不得删除 DOM 节点（会让 React 抛 removeChild 异常）"
    assert "innerHTML" not in code, "截图脚本不得改写 DOM 内容（同上）"


def test_screenshot_validates_page_before_capture():
    """截图前必须校验：不是 Next.js 错误页 + 大屏已渲染 + 无前端异常"""
    src = inspect.getsource(ri._render_board_screenshot)
    assert "Application error" in src and "client-side exception" in src
    assert "每日重点提醒" in src
    assert "pageerror" in src, "必须收集前端异常并据此判失败"


def test_screenshot_waits_for_new_board_readiness_contract():
    """网页大屏改版后，不得继续依赖旧版 .stat-card 才能截图。"""
    src = inspect.getsource(ri._render_board_screenshot)
    assert "data-report-board" in src
    assert "data-board-ready" in src
    assert "data-board-kpi" in src
    assert "board.screenshot" in src


def test_screenshot_hides_new_startup_layer_without_mutating_react_dom():
    src = inspect.getsource(ri._render_board_screenshot)
    assert '[data-startup-boot="true"]' in src


def test_screenshot_url_preserves_query_and_injects_sso_marker():
    target = ri._with_sso_checked(
        "http://auto_replenish_web:8000/plans/5?report_date=2026-11-06&sso_checked=0"
    )
    parsed = urlsplit(target)
    query = parse_qs(parsed.query)
    assert parsed.path == "/plans/5"
    assert query["report_date"] == ["2026-11-06"]
    assert query["sso_checked"] == ["1"]


def test_generate_image_bytes_falls_back_when_board_screenshot_fails(monkeypatch):
    """网页截图失败（如渲染成错误页）时必须回退 matplotlib，且仍然产出有效 PNG"""
    async def boom():
        raise RuntimeError("网页大屏渲染为 Next.js 错误页（Application error / client-side exception）")

    async def fake_summary():
        return {"results": [], "life_dist": [], "level_dist": []}

    monkeypatch.setattr(ri, "_render_board_screenshot", boom)
    monkeypatch.setattr(ri, "fetch_summary", fake_summary)
    monkeypatch.setattr(ri.settings, "REPORT_IMAGE_MODE", "browser", raising=False)

    data = asyncio.run(ri.generate_image_bytes())
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "兜底路径也必须产出合法 PNG"
    assert len(data) > 10_000
