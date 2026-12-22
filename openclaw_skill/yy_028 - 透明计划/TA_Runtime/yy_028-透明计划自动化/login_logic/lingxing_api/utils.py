from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path


def compact_text(value: str | None, max_length: int = 80) -> str:
    """压缩文本：合并空白字符并截断。"""
    if not value:
        return ""
    text = " ".join(value.split())
    return text if len(text) <= max_length else text[:max_length] + "..."


def log(message: str) -> None:
    """简单日志输出（lingxing_api 内部使用）。"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{now}] [lingxing] {message}"
    with _log_lock:
        print(line, flush=True)
        if _log_file:
            try:
                with _log_file.open("a", encoding="utf-8") as f:
                    f.write(f"{line}\n")
                    f.flush()
            except OSError:
                pass


def set_log_file(path: Path | str | None) -> None:
    global _log_file
    _log_file = Path(path) if path else None
    if _log_file:
        _log_file.parent.mkdir(parents=True, exist_ok=True)


def mask_value(value: str) -> str:
    if len(value) <= 8:
        return "***"
    return f"{value[:4]}...{value[-4:]}"


_log_file: Path | None = None
_log_lock = threading.RLock()

__all__ = ["compact_text", "log", "mask_value", "set_log_file"]
