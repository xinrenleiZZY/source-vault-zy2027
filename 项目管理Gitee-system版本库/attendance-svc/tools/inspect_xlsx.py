import sys
from openpyxl import load_workbook

path = r"E:\ZY2026\人事-考勤系统\attendance-svc\全部同事对应部门以及班次2026.11.24.xlsx"
wb = load_workbook(path, data_only=True)
print("SHEETS:", wb.sheetnames)
for ws in wb.worksheets:
    print("=" * 60)
    print("SHEET:", ws.title, "dims:", ws.dimensions, "max_row:", ws.max_row, "max_col:", ws.max_column)
    merged = [str(m) for m in ws.merged_cells.ranges][:20]
    print("MERGED:", merged)
    rows = list(ws.iter_rows(values_only=True))
    for i, row in enumerate(rows[:40], 1):
        vals = [("" if v is None else str(v)) for v in row]
        while vals and vals[-1] == "":
            vals.pop()
        print(f"R{i}: " + " | ".join(vals))
    print("... total rows:", len(rows))
