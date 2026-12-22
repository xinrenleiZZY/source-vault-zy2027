import sys, os
from openpyxl import load_workbook
from collections import Counter, defaultdict

def inspect(path):
    print("=" * 80)
    print(f"FILE: {os.path.basename(path)}")
    print("=" * 80)
    wb = load_workbook(path, data_only=True)
    print("SHEETS:", wb.sheetnames)
    for ws in wb.worksheets:
        print("-" * 60)
        print(f"  SHEET: {ws.title}  dims: {ws.dimensions}  rows: {ws.max_row}  cols: {ws.max_column}")
        merged = [str(m) for m in ws.merged_cells.ranges][:10]
        if merged:
            print(f"  MERGED: {merged}")
        rows = list(ws.iter_rows(values_only=True))
        # find header row
        header_idx = 0
        for i, r in enumerate(rows[:5]):
            non_empty = [c for c in r if c is not None and str(c).strip()]
            if len(non_empty) >= 2:
                header_idx = i
                header = [str(c).strip() if c else "" for c in r]
                print(f"  HEADER (R{i+1}): {header}")
                break
        else:
            print("  (no clear header)")
            header = []

        # print first 20 data rows
        data = rows[header_idx+1:]
        for i, r in enumerate(data[:20], header_idx+2):
            vals = [("" if v is None else str(v).strip()) for v in r]
            while vals and vals[-1] == "":
                vals.pop()
            if not vals:
                continue
            print(f"  R{i}: " + " | ".join(vals))

        # summary stats
        valid = [r for r in data if r[0] is not None and str(r[0]).strip()]
        print(f"  TOTAL VALID ROWS: {len(valid)}")
        if valid and header:
            for col_idx, col_name in enumerate(header):
                if col_idx == 0:
                    continue
                if col_name:
                    vals = [str(r[col_idx]).strip() for r in valid if col_idx < len(r) and r[col_idx] is not None]
                    c = Counter(vals)
                    if c and len(c) <= 20:
                        print(f"  [{col_name}] unique={len(c)}: " + ", ".join(f"{k}={v}" for k,v in c.most_common(20)))
    print()

if __name__ == "__main__":
    if len(sys.argv) > 1:
        files = sys.argv[1:]
    else:
        files = [
            r"E:\ZY2026\人事-考勤系统\attendance-svc\docs\全部同事对应部门以及班次和规则2026.11.27.xlsx",
        ]
        base = r"E:\ZY2026\人事-考勤系统\attendance-svc\docs\飞书12月多公司主体排班"
        for fn in sorted(os.listdir(base)):
            if fn.endswith(".xlsx"):
                files.append(os.path.join(base, fn))
    for f in files:
        inspect(f)
