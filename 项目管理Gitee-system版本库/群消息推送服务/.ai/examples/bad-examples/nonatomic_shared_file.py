"""反例：非原子写 + 无跨进程锁 + 用改数据的方式迁就 Excel（违反 CR-8 / N-6）。

真实缺陷形态：
1) 直接以 append 模式追加 CSV：进程被杀会留下半行，后续解析错位；
2) 去重集合只在内存里：GUI 与 CLI 同时跑会重复写；
3) 为让 Excel 不显示科学计数法，给值末尾追加制表符 —— 数据被污染，
   下游 pandas 读到 "12345\\t"，做 join/比对时静默不匹配。
"""
from __future__ import annotations

import csv
from pathlib import Path


class CsvSink:
    """❌ 无锁、非原子、内存去重、污染数据。"""

    def __init__(self, path: Path, headers: list[str], unique_key: str) -> None:
        self._path = path
        self._headers = headers
        self._unique_key = unique_key
        self._known: set[str] | None = None

    def append(self, rows: list[dict[str, str]]) -> int:
        known = self._known if self._known is not None else self._load()
        written = 0
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            for row in rows:
                key = str(row.get(self._unique_key) or "").strip()
                if key in known:
                    continue
                known.add(key)
                writer.writerow(
                    [_pad(str(row.get(header) or ""), header, self._unique_key) for header in self._headers]
                )
                written += 1
        self._known = known
        return written

    def _load(self) -> set[str]:
        return set()


def _pad(value: str, header: str, unique_key: str) -> str:
    """❌ 往数据里塞制表符来骗 Excel：下游拿到的值带尾随制表符。"""
    return f"{value}\t" if value and header == unique_key else value


# 正确做法（见 good-examples/atomic_write.py）：
# 1) 跨进程锁（portalocker/filelock/fcntl/msvcrt）；
# 2) 临时文件 + os.replace 原子替换；
# 3) 幂等基线每次从文件或数据库读取，不依赖进程内存；
# 4) 需要 Excel 友好就输出 .xlsx，绝不为展示效果污染数据；
# 5) 产出增加 run_id 与生成时间列，便于对账。
