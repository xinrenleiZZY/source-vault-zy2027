"""监控服务的文件读取辅助函数。"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from .config import PROJECT_DIR


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def find_generated_xlsx(output: str) -> Path | None:
    """从 download_wiki.py 输出中定位生成的 xlsx。"""
    patterns = (
        r"重命名\s*→\s*(.+\.xlsx)",
        r"已下载\s+.*?→\s*(.+\.xlsx)",
    )
    for pattern in patterns:
        match = re.search(pattern, output or "")
        if not match:
            continue
        candidate = Path(match.group(1).strip())
        if not candidate.is_absolute():
            candidate = PROJECT_DIR / candidate
        if candidate.exists():
            return candidate

    for root, _, files in os.walk(PROJECT_DIR):
        for filename in files:
            if filename.endswith(".xlsx"):
                return Path(root) / filename
    return None
