"""消息渲染的单元测试（不改动 messages.py，仅验证既有行为，TS-1）。"""

from __future__ import annotations

import json

from app.columns import normalize_columns, normalize_rows
from app.messages import (
    filter_visible,
    normalize_mode,
    regroup,
    render,
    render_markdown,
    visible_summary,
    worst_severity,
)


def _items(rows):
    cols = normalize_columns(None)
    return normalize_columns(None), normalize_rows(rows, cols)


ROWS = [
    ["店铺A", "运营A", "指标1", "1.28%", "APR 6.83%", "6 Outstanding defects", "$110.40 in fees"],
    ["店铺A", "运营A", "指标2", "0.24%", "APR 25.00%", "2 Outstanding defects", "$32.38 in fees"],
    ["店铺B", "运营B", "指标3", "0.00%", "APR 0.00%", "No defects, great job!", "$0.00 in fees"],
]


def test_normalize_mode_aliases() -> None:
    assert normalize_mode("卡片") == "card"
    assert normalize_mode("rich") == "post"
    assert normalize_mode("mdtable") == "post_md"
    assert normalize_mode("plain") == "text"
    assert normalize_mode(None, "card") == "card"
    # 默认形态为富文本表格（post_md）：@ 支持 open_id/union_id/user_id
    assert normalize_mode(None) == "post_md"


def test_worst_severity_and_filter() -> None:
    cols, items = _items(ROWS)
    assert worst_severity(items) == "high"
    visible = filter_visible(items, only_issues=True)
    assert len(visible) == 2
    assert all(item["severity"] in ("high", "warn") for item in visible)


def test_visible_summary_matches_filtered_items() -> None:
    cols, items = _items(ROWS)
    visible = filter_visible(items, only_issues=True)
    summary = visible_summary(visible, regroup(visible))
    assert summary["row_count"] == 2
    assert summary["fee_total"] == 142.78


def test_render_card_returns_interactive_json() -> None:
    cols, items = _items(ROWS)
    groups = regroup(items)
    rendered = render("card", items, groups, cols, title="标题", summary=visible_summary(items, groups))
    assert rendered["msg_type"] == "interactive"
    card = json.loads(rendered["content"])
    assert card["schema"] == "2.0"
    assert card["header"]["title"]["content"] == "标题"


def test_render_text_and_markdown_include_header_and_no_duplicate_label() -> None:
    cols, items = _items(ROWS)
    groups = regroup(items)
    text = render("text", items, groups, cols, title="标题")
    assert "标题" in text["content"]

    markdown = render_markdown(items, groups, cols, title="标题", summary=visible_summary(items, groups))
    assert "标题" in markdown
    # 取值已以列名开头时不重复拼接（APR APR）
    assert "APR APR" not in markdown


def test_render_post_has_zh_cn_title() -> None:
    cols, items = _items(ROWS)
    groups = regroup(items)
    rendered = render("post", items, groups, cols, title="标题")
    assert rendered["msg_type"] == "post"
    assert json.loads(rendered["content"])["zh_cn"]["title"] == "标题"


def _post_ats(rendered):
    """取出 post 消息体里所有 @ 节点的 user_id（按出现顺序）"""
    content = json.loads(rendered["content"])["zh_cn"]["content"]
    return [
        element["user_id"]
        for row in content
        for element in row
        if element.get("tag") == "at"
    ]


def test_post_mention_passes_union_id_through() -> None:
    """映射值原样进 at 节点：post 富文本支持 open_id / union_id / user_id（TS-1）"""
    cols, items = _items(ROWS)
    groups = regroup(items)
    at_map = {"运营A": "on_union_a", "运营B": "ou_open_b"}

    rendered = render("post", items, groups, cols, title="标题", at_map=at_map)

    assert _post_ats(rendered) == ["on_union_a", "ou_open_b"]


def test_post_mention_skips_operator_missing_from_at_map() -> None:
    """名单里没有的运营不生成 at 节点（现状：静默跳过，不报错）"""
    cols, items = _items(ROWS)
    groups = regroup(items)

    rendered = render("post", items, groups, cols, title="标题", at_map={"运营A": "on_union_a"})

    assert _post_ats(rendered) == ["on_union_a"]


def test_post_without_at_map_has_no_mention() -> None:
    cols, items = _items(ROWS)
    groups = regroup(items)

    rendered = render("post", items, groups, cols, title="标题", at_map={})

    assert _post_ats(rendered) == []


def _post_md_rows(rendered):
    return json.loads(rendered["content"])["zh_cn"]["content"]


def test_post_md_uses_gfm_table_and_keeps_mentions_outside_md() -> None:
    """post_md：表格走 md 标签，@ 仍用 post 的 at 元素（才能吃 union_id）"""
    cols, items = _items(ROWS)
    groups = regroup(items)

    rendered = render("post_md", items, groups, cols, title="标题", at_map={"运营A": "on_a"})

    assert rendered["msg_type"] == "post"
    rows = _post_md_rows(rendered)
    md_rows = [row for row in rows if any(element.get("tag") == "md" for element in row)]
    assert len(md_rows) == 1
    text = md_rows[0][0]["text"]
    assert "| 🏪店铺 | 👤负责人 | 📌5 项审查结果 |" in text
    assert "| 店铺A | 运营A |" in text
    # 同一店铺多指标在单元格内用 <br> 换行
    assert "<br>" in text
    # @ 不在 md 里，单独一行
    at_rows = [row for row in rows if any(element.get("tag") == "at" for element in row)]
    assert len(at_rows) == 1
    assert at_rows[0][0]["text"] == "请查收店铺报告："
    assert at_rows[0][-1] == {"tag": "at", "user_id": "on_a"}


def test_post_md_collapses_healthy_store_cell() -> None:
    rows = [
        ["店铺C", "运营C", "指标1", "0.00%", "APR 0.00%", "No defects, great job!", "$0.00 in fees"],
    ]
    cols, items = _items(rows)
    rendered = render("post_md", items, regroup(items), cols, title="标题")

    text = _post_md_rows(rendered)[0][0]["text"]
    assert "| 店铺C | 运营C | 健康 |" in text


def test_post_md_without_items() -> None:
    cols = normalize_columns(None)
    rendered = render("post_md", [], [], cols, title="标题")

    assert "本次没有需要推送的缺陷记录。" in _post_md_rows(rendered)[0][0]["text"]
