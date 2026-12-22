# -*- coding: utf-8 -*-
"""台账比对：未采集清单、硬件变更标记、离职/报损排除。"""
import json
import os

from .config import state_path

HW_FIELDS = (("CPU是否调", ("处理器",)),
             ("内存是否调", ("内存",)),
             ("显卡是否调", ("核显", "独显")))
HEADER_WORDS = ("姓名", "部门", "职务", "状态", "试用")

# 台账里写了这些词 = 已离职/不算在职
LEFT_WORDS = ("离职", "已离", "辞职", "辞退", "调出", "退工", "不在职")


def load_state():
    try:
        with open(state_path(), "r", encoding="utf-8") as f:
            st = json.load(f)
        if isinstance(st, dict):
            st.setdefault("hw", {})
            st.setdefault("people", {})
            return st
    except (OSError, ValueError):
        pass
    return {"hw": {}, "people": {}}


def save_state(state):
    tmp = state_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, state_path())


# ---------------------------------------------------------------- 台账来源
def load_ledger(path):
    """人员台账：姓名/部门/职务。支持 .json 或 .xlsx（表头含"姓名"的任意 sheet）。"""
    if not path or not os.path.exists(path):
        return []
    if path.lower().endswith(".json"):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [p for p in data if isinstance(p, dict)] if isinstance(data, list) else []
    return _ledger_from_xlsx(path)


def _ledger_from_xlsx(path):
    """读台账。除了列值，还认两种「标记」：状态列写离职/试用，或姓名格被标黄。"""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)      # 要读填色，不能用 read_only
    out = []
    try:
        for ws in wb.worksheets:
            rows = [[c.value for c in r] for r in ws.iter_rows()]
            cols, start = _find_header(rows)
            if not cols:
                continue
            for i in range(start, len(rows)):
                person = _row_to_person(rows[i], cols)
                if not person:
                    continue
                name_col = cols.get("姓名", 0) + 1
                if _is_marked(ws.cell(row=i + 1, column=name_col)):
                    person.setdefault("试用期", True)
                    person["试用期"] = True
                out.append(person)
    finally:
        wb.close()
    return out


def _is_marked(cell):
    """姓名格被标黄/标橙 = 手工标记（现在用来标试用期）。"""
    f = getattr(cell, "fill", None)
    if not f or not f.patternType:
        return False
    rgb = getattr(f.start_color, "rgb", None)
    if not isinstance(rgb, str) or len(rgb) < 6:
        return False
    try:
        r, g, b = int(rgb[-6:-4], 16), int(rgb[-4:-2], 16), int(rgb[-2:], 16)
    except ValueError:
        return False
    return r > 200 and g > 140 and b < 130                 # FFC000 / FFFF00 一类


def _is_left(person):
    """状态列写了离职之类 -> 不再纳入未采集核查。"""
    status = (person.get("状态") or "")
    return any(w in status for w in LEFT_WORDS)


def _find_header(rows):
    """找到含"姓名"的表头行，返回 ({字段: 列号}, 数据起始行)。"""
    for i, row in enumerate(rows[:10]):
        cells = [str(c).strip() if c is not None else "" for c in row]
        if not any("姓名" in c for c in cells):
            continue
        cols = {}
        for j, cell in enumerate(cells):
            for word in HEADER_WORDS:
                if word in cell and word not in cols:
                    cols[word] = j
        if "姓名" in cols:
            return cols, i + 1
    return {}, 0


def _row_to_person(row, cols):
    def pick(word):
        j = cols.get(word)
        return str(row[j]).strip() if j is not None and j < len(row) and row[j] is not None else ""

    name = pick("姓名")
    if not name or name in ("姓名", "岗位+姓名", "职位+姓名"):
        return None
    person = {"姓名": name, "部门": pick("部门"), "职务": pick("职务")}
    status = pick("状态")
    if status:
        person["状态"] = status
    if pick("试用"):
        person["试用期"] = True
    return person


# ---------------------------------------------------------------- 比对
def find_missing(records, ledger, excluded=None, include_probation=False):
    """台账有、本月没采 且 不是在离职/试用期 -> 未采集清单。"""
    excluded = excluded or {}
    have = {(r.get("姓名") or "").strip() for r in records}
    gone = set(excluded.get("names") or ())
    rows = []
    for p in ledger:
        name = (p.get("姓名") or "").strip()
        if not name or name in have or name in gone:
            continue
        if _is_left(p):
            continue
        if p.get("试用期") and not include_probation:
            continue
        rows.append({"部门": p.get("部门", ""), "姓名": name,
                     "设备": p.get("设备") or "—", "备注": ""})
    return rows


def find_extra(records, ledger):
    """采了但台账里没这个人：新人未入台账 / 已离职还在采 / 姓名写法不一致。"""
    known = {(p.get("姓名") or "").strip() for p in ledger if p.get("姓名")}
    if not known:
        return []
    rows = []
    for rec in records:
        name = (rec.get("姓名") or "").strip()
        if name and name in known:
            continue
        rows.append(rec)
    return rows


def find_abnormal(records):
    """数据状态=异常 或 备注里报故障 -> 异常设备清单。"""
    rows = []
    for rec in records:
        if rec.get("数据状态") == "异常" or rec.get("异常说明"):
            rows.append(rec)
    return rows


def change_flags(rec, prev):
    """与上月硬件比：变了=是，没变=否，首次=—。"""
    if not prev:
        return {flag: "—" for flag, _ in HW_FIELDS}
    out = {}
    for flag, keys in HW_FIELDS:
        cur_v = "|".join((rec.get(k) or "").strip() for k in keys)
        old_v = "|".join((prev.get(k) or "").strip() for k in keys)
        out[flag] = "否" if cur_v == old_v else "是"
    return out


def snapshot(records, prev_state=None):
    """生成本月硬件快照，供下月比对；返回新的 state。"""
    st = prev_state or load_state()
    hw = {}
    for rec in records:
        key = "%s|%s" % ((rec.get("姓名") or "").strip(),
                         rec.get("机器指纹") or rec.get("计算机名") or "")
        hw[key] = {k: rec.get(k, "") for k in
                   ("处理器", "内存", "核显", "独显", "采集时间", "部门", "计算机名")}
    st["hw"] = hw
    st["month_updated"] = True
    return st


def prev_hw(state, rec):
    key = "%s|%s" % ((rec.get("姓名") or "").strip(),
                     rec.get("机器指纹") or rec.get("计算机名") or "")
    return (state.get("hw") or {}).get(key)
