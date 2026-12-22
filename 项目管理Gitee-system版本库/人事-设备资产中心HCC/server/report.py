# -*- coding: utf-8 -*-
"""服务端月度报表：在线预览与 Excel 导出使用同一批数据（同源）。"""
from __future__ import annotations

import io
import json
import os

from . import config as C
from . import ledger
from . import settings
from . import sheets
from .store import Store

# 台账未配置时给页面/Excel 的提示
LEDGER_MISSING_NOTE = "未配置人员台账，无法生成未采集清单与台账外人员清单"


def _resolve_ledger(settings_data: dict) -> tuple[str, str]:
    """台账来源：环境变量 HCC_LEDGER_PATH 优先，其次 settings.json 的「台账路径」。

    返回 (路径, 来源)；来源为 "env" / "settings" / ""，只有文件真实存在才算有效。
    """
    env_path = (os.environ.get("HCC_LEDGER_PATH") or "").strip()
    if env_path and os.path.isfile(env_path):
        return env_path, "env"
    configured = str(settings_data.get("台账路径") or "").strip()
    if configured and os.path.isfile(configured):
        return configured, "settings"
    return "", ""


def _load_excluded(settings_data: dict) -> dict:
    """排除名单：settings「排除名单」指向的 json，支持 ["姓名"] 或 {"names": [...]}。"""
    path = str(settings_data.get("排除名单") or "").strip()
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return {}
    if isinstance(raw, list):
        names = [str(v).strip() for v in raw if str(v).strip()]
    elif isinstance(raw, dict):
        names = [str(v).strip() for v in (raw.get("names") or []) if str(v).strip()]
    else:
        names = []
    return {"names": names}


def prepare_month_report(store: Store, month: str) -> dict:
    """月度报表数据准备（预览与 xlsx 同源，3.4 契约 1.1）。

    返回 records（本月每设备最新快照，部门/姓名/计算机名排序）、depts（按部门归并）、
    missing（未采集）、extra（台账外）、abnormal（异常）与 ledger 配置信息。
    """
    try:
        cfg = settings.load()
    except OSError:
        cfg = dict(settings.DEFAULTS)
    include_probation = bool(cfg.get("试用期计入未采集"))
    ledger_path, ledger_source = _resolve_ledger(cfg)
    ledger_people: list[dict] = []
    ledger_note = ""
    if ledger_path:
        try:
            ledger_people = ledger.load_ledger(ledger_path)
        except Exception as exc:  # 台账损坏/被占用不应让整个报表 500
            ledger_note = "人员台账读取失败：%s" % exc
    else:
        ledger_note = LEDGER_MISSING_NOTE
    configured = bool(ledger_path) and not ledger_note

    records = store.month_latest_records(month)
    # 3.5 部门主数据：部门表名称精确匹配优先（新增/改名部门独立分组），
    # 历史快照里的旧写法再走 config.norm_dept 兼容（如 IT部 -> IT信息技术部门）。
    known_departments = set(store.department_names())

    def group_department(raw: str) -> str:
        value = str(raw or "").strip()
        if value in known_departments:
            return value
        return C.norm_dept(raw)

    depts: dict[str, list[dict]] = {}
    for rec in records:
        depts.setdefault(group_department(rec.get("部门", "")), []).append(rec)

    if configured:
        excluded = _load_excluded(cfg)
        missing = ledger.find_missing(records, ledger_people, excluded, include_probation)
        extra = ledger.find_extra(records, ledger_people)
    else:
        missing, extra = [], []
    abnormal = ledger.find_abnormal(records)
    return {
        "month": month,
        "records": records,
        "depts": depts,
        "missing": missing,
        "extra": extra,
        "abnormal": abnormal,
        "ledger": {
            "configured": configured,
            "source": ledger_source,
            "include_probation": include_probation,
            "note": ledger_note,
        },
    }


def report_stats(report: dict) -> dict:
    """KPI 统计（页面卡片用）。"""
    return {
        "departments": len(report["depts"]),
        "devices": len(report["records"]),
        "abnormal": len(report["abnormal"]),
        "missing": len(report["missing"]),
        "extra": len(report["extra"]),
        # 硬件变更数暂未接入 changes 统计，保留字段与前端契约一致
        "changes": 0,
    }


def report_sections(report: dict) -> list[dict]:
    """六块展示数据（rows 与 xlsx 单元格完全一致；空表用 empty_message 渲染）。"""
    depts = report["depts"]
    records = report["records"]
    ledger_info = report["ledger"]
    ledger_note = "" if ledger_info["configured"] else ledger_info["note"]

    groups = []
    dept_total = 0
    for dept in sorted(depts):
        rows = sheets.dept_rows(dept, depts[dept])
        dept_total += len(rows)
        groups.append({
            "dept": dept,
            "headers": list(C.DEPT_HDR),
            "rows": rows,
        })
    return [
        {
            "key": "summary",
            "title": "汇总",
            "headers": list(C.SUMMARY_HDR),
            "rows": sheets.summary_rows(depts, report["month"]),
            "count": len(depts),
            "empty_message": "本月暂无采集数据",
            "note": "",
        },
        {
            "key": "departments",
            "title": "部门明细",
            "groups": groups,
            "count": dept_total,
            "empty_message": "本月暂无部门明细",
            "note": "",
        },
        {
            "key": "master",
            "title": "总表",
            "headers": list(C.MASTER_HDR),
            "rows": sheets.master_rows(records),
            "count": len(records),
            "empty_message": "本月暂无采集数据",
            "note": "",
        },
        {
            "key": "missing",
            "title": "未采集清单",
            "headers": list(C.MISSING_HDR),
            "rows": sheets.missing_rows(report["missing"]),
            "count": len(report["missing"]),
            "empty_message": "本月无未采集人员",
            "note": ledger_note,
        },
        {
            "key": "abnormal",
            "title": "异常设备清单",
            "headers": list(C.ABNORMAL_HDR),
            "rows": sheets.abnormal_rows(report["abnormal"]),
            "count": len(report["abnormal"]),
            "empty_message": "本月无异常设备",
            "note": "",
        },
        {
            "key": "extra",
            "title": "台账外人员",
            "headers": list(C.EXTRA_HDR),
            "rows": sheets.extra_rows(report["extra"]),
            "count": len(report["extra"]),
            "empty_message": "台账与采集人员完全一致",
            "note": ledger_note,
        },
    ]


def build_month_xlsx(store: Store, month: str) -> bytes:
    """导出月度 Excel：与 /api/report/preview 使用同一批数据（表名/表头/空态文案不变）。"""
    report = prepare_month_report(store, month)
    wb = sheets.new_workbook()
    sheets.write_summary(wb, report["depts"], month)
    for dept, recs in sorted(report["depts"].items()):
        sheets.write_dept(wb, dept, recs)
    sheets.write_master(wb, report["records"])
    sheets.write_missing(wb, report["missing"], month)
    sheets.write_abnormal(wb, report["abnormal"])
    sheets.write_extra(wb, report["extra"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
