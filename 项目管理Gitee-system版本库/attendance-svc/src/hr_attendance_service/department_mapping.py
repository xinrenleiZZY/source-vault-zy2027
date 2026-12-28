from __future__ import annotations

from typing import Any


DEPARTMENT_ALIASES = {
    "开发设计": "亚马逊开发部",
    "开发设计组": "亚马逊开发部",
    "AIGC视觉组": "IT部",
    "美工": "亚马逊运营部",
}


def canonical_department_name(value: Any) -> str:
    """把飞书组织中的组名归并到人事系统展示和统计使用的部门。"""
    text = str(value or "").strip()
    if not text:
        return ""
    compact = "".join(text.split())
    return DEPARTMENT_ALIASES.get(text) or DEPARTMENT_ALIASES.get(compact, text)
