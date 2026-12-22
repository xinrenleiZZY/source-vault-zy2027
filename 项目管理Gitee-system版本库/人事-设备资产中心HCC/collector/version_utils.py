# -*- coding: utf-8 -*-
"""Semantic version helpers shared by both tray applications."""
import re


def parse_version(value: str) -> tuple[int, ...]:
    text = str(value or "").strip().lstrip("vV")
    match = re.match(r"^(\d+(?:\.\d+)*)", text)
    if not match:
        return (0,)
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(latest: str, current: str) -> bool:
    new_parts = list(parse_version(latest))
    old_parts = list(parse_version(current))
    size = max(len(new_parts), len(old_parts))
    new_parts.extend([0] * (size - len(new_parts)))
    old_parts.extend([0] * (size - len(old_parts)))
    return tuple(new_parts) > tuple(old_parts)
