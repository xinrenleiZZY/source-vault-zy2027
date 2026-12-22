# -*- coding: utf-8 -*-
"""临时：分析 Excel 各时间列的取值格式"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openpyxl import load_workbook

XLSX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "docs", "更新版-产品生命周期时间点2026.7.30.xlsx")
wb = load_workbook(XLSX, data_only=True)
ws = wb.worksheets[0]

HEADERS = ['节日', '上架时间', '节日时间', '结束时间', '启动期', '增长期', '热卖期', '成熟期', '下降期']
rows = []
for row in ws.iter_rows(min_row=2, values_only=True):
    if any(c is not None and str(c).strip() for c in row):
        rows.append(row)

for col_idx in range(1, 9):
    col_vals = []
    for r in rows:
        v = r[col_idx]
        if v is None or str(v).strip() == "":
            continue
        if isinstance(v, (int, float)):
            # Excel 序列号转日期
            from datetime import datetime, timedelta
            try:
                dt = datetime(1899, 12, 30) + timedelta(days=int(v))
                col_vals.append(f"[序列号:{v}→{dt.date()}]")
            except Exception:
                col_vals.append(f"[数字:{v}]")
        elif isinstance(v, datetime):
            col_vals.append(f"[datetime:{v.date()}]")
        else:
            col_vals.append(str(v).replace("\n", "\\n"))
    print(f"\n===== 列 {col_idx}: {HEADERS[col_idx]} ({len(col_vals)} 个非空) =====")
    for v in col_vals:
        print(f"  {v}")
