# -*- coding: utf-8 -*-
"""汇总端配置：表头口径（严格按需求文档）、部门归一、默认路径。"""
import os
import re

SERVER_APP = "HostSummary"
SHARE_DEFAULT = r"\\SERVER\主机采集"

# 报表落盘目录：第一个为主，其余为镜像（改 settings.json 的「报表目录」可覆盖）
REPORT_DIRS_DEFAULT = [
    r"\\192.168.0.104\主机采集\报表",
    r"D:\主机采集测试\报表",
]

# ---- 表头（需求文档原文顺序，不得随意增删） ----
SUMMARY_HDR = ["序号", "部门", "电脑数量", "备注"]
DEPT_HDR = ["序号", "采集时间", "姓名", "职务", "部门", "设备类型",
            "主机信息", "操作系统", "数据状态", "备注"]
MASTER_HDR = ["序号", "采集时间", "姓名", "部门", "职务", "设备类型", "操作系统",
              "处理器", "主板", "内存", "核显", "独显", "显示器",
              "磁盘1", "磁盘2", "磁盘3",
              "CPU是否调", "内存是否调", "显卡是否调", "数据状态", "备注"]
MISSING_HDR = ["序号", "部门", "姓名", "设备", "备注"]
EXTRA_HDR = ["序号", "采集时间", "姓名", "部门", "职务", "计算机名", "备注"]
ABNORMAL_HDR = ["序号", "部门", "姓名", "采集时间", "设备类型", "异常说明", "备注"]

# ---- 部门归一 ----
# 3.5 部门主数据：初始部门（按契约 §0 顺序，同时也是种子数据顺序）
DEPT_CANON = ["IT信息技术部门", "JIT运营部", "TEMU运营部", "亚马逊",
              "人事部", "开发部", "财务部", "运营部", "采购部"]
DEPT_ALIAS = {
    # IT
    "IT部": "IT信息技术部门", "IT": "IT信息技术部门", "信息技术部": "IT信息技术部门",
    "IT信息技术部": "IT信息技术部门", "信息技术部门": "IT信息技术部门",
    # 亚马逊
    "亚马逊运营部": "亚马逊", "亚马逊运营": "亚马逊", "亚马逊": "亚马逊",
    # 人事
    "人力资源部": "人事部", "行政部": "人事部", "人事": "人事部",
    # 运营 / TEMU / JIT
    "TEMU运营": "TEMU运营部", "TEMU": "TEMU运营部", "TEMU运营部": "TEMU运营部",
    "JIT运营": "JIT运营部", "JITT运营部": "JIT运营部", "JIT": "JIT运营部",
    # 历史写法：目标部门若不在部门表则保留原值（由 normalize_department 判断）
    "仓储部": "仓库部", "仓库": "仓库部", "仓管部": "仓库部",
    "备用": "备用机", "备用机器": "备用机",
    "总经办": "总经办", "总经理办": "总经办", "总办": "总经办",
    # 台账里的子团队写法，归到主部门
    "运营部美工": "运营部", "运营美工": "运营部", "美工组": "运营部",
    "开发部设计": "开发部", "开发设计": "开发部", "设计组": "开发部",
    "采购部义乌": "采购部", "义乌采购": "采购部",
}
# 去掉 ✔ ✅ 之类标记、首尾装饰符、末尾人数（开发部✅19 -> 开发部）
_NOISE_RE = re.compile(r"[\s✅✔✓❗⚠️*#·]+")
_TAIL_NUM_RE = re.compile(r"\d+$")


def server_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, SERVER_APP)
    os.makedirs(d, exist_ok=True)
    return d


def reports_dir():
    d = os.path.join(server_dir(), "reports")
    os.makedirs(d, exist_ok=True)
    return d


def state_path():
    return os.path.join(server_dir(), "ledger_state.json")


def clean_dept(raw):
    s = _NOISE_RE.sub("", (raw or "").strip())
    s = _TAIL_NUM_RE.sub("", s)
    return s.strip("-_— ")


def _contains_alias(text, alias):
    """英文缩写按词边界匹配，避免 JIT部 命中其中的 IT部。"""
    alias = (alias or "").strip()
    if not alias:
        return False
    prefix = r"(?<![A-Za-z])" if alias[0].isascii() and alias[0].isalpha() else ""
    suffix = r"(?![A-Za-z])" if alias[-1].isascii() and alias[-1].isalpha() else ""
    return bool(re.search(prefix + re.escape(alias) + suffix, text, flags=re.I))


def norm_dept(raw):
    """脏部门名 -> 标准部门名；认不出就返回清洗后的原值（不丢数据）。"""
    s = clean_dept(raw)
    if not s:
        return "未填部门"
    up = s.upper()
    if up in DEPT_ALIAS:
        return DEPT_ALIAS[up]
    for canon in DEPT_CANON:
        if canon.upper() == up:
            return canon
    for alias, canon in DEPT_ALIAS.items():          # 别名被包在长串里，如 "IT部-A班"
        if len(alias) >= 2 and _contains_alias(up, alias):
            return canon
    for canon in DEPT_CANON:
        if _contains_alias(up, canon) or _contains_alias(canon, up):
            return canon
    return s


def month_name(year=None, month=None):
    import datetime
    now = datetime.date.today()
    return "%04d-%02d" % (year or now.year, month or now.month)
