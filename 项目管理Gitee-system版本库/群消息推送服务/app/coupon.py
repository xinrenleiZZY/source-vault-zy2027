"""亚马逊 Coupon 提醒消息渲染。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

from app.catalog import COUPON_LINK_TEXT, COUPON_LINK_URL, COUPON_TITLE
from app.messages import normalize_mode

SHANGHAI = ZoneInfo("Asia/Shanghai")


def _query_time(value: datetime | None = None) -> str:
    current = value or datetime.now(SHANGHAI)
    return current.astimezone(SHANGHAI).strftime("%Y-%m-%d %H:%M:%S")


def build_coupon_post(
    *,
    personnel_names: List[str],
    warning_stores: List[str],
    at_map: Dict[str, str],
    title: str = COUPON_TITLE,
    link_text: str = COUPON_LINK_TEXT,
    link_url: str = COUPON_LINK_URL,
    queried_at: datetime | None = None,
) -> Dict[str, Any]:
    """构造飞书 post 富文本；@ 节点使用机器人维度人员名单中的真实 user_id。"""
    if not personnel_names:
        raise ValueError("至少需要一名提醒人员")
    if not link_url.strip():
        raise ValueError("Coupon 详情链接不能为空")

    mention_row: List[Dict[str, Any]] = [{"tag": "text", "text": "⭐请查收Coupon报告✅ "}]
    for index, name in enumerate(personnel_names):
        if index:
            mention_row.append({"tag": "text", "text": " "})
        mention_row.append({"tag": "at", "user_id": at_map[name]})

    content: List[List[Dict[str, Any]]] = [
        mention_row,
        [{"tag": "text", "text": f"📅查询时间：{_query_time(queried_at)}"}],
        [
            {"tag": "text", "text": "🚀详情请查看表格："},
            {"tag": "a", "text": link_text, "href": link_url},
        ],
    ]
    if warning_stores:
        content.extend(
            [[{"tag": "text", "text": line}] for line in _warning_lines(warning_stores)]
        )
    return {"zh_cn": {"title": title, "content": content}}


def _warning_lines(warning_stores: List[str]) -> List[str]:
    if not warning_stores:
        return []
    stores = " ".join(f"【{store}】" for store in warning_stores)
    return [
        "⭐失败店铺已重跑，请阅读飞书表格新加数据✅",
        f"上一轮失败店铺如下：{stores}",
    ]


def build_coupon_post_md(
    *,
    personnel_names: List[str],
    warning_stores: List[str],
    at_map: Dict[str, str],
    title: str = COUPON_TITLE,
    link_text: str = COUPON_LINK_TEXT,
    link_url: str = COUPON_LINK_URL,
    queried_at: datetime | None = None,
) -> Dict[str, Any]:
    """富文本 + Markdown 表格模式，@ 仍使用 post 的 at 节点。"""
    mention_row: List[Dict[str, Any]] = [{"tag": "text", "text": "⭐请查收Coupon报告✅ "}]
    for index, name in enumerate(personnel_names):
        if index:
            mention_row.append({"tag": "text", "text": " "})
        mention_row.append({"tag": "at", "user_id": at_map[name]})
    lines = [
        f"| 📅查询时间 | {_query_time(queried_at)} |",
        "| --- | --- |",
        f"| 🚀详情表格 | [{link_text}]({link_url}) |",
    ]
    warning = _warning_lines(warning_stores)
    if warning:
        lines.append("")
        lines.extend(warning)
    return {
        "zh_cn": {
            "title": title,
            "content": [
                mention_row,
                [{"tag": "md", "text": "\n".join(lines)}],
            ],
        }
    }


def build_coupon_card(
    *,
    personnel_names: List[str],
    warning_stores: List[str],
    at_map: Dict[str, str],
    title: str = COUPON_TITLE,
    link_text: str = COUPON_LINK_TEXT,
    link_url: str = COUPON_LINK_URL,
    queried_at: datetime | None = None,
) -> Dict[str, Any]:
    """交互卡片模式；人员组件支持 open_id / union_id / user_id。"""
    people = " ".join(
        "<person id='{0}' show_name=true show_avatar=false style='capsule'></person>".format(
            at_map[name]
        )
        for name in personnel_names
    )
    elements: List[Dict[str, Any]] = [
        {"tag": "markdown", "content": f"⭐请查收Coupon报告✅ {people}"},
        {"tag": "markdown", "content": f"📅查询时间：{_query_time(queried_at)}"},
        {
            "tag": "markdown",
            "content": f"🚀详情请查看表格：[{link_text}]({link_url})",
        },
        {
            "tag": "button",
            "type": "primary",
            "text": {"tag": "plain_text", "content": link_text},
            "behaviors": [{"type": "open_url", "default_url": link_url}],
        },
    ]
    warning = _warning_lines(warning_stores)
    if warning:
        elements.append({"tag": "markdown", "content": "\n\n".join(warning)})
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": "blue",
            "title": {"tag": "plain_text", "content": title},
        },
        "elements": elements,
    }


def build_coupon_text(
    *,
    personnel_names: List[str],
    warning_stores: List[str],
    at_map: Dict[str, str],
    title: str = COUPON_TITLE,
    link_text: str = COUPON_LINK_TEXT,
    link_url: str = COUPON_LINK_URL,
    queried_at: datetime | None = None,
) -> str:
    people = " ".join(
        f'<at user_id="{at_map[name]}"></at>' for name in personnel_names
    )
    lines = [
        title,
        f"⭐请查收Coupon报告✅ {people}",
        f"📅查询时间：{_query_time(queried_at)}",
        f"🚀详情请查看表格：[{link_text}]({link_url})",
        *_warning_lines(warning_stores),
    ]
    return "\n".join(lines)


def render_coupon(
    *,
    personnel_names: List[str],
    warning_stores: List[str],
    at_map: Dict[str, str],
    title: str = COUPON_TITLE,
    link_text: str = COUPON_LINK_TEXT,
    link_url: str = COUPON_LINK_URL,
    queried_at: datetime | None = None,
    mode: str = "post",
) -> Dict[str, Any]:
    selected_mode = normalize_mode(mode, "post")
    query_time = queried_at or datetime.now(SHANGHAI)
    kwargs = {
        "personnel_names": personnel_names,
        "warning_stores": warning_stores,
        "at_map": at_map,
        "title": title,
        "link_text": link_text,
        "link_url": link_url,
        "queried_at": query_time,
    }
    if selected_mode == "card":
        rendered = build_coupon_card(**kwargs)
        msg_type, content = "interactive", json.dumps(rendered, ensure_ascii=False)
    elif selected_mode == "post_md":
        rendered = build_coupon_post_md(**kwargs)
        msg_type, content = "post", json.dumps(rendered, ensure_ascii=False)
    elif selected_mode == "text":
        text = build_coupon_text(**kwargs)
        msg_type, content = "text", json.dumps({"text": text}, ensure_ascii=False)
    else:
        selected_mode = "post"
        rendered = build_coupon_post(**kwargs)
        msg_type, content = "post", json.dumps(rendered, ensure_ascii=False)
    mention = " ".join(f"@{name}" for name in personnel_names)
    preview = (
        f"{title}\n⭐请查收Coupon报告✅ {mention}\n"
        f"📅查询时间：{_query_time(query_time)}\n"
        f"🚀详情请查看表格：[{link_text}]({link_url})"
    )
    if warning_stores:
        preview += "\n" + "\n".join(_warning_lines(warning_stores))
    return {
        "msg_type": msg_type,
        "mode": selected_mode,
        "content": content,
        "preview": preview,
        "query_time": _query_time(query_time),
    }


__all__ = ["build_coupon_post", "render_coupon"]
