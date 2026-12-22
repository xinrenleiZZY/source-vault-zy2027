"""原子文件写入（CR-8.2）。

共享文件禁止"直接覆盖写"——崩溃会留下半截文件。统一走 临时文件 → fsync → `os.replace`。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def atomic_write_text(path: Path, text: str, *, encoding: str = "utf-8") -> None:
    """原子写入文本文件（同目录临时文件 + os.replace）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle_fd, temp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle_fd, "w", encoding=encoding, newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def append_line(path: Path, text: str, *, encoding: str = "utf-8") -> None:
    """追加一行并落盘（每次独立打开，避免长期持有半行句柄）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding=encoding, newline="") as handle:
        handle.write(text.rstrip("\n") + "\n")
        handle.flush()
        os.fsync(handle.fileno())


__all__ = ["append_line", "atomic_write_text"]
