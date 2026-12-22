# -*- coding: utf-8 -*-
"""读回传 JSON：扫月份目录 -> 归一部门 -> 同人同设备去重取最新。"""
import glob
import json
import os

from .config import norm_dept


def _load(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, ValueError) as e:
        return {"_file": os.path.basename(path), "_error": str(e)}
    if not isinstance(rec, dict):
        return {"_file": os.path.basename(path), "_error": "不是 JSON 对象"}
    rec["_file"] = os.path.basename(path)
    rec["_mtime"] = os.path.getmtime(path)
    rec["部门"] = norm_dept(rec.get("部门", ""))
    for k in ("姓名", "职务", "计算机名", "机器指纹"):
        rec[k] = (rec.get(k) or "").strip()
    return rec


def scan(month_dir):
    """返回 (正常记录, 坏文件)。坏文件不静默吞掉，要进汇总报告。"""
    good, bad = [], []
    for path in sorted(glob.glob(os.path.join(month_dir, "*.json"))):
        rec = _load(path)
        if "_error" in rec:
            bad.append(rec)
        else:
            good.append(rec)
    return good, bad


def device_key(rec):
    """设备唯一键：机器指纹优先，退化到计算机名。"""
    return rec.get("机器指纹") or ("名:" + rec.get("计算机名", "")) or rec.get("_file", "")


def person_key(rec):
    return (rec.get("姓名", ""), device_key(rec))


def _rank(rec):
    return (rec.get("上报时间") or rec.get("采集时间") or "", rec.get("_mtime", 0))


def dedupe(records):
    """同 (姓名, 设备) 只留最新一条。返回 (保留列表, 被覆盖条数)。"""
    best = {}
    for rec in records:
        k = person_key(rec)
        cur = best.get(k)
        if cur is None or _rank(rec) > _rank(cur):
            best[k] = rec
    kept = sorted(best.values(), key=lambda r: (r.get("部门", ""), r.get("姓名", "")))
    return kept, len(records) - len(kept)


def order_and_tag(records):
    """按 部门 -> 姓名 -> 采集时间 排好；同人多台上下行挨在一起并打标。"""
    ordered = sorted(records, key=lambda r: (r.get("部门", ""), r.get("姓名", ""),
                                             r.get("采集时间", "")))
    counts, seen = {}, {}
    for rec in ordered:
        name = rec.get("姓名", "")
        counts[name] = counts.get(name, 0) + 1
    for rec in ordered:
        name = rec.get("姓名", "")
        if counts.get(name, 0) > 1:
            seen[name] = seen.get(name, 0) + 1
            rec["_台序"] = seen[name]
            rec["_多台"] = "同人第%d台" % seen[name]
    return ordered


def load_month(month_dir):
    """一步到位：返回 dict(records/bad/depts/dups/month)。"""
    if not os.path.isdir(month_dir):
        raise FileNotFoundError("回传目录不存在：%s" % month_dir)
    raw, bad = scan(month_dir)
    kept, dups = dedupe(raw)
    kept = order_and_tag(kept)
    depts = {}
    for rec in kept:
        depts.setdefault(rec.get("部门") or "未填部门", []).append(rec)
    return {
        "month": os.path.basename(os.path.normpath(month_dir)),
        "records": kept,
        "bad": bad,
        "raw_count": len(raw),
        "dup_count": dups,
        "depts": depts,
    }
