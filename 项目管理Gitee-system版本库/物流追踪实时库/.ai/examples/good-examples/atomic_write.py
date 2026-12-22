"""正例：原子写 + 跨进程锁 + 幂等去重 + 审计列（CR-8 / CR-9 / N-6）。

要点：
1. 先读入已有数据（幂等基线），再写临时文件，最后 os.replace 原子替换；
2. 全程持有跨进程文件锁，避免 GUI/CLI/计划任务并发写坏文件；
3. 不修改数据本身去迁就 Excel（不用 \\t 之类的"防科学计数法"hack）；
   需要 Excel 友好格式就输出 .xlsx，而不是污染 CSV 值。
"""
from __future__ import annotations

import csv
import os
import tempfile
from collections.abc import Iterable, Mapping
from pathlib import Path

import portalocker


class FileLock:
    """跨进程独占锁（Windows/Linux 通用）。"""

    def __init__(self, target: Path, timeout: float = 30.0) -> None:
        self._lock_path = target.with_suffix(target.suffix + ".lock")
        self._timeout = timeout
        self._handle = None

    def __enter__(self) -> "FileLock":
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = open(self._lock_path, "a+", encoding="utf-8")
        portalocker.lock(self._handle, portalocker.LOCK_EX, timeout=self._timeout)
        return self

    def __exit__(self, *exc_info: object) -> None:
        if self._handle is not None:
            portalocker.unlock(self._handle)
            self._handle.close()


HEADERS = ("产品ID", "品名", "校验结果", "run_id", "生成时间", "logic_version")


def read_existing(path: Path) -> dict[str, dict[str, str]]:
    """读取现有数据，建立幂等基线（按产品ID）。"""
    if not path.exists() or path.stat().st_size == 0:
        return {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return {row["产品ID"].strip(): row for row in csv.DictReader(handle) if row.get("产品ID")}


def upsert_rows(path: Path, rows: Iterable[Mapping[str, str]]) -> int:
    """幂等追加：已存在的产品ID 跳过；原子替换写入；返回新增条数。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(path):
        existing = read_existing(path)
        fresh = [dict(row) for row in rows if str(row.get("产品ID", "")).strip() not in existing]
        if not fresh:
            return 0
        merged = list(existing.values()) + fresh

        # 原子写：同目录临时文件 + os.replace（同分区，替换是原子的）
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(HEADERS))
                writer.writeheader()
                writer.writerows(merged)
            os.replace(tmp_name, path)     # 崩溃也不会留下半份文件
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
        return len(fresh)


def demo() -> None:
    target = Path("./out/result.csv")
    added = upsert_rows(
        target,
        [
            {"产品ID": "B0TEST0001", "品名": "示例", "校验结果": "正常",
             "run_id": "abc123", "生成时间": "2026-10-06T10:00:00+08:00", "logic_version": "rules-2026.10"},
        ],
    )
    print(f"新增 {added} 行 -> {target}（重复执行第二次将新增 0 行）")


if __name__ == "__main__":
    demo()
