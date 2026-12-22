# -*- coding: utf-8 -*-
"""读取 Excel/CSV 文件中的 ASIN 列表（透明计划 Skill 工具）

只接受 .csv / .xlsx / .xlsm（可选 .xls，需安装 xlrd）。
识别规则：
  1. 优先找表头含 "asin" 的列，取该列全部值；
  2. 无 ASIN 表头时，全表扫描匹配 ASIN 格式（B 开头 + 9 位字母数字，共 10 位）。
输出默认逗号分隔的 ASIN 列表（可直接作为 --asins 参数）。

用法：
    python scripts/read_asins.py <文件路径>            # 输出 "B0GXVTYSKJ,B0FR99SCSP"
    python scripts/read_asins.py <文件路径> --json     # 输出 JSON 列表 ["B0...", ...]
    python scripts/read_asins.py <文件路径> --sep " "  # 自定义分隔符
    python scripts/read_asins.py <文件路径> --head 50  # 只读前 50 个（防误读整列脏数据）
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    import openpyxl
except ImportError:
    openpyxl = None

import csv

ALLOWED_EXTS = {".csv", ".xlsx", ".xlsm", ".xls"}
ASIN_RE = re.compile(r"^B[A-Z0-9]{9}$", re.IGNORECASE)


def check_ext(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise ValueError(f"不支持的文件格式: {ext}（仅支持 {'/'.join(sorted(ALLOWED_EXTS))}）")
    return ext


def read_cells(path: str) -> list:
    """读取文件为二维数组（行），供通用识别逻辑使用"""
    ext = check_ext(path)
    rows = []
    if ext == ".csv":
        with open(path, encoding="utf-8-sig", errors="ignore", newline="") as f:
            rows = list(csv.reader(f))
    else:
        if openpyxl is None:
            raise RuntimeError("未安装 openpyxl，请先: pip install openpyxl")
        if ext == ".xls":
            try:
                import xlrd
            except ImportError:
                raise RuntimeError("读取 .xls 需要 xlrd，请先: pip install xlrd")
            wb = xlrd.open_workbook(path)
            ws = wb.sheet_by_index(0)
            rows = [ws.row_values(r) for r in range(ws.nrows)]
        else:
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            ws = wb.active
            for row in ws.iter_rows(values_only=True):
                rows.append(["" if v is None else str(v).strip() for v in row])
            wb.close()
    return rows


def extract_asins(rows: list, head: int = None) -> list:
    """从二维数组提取 ASIN 列表（去重保序）"""
    if not rows:
        return []

    # 1) 找 ASIN 表头列（前 5 行内扫描表头）
    asin_col = None
    for r in rows[:5]:
        for c, val in enumerate(r):
            if str(val).strip().lower() == "asin":
                asin_col = c
                break
        if asin_col is not None:
            data_rows = rows[1:]
            break
    else:
        data_rows = rows

    seen, result = set(), []
    limit = head or len(data_rows)
    for r in data_rows[:limit]:
        if asin_col is not None:
            vals = [str(r[asin_col]).strip()] if asin_col < len(r) else []
        else:
            vals = [str(v).strip() for v in r if ASIN_RE.match(str(v).strip())]
        for v in vals:
            v = v.upper()
            if not v or v in seen:
                continue
            # 无表头时已按正则过滤；有表头列时也做一次兜底过滤（空/明显非 ASIN 跳过）
            if ASIN_RE.match(v) or (not ASIN_RE.match(v) and len(v) == 10):
                seen.add(v)
                result.append(v)
    return result


def main():
    parser = argparse.ArgumentParser(description="读取 Excel/CSV 中的 ASIN 列表")
    parser.add_argument("file", help="文件路径（.csv/.xlsx/.xlsm/.xls）")
    parser.add_argument("--json", action="store_true", help="输出 JSON 列表")
    parser.add_argument("--sep", default=",", help="输出分隔符（默认逗号）")
    parser.add_argument("--head", type=int, default=None, help="只读前 N 个（防误读整列脏数据）")
    args = parser.parse_args()

    try:
        rows = read_cells(args.file)
        asins = extract_asins(rows, args.head)
    except Exception as e:
        print(f"[read_asins] 读取失败: {e}", file=sys.stderr)
        return 1

    if not asins:
        print("[read_asins] 未识别到 ASIN（文件为空或没有 B 开头 10 位编码）", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(asins, ensure_ascii=False))
    else:
        print(args.sep.join(asins))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
