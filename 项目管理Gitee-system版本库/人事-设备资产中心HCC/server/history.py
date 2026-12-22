# -*- coding: utf-8 -*-
"""历史索引：每月一条，重跑同月覆盖，方便半年后回溯。"""
import json
import os
import time

from .config import server_dir


def history_path():
    return os.path.join(server_dir(), "history.json")


def load():
    try:
        with open(history_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def append(entry):
    rows = [r for r in load() if r.get("month") != entry.get("month")]
    item = dict(entry)
    item.setdefault("生成时间", time.strftime("%Y-%m-%d %H:%M:%S"))
    rows.append(item)
    rows.sort(key=lambda r: str(r.get("month", "")))
    path = history_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return path
