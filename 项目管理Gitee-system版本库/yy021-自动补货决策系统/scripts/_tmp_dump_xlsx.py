# -*- coding: utf-8 -*-
"""临时：读取产品生命周期时间点 Excel，dump 全部行和列内容"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openpyxl import load_workbook

XLSX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "docs", "更新版-产品生命周期时间点2026.7.30.xlsx")

wb = load_workbook(XLSX, data_only=True)
for ws in wb.worksheets:
    print(f"=== Sheet: {ws.title} | 行数={ws.max_row} 列数={ws.max_column} ===")
    for row in ws.iter_rows(values_only=True):
        # 只打印非空行
        if any(c is not None and str(c).strip() for c in row):
            print(row)
    print()
