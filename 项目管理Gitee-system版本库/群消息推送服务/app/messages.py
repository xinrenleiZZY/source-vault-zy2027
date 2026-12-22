"""消息渲染：把标准化条目渲染成飞书卡片 / 富文本 / 纯文本。

四种形态：
- post   : 飞书富文本（post），默认使用；@ 指定人时 open_id / union_id / user_id 均可
- post_md: 富文本 + `md` 标签表格，接近卡片的表格观感，@ 仍走 post 的 at 元素
- card   : 飞书交互卡片（interactive），信息层级最清晰，但 @ 指定人只支持 open_id / user_id
- text   : 纯文本，兼容性最好，便于排查（@ 仅为文字，不是真正的提醒）
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from .columns import DETAIL_KEYS, GROUP_KEYS, TITLE_KEYS, SEVERITY_LABEL, parse_percent

# 严重度 -> 视觉表现
SEVERITY_FONT = {
    "high": "red",
    "warn": "orange",
    "good": "green",
    "unknown": "grey",
}
SEVERITY_MARK = {
    "high": "【严重】",
    "warn": "【关注】",
    "good": "【正常】",
    "unknown": "【未知】",
}
SEVERITY_ORDER = {"high": 3, "warn": 2, "unknown": 1, "good": 0}

# 卡片结构常量（对齐功能小脚本 feishu_store_report.py 的 Card 2.0）
CARD_TITLE = "店铺审查报告"
RESULT_COLUMN_NAME = "📌5 项审查结果"
RESULT_DETAIL_TITLE = "📝 5 项审查结果明细"
COLUMN_WIDTH_RATIOS = (1, 1, 3)  # 店铺 : 负责人 : 5项审查结果
METRIC_LINE_PREFIX = "📦 "  # 每条审查结果记录的前缀
METRIC_NAME_SEP = " ➤"  # 指标名与数值之间的分隔符
METRIC_VALUE_SEP = " ，"  # 数值与 APR 数值之间的分隔符
HEALTHY_CELL_TEXT = "健康"
COLLAPSE_ALL_ZERO_CELL = True  # 5 项全为 0 时整格只显示「健康」
COLOR_TOTAL = "blue"
COLOR_HEALTHY = "green"
COLOR_ATTENTION = "orange"
SORT_BY_OWNER = True
FOOTER_NOTE = "本消息由脚本自动发送，请相关负责人及时跟进。"
# 明细渲染方式：
#   "table"    = 原生表格（有格线，单元格正文固定 14px，字号不可调）
#   "markdown" = 分栏紧凑版（正文 12px，但无格线）
#   "mdtable"  = markdown 表格（有格线 + 正文 12px，只占 1 个组件）
RESULT_LAYOUT = "mdtable"
RESULT_TEXT_SIZE = "notation"  # 紧凑版正文字号：notation(12px)
# 分栏版每行约 7 个组件，行数过多会撞飞书单卡片 200 组件上限，超过阈值回退原生表格
MARKDOWN_LAYOUT_MAX_ROWS = 20
CARD_MAX_ELEMENTS = 200

MODE_ALIASES = {
    "card": "card",
    "interactive": "card",
    "卡片": "card",
    "post": "post",
    "rich": "post",
    "富文本": "post",
    "post_md": "post_md",
    "mdtable": "post_md",
    "表格富文本": "post_md",
    "text": "text",
    "plain": "text",
    "文本": "text",
}


def normalize_mode(mode: Optional[str], default: str = "post_md") -> str:
    return MODE_ALIASES.get(str(mode or "").strip().lower(), default)


def worst_severity(items: Iterable[Dict[str, Any]]) -> str:
    level = "unknown"
    best = -1
    for item in items:
        cur = item.get("severity", "unknown")
        rank = SEVERITY_ORDER.get(cur, -1)
        if rank > best:
            best = rank
            level = cur
    return level


def filter_visible(
    items: List[Dict[str, Any]], only_issues: bool
) -> List[Dict[str, Any]]:
    """只保留需要关注的条目（严重 / 关注）"""
    if not only_issues:
        return list(items)
    return [it for it in items if it.get("severity") in ("high", "warn")]


def regroup(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """按 店铺账号 + 运营 重新分组，保持出现顺序"""
    groups: List[Dict[str, Any]] = []
    index: Dict[tuple, Dict[str, Any]] = {}
    for item in items:
        key = (item.get("account", ""), item.get("operator", ""))
        bucket = index.get(key)
        if bucket is None:
            bucket = {
                "account": item.get("account", ""),
                "operator": item.get("operator", ""),
                "items": [],
            }
            index[key] = bucket
            groups.append(bucket)
        bucket["items"].append(item)
    return groups


def visible_summary(
    items: List[Dict[str, Any]], groups: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """基于过滤后的条目重新汇总，保证消息头部与正文一致"""
    fee_total = 0.0
    outstanding_total = 0
    counts = {"high": 0, "warn": 0, "good": 0, "unknown": 0}
    for item in items:
        fee = item.get("fee_amount")
        if fee:
            fee_total += fee
        outstanding_total += int(item.get("outstanding") or 0)
        level = item.get("severity", "unknown")
        counts[level] = counts.get(level, 0) + 1
    return {
        "row_count": len(items),
        "account_count": len(groups),
        "operator_count": len({g["operator"] for g in groups if g.get("operator")}),
        "fee_total": round(fee_total, 2),
        "fee_total_text": "${:,.2f}".format(fee_total),
        "outstanding_total": outstanding_total,
        "severity": counts,
    }


# ────────────────────────────── 文本渲染 ──────────────────────────────


def _item_parts(item: Dict[str, Any], columns: List[Dict[str, Any]]) -> List[str]:
    """条目明细：除分组列与标题列之外的所有非空列

    若取值本身已经以列名开头（例如列名 `APR`、取值 `APR 6.83%`），
    则不再重复拼接列名，避免出现 `APR APR 6.83%` 这类重复文案。
    """
    parts: List[str] = []
    for column in columns:
        key = column["key"]
        if key in GROUP_KEYS or key in TITLE_KEYS:
            continue
        value = str(item.get(key) or "").strip()
        if not value:
            continue
        label = str(column.get("label") or key).strip()
        head = value[: len(label)].lower()
        if label and head == label.lower():
            parts.append(value)
        else:
            parts.append(f"{label} {value}")
    return parts


def _at_tag(operator: str, at_map: Dict[str, str], markdown: bool) -> str:
    open_id = at_map.get(operator)
    if not open_id:
        return ""
    if markdown:
        return f" <at id={open_id}></at>"
    return f" @{operator}"


def render_lines(
    items: List[Dict[str, Any]],
    groups: List[Dict[str, Any]],
    columns: List[Dict[str, Any]],
    *,
    summary: Optional[Dict[str, Any]] = None,
    title: str = "",
    markdown: bool = False,
    at_map: Optional[Dict[str, str]] = None,
    note: str = "",
) -> List[str]:
    """渲染成逐行文本（markdown 控制是否输出加粗 / 颜色标记）"""
    at_map = at_map or {}
    summary = summary or visible_summary(items, groups)
    lines: List[str] = []

    if title:
        lines.append(f"**{title}**" if markdown else title)

    head = (
        f"共 {summary['row_count']} 条记录 · {summary['account_count']} 个店铺"
        f" · 未决缺陷 {summary['outstanding_total']}"
        f" · 费用 {summary['fee_total_text']}"
    )
    lines.append(head)

    if not items:
        lines.append("")
        lines.append("本次没有需要推送的缺陷记录。")
        return lines

    for group in groups:
        account = group.get("account") or "未标注店铺"
        operator = group.get("operator") or ""
        header = account if not operator else f"{account} · {operator}"
        if markdown:
            header = f"**{header}**"
        header += _at_tag(operator, at_map, markdown)
        lines.append("")
        lines.append(header)
        for item in group["items"]:
            level = item.get("severity", "unknown")
            mark = SEVERITY_MARK.get(level, SEVERITY_MARK["unknown"])
            head_text = str(item.get("metric") or "").strip() or "未命名缺陷项"
            if markdown:
                color = SEVERITY_FONT.get(level, "grey")
                head_text = f"<font color='{color}'>{mark}</font> {head_text}"
            else:
                head_text = f"{mark} {head_text}"
            parts = _item_parts(item, columns)
            tail = f" ｜ {' ｜ '.join(parts)}" if parts else ""
            if markdown:
                bullet = "- "
            else:
                bullet = "  - "
            lines.append(f"{bullet}{head_text}{tail}")

    if note:
        lines.append("")
        lines.append(note)
    return lines


def render_text(
    items: List[Dict[str, Any]],
    groups: List[Dict[str, Any]],
    columns: List[Dict[str, Any]],
    **kwargs: Any,
) -> str:
    kwargs.pop("markdown", None)
    return "\n".join(
        render_lines(items, groups, columns, markdown=False, **kwargs)
    )


def render_markdown(
    items: List[Dict[str, Any]],
    groups: List[Dict[str, Any]],
    columns: List[Dict[str, Any]],
    **kwargs: Any,
) -> str:
    return "\n".join(render_lines(items, groups, columns, markdown=True, **kwargs))


# ────────────────────────────── 飞书消息体 ──────────────────────────────


def _is_zero(text: Any) -> bool:
    """数值是否为 0（无法解析时按「非 0」处理，保证内容不被误吞）"""
    value = parse_percent(text)
    return value is not None and value == 0


def _metric_line(name: Any, value: Any, apr: Any) -> str:
    """单个指标的渲染行（统一前缀 📦）

    数值与 APR 都不为 0 → 「📦指标名 ➤数值，APR数值」
    仅数值为 0          → 「📦指标名 ➤APR数值」
    仅 APR 为 0         → 「📦指标名 ➤数值」
    两者都为 0          → 「📦指标名 ➤健康」
    数值与 APR 均为空   → 「📦指标名」（不输出悬空分隔符）
    """
    name_text = str(name or "").strip()
    value_text = str(value or "").strip()
    apr_text = str(apr or "").strip()
    value_zero = _is_zero(value_text)
    apr_zero = _is_zero(apr_text)
    if value_zero and apr_zero:
        return f"{METRIC_LINE_PREFIX}{name_text}{METRIC_NAME_SEP}{HEALTHY_CELL_TEXT}"
    segments: List[str] = []
    if value_text and not value_zero:
        segments.append(value_text)
    if apr_text and not apr_zero:
        segments.append(apr_text)
    if not segments:
        # 数值与 APR 均为空（且非 0）时，不输出悬空的分隔符
        return f"{METRIC_LINE_PREFIX}{name_text}"
    return f"{METRIC_LINE_PREFIX}{name_text}{METRIC_NAME_SEP}{METRIC_VALUE_SEP.join(segments)}"


def _format_metrics(group_items: List[Dict[str, Any]]) -> str:
    """把同一店铺+运营的多个指标渲染成结果单元格文本（每指标一行）

    全部指标都为 0 时整格只显示「健康」。
    """
    lines: List[str] = []
    all_zero = bool(group_items)
    for item in group_items:
        value_zero = _is_zero(item.get("value"))
        apr_zero = _is_zero(item.get("apr"))
        if not (value_zero and apr_zero):
            all_zero = False
        lines.append(_metric_line(item.get("metric"), item.get("value"), item.get("apr")))
    if all_zero and COLLAPSE_ALL_ZERO_CELL:
        return HEALTHY_CELL_TEXT
    return "\n".join(lines) if lines else HEALTHY_CELL_TEXT


def _is_healthy(group_items: List[Dict[str, Any]]) -> bool:
    """该店铺是否健康：所有指标的数值与 APR 都为 0"""
    if not group_items:
        return False
    return all(
        _is_zero(item.get("value")) and _is_zero(item.get("apr"))
        for item in group_items
    )


def _style_result(text: str, healthy: bool) -> str:
    """结果单元格着色：健康项标绿，其余原样输出（按行着色）"""
    if healthy and text:
        return "\n".join(
            f"<font color='{COLOR_HEALTHY}'>{line}</font>" for line in text.split("\n")
        )
    return text


def _metric_column(value: Any, label: str, color: str) -> Dict[str, Any]:
    """指标卡：大号数字 + 灰色说明"""
    return {
        "tag": "column",
        "background_style": "grey-50",
        "padding": "12px",
        "vertical_spacing": "2px",
        "elements": [
            {"tag": "markdown", "content": f"## <font color='{color}'>{value}</font>", "text_align": "center"},
            {"tag": "markdown", "content": f"<font color='grey'>{label}</font>", "text_align": "center", "text_size": "notation"},
        ],
    }


def _column_widths(ratios: tuple = COLUMN_WIDTH_RATIOS) -> List[str]:
    """把三列宽度比例换算成飞书表格支持的 width 值，(1, 1, 3) → ["20%", "20%", "60%"]"""
    usable = [r for r in ratios if r is not None and r != ""]
    numeric = all(isinstance(r, (int, float)) and not isinstance(r, bool) for r in usable)
    total = sum(float(r) for r in usable) if numeric and usable else 0.0
    if numeric and total > 0:
        widths: List[str] = []
        for value in usable:
            pct = float(value) / total * 100
            widths.append(f"{pct:.2f}".rstrip("0").rstrip(".") + "%")
        return widths
    return [str(r) for r in ratios]


def _result_table(rows: List[Dict[str, str]]) -> Dict[str, Any]:
    """结果明细表：3 列（店铺 / 负责人 / 5项审查结果）"""
    page_size = min(max(len(rows), 1), 10)  # 取值区间 [1,10]
    store_w, owner_w, result_w = _column_widths()
    return {
        "tag": "table",
        "page_size": page_size,
        "row_height": "auto",
        "row_max_height": "180px",
        "freeze_first_column": True,
        "header_style": {
            "background_style": "grey",
            "bold": True,
            "lines": 1,
            "text_size": "normal",
        },
        "columns": [
            {"name": "store", "display_name": "🏪店铺", "data_type": "text", "width": store_w},
            {"name": "owner", "display_name": "👤负责人", "data_type": "text", "width": owner_w},
            {"name": "result", "display_name": RESULT_COLUMN_NAME, "data_type": "lark_md", "width": result_w},
        ],
        "rows": rows,
    }


def _md_cell(text: str, weight: int, *, header: bool = False) -> Dict[str, Any]:
    """分栏紧凑版的一格（weighted 宽度按比例分配）"""
    column: Dict[str, Any] = {
        "tag": "column",
        "width": "weighted",
        "weight": min(max(int(weight), 1), 5),  # 飞书取值区间 [1,5]
        "vertical_align": "top",
        "elements": [
            {
                "tag": "markdown",
                "content": f"**{text}**" if header else text,
                "text_size": RESULT_TEXT_SIZE,
            }
        ],
    }
    if header:
        column["background_style"] = "grey"
        column["padding"] = "6px 8px"
    return column


def _result_markdown(rows: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """明细的分栏紧凑版：表头 + 每店铺一行，三列按 COLUMN_WIDTH_RATIOS 分配宽度"""
    def row_columns(store: str, owner: str, result: str, *, header: bool = False) -> Dict[str, Any]:
        ratios = COLUMN_WIDTH_RATIOS
        return {
            "tag": "column_set",
            "flex_mode": "none",
            "horizontal_spacing": "8px",
            "columns": [
                _md_cell(store, ratios[0], header=header),
                _md_cell(owner, ratios[1], header=header),
                _md_cell(result, ratios[2], header=header),
            ],
        }

    elements: List[Dict[str, Any]] = [
        row_columns("🏪店铺", "👤负责人", RESULT_COLUMN_NAME, header=True)
    ]
    for row in rows:
        elements.append(
            row_columns(
                str(row.get("store") or ""),
                str(row.get("owner") or ""),
                str(row.get("result") or ""),
            )
        )
    return elements


def _result_mdtable(rows: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """明细的 markdown 表格版：单组件画表格，自带格线且整表正文 12px"""
    def cell(text: Any) -> str:
        return str(text or "").replace("|", "\\|").replace("\n", "<br>")

    lines = [
        f"| 🏪店铺 | 👤负责人 | {RESULT_COLUMN_NAME} |",
        "| --- | --- | --- |",
    ]
    for row in rows:
        lines.append(
            f"| {cell(row.get('store'))} | {cell(row.get('owner'))} | {cell(row.get('result'))} |"
        )
    return [
        {"tag": "markdown", "content": "\n".join(lines), "text_size": RESULT_TEXT_SIZE}
    ]


def _mention_line(
    groups: List[Dict[str, Any]], at_map: Dict[str, str]
) -> Optional[Dict[str, Any]]:
    """按负责人生成 @ 提醒行（需配置 at_map：运营名 -> open_id）"""
    if not at_map:
        return None
    operators: List[str] = []
    for group in groups:
        operator = str(group.get("operator") or "").strip()
        if operator and operator not in operators:
            operators.append(operator)
    ats = [f"<at id={at_map[o]}></at>" for o in operators if o in at_map]
    if not ats:
        return None
    return {"tag": "markdown", "content": "请查收店铺报告：" + " ".join(ats)}


def build_card(
    items: List[Dict[str, Any]],
    groups: List[Dict[str, Any]],
    columns: List[Dict[str, Any]],
    *,
    title: str = "",
    summary: Optional[Dict[str, Any]] = None,
    at_map: Optional[Dict[str, str]] = None,
    note: str = "",
) -> Dict[str, Any]:
    """飞书交互卡片（msg_type=interactive）—— Card 2.0 表格版"""
    at_map = at_map or {}
    card_title = title or CARD_TITLE

    ordered = list(groups)
    if SORT_BY_OWNER:
        ordered.sort(key=lambda g: (g.get("operator", ""), g.get("account", "")))

    total = len(ordered)
    healthy = sum(1 for g in ordered if _is_healthy(g.get("items") or []))
    attention = total - healthy
    query_time = datetime.now().strftime("%Y-%m-%d")

    rows: List[Dict[str, str]] = []
    for group in ordered:
        group_items = group.get("items") or []
        rows.append(
            {
                "store": str(group.get("account") or ""),
                "owner": str(group.get("operator") or ""),
                "result": _style_result(_format_metrics(group_items), _is_healthy(group_items)),
            }
        )

    elements: List[Dict[str, Any]] = [
        {
            "tag": "column_set",
            "flex_mode": "trisect",
            "horizontal_spacing": "8px",
            "columns": [
                _metric_column(total, "店铺总数", COLOR_TOTAL),
                _metric_column(healthy, "健康店铺", COLOR_HEALTHY),
                _metric_column(attention, "待关注", COLOR_ATTENTION if attention else COLOR_HEALTHY),
            ],
        }
    ]

    if rows:
        elements.append({"tag": "markdown", "content": f"**{RESULT_DETAIL_TITLE}**"})
        if RESULT_LAYOUT == "mdtable":
            elements.extend(_result_mdtable(rows))
        elif RESULT_LAYOUT == "markdown" and len(rows) <= MARKDOWN_LAYOUT_MAX_ROWS:
            elements.extend(_result_markdown(rows))
        else:
            # 分栏版行数过多会超过单卡片组件上限，回退原生表格
            elements.append(_result_table(rows))
    else:
        elements.append({"tag": "markdown", "content": "本次没有需要推送的缺陷记录。"})

    mention = _mention_line(ordered, at_map)
    if mention:
        elements.append(mention)

    elements.append(
        {
            "tag": "markdown",
            "content": f"<font color='grey'>{note or FOOTER_NOTE}</font>",
            "text_size": "notation",
        }
    )

    return {
        "schema": "2.0",
        "config": {
            "update_multi": True,
            "width_mode": "default",
            "summary": {"content": f"{card_title} · 共 {total} 家店铺，{attention} 家待关注"},
        },
        "header": {
            "title": {"tag": "plain_text", "content": card_title},
            "subtitle": {"tag": "plain_text", "content": f"查询时间：{query_time}"},
            "template": "blue",
            "icon": {"tag": "standard_icon", "token": "wiki-bitable_colorful"},
            "text_tag_list": [
                {"tag": "text_tag", "text": {"tag": "plain_text", "content": f"共 {total} 家"}, "color": COLOR_TOTAL},
                {"tag": "text_tag", "text": {"tag": "plain_text", "content": f"{attention} 家待关注"}, "color": COLOR_ATTENTION},
            ],
        },
        "body": {
            "direction": "vertical",
            "padding": "12px 12px 20px 12px",
            "vertical_spacing": "12px",
            "elements": elements,
        },
    }


def build_post(
    items: List[Dict[str, Any]],
    groups: List[Dict[str, Any]],
    columns: List[Dict[str, Any]],
    *,
    title: str = "",
    summary: Optional[Dict[str, Any]] = None,
    at_map: Optional[Dict[str, str]] = None,
    note: str = "",
) -> Dict[str, Any]:
    """飞书富文本（msg_type=post）"""
    at_map = at_map or {}
    summary = summary or visible_summary(items, groups)
    lines: List[List[Dict[str, Any]]] = []

    def text_row(text: str) -> List[Dict[str, Any]]:
        return [{"tag": "text", "text": text}]

    lines.append(
        text_row(
            f"共 {summary['row_count']} 条记录 · {summary['account_count']} 个店铺"
            f" · 未决缺陷 {summary['outstanding_total']} · 费用 {summary['fee_total_text']}"
        )
    )

    if not items:
        lines.append(text_row("本次没有需要推送的缺陷记录。"))
    else:
        for group in groups:
            account = group.get("account") or "未标注店铺"
            operator = group.get("operator") or ""
            header = account if not operator else f"{account} · {operator}"
            row: List[Dict[str, Any]] = [{"tag": "text", "text": f"\n{header}"}]
            open_id = at_map.get(operator)
            if open_id:
                row.append({"tag": "at", "user_id": open_id})
            lines.append(row)
            for item in group["items"]:
                item_level = item.get("severity", "unknown")
                mark = SEVERITY_MARK.get(item_level, SEVERITY_MARK["unknown"])
                name = str(item.get("metric") or "").strip() or "未命名缺陷项"
                parts = _item_parts(item, columns)
                tail = f" ｜ {' ｜ '.join(parts)}" if parts else ""
                lines.append(text_row(f"  {mark} {name}{tail}"))

    if note:
        lines.append(text_row(f"\n{note}"))

    return {
        "zh_cn": {
            "title": title or "店铺绩效缺陷预警",
            "content": lines,
        }
    }


def _md_cell_text(value: Any) -> str:
    """GFM 表格单元格：转义竖线，单元格内换行用 <br>。"""
    return (
        str(value or "")
        .replace("|", "\\|")
        .replace(" ，", "，")
        .replace("\n", "<br>")
    )


def build_post_md(
    items: List[Dict[str, Any]],
    groups: List[Dict[str, Any]],
    columns: List[Dict[str, Any]],
    *,
    title: str = "",
    summary: Optional[Dict[str, Any]] = None,
    at_map: Optional[Dict[str, str]] = None,
    note: str = "",
) -> Dict[str, Any]:
    """飞书富文本（post）+ md 表格：接近卡片的表格观感，同时保留 union_id @ 能力。

    表格用 post 的 `md` 标签渲染（CommonMark 0.31 + GFM，支持表格）；
    @ 用 post 自己的 `at` 元素单独成行——md 里的 @ 只认 open_id，
    而名单可能是 union_id，放在 md 外才能保证三种 ID 都能用。
    """
    at_map = at_map or {}
    summary = summary or visible_summary(items, groups)

    ordered = list(groups)
    if SORT_BY_OWNER:
        ordered.sort(key=lambda g: (g.get("operator", ""), g.get("account", "")))
    total = len(ordered)
    healthy = sum(1 for group in ordered if _is_healthy(group.get("items") or []))
    attention = total - healthy

    content: List[List[Dict[str, Any]]] = []

    if not items:
        content.append([{"tag": "md", "text": "本次没有需要推送的缺陷记录。"}])
    else:
        meta = (
            f"共 {summary['row_count']} 条记录 · 未决缺陷 {summary['outstanding_total']}"
            f" · 费用 {summary['fee_total_text']}"
            f" · 🏪 {total} 店 · ✅ {healthy} 健康 · ⚠️ {attention} 待关注"
        )
        table: List[str] = [
            "| 🏪店铺 | 👤负责人 | 📌5 项审查结果 |",
            "| --- | --- | --- |",
        ]
        for group in ordered:
            store = _md_cell_text(group.get("account") or "未标注店铺")
            owner = _md_cell_text(group.get("operator"))
            result = _md_cell_text(_format_metrics(group.get("items") or []))
            table.append(f"| {store} | {owner} | {result} |")
        # 表格前后必须用空行与其他块级元素分隔，否则会被当成表格续行
        content.append([{"tag": "md", "text": meta + "\n\n" + "\n".join(table)}])

    operators: List[str] = []
    for group in ordered:
        operator = str(group.get("operator") or "").strip()
        if operator and operator not in operators:
            operators.append(operator)
    mentioned = [operator for operator in operators if at_map.get(operator)]
    if mentioned:
        mention_row: List[Dict[str, Any]] = [{"tag": "text", "text": "请查收店铺报告："}]
        for index, operator in enumerate(mentioned):
            if index:
                mention_row.append({"tag": "text", "text": " "})
            mention_row.append({"tag": "at", "user_id": at_map[operator]})
        content.append(mention_row)

    content.append([{"tag": "text", "text": note or FOOTER_NOTE}])

    return {"zh_cn": {"title": title or CARD_TITLE, "content": content}}


def build_text(
    items: List[Dict[str, Any]],
    groups: List[Dict[str, Any]],
    columns: List[Dict[str, Any]],
    **kwargs: Any,
) -> str:
    return render_text(items, groups, columns, **kwargs)


def render(
    mode: str,
    items: List[Dict[str, Any]],
    groups: List[Dict[str, Any]],
    columns: List[Dict[str, Any]],
    **kwargs: Any,
) -> Dict[str, Any]:
    """按模式渲染，返回 {msg_type, content}（content 已序列化为字符串）"""
    import json

    if mode == "card":
        return {"msg_type": "interactive", "content": json.dumps(build_card(items, groups, columns, **kwargs), ensure_ascii=False)}
    if mode == "post":
        return {"msg_type": "post", "content": json.dumps(build_post(items, groups, columns, **kwargs), ensure_ascii=False)}
    if mode == "post_md":
        return {"msg_type": "post", "content": json.dumps(build_post_md(items, groups, columns, **kwargs), ensure_ascii=False)}
    return {"msg_type": "text", "content": json.dumps({"text": build_text(items, groups, columns, **kwargs)}, ensure_ascii=False)}
