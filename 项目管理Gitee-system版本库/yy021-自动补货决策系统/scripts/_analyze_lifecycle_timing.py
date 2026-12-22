# -*- coding: utf-8 -*-
"""分析节日生命周期时间点 xlsx：找出无法解析/非纯时间描述的单元格"""
import sys
import re

sys.path.insert(0, "/app")

from openpyxl import load_workbook
from app.services.festival_lifecycle import parse_stage

PATH = "/app/lifecycle_timing.xlsx"
STAGES = [("启动期", 4), ("增长期", 5), ("热卖期", 6), ("成熟期", 7), ("下降期", 8)]


def main():
    wb = load_workbook(PATH, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    print(f"文件: {PATH}\n工作表: {ws.title}  总行: {len(rows)}  列数: {ws.max_column}")
    print("表头:", [str(c) if c is not None else "" for c in rows[0]][:10])

    total = 0
    problems = []
    parse_fail = 0
    for idx, row in enumerate(rows[1:], start=2):
        if not row or not row[0] or not str(row[0]).strip():
            continue
        festival = str(row[0]).strip()
        total += 1
        row_problems = []
        for name, col in STAGES:
            val = row[col] if col < len(row) else None
            if val is None or str(val).strip() in ("", "-", "None"):
                continue
            text = str(val).strip()
            r = parse_stage(text)
            if not r:
                parse_fail += 1
                row_problems.append(f"{name}=「{text}」(无法解析)")
            elif text.isdigit() and len(text) >= 4:
                row_problems.append(f"{name}=「{text}」(数字序列号)")
        note = str(row[9]).strip() if len(row) > 9 and row[9] else ""
        if note:
            row_problems.append(f"备注=「{note}」")
        if row_problems:
            problems.append((festival, row_problems))

    print(f"\n数据行: {total}  有问题行: {len(problems)}  无法解析单元格: {parse_fail}\n")
    for festival, probs in problems:
        print(f"[{festival}]")
        for p in probs:
            print(f"    {p}")

    # 全表扫描：列出所有含中文描述/日期文字但无法解析的单元格
    print("\n===== 含描述性文字的单元格（无法解析） =====")
    for idx, row in enumerate(rows[1:], start=2):
        if not row or not row[0] or not str(row[0]).strip():
            continue
        festival = str(row[0]).strip()
        for name, col in STAGES:
            val = row[col] if col < len(row) else None
            if val is None or str(val).strip() in ("", "-", "None"):
                continue
            text = str(val).strip()
            if not parse_stage(text):
                print(f"行{idx} [{festival}] {name}=「{text}」")


if __name__ == "__main__":
    main()
