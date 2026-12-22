# -*- coding: utf-8 -*-
"""姓名归一与 @ 对象解析。

坑：多维表格里的人员 open_id 可能来自旧租户/别的应用，直接在群里 @ 是死链。
做法：一律按「姓名归一」对到当前群成员，表里的 open_id 只当参考。
"""
from __future__ import annotations

import re

_SEP = re.compile(r"[-—－_/\s]+")


def normalize(name: str, noise: list[str]) -> str:
    """去掉部门/班次/公司后缀，只留人名。例：'IT部A班-张莺弋' -> '张莺弋'。"""
    if not name:
        return ""
    text = str(name).strip()
    parts = [p for p in _SEP.split(text) if p]
    kept = [p for p in parts if not _is_noise(p, noise)]
    return "".join(kept) or text


def _is_noise(part: str, noise: list[str]) -> bool:
    if part in noise:
        return True
    # IT部A班 / 视觉助理B班 / IT助理 / 视觉部 之类
    if re.fullmatch(r"(IT|视觉)?(部|助理)?[AB]班", part):
        return True
    if re.fullmatch(r"(IT|视觉)(部|助理)", part):
        return True
    return False


class Resolver:
    """群成员姓名 -> open_id 的解析器，归一后唯一才算命中。"""

    def __init__(self, members: list[dict], noise: list[str]):
        self._noise = noise
        self._index: dict[str, list[dict]] = {}
        for m in members:
            key = normalize(m.get("name"), noise)
            if key:
                self._index.setdefault(key, []).append(m)

    def resolve(self, raw_name: str) -> tuple[str | None, str]:
        """返回 (open_id, 状态)；状态 = ok / ambiguous / missing。"""
        key = normalize(raw_name, self._noise)
        hits = self._index.get(key) or []
        if len(hits) == 1:
            return hits[0].get("member_id"), "ok"
        if len(hits) > 1:
            return None, "ambiguous"
        return None, "missing"

    def known(self) -> list[str]:
        return sorted(self._index)
