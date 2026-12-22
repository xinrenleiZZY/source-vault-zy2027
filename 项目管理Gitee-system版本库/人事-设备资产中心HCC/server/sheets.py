# -*- coding: utf-8 -*-
"""出表：汇总 / 部门表 / 总表 / 未采集清单 / 异常设备清单。"""
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import config as C

HDR_FILL = PatternFill("solid", fgColor="D9E1F2")
HDR_FONT = Font(bold=True, size=11)
TITLE_FONT = Font(bold=True, size=14)
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(vertical="center", wrap_text=True)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)


def hw_text(rec):
    """部门表「主机信息」列：一格里多行，跟人事看的旧表习惯一致。"""
    pairs = (("处理器", "处理器"), ("主板", "主板"), ("内存", "内存"),
             ("核显", "核显"), ("独显", "独显"), ("显示器", "显示器"),
             ("磁盘1", "磁盘1"), ("磁盘2", "磁盘2"), ("磁盘3", "磁盘3"))
    lines = ["%s：%s" % (lab, (rec.get(key) or "").strip())
             for lab, key in pairs if (rec.get(key) or "").strip()]
    return "\n".join(lines) or "（未采集到硬件信息）"


def _width(text):
    return sum(2 if ord(ch) > 127 else 1 for ch in str(text))


def _write_header(ws, hdr, widths=None):
    ws.append(hdr)
    for j, _ in enumerate(hdr, start=1):
        cell = ws.cell(row=1, column=j)
        cell.fill, cell.font, cell.border = HDR_FILL, HDR_FONT, BORDER
        cell.alignment = CENTER
        letter = get_column_letter(j)
        if widths and j - 1 < len(widths) and widths[j - 1]:
            ws.column_dimensions[letter].width = widths[j - 1]
    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 22


def _fill(ws, rows, widths=None, center_cols=()):
    for row in rows:
        ws.append(row)
    for i in range(2, ws.max_row + 1):
        for j in range(1, ws.max_column + 1):
            cell = ws.cell(row=i, column=j)
            cell.border = BORDER
            cell.alignment = CENTER if j in center_cols else WRAP
    if widths:
        for j, w in enumerate(widths, start=1):
            if w:
                ws.column_dimensions[get_column_letter(j)].width = w


# ---------------------------------------------------------------- 行构造函数
# 3.4：Excel 导出与在线预览共用同一批行数据（契约 1.1），write_* 内部只负责落表与样式。
def summary_rows(depts, month):
    """汇总表数据行（含最后的「合计」行）。"""
    rows, total = [], 0
    for i, (dept, recs) in enumerate(sorted(depts.items()), start=1):
        rows.append([i, dept, len(recs), ""])
        total += len(recs)
    rows.append(["", "合计", total, "统计月份 %s" % month])
    return rows


def dept_rows(dept, recs, state=None):
    """部门明细数据行。"""
    from .ledger import change_flags, prev_hw
    rows = []
    for i, rec in enumerate(recs, start=1):
        flags = change_flags(rec, prev_hw(state or {}, rec))
        note = _note(rec, flags)
        rows.append([i, rec.get("采集时间", ""), rec.get("姓名", ""),
                     rec.get("职务", ""), dept,
                     rec.get("设备类型", ""), hw_text(rec), rec.get("操作系统", ""),
                     rec.get("数据状态", ""), note])
    return rows


def master_rows(records, state=None):
    """总表数据行。"""
    from .ledger import change_flags, prev_hw
    rows = []
    for i, rec in enumerate(records, start=1):
        flags = change_flags(rec, prev_hw(state or {}, rec))
        rows.append([i, rec.get("采集时间", ""), rec.get("姓名", ""), rec.get("部门", ""),
                     rec.get("职务", ""), rec.get("设备类型", ""), rec.get("操作系统", ""),
                     rec.get("处理器", ""), rec.get("主板", ""), rec.get("内存", ""),
                     rec.get("核显", ""), rec.get("独显", ""), rec.get("显示器", ""),
                     rec.get("磁盘1", ""), rec.get("磁盘2", ""), rec.get("磁盘3", ""),
                     flags["CPU是否调"], flags["内存是否调"], flags["显卡是否调"],
                     rec.get("数据状态", ""), _note(rec, flags)])
    return rows


def missing_rows(rows):
    """未采集清单数据行（空表占位行由 write_missing 负责）。"""
    return [[i, r["部门"], r["姓名"], r["设备"], r["备注"]]
            for i, r in enumerate(rows, start=1)]


def extra_rows(records):
    """台账外人员数据行（空表占位行由 write_extra 负责）。"""
    data = []
    for i, rec in enumerate(records, start=1):
        data.append([i, rec.get("采集时间", ""), rec.get("姓名", ""), rec.get("部门", ""),
                     rec.get("职务", ""), rec.get("计算机名", ""),
                     "台账查无此人（新入职未登记 / 已离职 / 姓名写法不一致）"])
    return data


def abnormal_rows(records, state=None):
    """异常设备清单数据行（空表占位行由 write_abnormal 负责）。"""
    from .ledger import change_flags, prev_hw
    data = []
    for i, rec in enumerate(records, start=1):
        flags = change_flags(rec, prev_hw(state or {}, rec))
        changed = [k for k, v in flags.items() if v == "是"]
        note = ("硬件变动：" + "、".join(changed)) if changed else (rec.get("备注") or "")
        data.append([i, rec.get("部门", ""), rec.get("姓名", ""), rec.get("采集时间", ""),
                     rec.get("设备类型", ""), rec.get("异常说明") or "—", note])
    return data


def write_summary(wb, depts, month):
    ws = wb.create_sheet("汇总")
    hdr = list(C.SUMMARY_HDR)
    _write_header(ws, hdr, [8, 22, 12, 30])
    rows = summary_rows(depts, month)
    _fill(ws, rows, center_cols=(1, 3))
    ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    ws.cell(row=ws.max_row, column=2).font = Font(bold=True)
    ws.cell(row=ws.max_row, column=3).font = Font(bold=True)
    return ws


def write_dept(wb, dept, recs, state=None):
    ws = wb.create_sheet(_sheet_name(dept, wb))
    _write_header(ws, list(C.DEPT_HDR), [6, 19, 14, 12, 14, 10, 58, 20, 10, 18])
    rows = dept_rows(dept, recs, state)
    _fill(ws, rows, center_cols=(1, 4, 6, 9))
    for i in range(2, ws.max_row + 1):
        ws.row_dimensions[i].height = 96
    return ws


def write_master(wb, records, state=None):
    ws = wb.create_sheet("总表")
    _write_header(ws, list(C.MASTER_HDR),
                  [6, 19, 12, 14, 12, 10, 18, 30, 32, 26, 22, 26, 28, 22, 22, 22,
                   10, 10, 10, 10, 20])
    rows = master_rows(records, state)
    _fill(ws, rows, center_cols=(1, 6, 17, 18, 19, 20))
    for i in range(2, ws.max_row + 1):
        ws.row_dimensions[i].height = 48
    ws.auto_filter.ref = "A1:%s%d" % (get_column_letter(ws.max_column), max(1, ws.max_row))
    return ws


def write_missing(wb, rows, month, empty_message=None):
    ws = wb.create_sheet("未采集清单")
    _write_header(ws, list(C.MISSING_HDR), [6, 16, 14, 26, 26])
    data = missing_rows(rows)
    if not data:
        data = [["", "—", "—", empty_message or "本月无未采集人员", ""]]
    _fill(ws, data, center_cols=(1,))
    ws.cell(row=1, column=1).comment = None
    return ws


def write_extra(wb, records, empty_message=None):
    """台账外人员：采集名单里出现、但台账查不到的人。"""
    ws = wb.create_sheet("台账外人员")
    _write_header(ws, list(C.EXTRA_HDR), [6, 19, 14, 16, 18, 20, 34])
    data = extra_rows(records)
    if not data:
        data = [["", "—", "—", "—", "—", "—",
                 empty_message or "台账与采集人员完全一致"]]
    _fill(ws, data, center_cols=(1,))
    return ws


def write_abnormal(wb, records, state=None):
    ws = wb.create_sheet("异常设备清单")
    _write_header(ws, list(C.ABNORMAL_HDR), [6, 16, 14, 19, 10, 40, 24])
    data = abnormal_rows(records, state)
    if not data:
        data = [["", "—", "—", "—", "—", "本月无异常设备", ""]]
    _fill(ws, data, center_cols=(1, 5))
    return ws


def _note(rec, flags):
    bits = []
    if rec.get("_多台"):
        bits.append(rec["_多台"])
    changed = [k.replace("是否调", "") for k, v in flags.items() if v == "是"]
    if changed:
        bits.append("硬件变动：" + "、".join(changed))
    if rec.get("数据状态") == "异常":
        bits.append(rec.get("异常说明") or "异常")
    src = rec.get("上报来源", "")
    if src and src != "collector":
        bits.append("来源：" + src)
    return "；".join(bits)


def _sheet_name(dept, wb):
    base = "".join(c for c in str(dept) if c not in '[]:*?/\\')[:28] or "未填部门"
    name, n = base, 2
    while name in wb.sheetnames:
        name = "%s%d" % (base[:26], n)
        n += 1
    return name


def new_workbook():
    wb = Workbook()
    wb.remove(wb.active)
    return wb


def save(wb, path):
    """先写 .tmp 再原子替换，避免半截文件。"""
    tmp = path + ".tmp"
    wb.save(tmp)
    import os
    os.replace(tmp, path)
    return path
