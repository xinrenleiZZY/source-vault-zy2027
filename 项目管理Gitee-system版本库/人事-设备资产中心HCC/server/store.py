# -*- coding: utf-8 -*-
"""HCC 服务端持久层：SQLite 单文件数据库，适合内网单机 Docker 部署。"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import uuid
from typing import Any

from . import config as C

# 3.1 契约：这些绑定状态表示设备已回收/归还，agent 的 push / heartbeat / 归还申请接口需要返回 409
RECYCLED_BINDING_STATUSES = frozenset({"设备回收", "离职设备回收", "设备正常归还"})
# 归还申请类型 -> 验收后解除绑定时的绑定状态
RETURN_KIND_TO_BINDING = {"离职设备归还": "离职设备回收", "设备归还": "设备正常归还"}
# 绑定状态 -> 租约关闭后的状态
BINDING_TO_LEASE_STATUS = {"设备回收": "已回收", "离职设备回收": "离职回收",
                           "设备正常归还": "已归还"}
RETURN_REQUEST_KINDS = ("离职设备归还", "设备归还")
UNBIND_KINDS = ("设备回收", "离职设备回收", "设备正常归还")
# 归还申请状态：待验收 -> 已验收（管理员确认）/ 已取消（解绑或重新绑定时清理遗留申请）
RETURN_STATUS_PENDING = "待验收"
RETURN_STATUS_ACCEPTED = "已验收"
RETURN_STATUS_CANCELLED = "已取消"

# 3.1 契约：配件变更检测字段及配件分类（/api/parts-changes 使用）
PART_FIELD_CATEGORY = {
    "处理器": "CPU",
    "主板": "主板",
    "内存": "内存",
    "核显": "显卡",
    "独显": "显卡",
    "显示器": "显示器",
    "磁盘1": "硬盘",
    "磁盘2": "硬盘",
    "磁盘3": "硬盘",
    "设备序列号": "整机",
}
CHANGE_FIELDS = tuple(PART_FIELD_CATEGORY)
PART_CATEGORY_FIELDS: dict[str, tuple[str, ...]] = {}
for _field, _part in PART_FIELD_CATEGORY.items():
    PART_CATEGORY_FIELDS[_part] = PART_CATEGORY_FIELDS.get(_part, ()) + (_field,)


def now_text() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _loads(value: str | None) -> dict:
    try:
        item = json.loads(value or "{}")
        return item if isinstance(item, dict) else {}
    except (TypeError, ValueError):
        return {}


def _pick(data: dict, *keys: str) -> str:
    for key in keys:
        value = data.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _row_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


# --------------------------------------------------------- 3.7 硬件基线 / 差异比对
HARDWARE_CATEGORIES = ("处理器", "内存", "硬盘", "显卡")
_DDR_TYPES = {20: "DDR", 21: "DDR2", 24: "DDR3", 26: "DDR4", 34: "DDR5"}
_VIRTUAL_GPU_RE = re.compile(
    r"Microsoft|Basic|Oray|Sunlogin|ToDesk|Virtual|虚拟|Remote|Parsec", re.I
)
_MEM_LAYOUT_RE = re.compile(
    r"[（(]\s*(\d+(?:\.\d+)?)\s*GB\s*[×xX*]\s*(\d+)\s*[）)]"
)
_MEM_GROUP_RE = re.compile(r"[（(]([^）)]*?GB[^）)]*)[）)]")
_CAPACITY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(TB|GB)\b", re.I)
_DISK_KEY_RE = re.compile(r"^磁盘(\d+)$")


def _to_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _capacity_gb(text: Any) -> float:
    """从磁盘文本（如「致态 Ti600 1TB（1024GB）」）解析容量 GB，取最后一个容量值。"""
    matches = list(_CAPACITY_RE.finditer(str(text or "")))
    if not matches:
        return 0.0
    last = matches[-1]
    number = _to_float(last.group(1))
    return number * 1000.0 if last.group(2).upper() == "TB" else number


def _parse_raw_summary(payload: dict) -> dict:
    """解析 payload 的「原始摘要」结构化 JSON（Processors/Memory/Disks/GPUs）。

    原始摘要可能被 collector 截断成非法 JSON，解析失败返回 {} 走文本兜底。
    """
    raw = payload.get("原始摘要")
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _cpu_spec(payload: dict, raw: dict) -> dict:
    names = []
    for processor in raw.get("Processors") or []:
        name = str(processor.get("Name") or "").strip()
        if name:
            names.append(name)
    if not names:
        text = str(payload.get("处理器") or "").strip()
        if text:
            names = [text]
    return {"text": " / ".join(names), "models": names}


def _memory_spec(payload: dict, raw: dict) -> dict:
    sizes: list[int] = []
    speed = 0
    for stick in raw.get("Memory") or []:
        capacity = _to_float(stick.get("CapacityGB"))
        if capacity > 0:
            sizes.append(int(round(capacity)))
        speed = max(speed, int(_to_float(stick.get("SpeedMHz"))))
    if sizes:
        sizes.sort()
        if len(set(sizes)) == 1:
            text = "%dGB×%d" % (sizes[0], len(sizes))
        else:
            text = "+".join("%dGB" % size for size in sizes)
        return {"text": text, "count": len(sizes), "sizes": sizes, "speed": speed}
    # 文本兜底：优先「（32GB×2）」，其次「（16GB+8GB）」，最后取首个容量
    text_raw = str(payload.get("内存") or "").strip()
    count = None
    layout = _MEM_LAYOUT_RE.search(text_raw)
    if layout:
        stick = int(round(_to_float(layout.group(1))))
        count = int(layout.group(2))
        sizes = [stick] * count
    else:
        group = _MEM_GROUP_RE.search(text_raw)
        if group:
            sizes = [int(round(_to_float(value))) for value in
                     re.findall(r"(\d+(?:\.\d+)?)\s*GB", group.group(1))]
            count = len(sizes) if sizes else None
    if not sizes:
        cap = _CAPACITY_RE.search(text_raw)
        if cap:
            sizes = [int(round(_to_float(cap.group(1))))]
    display = text_raw
    if sizes:
        if len(set(sizes)) == 1 and (count or len(sizes)) > 1:
            display = "%dGB×%d" % (sizes[0], count or len(sizes))
        elif len(set(sizes)) == 1:
            display = "%dGB" % sizes[0]
        else:
            display = "+".join("%dGB" % size for size in sizes)
    return {"text": display, "count": count, "sizes": sorted(sizes), "speed": speed}


def _disk_spec(payload: dict, raw: dict) -> dict:
    entries: list[dict] = []
    for disk in raw.get("Disks") or []:
        model = str(disk.get("Model") or "").strip()
        size = int(round(_to_float(disk.get("SizeGB"))))
        if model or size:
            entries.append({"model": model, "size": size})
    if not entries:
        disk_keys = sorted(
            (key for key in payload if _DISK_KEY_RE.match(str(key))),
            key=lambda key: int(_DISK_KEY_RE.match(str(key)).group(1)),
        )
        for key in disk_keys:
            text = str(payload.get(key) or "").strip()
            if not text:
                continue
            model = re.sub(r"[（(][^）)]*[）)]\s*$", "", text).strip() or text
            entries.append({"model": model, "size": int(round(_capacity_gb(text)))})
    sizes = sorted(entry["size"] for entry in entries if entry["size"] > 0)
    display = " / ".join(entry["model"] for entry in entries if entry["model"])
    if not display and sizes:
        display = "+".join("%dGB" % size for size in sizes)
    return {
        "text": display, "count": len(entries) or None, "sizes": sizes,
        "models": [entry["model"] for entry in entries],
    }


def _gpu_spec(payload: dict, raw: dict) -> dict:
    models = []
    for gpu in raw.get("GPUs") or []:
        name = str(gpu.get("Name") or "").strip()
        if not name or _VIRTUAL_GPU_RE.search(name):
            continue
        ram = _to_float(gpu.get("VideoRAMGB"))
        models.append(name + (("（%gGB）" % ram) if ram else ""))
    if not models:
        for key in ("核显", "独显"):
            text = str(payload.get(key) or "").strip()
            if text:
                models.append(text)
    return {"text": " / ".join(models), "models": models}


def _hardware_spec(payload: dict) -> dict:
    data = payload if isinstance(payload, dict) else {}
    raw = _parse_raw_summary(data)
    return {
        "处理器": _cpu_spec(data, raw),
        "内存": _memory_spec(data, raw),
        "硬盘": _disk_spec(data, raw),
        "显卡": _gpu_spec(data, raw),
    }


def _hardware_display(payload: dict) -> dict:
    spec = _hardware_spec(payload)
    return {key: spec[key]["text"] for key in HARDWARE_CATEGORIES}


def _compare_models(base_spec: dict, current_spec: dict) -> str | None:
    base, current = base_spec["models"], current_spec["models"]
    if base == current:
        return None
    if base and not current:
        return "配件缺失"
    if current and not base:
        return "新增硬件"
    if len(current) < len(base):
        return "配件缺失"
    if len(current) > len(base):
        return "新增硬件"
    return "配件更换"


def _compare_parts(base_spec: dict, current_spec: dict,
                   compare_models: bool = False) -> str | None:
    """内存/硬盘：比较数量 + 单条容量（同数量不同容量=配件更换）。

    compare_models=True（硬盘）：数量与容量都相同但型号变化，也视为配件更换。
    """
    if not base_spec["text"] and not current_spec["text"]:
        return None
    if base_spec["text"] and not current_spec["text"]:
        return "配件缺失"
    if current_spec["text"] and not base_spec["text"]:
        return "新增硬件"
    base_count = base_spec["count"] or len(base_spec["sizes"])
    current_count = current_spec["count"] or len(current_spec["sizes"])
    if base_count and current_count:
        if current_count < base_count:
            return "配件缺失"
        if current_count > base_count:
            return "新增硬件"
        if base_spec["sizes"] != current_spec["sizes"]:
            return "配件更换"
        if (compare_models and base_spec.get("models") and current_spec.get("models")
                and base_spec["models"] != current_spec["models"]):
            return "配件更换"
        return None
    base_total = sum(base_spec["sizes"])
    current_total = sum(current_spec["sizes"])
    if base_total and current_total:
        if current_total < base_total:
            return "配件缺失"
        if current_total > base_total:
            return "新增硬件"
        return "配件更换" if base_spec["text"] != current_spec["text"] else None
    return "配件更换" if base_spec["text"] != current_spec["text"] else None


def _diff_detail(category: str, change: str, base_spec: dict,
                 current_spec: dict) -> str:
    label = "CPU" if category == "CPU" else category
    if change == "配件缺失":
        return "%s「%s」在离职当前缺失" % (label, base_spec["text"])
    if change == "新增硬件":
        return "入职基线无 %s，离职当前为「%s」" % (label, current_spec["text"])
    return "%s 由「%s」变为「%s」" % (label, base_spec["text"], current_spec["text"])


def _build_hardware_diff(baseline_payload: dict, current_payload: dict) -> dict:
    """生成 3.7 硬件差异（CPU/内存/硬盘/显卡 → 配件缺失/配件更换/新增硬件）。"""
    base = _hardware_spec(baseline_payload)
    current = _hardware_spec(current_payload)
    rules = (
        ("CPU", "处理器", _compare_models),
        ("内存", "内存", _compare_parts),
        ("硬盘", "硬盘",
         lambda base_spec, current_spec: _compare_parts(
             base_spec, current_spec, compare_models=True)),
        ("显卡", "显卡", _compare_models),
    )
    items = []
    for category, key, comparator in rules:
        base_spec, current_spec = base[key], current[key]
        change = comparator(base_spec, current_spec)
        if not change:
            continue
        items.append({
            "category": category,
            "change": change,
            "baseline": base_spec["text"],
            "current": current_spec["text"],
            "detail": _diff_detail(category, change, base_spec, current_spec),
        })
    baseline_display = {key: base[key]["text"] for key in HARDWARE_CATEGORIES}
    current_display = {key: current[key]["text"] for key in HARDWARE_CATEGORIES}
    return {
        "status": "有差异" if items else "一致",
        "items": items,
        "baseline": baseline_display,
        "current": current_display,
    }


def _diff_summary(diff: dict) -> str:
    """差异摘要文本（写入 hardware_reports.summary / 列表展示）。"""
    items = diff.get("items") or []
    if not items:
        return "硬件一致"
    return "；".join("%s：%s" % (item.get("category", ""), item.get("change", ""))
                    for item in items)


def _asset_hardware(payload: dict) -> dict:
    """设备资产查询用硬件展示文本：CPU/内存/硬盘/显卡（取最新快照口径）。"""
    spec = _hardware_spec(payload if isinstance(payload, dict) else {})
    return {
        "CPU": spec["处理器"]["text"],
        "内存": spec["内存"]["text"],
        "硬盘": spec["硬盘"]["text"],
        "显卡": spec["显卡"]["text"],
    }


class _ClosingConnection(sqlite3.Connection):
    """sqlite 的连接上下文只负责提交，这里额外关闭，避免 Windows 文件句柄残留。"""

    def __exit__(self, exc_type, exc_value, traceback):
        result = super().__exit__(exc_type, exc_value, traceback)
        self.close()
        return result


class Store:
    def __init__(self, path: str):
        self.path = path
        self._init_lock = threading.Lock()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.init_db()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=20, factory=_ClosingConnection)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        # 2026-11-16：Windows Docker 绑定挂载（9p/virtiofs）下 WAL 的 -wal/-shm 文件
        # 在容器强制重建/跨系统并发访问时可能丢失，导致 "database disk image is malformed"。
        # 库很小（几 MB）、uvicorn 单 workers，改用回滚日志模式更稳；可用 HCC_DB_JOURNAL=WAL 恢复旧行为。
        journal = (os.environ.get("HCC_DB_JOURNAL") or "DELETE").strip().upper()
        conn.execute("PRAGMA journal_mode=%s" % ("WAL" if journal == "WAL" else "DELETE"))
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    def init_db(self) -> None:
        with self._init_lock, self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS machines (
                    fingerprint      TEXT PRIMARY KEY,
                    hostname         TEXT NOT NULL DEFAULT '',
                    os               TEXT NOT NULL DEFAULT '',
                    employee_name    TEXT NOT NULL DEFAULT '',
                    department       TEXT NOT NULL DEFAULT '',
                    position         TEXT NOT NULL DEFAULT '',
                    agent_version    TEXT NOT NULL DEFAULT '',
                    first_seen       TEXT NOT NULL,
                    last_seen        TEXT NOT NULL,
                    last_push_at     TEXT NOT NULL DEFAULT '',
                    last_ip          TEXT NOT NULL DEFAULT '',
                    last_status      TEXT NOT NULL DEFAULT '正常',
                    enabled          INTEGER NOT NULL DEFAULT 1,
                    disabled_at      TEXT NOT NULL DEFAULT '',
                    config_json      TEXT NOT NULL DEFAULT '{}',
                    token            TEXT NOT NULL,
                    updated_at       TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_machines_last_seen ON machines(last_seen);
                CREATE INDEX IF NOT EXISTS idx_machines_department ON machines(department);

                CREATE TABLE IF NOT EXISTS snapshots (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint    TEXT NOT NULL REFERENCES machines(fingerprint) ON DELETE CASCADE,
                    day            TEXT NOT NULL,
                    collected_at   TEXT NOT NULL,
                    payload_json   TEXT NOT NULL,
                    source         TEXT NOT NULL DEFAULT '',
                    status         TEXT NOT NULL DEFAULT '正常',
                    abnormal       TEXT NOT NULL DEFAULT '',
                    created_at     TEXT NOT NULL,
                    UNIQUE(fingerprint, day)
                );
                CREATE INDEX IF NOT EXISTS idx_snapshots_day ON snapshots(day);

                CREATE TABLE IF NOT EXISTS changes (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint    TEXT NOT NULL REFERENCES machines(fingerprint) ON DELETE CASCADE,
                    field          TEXT NOT NULL,
                    old_value      TEXT NOT NULL DEFAULT '',
                    new_value      TEXT NOT NULL DEFAULT '',
                    detected_at    TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_changes_time ON changes(detected_at);

                CREATE TABLE IF NOT EXISTS pushes (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint    TEXT NOT NULL,
                    kind           TEXT NOT NULL,
                    result         TEXT NOT NULL,
                    message        TEXT NOT NULL DEFAULT '',
                    received_at    TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_pushes_time ON pushes(received_at);

                CREATE TABLE IF NOT EXISTS deleted_machines (
                    fingerprint    TEXT PRIMARY KEY,
                    token_hash     TEXT NOT NULL,
                    deleted_at     TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS departments (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    name        TEXT NOT NULL UNIQUE,
                    sort_order  INTEGER NOT NULL DEFAULT 0,
                    created_at  TEXT NOT NULL,
                    updated_at  TEXT NOT NULL
                );
                """
            )
            machine_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(machines)").fetchall()
            }
            if "enabled" not in machine_columns:
                conn.execute(
                    "ALTER TABLE machines ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1"
                )
            if "disabled_at" not in machine_columns:
                conn.execute(
                    "ALTER TABLE machines ADD COLUMN disabled_at TEXT NOT NULL DEFAULT ''"
                )
            # 3.1 幂等迁移：machines 新增 7 列，老库直接 ALTER，不丢数据
            new_columns = (
                ("device_serial", "TEXT NOT NULL DEFAULT ''"),
                ("onboard_date", "TEXT NOT NULL DEFAULT ''"),
                ("first_login_at", "TEXT NOT NULL DEFAULT ''"),
                ("binding_status", "TEXT NOT NULL DEFAULT '已绑定'"),
                ("unbound_at", "TEXT NOT NULL DEFAULT ''"),
                ("return_state", "TEXT NOT NULL DEFAULT ''"),
                ("return_kind", "TEXT NOT NULL DEFAULT ''"),
            )
            for column, ddl in new_columns:
                if column not in machine_columns:
                    conn.execute("ALTER TABLE machines ADD COLUMN %s %s" % (column, ddl))
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS employees (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    name           TEXT NOT NULL,
                    department     TEXT NOT NULL DEFAULT '',
                    position       TEXT NOT NULL DEFAULT '',
                    onboard_date   TEXT NOT NULL DEFAULT '',
                    first_login_at TEXT NOT NULL DEFAULT '',
                    status         TEXT NOT NULL DEFAULT '在职',
                    created_at     TEXT NOT NULL,
                    updated_at     TEXT NOT NULL,
                    UNIQUE(name, department)
                );

                CREATE TABLE IF NOT EXISTS device_leases (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint    TEXT NOT NULL,
                    employee_id    INTEGER NOT NULL,
                    employee_name  TEXT NOT NULL DEFAULT '',
                    department     TEXT NOT NULL DEFAULT '',
                    position       TEXT NOT NULL DEFAULT '',
                    onboard_date   TEXT NOT NULL DEFAULT '',
                    device_serial  TEXT NOT NULL DEFAULT '',
                    hostname       TEXT NOT NULL DEFAULT '',
                    assigned_at    TEXT NOT NULL,
                    released_at    TEXT NOT NULL DEFAULT '',
                    release_kind   TEXT NOT NULL DEFAULT '',
                    status         TEXT NOT NULL DEFAULT '使用中'
                );
                CREATE INDEX IF NOT EXISTS idx_leases_fp ON device_leases(fingerprint, status);
                CREATE INDEX IF NOT EXISTS idx_leases_emp ON device_leases(employee_id);

                CREATE TABLE IF NOT EXISTS return_requests (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint    TEXT NOT NULL,
                    kind           TEXT NOT NULL,
                    employee_name  TEXT NOT NULL DEFAULT '',
                    department     TEXT NOT NULL DEFAULT '',
                    hostname       TEXT NOT NULL DEFAULT '',
                    submitted_at   TEXT NOT NULL,
                    status         TEXT NOT NULL DEFAULT '待验收',
                    accepted_at    TEXT NOT NULL DEFAULT '',
                    accepted_by    TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_returns_status ON return_requests(status);

                CREATE TABLE IF NOT EXISTS onboard_baselines (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    employee_id    INTEGER NOT NULL DEFAULT 0,
                    employee_name  TEXT NOT NULL DEFAULT '',
                    fingerprint    TEXT NOT NULL,
                    hostname       TEXT NOT NULL DEFAULT '',
                    device_serial  TEXT NOT NULL DEFAULT '',
                    payload_json   TEXT NOT NULL DEFAULT '{}',
                    collected_at   TEXT NOT NULL DEFAULT '',
                    lease_id       INTEGER NOT NULL DEFAULT 0,
                    created_at     TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_baselines_lease
                    ON onboard_baselines(lease_id);
                CREATE INDEX IF NOT EXISTS idx_baselines_emp
                    ON onboard_baselines(employee_id);
                CREATE INDEX IF NOT EXISTS idx_baselines_fp
                    ON onboard_baselines(fingerprint);

                CREATE TABLE IF NOT EXISTS departure_snapshots (
                    id                INTEGER PRIMARY KEY AUTOINCREMENT,
                    employee_id       INTEGER NOT NULL DEFAULT 0,
                    employee_name     TEXT NOT NULL DEFAULT '',
                    fingerprint       TEXT NOT NULL,
                    hostname          TEXT NOT NULL DEFAULT '',
                    device_serial     TEXT NOT NULL DEFAULT '',
                    kind              TEXT NOT NULL DEFAULT '',
                    source            TEXT NOT NULL DEFAULT '',
                    payload_json      TEXT NOT NULL DEFAULT '{}',
                    collected_at      TEXT NOT NULL DEFAULT '',
                    return_request_id INTEGER NOT NULL DEFAULT 0,
                    lease_id          INTEGER NOT NULL DEFAULT 0,
                    created_at        TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_snapshots_return
                    ON departure_snapshots(return_request_id);
                CREATE INDEX IF NOT EXISTS idx_snapshots_emp
                    ON departure_snapshots(employee_id);
                CREATE INDEX IF NOT EXISTS idx_snapshots_fp
                    ON departure_snapshots(fingerprint);

                CREATE TABLE IF NOT EXISTS hardware_reports (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    employee_id    INTEGER NOT NULL DEFAULT 0,
                    employee_name  TEXT NOT NULL DEFAULT '',
                    fingerprint    TEXT NOT NULL,
                    hostname       TEXT NOT NULL DEFAULT '',
                    device_serial  TEXT NOT NULL DEFAULT '',
                    baseline_id    INTEGER NOT NULL DEFAULT 0,
                    snapshot_id    INTEGER NOT NULL DEFAULT 0,
                    lease_id       INTEGER NOT NULL DEFAULT 0,
                    status         TEXT NOT NULL DEFAULT '一致',
                    summary        TEXT NOT NULL DEFAULT '',
                    diff_json      TEXT NOT NULL DEFAULT '{}',
                    remark         TEXT NOT NULL DEFAULT '',
                    created_at     TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_reports_emp
                    ON hardware_reports(employee_id);
                CREATE INDEX IF NOT EXISTS idx_reports_fp
                    ON hardware_reports(fingerprint);

                CREATE TABLE IF NOT EXISTS hardware_report_notes (
                    report_id   INTEGER NOT NULL,
                    item_index  INTEGER NOT NULL,
                    note        TEXT NOT NULL DEFAULT '',
                    updated_at  TEXT NOT NULL,
                    PRIMARY KEY(report_id, item_index)
                );

                CREATE TABLE IF NOT EXISTS change_notes (
                    change_id  INTEGER PRIMARY KEY,
                    note       TEXT NOT NULL DEFAULT '',
                    operator   TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                """
            )
            # 3.7 增强：老库 hardware_reports 幂等补 remark 列（整份报告的管理员备注）
            report_columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(hardware_reports)").fetchall()
            }
            if "remark" not in report_columns:
                conn.execute(
                    "ALTER TABLE hardware_reports ADD COLUMN remark TEXT NOT NULL DEFAULT ''"
                )
            # 3.7.1 T2：hardware_reports 增加 lease_id（离职确认生成全部设备报告时幂等去重）
            if "lease_id" not in report_columns:
                conn.execute(
                    "ALTER TABLE hardware_reports ADD COLUMN lease_id INTEGER NOT NULL DEFAULT 0"
                )
            # 索引必须等老库 ALTER 完成后再建（新库表已含该列）
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_reports_lease "
                "ON hardware_reports(lease_id)"
            )
            # 3.7.1 T2：departure_snapshots 增加 source（审计来源：return_request/resign）
            snapshot_columns = {
                row["name"]
                for row in conn.execute(
                    "PRAGMA table_info(departure_snapshots)"
                ).fetchall()
            }
            if "source" not in snapshot_columns:
                conn.execute(
                    "ALTER TABLE departure_snapshots ADD COLUMN source TEXT NOT NULL DEFAULT ''"
                )
            # 3.5 部门主数据：空表时按契约顺序播种九个部门（已有库同样执行）
            self._seed_departments(conn)
            # 3.5 别名迁移：旧部门写法归一到部门表标准名（幂等，重复执行无副作用）
            self._migrate_department_aliases(conn)
            # 老库无损升级：为已有绑定关系补建员工档案与领用租约（幂等，可重复执行）
            self._backfill_legacy(conn)
            # 修复历史遗留的失效「待验收」归还申请（只清理不一致数据，幂等）
            self._repair_stale_return_requests(conn)

    # ----------------------------------------------------------- 内部工具
    @staticmethod
    def _upsert_employee(conn: sqlite3.Connection, name: str, department: str,
                         position: str, onboard_date: str,
                         first_login_at: str) -> sqlite3.Row:
        """员工档案 upsert：姓名+部门唯一，空字段不覆盖已有值。"""
        now = now_text()
        row = conn.execute(
            "SELECT * FROM employees WHERE name=? AND department=?", (name, department)
        ).fetchone()
        if row:
            conn.execute(
                """
                UPDATE employees SET position=?, onboard_date=?, first_login_at=?,
                    status='在职', updated_at=? WHERE id=?
                """,
                (position or row["position"],
                 onboard_date or row["onboard_date"],
                 row["first_login_at"] or first_login_at or now,
                 now, row["id"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO employees(
                    name, department, position, onboard_date, first_login_at,
                    status, created_at, updated_at
                ) VALUES (?,?,?,?,?, '在职', ?,?)
                """,
                (name, department, position, onboard_date, first_login_at or now,
                 now, now),
            )
        return conn.execute(
            "SELECT * FROM employees WHERE name=? AND department=?", (name, department)
        ).fetchone()

    @staticmethod
    def _active_lease(conn: sqlite3.Connection, fingerprint: str) -> sqlite3.Row | None:
        return conn.execute(
            """
            SELECT * FROM device_leases
            WHERE fingerprint=? AND status='使用中'
            ORDER BY id DESC LIMIT 1
            """,
            (fingerprint,),
        ).fetchone()

    def _bind_lease(self, conn: sqlite3.Connection, fingerprint: str,
                    employee: sqlite3.Row, hostname: str, device_serial: str,
                    occurred_at: str) -> str:
        """保证设备存在一条属于当前员工的"使用中"租约，返回本次领用时间。

        3.1 P2 口径：领用/激活时间针对"本次领用"。
        - 在用租约属于同一员工（employee_id 相同，兼容姓名+部门相同）：仅更新档案信息，
          保留原 assigned_at；
        - 在用租约属于其他员工（换人重绑）：先按「换绑」关闭旧租约
          （released_at=本次时间、release_kind='换绑'、status='已归还'），再新建租约；
        - 新建租约的 assigned_at = occurred_at（本次登录时间），不再沿用设备旧 first_login_at。
        """
        occurred_at = occurred_at or now_text()
        lease = self._active_lease(conn, fingerprint)
        same_employee = bool(
            lease
            and (
                int(lease["employee_id"]) == int(employee["id"])
                or (
                    str(lease["employee_name"] or "") == str(employee["name"] or "")
                    and str(lease["department"] or "") == str(employee["department"] or "")
                )
            )
        )
        if same_employee:
            conn.execute(
                """
                UPDATE device_leases SET employee_id=?, employee_name=?,
                    department=?, position=?, onboard_date=?, device_serial=?,
                    hostname=? WHERE id=?
                """,
                (employee["id"], employee["name"], employee["department"],
                 employee["position"], employee["onboard_date"], device_serial,
                 hostname, lease["id"]),
            )
            return lease["assigned_at"] or occurred_at
        if lease:
            # 换人重绑：旧员工租约按「换绑」关闭，避免新老领用档案混在一起
            conn.execute(
                """
                UPDATE device_leases SET released_at=?, release_kind='换绑',
                    status='已归还' WHERE id=?
                """,
                (occurred_at, lease["id"]),
            )
        conn.execute(
            """
            INSERT INTO device_leases(
                fingerprint, employee_id, employee_name, department, position,
                onboard_date, device_serial, hostname, assigned_at, status
            ) VALUES (?,?,?,?,?,?,?,?,?, '使用中')
            """,
            (fingerprint, employee["id"], employee["name"], employee["department"],
             employee["position"], employee["onboard_date"], device_serial,
             hostname, occurred_at),
        )
        return occurred_at

    # --------------------------------------------------- 3.7 入职基线 / 离职报告
    @staticmethod
    def _has_hardware(payload: dict) -> bool:
        for key in ("处理器", "内存", "原始摘要", "磁盘1", "磁盘2", "核显", "独显"):
            if payload.get(key):
                return True
        return False

    @staticmethod
    def _latest_snapshot_payload(conn: sqlite3.Connection,
                                 fingerprint: str) -> dict:
        row = conn.execute(
            """
            SELECT payload_json FROM snapshots WHERE fingerprint=?
            ORDER BY collected_at DESC, id DESC LIMIT 1
            """,
            (fingerprint,),
        ).fetchone()
        return _loads(row["payload_json"]) if row else {}

    def _capture_onboard_baseline(self, conn: sqlite3.Connection,
                                  fingerprint: str, lease_id: int,
                                  payload: dict) -> int:
        """按租约写入入职基线（每个租约一条；同一租约重复登录不覆盖首次基线）。

        硬件优先取 register payload（3.7 托盘 make_payload 已带硬件/原始摘要），
        旧托盘没带硬件时回退该机器最新一次 push 快照；写入失败不影响注册主流程。
        """
        if not lease_id:
            return 0
        exists = conn.execute(
            "SELECT id FROM onboard_baselines WHERE lease_id=?", (lease_id,)
        ).fetchone()
        if exists:
            return int(exists["id"])
        lease = conn.execute(
            "SELECT * FROM device_leases WHERE id=?", (lease_id,)
        ).fetchone()
        if not lease:
            return 0
        data = payload if self._has_hardware(payload or {}) else \
            self._latest_snapshot_payload(conn, fingerprint)
        if not isinstance(data, dict):
            data = {}
        machine = conn.execute(
            "SELECT hostname, device_serial FROM machines WHERE fingerprint=?",
            (fingerprint,),
        ).fetchone()
        hostname = str((machine["hostname"] if machine else "") or "")
        device_serial = str((machine["device_serial"] if machine else "") or "")
        collected_at = _pick(data, "采集时间") or now_text()
        cursor = conn.execute(
            """
            INSERT INTO onboard_baselines(
                employee_id, employee_name, fingerprint, hostname, device_serial,
                payload_json, collected_at, lease_id, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?)
            """,
            (int(lease["employee_id"]), str(lease["employee_name"] or ""),
             fingerprint, hostname, device_serial, _json(data), collected_at,
             lease_id, now_text()),
        )
        return int(cursor.lastrowid)

    def _create_departure_report(self, conn: sqlite3.Connection, machine: sqlite3.Row,
                                 request_id: int, payload: dict,
                                 kind: str) -> tuple[int | None, str]:
        """3.7 离职归还：写离职快照并与当前租约入职基线比对生成差异报告。

        返回 (report_id, report_status)；无基线时仍写离职快照，但不生成报告。
        """
        fingerprint = str(machine["fingerprint"] or "")
        lease = self._active_lease(conn, fingerprint)
        lease_id = int(lease["id"]) if lease else 0
        employee_id = int(lease["employee_id"]) if lease else 0
        employee_name = str((lease["employee_name"] if lease
                             else machine["employee_name"]) or "")
        if not employee_id:
            employee = conn.execute(
                "SELECT id FROM employees WHERE name=? AND department=?",
                (employee_name, str(machine["department"] or "")),
            ).fetchone()
            employee_id = int(employee["id"]) if employee else 0
        # 当前硬件：员工端上传的「硬件快照」优先，否则取该机器最新 push 快照
        hardware_snapshot = payload.get("硬件快照")
        if isinstance(hardware_snapshot, str):
            try:
                hardware_snapshot = json.loads(hardware_snapshot)
            except (TypeError, ValueError):
                hardware_snapshot = None
        if not isinstance(hardware_snapshot, dict) or not hardware_snapshot:
            hardware_snapshot = self._latest_snapshot_payload(conn, fingerprint)
        if not isinstance(hardware_snapshot, dict):
            hardware_snapshot = {}
        collected_at = _pick(hardware_snapshot, "采集时间") or now_text()
        snapshot_cursor = conn.execute(
            """
            INSERT INTO departure_snapshots(
                employee_id, employee_name, fingerprint, hostname, device_serial,
                kind, source, payload_json, collected_at, return_request_id,
                lease_id, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (employee_id, employee_name, fingerprint,
             str(machine["hostname"] or ""), str(machine["device_serial"] or ""),
             kind, "return_request", _json(hardware_snapshot), collected_at,
             int(request_id), lease_id, now_text()),
        )
        snapshot_id = int(snapshot_cursor.lastrowid)
        baseline = conn.execute(
            """
            SELECT * FROM onboard_baselines WHERE lease_id=?
            ORDER BY id DESC LIMIT 1
            """,
            (lease_id,),
        ).fetchone()
        if not baseline:
            # 契约：只与「当前租约」的入职基线比对；无基线（如 3.7 前的老租约）时
            # 仅保留离职快照，不生成差异报告（响应 report_id=None）。
            return None, ""
        diff = _build_hardware_diff(
            _loads(baseline["payload_json"]), hardware_snapshot
        )
        report_cursor = conn.execute(
            """
            INSERT INTO hardware_reports(
                employee_id, employee_name, fingerprint, hostname, device_serial,
                baseline_id, snapshot_id, lease_id, status, summary, diff_json,
                created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (employee_id, employee_name, fingerprint,
             str(machine["hostname"] or ""), str(machine["device_serial"] or ""),
             int(baseline["id"]), snapshot_id, lease_id, diff["status"],
             _diff_summary(diff), _json(diff), now_text()),
        )
        return int(report_cursor.lastrowid), str(diff["status"])

    def _ensure_lease_report(self, conn: sqlite3.Connection, lease: sqlite3.Row,
                             employee: sqlite3.Row, operator: str = "",
                             kind: str = "离职设备回收",
                             source: str = "resign") -> tuple[int | None, str, bool]:
        """3.7.1 T2：为一条租约生成/补全离职硬件差异报告，返回 (id, status, 是否新建)。

        - 幂等：该租约已有报告（lease_id 命中，或历史报告快照的 lease_id 命中）→ 跳过；
        - 基线：该租约 onboard_baselines；当前硬件：在用→最新 push、已归还→已有离职
          快照，否则归还前最后 push；
        - 缺基线/当前快照 → status='资料不完整'、diff.items=[]、summary 说明缺项；
        - 每次新建都写 departure_snapshots(kind=..., source=resign) 供审计。
        """
        lease_id = int(lease["id"] or 0)
        fingerprint = str(lease["fingerprint"] or "")
        existing = conn.execute(
            """
            SELECT r.id, r.status FROM hardware_reports r
            LEFT JOIN departure_snapshots s ON s.id = r.snapshot_id
            WHERE r.lease_id=? OR s.lease_id=?
            ORDER BY r.id DESC LIMIT 1
            """,
            (lease_id, lease_id),
        ).fetchone()
        if existing:
            return int(existing["id"]), str(existing["status"] or ""), False
        employee_id = int(lease["employee_id"] or employee["id"] or 0)
        employee_name = str(lease["employee_name"] or employee["name"] or "")
        department = str(lease["department"] or employee["department"] or "")
        hostname = str(lease["hostname"] or "")
        device_serial = str(lease["device_serial"] or "")
        machine = conn.execute(
            "SELECT * FROM machines WHERE fingerprint=?", (fingerprint,)
        ).fetchone()
        if machine is not None:
            hostname = str(machine["hostname"] or "") or hostname
            device_serial = str(machine["device_serial"] or "") or device_serial
        else:
            archived_host, archived_serial = self._archived_asset_identity(
                conn, fingerprint
            )
            hostname = hostname or archived_host
            device_serial = device_serial or archived_serial
        baseline = conn.execute(
            """
            SELECT * FROM onboard_baselines WHERE lease_id=?
            ORDER BY id DESC LIMIT 1
            """,
            (lease_id,),
        ).fetchone()
        baseline_payload = _loads(baseline["payload_json"]) if baseline else {}
        released_at = str(lease["released_at"] or "")
        if not released_at:
            # 解绑前的在用租约：当前硬件取最新 push
            current_payload = self._latest_snapshot_payload(conn, fingerprint)
        else:
            snapshot = conn.execute(
                """
                SELECT payload_json FROM departure_snapshots WHERE lease_id=?
                ORDER BY id DESC LIMIT 1
                """,
                (lease_id,),
            ).fetchone()
            if snapshot:
                current_payload = _loads(snapshot["payload_json"])
            else:
                # 归还前最后一条 push（按归还时间窗上限）
                row = conn.execute(
                    """
                    SELECT payload_json FROM snapshots
                    WHERE fingerprint=? AND collected_at<=?
                    ORDER BY collected_at DESC, id DESC LIMIT 1
                    """,
                    (fingerprint, released_at),
                ).fetchone()
                current_payload = _loads(row["payload_json"]) if row else {}
        if not isinstance(current_payload, dict):
            current_payload = {}
        has_baseline = bool(baseline_payload)
        has_current = bool(current_payload) and self._has_hardware(current_payload)
        collected_at = _pick(current_payload, "采集时间") or now_text()
        snapshot_cursor = conn.execute(
            """
            INSERT INTO departure_snapshots(
                employee_id, employee_name, fingerprint, hostname, device_serial,
                kind, source, payload_json, collected_at, return_request_id,
                lease_id, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (employee_id, employee_name, fingerprint, hostname, device_serial,
             kind, source, _json(current_payload), collected_at, 0, lease_id,
             now_text()),
        )
        snapshot_id = int(snapshot_cursor.lastrowid)
        missing = []
        if not has_baseline:
            missing.append("缺少入职基线")
        if not has_current:
            missing.append("缺少离职硬件快照")
        if missing:
            diff = {"status": "资料不完整", "items": [], "baseline": {},
                    "current": {}}
            status = "资料不完整"
            summary = "资料不完整：" + "、".join(missing)
        else:
            diff = _build_hardware_diff(baseline_payload, current_payload)
            status = str(diff["status"])
            summary = _diff_summary(diff)
        cursor = conn.execute(
            """
            INSERT INTO hardware_reports(
                employee_id, employee_name, fingerprint, hostname, device_serial,
                baseline_id, snapshot_id, lease_id, status, summary, diff_json,
                created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (employee_id, employee_name, fingerprint, hostname, device_serial,
             int(baseline["id"]) if baseline else 0, snapshot_id, lease_id,
             status, summary, _json(diff), now_text()),
        )
        return int(cursor.lastrowid), status, True

    @staticmethod
    def _return_request_report(conn: sqlite3.Connection,
                               request_id: int) -> tuple[int | None, str]:
        row = conn.execute(
            """
            SELECT r.id, r.status FROM hardware_reports r
            JOIN departure_snapshots s ON s.id = r.snapshot_id
            WHERE s.return_request_id=?
            ORDER BY r.id DESC LIMIT 1
            """,
            (int(request_id),),
        ).fetchone()
        if not row:
            return None, ""
        return int(row["id"]), str(row["status"] or "")

    def _cancel_pending_returns(self, conn: sqlite3.Connection, fingerprint: str,
                                operator: str = "", reason: str = "") -> int:
        """把该设备遗留的「待验收」归还申请置为终态「已取消」，返回取消条数。

        解绑 / 重新绑定时必须调用：否则旧申请会一直挂在「待验收」，
        既让 pending_return、overview.pending_returns 不归零，也可能在验收时误伤新绑定人。
        """
        now = now_text()
        cursor = conn.execute(
            """
            UPDATE return_requests SET status=?, accepted_at=?, accepted_by=?
            WHERE fingerprint=? AND status=?
            """,
            (RETURN_STATUS_CANCELLED, now, (operator or "").strip(),
             fingerprint, RETURN_STATUS_PENDING),
        )
        if cursor.rowcount:
            self._push_log(conn, fingerprint, "return_request", "cancelled",
                           reason or "遗留归还申请已取消")
        return int(cursor.rowcount)

    # ----------------------------------------------------- 3.5 部门主数据迁移
    @staticmethod
    def _department_targets(conn: sqlite3.Connection) -> tuple[list[str], dict[str, str]]:
        """返回 (部门表名称列表, 大小写不敏感查找表)。"""
        names = [row["name"] for row in conn.execute(
            "SELECT name FROM departments ORDER BY sort_order, name"
        ).fetchall()]
        return names, {name.casefold(): name for name in names}

    @staticmethod
    def _seed_departments(conn: sqlite3.Connection) -> None:
        """部门表为空时按契约 §0 顺序播种九个部门（sort_order = 序号×10）。"""
        count = conn.execute("SELECT COUNT(*) n FROM departments").fetchone()["n"]
        if count:
            return
        now = now_text()
        for order, name in enumerate(C.DEPT_CANON, start=1):
            conn.execute(
                "INSERT INTO departments(name, sort_order, created_at, updated_at) "
                "VALUES (?,?,?,?)",
                (name, order * 10, now, now),
            )
        print("[部门主数据] 已初始化 %d 个部门：%s"
              % (len(C.DEPT_CANON), "、".join(C.DEPT_CANON)), flush=True)

    @staticmethod
    def _resolve_department_alias(raw: str, names: list[str],
                                 lookup: dict[str, str]) -> str:
        """把单个旧部门写法归一到部门表标准名；无法识别/目标不在表内时保留原值。"""
        value = (raw or "").strip()
        if not value:
            return ""
        cleaned = C.clean_dept(value)
        for candidate in (value, cleaned):
            if not candidate:
                continue
            if candidate.casefold() in lookup:
                return lookup[candidate.casefold()]
        # 别名映射：目标部门必须真实存在于部门表，否则保留原值（不硬造部门）
        for candidate in (value, cleaned):
            target = C.DEPT_ALIAS.get(candidate.upper())
            if target and target.casefold() in lookup:
                return lookup[target.casefold()]
        # 兜底走历史 norm_dept（处理别名被包在长串里的情况），同样要求目标在表内
        normalized = C.norm_dept(value)
        if normalized.casefold() in lookup:
            return lookup[normalized.casefold()]
        return value

    def _migrate_department_aliases(self, conn: sqlite3.Connection) -> None:
        """把 machines/employees/device_leases 的旧部门写法归一到部门表标准名。

        幂等：已等于标准名的值不会被改写；重复启动无副作用，只有发生变更时才 print。
        employees 有 UNIQUE(name, department)：迁移时先找目标部门下同名档案，
        命中则把 device_leases.employee_id 指过去再删除重复行，避免 UNIQUE 冲突。
        """
        names, lookup = self._department_targets(conn)
        if not names:
            return

        def plan_updates(table: str) -> dict[str, str]:
            try:
                raw_values = [row[0] for row in conn.execute(
                    "SELECT DISTINCT department FROM %s WHERE department<>''" % table
                ).fetchall()]
            except sqlite3.OperationalError:
                return {}
            updates = {}
            for raw in raw_values:
                target = self._resolve_department_alias(str(raw or ""), names, lookup)
                if target and target != raw:
                    updates[raw] = target
            return updates

        def log_updates(table: str, updates: dict[str, str]) -> None:
            if not updates:
                return
            print("[部门主数据] %s 部门归一 %d 种旧写法：%s" % (
                table, len(updates),
                "；".join("%s→%s" % (raw, target) for raw, target in updates.items()),
            ), flush=True)

        # machines / device_leases 无唯一约束冲突，直接批量 UPDATE
        for table in ("machines", "device_leases"):
            updates = plan_updates(table)
            for raw, target in updates.items():
                conn.execute(
                    "UPDATE %s SET department=? WHERE department=?" % table,
                    (target, raw),
                )
            log_updates(table, updates)

        # employees：逐行迁移；目标部门已有同名档案则合并（租约指向保留 id）
        employee_updates = plan_updates("employees")
        merged = 0
        for raw, target in employee_updates.items():
            rows = conn.execute(
                "SELECT id, name FROM employees WHERE department=?", (raw,)
            ).fetchall()
            for row in rows:
                keep = conn.execute(
                    "SELECT id FROM employees WHERE name=? AND department=?",
                    (row["name"], target),
                ).fetchone()
                if keep:
                    conn.execute(
                        "UPDATE device_leases SET employee_id=? WHERE employee_id=?",
                        (keep["id"], row["id"]),
                    )
                    conn.execute("DELETE FROM employees WHERE id=?", (row["id"],))
                    merged += 1
                else:
                    conn.execute(
                        "UPDATE employees SET department=? WHERE id=?",
                        (target, row["id"]),
                    )
        log_updates("employees", employee_updates)
        # 兜底：合并历史数据中已存在的同名同部门重复档案（正常 UNIQUE 不会出现）
        duplicates = conn.execute(
            """
            SELECT name, department, MIN(id) AS keep_id
            FROM employees GROUP BY name, department HAVING COUNT(*) > 1
            """
        ).fetchall()
        for dup in duplicates:
            extra_rows = conn.execute(
                "SELECT id FROM employees WHERE name=? AND department=? AND id<>?",
                (dup["name"], dup["department"], dup["keep_id"]),
            ).fetchall()
            for extra in extra_rows:
                conn.execute(
                    "UPDATE device_leases SET employee_id=? WHERE employee_id=?",
                    (dup["keep_id"], extra["id"]),
                )
                conn.execute("DELETE FROM employees WHERE id=?", (extra["id"],))
                merged += 1
        if merged:
            print("[部门主数据] employees 合并同名同部门重复档案 %d 条" % merged,
                  flush=True)

    def _repair_stale_return_requests(self, conn: sqlite3.Connection) -> None:
        """升级/启动修复：把历史遗留且已失效的「待验收」申请置为「已取消」。

        失效判据：设备不存在、设备已不是「已绑定」、或当前使用人与申请人不一致。
        只清理不一致数据，正常待验收申请不受影响。
        """
        rows = conn.execute(
            """
            SELECT r.id, r.fingerprint, r.employee_name,
                   m.binding_status, m.employee_name AS machine_employee
            FROM return_requests r
            LEFT JOIN machines m ON m.fingerprint = r.fingerprint
            WHERE r.status=?
            """,
            (RETURN_STATUS_PENDING,),
        ).fetchall()
        stale_ids, stale_fingerprints = [], set()
        for row in rows:
            binding = str(row["binding_status"] or "")
            request_employee = str(row["employee_name"] or "").strip()
            machine_employee = str(row["machine_employee"] or "").strip()
            if (not row["binding_status"] or binding != "已绑定"
                    or machine_employee != request_employee):
                stale_ids.append(row["id"])
                stale_fingerprints.add(row["fingerprint"])
        if not stale_ids:
            return
        now = now_text()
        placeholders = ",".join("?" * len(stale_ids))
        conn.execute(
            """
            UPDATE return_requests SET status=?, accepted_at=?, accepted_by=?
            WHERE id IN (%s)
            """ % placeholders,
            (RETURN_STATUS_CANCELLED, now, "系统升级清理", *stale_ids),
        )
        if stale_fingerprints:
            fingerprints = list(stale_fingerprints)
            placeholders = ",".join("?" * len(fingerprints))
            conn.execute(
                """
                UPDATE machines SET return_state='', return_kind=''
                WHERE fingerprint IN (%s)
                """ % placeholders,
                fingerprints,
            )

    def _backfill_legacy(self, conn: sqlite3.Connection) -> None:
        """老库升级：把 machines 上已有的人员绑定补进 employees / device_leases。"""
        rows = conn.execute(
            """
            SELECT fingerprint, hostname, employee_name, department, position,
                   first_seen, first_login_at, device_serial
            FROM machines WHERE employee_name<>''
            """
        ).fetchall()
        if not rows:
            return
        now = now_text()
        for row in rows:
            first_login = row["first_login_at"] or row["first_seen"] or now
            if not row["first_login_at"]:
                conn.execute(
                    "UPDATE machines SET first_login_at=? WHERE fingerprint=?",
                    (first_login, row["fingerprint"]),
                )
            employee = self._upsert_employee(
                conn, row["employee_name"], row["department"], row["position"],
                "", first_login,
            )
            if not self._active_lease(conn, row["fingerprint"]):
                conn.execute(
                    """
                    INSERT INTO device_leases(
                        fingerprint, employee_id, employee_name, department,
                        position, onboard_date, device_serial, hostname,
                        assigned_at, status
                    ) VALUES (?,?,?,?,?,?,?,?,?, '使用中')
                    """,
                    (row["fingerprint"], employee["id"], employee["name"],
                     employee["department"], employee["position"],
                     employee["onboard_date"], row["device_serial"],
                     row["hostname"], first_login),
                )

    # ----------------------------------------------------------- agent
    def existing_token(self, fingerprint: str) -> str:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT token FROM machines WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
        return row["token"] if row else ""

    def machine_auth_state(self, fingerprint: str, token: str | None) -> str:
        """active / invalid / deleted / unknown。"""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT token FROM machines WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
            if row:
                if token and secrets.compare_digest(row["token"], token):
                    return "active"
                return "invalid"
            deleted = conn.execute(
                "SELECT token_hash FROM deleted_machines WHERE fingerprint=?",
                (fingerprint,),
            ).fetchone()
        if deleted and token:
            supplied = hashlib.sha256(token.encode("utf-8")).hexdigest()
            return "deleted" if secrets.compare_digest(deleted["token_hash"], supplied) \
                else "invalid"
        return "invalid" if deleted else "unknown"

    def machine_binding_state(self, fingerprint: str) -> str:
        """查询设备的绑定状态（3.1 新增）：已绑定/未绑定/设备回收/离职设备回收/设备正常归还。"""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT binding_status FROM machines WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
        return str(row["binding_status"] or "") if row else ""

    def machine_agent_state(self, fingerprint: str) -> dict | None:
        """托盘 10 秒轮询状态（3.6 契约 B）：机器不存在返回 None。

        - 待验收：machines.return_state='待验收'（存在待验收归还申请）；
        - 需要重新登录：绑定状态 ∈ {设备回收, 离职设备回收, 设备正常归还}；
        - 需要等待验收：需要展示「等待管理员验收/回收」窗口的状态（待验收或需要重新登录）；
        - 归还状态/类型/申请时间：优先 machines 上的待验收字段，其次最近一条
          待验收/已验收申请（已取消的历史申请不算）。
        """
        with self.connect() as conn:
            machine = conn.execute(
                "SELECT * FROM machines WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
            if not machine:
                return None
            latest = conn.execute(
                """
                SELECT * FROM return_requests WHERE fingerprint=?
                ORDER BY submitted_at DESC, id DESC LIMIT 1
                """,
                (fingerprint,),
            ).fetchone()
        binding = str(machine["binding_status"] or "")
        return_state = str(machine["return_state"] or "")
        return_kind = str(machine["return_kind"] or "")
        request_state = ""
        request_kind = ""
        submitted_at = ""
        if latest is not None:
            status = str(latest["status"] or "")
            if status in (RETURN_STATUS_PENDING, RETURN_STATUS_ACCEPTED):
                request_state = ("待验收" if status == RETURN_STATUS_PENDING else "已验收")
                request_kind = str(latest["kind"] or "")
                submitted_at = str(latest["submitted_at"] or "")
        pending = return_state == RETURN_STATUS_PENDING
        employee_name = str(machine["employee_name"] or "").strip()
        department = str(machine["department"] or "").strip()
        onboard_date = str(machine["onboard_date"] or "").strip()
        # 3.7.1 T1：已绑定 + 姓名空属于脏绑定，同样要求重新登录补全资料
        need_login = bool(
            binding in RECYCLED_BINDING_STATUSES
            or (binding == "已绑定" and not employee_name)
        )
        complete = bool(
            binding == "已绑定" and employee_name
            and department and onboard_date
        )
        return {
            "机器指纹": fingerprint,
            "计算机名": str(machine["hostname"] or ""),
            "绑定状态": binding,
            "归还状态": return_state or request_state,
            "归还类型": return_kind or request_kind,
            "归还申请时间": submitted_at,
            "待验收": pending,
            "需要等待验收": bool(pending or need_login),
            "需要重新登录": need_login,
            "资料完整": complete,
            "服务器时间": now_text(),
        }

    def registration_identity_matches(self, fingerprint: str, payload: dict) -> bool:
        """Allow token recovery only for the same machine and same bound employee."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT hostname, employee_name FROM machines WHERE fingerprint=?",
                (fingerprint,),
            ).fetchone()
        if not row:
            return False
        hostname = _pick(payload, "计算机名", "hostname")
        employee = _pick(payload, "姓名", "employee_name")
        return bool(
            hostname and employee
            and hostname.casefold() == str(row["hostname"] or "").casefold()
            and employee == str(row["employee_name"] or "")
        )

    def register_machine(self, payload: dict, token: str) -> dict:
        """注册/重新登录：更新人员资料、首次登录时间、员工档案与领用租约。"""
        fingerprint = _pick(payload, "机器指纹", "fingerprint")
        if not fingerprint:
            raise ValueError("缺少机器指纹")
        now = now_text()
        hostname = _pick(payload, "计算机名", "hostname")
        os_name = _pick(payload, "操作系统", "os")
        name = _pick(payload, "姓名", "employee_name")
        department = _pick(payload, "部门", "department")
        position = _pick(payload, "职务", "position")
        onboard_date = _pick(payload, "入职时间", "onboard_date")
        device_serial = _pick(payload, "设备序列号", "device_serial")
        version = _pick(payload, "托盘版本", "agent_version")
        config = payload.get("当前配置") or {}
        ip = _pick(payload, "IP", "ip") or _first_ip(config)
        # 3.7.1 T1：姓名/部门/入职时间必填（strip 后空即拒绝），从源头杜绝
        # 「已绑定 + 姓名空」脏数据；旧客户端会收到 422 明确提示升级资料。
        if not name or not department or not onboard_date:
            raise ValueError("人员资料不完整，请重新填写")
        with self.connect() as conn:
            old = conn.execute(
                "SELECT * FROM machines WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
            if old:
                # 兼容旧托盘：请求里没有的字段保留原值
                old_binding = str(old["binding_status"] or "")
                old_employee = str(old["employee_name"] or "")
                hostname = hostname or old["hostname"]
                os_name = os_name or old["os"]
                name = name or old["employee_name"]
                department = department or old["department"]
                department = self.normalize_department(department)
                position = position or old["position"]
                onboard_date = onboard_date or old["onboard_date"]
                device_serial = device_serial or old["device_serial"]
                version = version or old["agent_version"]
                ip = ip or old["last_ip"]
                first_login_at = old["first_login_at"] or now
                # 3.1 修复：已回收状态、原使用人为空或更换了使用人，都属于"重新绑定"，
                # 需要把该设备遗留的待验收归还申请置为终态，避免旧申请挂在列表里、
                # 以及后续验收时误伤新绑定人。
                rebinding = bool(
                    old_binding in RECYCLED_BINDING_STATUSES
                    or not old_employee
                    or (name and name != old_employee)
                )
                conn.execute(
                    """
                    UPDATE machines SET
                        hostname=?, os=?, employee_name=?, department=?, position=?,
                        onboard_date=?, device_serial=?, first_login_at=?,
                        binding_status='已绑定', unbound_at='', return_state='',
                        return_kind='', agent_version=?, last_seen=?, last_ip=?,
                        token=?, updated_at=?
                    WHERE fingerprint=?
                    """,
                    (hostname, os_name, name, department, position, onboard_date,
                     device_serial, first_login_at, version, now, ip, token, now,
                     fingerprint),
                )
            else:
                first_login_at = now
                rebinding = False
                department = self.normalize_department(department)
                conn.execute(
                    """
                    INSERT INTO machines(
                        fingerprint, hostname, os, employee_name, department,
                        position, onboard_date, device_serial, first_login_at,
                        binding_status, agent_version, first_seen, last_seen,
                        last_ip, token, updated_at
                    ) VALUES (?,?,?,?,?,?,?,?,?, '已绑定', ?,?,?,?,?,?)
                    """,
                    (fingerprint, hostname, os_name, name, department, position,
                     onboard_date, device_serial, first_login_at, version, now,
                     now, ip, token, now),
                )
            employee_id = 0
            assigned_at = ""
            if name:
                # 员工档案激活时间同样按"本次登录"口径：老员工已有时不覆盖，新员工记本次时间
                employee = self._upsert_employee(
                    conn, name, department, position, onboard_date, now
                )
                employee_id = int(employee["id"])
                assigned_at = self._bind_lease(
                    conn, fingerprint, employee, hostname, device_serial, now,
                )
                # 3.7 入职基线：每个租约首次登记时抓取硬件快照（重绑新增、同租约不覆盖）
                lease = self._active_lease(conn, fingerprint)
                if lease:
                    self._capture_onboard_baseline(
                        conn, fingerprint, int(lease["id"]), payload
                    )
            if rebinding:
                # 重新绑定成功后，旧使用人遗留的待验收归还申请直接取消，避免验收误伤新人
                self._cancel_pending_returns(
                    conn, fingerprint, "机器重新注册",
                    "机器重新绑定，遗留归还申请已取消",
                )
            self._push_log(conn, fingerprint, "register", "ok", "机器注册/人员绑定")
        return {
            "status": "ok",
            "机器指纹": fingerprint,
            "agent_token": token,
            "服务器时间": now,
            "绑定状态": "已绑定",
            "首次登录时间": first_login_at,
            "领用时间": assigned_at,
            "员工ID": employee_id,
        }

    def push_snapshot(self, payload: dict) -> dict:
        fingerprint = _pick(payload, "机器指纹", "fingerprint")
        if not fingerprint:
            raise ValueError("缺少机器指纹")
        collected_at = _pick(payload, "采集时间", "collected_at") or now_text()
        day = collected_at[:10]
        source = _pick(payload, "采集源", "source")
        status = _pick(payload, "数据状态", "status") or "正常"
        abnormal = _pick(payload, "异常说明", "abnormal")
        ip = _first_ip(payload.get("网络") or payload.get("网络信息") or {})
        now = now_text()
        with self.connect() as conn:
            machine = conn.execute(
                "SELECT * FROM machines WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
            if not machine:
                raise LookupError("机器尚未注册")
            prev = conn.execute(
                """
                SELECT payload_json FROM snapshots
                WHERE fingerprint=? AND day<>?
                ORDER BY day DESC LIMIT 1
                """,
                (fingerprint, day),
            ).fetchone()
            prev_data = _loads(prev["payload_json"]) if prev else {}
            # 配件变更检测：3.1 增加「设备序列号」；旧快照没有该键时用机器档案兜底
            for field in CHANGE_FIELDS:
                after = str(payload.get(field) or "")
                if field == "设备序列号":
                    if not after:
                        # 旧版托盘不带序列号，不能误报为"序列号被清空"
                        continue
                    before = str(prev_data.get("设备序列号") or "")
                    if "设备序列号" not in prev_data:
                        before = str(machine["device_serial"] or "")
                else:
                    before = str(prev_data.get(field) or "")
                if prev and before != after:
                    conn.execute(
                        """
                        INSERT INTO changes(fingerprint, field, old_value, new_value, detected_at)
                        VALUES (?,?,?,?,?)
                        """,
                        (fingerprint, field, before, after, now),
                    )
            conn.execute(
                """
                INSERT INTO snapshots(
                    fingerprint, day, collected_at, payload_json, source, status,
                    abnormal, created_at
                ) VALUES (?,?,?,?,?,?,?,?)
                ON CONFLICT(fingerprint, day) DO UPDATE SET
                    collected_at=excluded.collected_at,
                    payload_json=excluded.payload_json,
                    source=excluded.source,
                    status=excluded.status,
                    abnormal=excluded.abnormal,
                    created_at=excluded.created_at
                """,
                (fingerprint, day, collected_at, _json(payload), source,
                 status, abnormal, now),
            )
            hostname = _pick(payload, "计算机名") or machine["hostname"]
            os_name = _pick(payload, "操作系统") or machine["os"]
            name = _pick(payload, "姓名") or machine["employee_name"]
            department = _pick(payload, "部门") or machine["department"]
            department = self.normalize_department(department)
            position = _pick(payload, "职务") or machine["position"]
            onboard_date = _pick(payload, "入职时间", "onboard_date") \
                or machine["onboard_date"]
            device_serial = _pick(payload, "设备序列号", "device_serial") \
                or machine["device_serial"]
            first_login_at = machine["first_login_at"] or (now if name else "")
            conn.execute(
                """
                UPDATE machines SET
                    hostname=?, os=?, employee_name=?, department=?, position=?,
                    onboard_date=?, device_serial=?, first_login_at=?,
                    agent_version=?, last_seen=?, last_push_at=?, last_ip=?,
                    last_status=?, config_json=?, updated_at=?
                WHERE fingerprint=?
                """,
                (hostname, os_name, name, department, position, onboard_date,
                 device_serial, first_login_at,
                 _pick(payload, "托盘版本") or machine["agent_version"],
                 now, now, ip or machine["last_ip"], status, _json(payload), now,
                 fingerprint),
            )
            if name:
                employee = self._upsert_employee(
                    conn, name, department, position, onboard_date, now,
                )
                self._bind_lease(
                    conn, fingerprint, employee, hostname, device_serial, now,
                )
            self._push_log(conn, fingerprint, "snapshot", "ok", "每日快照")
        return {
            "status": "ok",
            "机器指纹": fingerprint,
            "采集日": day,
            "服务器时间": now,
        }

    def heartbeat(self, payload: dict) -> dict:
        fingerprint = _pick(payload, "机器指纹", "fingerprint")
        if not fingerprint:
            raise ValueError("缺少机器指纹")
        now = now_text()
        net = payload.get("网络") or {}
        ip = _first_ip(net)
        status = _pick(payload, "数据状态", "status")
        with self.connect() as conn:
            machine = conn.execute(
                "SELECT fingerprint, binding_status FROM machines WHERE fingerprint=?",
                (fingerprint,),
            ).fetchone()
            if not machine:
                raise LookupError("机器尚未注册")
            conn.execute(
                """
                UPDATE machines SET last_seen=?, last_ip=?, agent_version=?,
                    updated_at=? WHERE fingerprint=?
                """,
                (now, ip, _pick(payload, "托盘版本", "agent_version"), now, fingerprint),
            )
            if status:
                conn.execute(
                    "UPDATE machines SET last_status=? WHERE fingerprint=?",
                    (status, fingerprint),
                )
            self._push_log(conn, fingerprint, "heartbeat", "ok", "在线心跳")
        return {
            "status": "ok",
            "服务器时间": now,
            "绑定状态": str(machine["binding_status"] or "已绑定"),
        }

    def _push_log(self, conn: sqlite3.Connection, fingerprint: str, kind: str,
                  result: str, message: str = "") -> None:
        conn.execute(
            """
            INSERT INTO pushes(fingerprint, kind, result, message, received_at)
            VALUES (?,?,?,?,?)
            """,
            (fingerprint, kind, result, message, now_text()),
        )

    # ----------------------------------------------------------- 绑定 / 归还（3.1 新增）
    def unbind_machine(self, fingerprint: str, kind: str,
                       operator: str = "") -> dict | None:
        """解除绑定：清空人员字段，关闭使用中租约，标记回收/归还状态。"""
        kind = (kind or "设备回收").strip()
        if kind not in UNBIND_KINDS:
            raise ValueError("解绑类型无效，应为：设备回收 / 离职设备回收 / 设备正常归还")
        now = now_text()
        operator = (operator or "").strip()
        with self.connect() as conn:
            machine = conn.execute(
                "SELECT fingerprint FROM machines WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
            if not machine:
                return None
            conn.execute(
                """
                UPDATE machines SET employee_name='', department='', position='',
                    onboard_date='', binding_status=?, unbound_at=?,
                    return_state='', return_kind='', updated_at=?
                WHERE fingerprint=?
                """,
                (kind, now, now, fingerprint),
            )
            conn.execute(
                """
                UPDATE device_leases SET released_at=?, release_kind=?, status=?
                WHERE fingerprint=? AND status='使用中'
                """,
                (now, kind, BINDING_TO_LEASE_STATUS[kind], fingerprint),
            )
            # 解绑时把遗留的待验收归还申请置为终态，保证 pending_return / overview 归零，
            # 也防止解绑后、换人重新绑定前旧申请被误验收。
            self._cancel_pending_returns(
                conn, fingerprint, operator,
                (operator + " 解除绑定，遗留归还申请已取消") if operator
                else "解除绑定，遗留归还申请已取消",
            )
            message = (operator + " 解除绑定：" + kind) if operator else ("解除绑定：" + kind)
            self._push_log(conn, fingerprint, "manage", "unbind", message)
        return self.machine(fingerprint)

    def submit_return_request(self, payload: dict) -> dict:
        """员工端提交设备归还申请；同设备已有待验收申请时原样返回该申请。"""
        fingerprint = _pick(payload, "机器指纹", "fingerprint")
        if not fingerprint:
            raise ValueError("缺少机器指纹")
        kind = _pick(payload, "类型", "kind")
        if kind not in RETURN_REQUEST_KINDS:
            raise ValueError("归还类型无效，应为：离职设备归还 / 设备归还")
        now = now_text()
        with self.connect() as conn:
            machine = conn.execute(
                "SELECT * FROM machines WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
            if not machine:
                raise LookupError("机器尚未注册")
            pending = conn.execute(
                """
                SELECT * FROM return_requests
                WHERE fingerprint=? AND status='待验收'
                ORDER BY submitted_at DESC, id DESC LIMIT 1
                """,
                (fingerprint,),
            ).fetchone()
            if pending:
                # 申请与当前绑定一致才原样返回；不一致的老数据先取消，避免继续残留
                if (str(machine["return_state"] or "") == RETURN_STATUS_PENDING
                        and str(pending["employee_name"] or "").strip()
                        == str(machine["employee_name"] or "").strip()):
                    existing = dict(pending)
                    existing["report_id"], existing["report_status"] = \
                        self._return_request_report(conn, int(pending["id"]))
                    return existing
                self._cancel_pending_returns(
                    conn, fingerprint, "系统自动清理",
                    "遗留归还申请与当前绑定不一致，已取消",
                )
            employee_name = _pick(payload, "姓名", "employee_name") \
                or machine["employee_name"]
            department = _pick(payload, "部门", "department") or machine["department"]
            hostname = _pick(payload, "计算机名", "hostname") or machine["hostname"]
            cursor = conn.execute(
                """
                INSERT INTO return_requests(
                    fingerprint, kind, employee_name, department, hostname,
                    submitted_at, status
                ) VALUES (?,?,?,?,?,?, '待验收')
                """,
                (fingerprint, kind, employee_name, department, hostname, now),
            )
            conn.execute(
                """
                UPDATE machines SET return_state='待验收', return_kind=?,
                    updated_at=? WHERE fingerprint=?
                """,
                (kind, now, fingerprint),
            )
            self._push_log(conn, fingerprint, "return_request", "ok",
                           kind + "申请已提交")
            row = conn.execute(
                "SELECT * FROM return_requests WHERE id=?", (cursor.lastrowid,)
            ).fetchone()
            result = dict(row)
            report_id, report_status = None, ""
            if kind == "离职设备归还":
                # 3.7 离职快照 + 入职基线硬件差异报告（仅离职设备归还）
                report_id, report_status = self._create_departure_report(
                    conn, machine, int(row["id"]), payload, kind
                )
                if report_id:
                    self._push_log(conn, fingerprint, "hardware_report", "ok",
                                   "离职硬件差异报告 #%d（%s）"
                                   % (report_id, report_status))
            result["report_id"] = report_id
            result["report_status"] = report_status
        return result

    def pending_return_request(self, fingerprint: str) -> dict | None:
        """最近一条归还申请（含已验收/已取消终态），供 agent 查询申请状态。"""
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM return_requests
                WHERE fingerprint=?
                ORDER BY submitted_at DESC, id DESC LIMIT 1
                """,
                (fingerprint,),
            ).fetchone()
        return _row_dict(row)

    def accept_return_request(self, request_id: int,
                              operator: str = "") -> tuple[dict, dict] | None:
        """管理员确认验收：申请置为已验收，并按类型解除设备绑定。

        只允许验收「当前仍绑定该申请人」的待验收申请：
        申请已取消/已验收、设备已解绑、设备已换绑其他使用人等历史或过期申请
        一律抛 ValueError（接口返回 409），避免误伤新绑定人。
        """
        with self.connect() as conn:
            request = conn.execute(
                "SELECT * FROM return_requests WHERE id=?", (request_id,)
            ).fetchone()
            if not request:
                return None
            if request["status"] == RETURN_STATUS_CANCELLED:
                raise ValueError("该归还申请已取消，无法再验收")
            if request["status"] != RETURN_STATUS_PENDING:
                raise ValueError("该归还申请已验收，无需重复操作")
            if request["kind"] not in RETURN_KIND_TO_BINDING:
                raise ValueError("归还类型无效，无法验收")
            machine = conn.execute(
                "SELECT * FROM machines WHERE fingerprint=?", (request["fingerprint"],)
            ).fetchone()
            if not machine:
                raise LookupError("机器不存在")
            machine_binding = str(machine["binding_status"] or "")
            machine_employee = str(machine["employee_name"] or "").strip()
            request_employee = str(request["employee_name"] or "").strip()
            # 防御 1：设备当前必须仍处于「已绑定」状态（解绑后的申请已取消/不允许验收）
            if machine_binding != "已绑定":
                raise ValueError("设备当前未处于绑定状态，无法验收该归还申请")
            # 防御 2：申请提交时的使用人必须与当前使用人一致，防止换绑后误验收新人
            if machine_employee != request_employee:
                raise ValueError("该申请提交后设备已重新绑定其他人员，无法验收")
            # 防御 3：设备必须仍有使用中的领用档案（老库/异常数据兜底）
            lease = self._active_lease(conn, request["fingerprint"])
            if not lease:
                raise ValueError("设备当前没有使用中的领用档案，无法验收该归还申请")
            if str(lease["employee_name"] or "").strip() != request_employee:
                raise ValueError("该申请提交后设备已重新绑定其他人员，无法验收")
            now = now_text()
            conn.execute(
                """
                UPDATE return_requests SET status='已验收', accepted_at=?,
                    accepted_by=? WHERE id=?
                """,
                (now, (operator or "").strip(), request_id),
            )
            accepted = dict(conn.execute(
                "SELECT * FROM return_requests WHERE id=?", (request_id,)
            ).fetchone())
        binding_kind = RETURN_KIND_TO_BINDING[accepted["kind"]]
        machine_item = self.unbind_machine(
            accepted["fingerprint"], binding_kind, operator
        )
        if not machine_item:
            raise LookupError("机器不存在")
        return accepted, machine_item

    def return_requests(self, status: str = "", limit: int = 100) -> list[dict]:
        """归还申请列表：联 machines 取主机名/职务/序列号。"""
        limit = max(1, min(int(limit or 100), 500))
        where, args = [], []
        status = (status or "").strip()
        if status and status != "全部":
            where.append("r.status=?")
            args.append(status)
        sql = """
            SELECT r.id, r.fingerprint,
                   COALESCE(NULLIF(m.hostname,''), r.hostname) AS hostname,
                   r.kind, r.employee_name, r.department,
                   COALESCE(m.position,'') AS position,
                   r.submitted_at, r.status, r.accepted_at, r.accepted_by,
                   COALESCE(m.device_serial,'') AS device_serial
            FROM return_requests r
            LEFT JOIN machines m ON m.fingerprint = r.fingerprint
        """
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += """
            ORDER BY CASE WHEN r.status='待验收' THEN 0 ELSE 1 END,
                     r.submitted_at DESC, r.id DESC
            LIMIT ?
        """
        with self.connect() as conn:
            rows = conn.execute(sql, args + [limit]).fetchall()
        return [dict(r) for r in rows]

    def parts_changes(self, limit: int = 100, part: str = "",
                      date_from: str = "", date_to: str = "",
                      employee_id: int | None = None) -> list[dict]:
        """配件更换记录：changes 表按字段分类，支持配件类别 + 检测日期范围 + 使用人筛选。"""
        limit = max(1, min(int(limit or 100), 500))
        return self._parts_change_items(part, date_from, date_to, limit,
                                        employee_id)

    def parts_changes_export(self, part: str = "", date_from: str = "",
                             date_to: str = "",
                             employee_id: int | None = None) -> list[dict]:
        """配件更换记录导出（当前筛选全部记录，不受列表 limit 上限限制）。"""
        return self._parts_change_items(part, date_from, date_to, 10000,
                                        employee_id)

    def _parts_change_items(self, part: str = "", date_from: str = "",
                            date_to: str = "", limit: int = 100,
                            employee_id: int | None = None) -> list[dict]:
        where: list[str] = []
        args: list[Any] = []
        if employee_id is not None:
            # 3.7.1 T3：按使用人筛选（员工姓名 + 部门匹配 machines 当前绑定）
            with self.connect() as conn:
                employee = conn.execute(
                    "SELECT name, department FROM employees WHERE id=?",
                    (int(employee_id),),
                ).fetchone()
            if not employee:
                return []
            where.append("m.employee_name=? AND m.department=?")
            args.extend([str(employee["name"] or ""),
                         str(employee["department"] or "")])
        part = (part or "").strip()
        fields = PART_CATEGORY_FIELDS.get(part) if part and part != "全部" else None
        if part and part != "全部":
            if not fields:
                return []
            where.append("c.field IN (%s)" % ",".join("?" * len(fields)))
            args.extend(fields)
        else:
            where.append("c.field IN (%s)" % ",".join("?" * len(CHANGE_FIELDS)))
            args.extend(CHANGE_FIELDS)
        date_from = (date_from or "").strip()
        date_to = (date_to or "").strip()
        if date_from:
            where.append("c.detected_at >= ?")
            args.append(date_from + " 00:00:00")
        if date_to:
            where.append("c.detected_at <= ?")
            args.append(date_to + " 23:59:59")
        sql = """
            SELECT c.id, c.fingerprint, m.hostname, m.employee_name,
                   m.department, c.field, c.old_value, c.new_value, c.detected_at,
                   COALESCE(n.note, '') AS note,
                   COALESCE(n.operator, '') AS note_operator,
                   COALESCE(n.updated_at, '') AS note_updated_at
            FROM changes c
            JOIN machines m USING(fingerprint)
            LEFT JOIN change_notes n ON n.change_id = c.id
            WHERE %s
            ORDER BY c.detected_at DESC, c.id DESC LIMIT ?
        """ % " AND ".join(where)
        with self.connect() as conn:
            rows = conn.execute(sql, args + [limit]).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["part"] = PART_FIELD_CATEGORY.get(item["field"], "")
            items.append(item)
        return items

    def set_change_note(self, change_id: int, note: Any,
                        operator: str = "") -> dict | None:
        """写/覆盖/清除单条配件更换备注（仅保留最新备注+操作人+时间）。

        change_id 不存在返回 None；note 空字符串表示清除备注（操作人/时间一并清空）。
        """
        note = "" if note is None else str(note).strip()
        if len(note) > 500:
            raise ValueError("备注不能超过 500 字")
        operator = (operator or "").strip()
        with self.connect() as conn:
            exists = conn.execute(
                "SELECT id FROM changes WHERE id=?", (change_id,)
            ).fetchone()
            if not exists:
                return None
            if not note:
                conn.execute(
                    "DELETE FROM change_notes WHERE change_id=?", (change_id,)
                )
                return {"change_id": int(change_id), "note": "",
                        "note_operator": "", "note_updated_at": ""}
            now = now_text()
            conn.execute(
                """
                INSERT INTO change_notes(change_id, note, operator, updated_at)
                VALUES (?,?,?,?)
                ON CONFLICT(change_id) DO UPDATE SET
                    note=excluded.note, operator=excluded.operator,
                    updated_at=excluded.updated_at
                """,
                (int(change_id), note, operator, now),
            )
        return {"change_id": int(change_id), "note": note,
                "note_operator": operator, "note_updated_at": now}

    def machine_leases(self, fingerprint: str) -> list[dict]:
        """设备领用档案（详情页用）。"""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM device_leases WHERE fingerprint=?
                ORDER BY assigned_at DESC, id DESC
                """,
                (fingerprint,),
            ).fetchall()
        return [dict(r) for r in rows]

    def machine_return_requests(self, fingerprint: str) -> list[dict]:
        """设备归还申请记录（详情页用）。"""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM return_requests WHERE fingerprint=?
                ORDER BY submitted_at DESC, id DESC
                """,
                (fingerprint,),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def _pending_return_map(conn: sqlite3.Connection,
                            fingerprints: list[str]) -> dict[str, dict]:
        """批量取各设备最近一条待验收申请，供 machines()/machine() 的 pending_return。"""
        fingerprints = [fp for fp in fingerprints if fp]
        if not fingerprints:
            return {}
        placeholders = ",".join("?" * len(fingerprints))
        rows = conn.execute(
            """
            SELECT * FROM return_requests
            WHERE status='待验收' AND fingerprint IN (%s)
            ORDER BY submitted_at DESC, id DESC
            """ % placeholders,
            fingerprints,
        ).fetchall()
        out: dict[str, dict] = {}
        for row in rows:
            fingerprint = row["fingerprint"]
            if fingerprint in out:
                continue
            out[fingerprint] = {
                "id": row["id"],
                "kind": row["kind"],
                "submitted_at": row["submitted_at"],
                "status": row["status"],
            }
        return out

    # ----------------------------------------------------------- views
    def overview(self, online_minutes: int = 15) -> dict:
        now = dt.datetime.now()
        cutoff = (now - dt.timedelta(minutes=online_minutes)).strftime("%Y-%m-%d %H:%M:%S")
        today = now.strftime("%Y-%m-%d")
        week = (now - dt.timedelta(days=6)).strftime("%Y-%m-%d")
        part_placeholders = ",".join("?" * len(CHANGE_FIELDS))
        with self.connect() as conn:
            total = conn.execute("SELECT COUNT(*) n FROM machines").fetchone()["n"]
            online = conn.execute(
                "SELECT COUNT(*) n FROM machines WHERE last_seen>=?", (cutoff,)
            ).fetchone()["n"]
            today_n = conn.execute(
                "SELECT COUNT(DISTINCT fingerprint) n FROM snapshots WHERE day=?", (today,)
            ).fetchone()["n"]
            abnormal = conn.execute(
                "SELECT COUNT(*) n FROM machines WHERE last_status='异常'"
            ).fetchone()["n"]
            unmatched = conn.execute(
                "SELECT COUNT(*) n FROM machines WHERE employee_name=''"
            ).fetchone()["n"]
            changes = conn.execute(
                "SELECT COUNT(*) n FROM changes WHERE detected_at>=?",
                (week + " 00:00:00",),
            ).fetchone()["n"]
            pending_returns = conn.execute(
                "SELECT COUNT(*) n FROM return_requests WHERE status='待验收'"
            ).fetchone()["n"]
            parts_changes_7d = conn.execute(
                "SELECT COUNT(*) n FROM changes WHERE detected_at>=? AND field IN (%s)"
                % part_placeholders,
                (week + " 00:00:00", *CHANGE_FIELDS),
            ).fetchone()["n"]
            recent = conn.execute(
                """
                SELECT * FROM machines ORDER BY
                    CASE WHEN last_seen>=? THEN 0 ELSE 1 END,
                    COALESCE(last_push_at, last_seen) DESC LIMIT 8
                """,
                (cutoff,),
            ).fetchall()
            trend = conn.execute(
                """
                SELECT day, COUNT(DISTINCT fingerprint) count
                FROM snapshots WHERE day>=? GROUP BY day ORDER BY day
                """,
                (week,),
            ).fetchall()
        return {
            "total": total,
            "online": online,
            "today_collected": today_n,
            "abnormal": abnormal,
            "unmatched": unmatched,
            "changes_7d": changes,
            "pending_returns": pending_returns,
            "parts_changes_7d": parts_changes_7d,
            "recent": [self._machine_row(r, cutoff) for r in recent],
            "trend": [dict(r) for r in trend],
            "online_minutes": online_minutes,
            "server_time": now_text(),
        }

    def machines(self, q: str = "", department: str = "", state: str = "") -> list[dict]:
        cutoff = (
            dt.datetime.now() - dt.timedelta(minutes=15)
        ).strftime("%Y-%m-%d %H:%M:%S")
        where, args = [], []
        if q:
            like = "%" + q.strip() + "%"
            where.append(
                "(hostname LIKE ? OR employee_name LIKE ? OR department LIKE ? "
                "OR position LIKE ? OR last_ip LIKE ? OR fingerprint LIKE ? "
                "OR device_serial LIKE ?)"
            )
            args.extend([like] * 7)
        if department:
            where.append("department=?")
            args.append(department)
        if state == "online":
            where.append("last_seen>=?")
            args.append(cutoff)
        elif state == "offline":
            where.append("last_seen<?")
            args.append(cutoff)
        elif state == "abnormal":
            where.append("last_status='异常'")
        elif state == "unmatched":
            where.append("employee_name=''")
        elif state == "disabled":
            where.append("enabled=0")
        sql = "SELECT * FROM machines"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY department, employee_name, hostname"
        with self.connect() as conn:
            rows = conn.execute(sql, args).fetchall()
            pending = self._pending_return_map(
                conn, [row["fingerprint"] for row in rows]
            )
        items = []
        for row in rows:
            item = self._machine_row(row, cutoff)
            item["pending_return"] = pending.get(row["fingerprint"])
            items.append(item)
        return items

    def machine(self, fingerprint: str) -> dict | None:
        cutoff = (
            dt.datetime.now() - dt.timedelta(minutes=15)
        ).strftime("%Y-%m-%d %H:%M:%S")
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM machines WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
            if not row:
                return None
            history = conn.execute(
                """
                SELECT day, collected_at, source, status, abnormal, payload_json
                FROM snapshots WHERE fingerprint=? ORDER BY day DESC LIMIT 31
                """,
                (fingerprint,),
            ).fetchall()
            changes = conn.execute(
                """
                SELECT field, old_value, new_value, detected_at FROM changes
                WHERE fingerprint=? ORDER BY detected_at DESC LIMIT 50
                """,
                (fingerprint,),
            ).fetchall()
            pending = self._pending_return_map(conn, [fingerprint]).get(fingerprint)
            lease_rows = conn.execute(
                """
                SELECT * FROM device_leases WHERE fingerprint=?
                ORDER BY assigned_at DESC, id DESC
                """,
                (fingerprint,),
            ).fetchall()
            return_rows = conn.execute(
                """
                SELECT * FROM return_requests WHERE fingerprint=?
                ORDER BY submitted_at DESC, id DESC
                """,
                (fingerprint,),
            ).fetchall()
        item = self._machine_row(row, cutoff)
        item["pending_return"] = pending
        item["history"] = [
            {
                "day": h["day"],
                "collected_at": h["collected_at"],
                "source": h["source"],
                "status": h["status"],
                "abnormal": h["abnormal"],
            }
            for h in history
        ]
        item["changes"] = [dict(c) for c in changes]
        item["leases"] = [dict(r) for r in lease_rows]
        item["return_requests"] = [dict(r) for r in return_rows]
        item["timeline"] = self._machine_timeline(row, lease_rows, return_rows)
        return item

    @staticmethod
    def _machine_timeline(machine: sqlite3.Row, lease_rows, return_rows) -> list[dict]:
        """3.6 机器历史轨迹：按时间倒序的事件列表（tone: accent/warn/danger/muted）。

        事件来源：首次接入（first_seen）、设备首次登录（first_login_at）、
        人员绑定/解除绑定（device_leases）、归还申请提交/验收/取消（return_requests）。
        """
        events: list[dict] = []
        counter = 0

        def add(time_value, event_type: str, title: str, detail: str, tone: str) -> None:
            nonlocal counter
            time_text = str(time_value or "").strip()
            if not time_text:
                return
            counter += 1
            events.append({
                "time": time_text,
                "type": event_type,
                "title": title,
                "detail": detail,
                "tone": tone,
                "_seq": counter,
            })

        def person_detail(name, department, position) -> str:
            parts = [str(value or "").strip()
                     for value in (name, department, position)]
            return " / ".join(part for part in parts if part)

        add(machine["first_seen"], "first_seen", "首次接入",
            "设备第一次上报", "muted")
        add(machine["first_login_at"], "first_login", "首次登录（激活）",
            "设备第一次登录并绑定人员", "accent")
        for lease in lease_rows:
            person = person_detail(lease["employee_name"], lease["department"],
                                   lease["position"])
            add(lease["assigned_at"], "lease_in", "人员绑定", person, "accent")
            release_kind = str(lease["release_kind"] or "").strip()
            title = ("解除绑定（%s）" % release_kind) if release_kind else "解除绑定"
            add(lease["released_at"], "lease_out", title, person, "danger")
        for request in return_rows:
            kind = str(request["kind"] or "").strip()
            applicant = person_detail(request["employee_name"],
                                      request["department"], "")
            add(request["submitted_at"], "return_submit",
                ("提交%s申请" % kind) if kind else "提交归还申请",
                applicant, "warn")
            status = str(request["status"] or "")
            accepted_by = str(request["accepted_by"] or "").strip()
            if status == RETURN_STATUS_ACCEPTED:
                add(request["accepted_at"], "return_accept",
                    ("管理员确认验收（%s）" % kind) if kind else "管理员确认验收",
                    ("验收人：%s" % accepted_by) if accepted_by else "管理员确认验收",
                    "accent")
            elif status == RETURN_STATUS_CANCELLED:
                add(request["accepted_at"] or request["submitted_at"],
                    "return_cancel", "申请已取消",
                    ("操作人：%s" % accepted_by) if accepted_by else "申请已取消",
                    "muted")
        events.sort(key=lambda event: (event["time"], event["_seq"]), reverse=True)
        return [{key: value for key, value in event.items() if key != "_seq"}
                for event in events]

    def employees(self, include_deleted: bool = False) -> list[dict]:
        """人员档案（employees LEFT JOIN machines 聚合，保留 employee_name 旧键名）。

        3.6：默认过滤软删除人员（status='已删除'），include_deleted=True 时可包含。
        """
        cutoff = (
            dt.datetime.now() - dt.timedelta(minutes=15)
        ).strftime("%Y-%m-%d %H:%M:%S")
        sql = """
            SELECT e.id AS id, e.name AS employee_name, e.department,
                   e.position, e.onboard_date, e.first_login_at, e.status,
                   COUNT(m.fingerprint) AS machine_count,
                   COALESCE(SUM(CASE WHEN m.last_seen>=? THEN 1 ELSE 0 END), 0)
                       AS online_count,
                   MAX(m.last_push_at) AS last_push_at
            FROM employees e
            LEFT JOIN machines m
                ON m.employee_name = e.name AND m.department = e.department
        """
        if not include_deleted:
            sql += " WHERE COALESCE(e.status, '') <> '已删除'"
        sql += " GROUP BY e.id ORDER BY e.department, e.name"
        with self.connect() as conn:
            rows = conn.execute(sql, (cutoff,)).fetchall()
        return [dict(r) for r in rows]

    def delete_employee(self, employee_id: int) -> tuple[bool, str]:
        """3.6 软删除人员档案：仍有在绑设备时拒绝；保留 device_leases 历史用于轨迹/审计。"""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, name, department FROM employees WHERE id=?",
                (employee_id,),
            ).fetchone()
            if not row:
                return False, "人员不存在"
            bound = conn.execute(
                """
                SELECT COUNT(*) n FROM machines
                WHERE binding_status='已绑定' AND employee_name=? AND department=?
                """,
                (row["name"], row["department"]),
            ).fetchone()["n"]
            if bound:
                return False, "该人员还绑定 %d 台设备，请先在机器档案解除绑定" % bound
            conn.execute(
                "UPDATE employees SET status='已删除', updated_at=? WHERE id=?",
                (now_text(), employee_id),
            )
        return True, "已删除"

    # --------------------------------------------------- 3.7 离职确认 / 硬件报告
    def resign_employee(self, employee_id: int, operator: str = "") -> dict | None:
        """离职确认：批量解除在绑设备，并为该人员全部领用租约生成/补全差异报告。

        不存在/已软删除返回 None；幂等：重复调用不会重复生成报告。
        返回 unbound_count / machines / reports_created / report_ids。
        """
        operator = (operator or "").strip()
        with self.connect() as conn:
            employee = conn.execute(
                "SELECT id, name, department, status FROM employees WHERE id=?",
                (employee_id,),
            ).fetchone()
            if not employee or str(employee["status"] or "") == "已删除":
                return None
            bound_rows = conn.execute(
                """
                SELECT fingerprint, hostname FROM machines
                WHERE binding_status='已绑定' AND employee_name=? AND department=?
                ORDER BY hostname, fingerprint
                """,
                (employee["name"], employee["department"]),
            ).fetchall()
            # 在解绑前抓取全部租约（含在用/历史归还），用于离职报告生成
            lease_rows = conn.execute(
                """
                SELECT * FROM device_leases WHERE employee_id=?
                ORDER BY assigned_at ASC, id ASC
                """,
                (employee_id,),
            ).fetchall()
            conn.execute(
                "UPDATE employees SET status='离职', updated_at=? WHERE id=?",
                (now_text(), employee_id),
            )
        machines = [
            {"fingerprint": str(row["fingerprint"] or ""),
             "hostname": str(row["hostname"] or "")}
            for row in bound_rows
        ]
        unbound_count = 0
        for item in machines:
            if not self.unbind_machine(item["fingerprint"], "离职设备回收", operator):
                continue
            # 契约 C：离职确认后机器绑定状态统一显示「设备回收」（托盘进入等待→重登），
            # 租约 release_kind / 操作日志保留「离职设备回收」用于审计。
            with self.connect() as conn:
                conn.execute(
                    "UPDATE machines SET binding_status='设备回收' WHERE fingerprint=?",
                    (item["fingerprint"],),
                )
            unbound_count += 1
        # 3.7.1 T2：为该人员全部租约（去重）生成/补全离职硬件差异报告
        report_ids: list[int] = []
        for lease in lease_rows:
            try:
                with self.connect() as conn:
                    report_id, _status, created = self._ensure_lease_report(
                        conn, lease, employee, operator
                    )
            except Exception:  # noqa: BLE001 - 单台报告失败不影响离职确认主流程
                report_id, created = None, False
            if created and report_id:
                report_ids.append(int(report_id))
        with self.connect() as conn:
            # 3.7：写 leaver 操作记录（全局动作，fingerprint 为空）
            self._push_log(
                conn, "", "leaver", "resigned",
                "%s 离职确认：解除绑定 %d 台设备（离职设备回收），生成硬件差异报告 %d 份"
                % (operator or "系统", unbound_count, len(report_ids)),
            )
        return {
            "status": "resigned",
            "employee_id": int(employee["id"]),
            "name": str(employee["name"] or ""),
            "unbound_count": unbound_count,
            "machines": machines,
            "reports_created": len(report_ids),
            "report_ids": report_ids,
        }

    def hardware_reports(self, employee_id: int | None = None,
                         fingerprint: str = "", status: str = "",
                         q: str = "") -> list[dict]:
        """3.7 硬件差异报告列表（按员工/机器/状态/关键字筛选，按创建时间倒序）。

        q 模糊匹配员工姓名 / 主机名 / 设备序列号（供「硬件差异报告」独立页面筛选）。
        """
        where, args = [], []
        if employee_id is not None:
            where.append("employee_id=?")
            args.append(int(employee_id))
        if fingerprint:
            where.append("fingerprint=?")
            args.append(str(fingerprint))
        status = (status or "").strip()
        if status:
            where.append("status=?")
            args.append(status)
        keyword = (q or "").strip()
        if keyword:
            like = "%" + keyword + "%"
            where.append(
                "(employee_name LIKE ? OR hostname LIKE ? OR device_serial LIKE ?)"
            )
            args.extend([like, like, like])
        sql = """
            SELECT id, employee_id, employee_name, fingerprint, hostname,
                   device_serial, status, summary, remark, created_at
            FROM hardware_reports
        """
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY created_at DESC, id DESC"
        with self.connect() as conn:
            rows = conn.execute(sql, args).fetchall()
        return [dict(row) for row in rows]

    def hardware_report(self, report_id: int) -> dict | None:
        """3.7 硬件差异报告详情：员工/机器/入职基线/离职当前/差异/导出地址。

        增强：diff.items[i] 合并人工备注 note，顶层返回整份报告的 remark。
        """
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM hardware_reports WHERE id=?", (report_id,)
            ).fetchone()
            if not row:
                return None
            baseline = conn.execute(
                "SELECT * FROM onboard_baselines WHERE id=?",
                (row["baseline_id"],),
            ).fetchone()
            snapshot = conn.execute(
                "SELECT * FROM departure_snapshots WHERE id=?",
                (row["snapshot_id"],),
            ).fetchone()
            employee = conn.execute(
                "SELECT id, name, position FROM employees WHERE id=?",
                (row["employee_id"],),
            ).fetchone()
            note_rows = conn.execute(
                "SELECT item_index, note FROM hardware_report_notes WHERE report_id=?",
                (report_id,),
            ).fetchall()
        baseline_payload = _loads(baseline["payload_json"]) if baseline else {}
        current_payload = _loads(snapshot["payload_json"]) if snapshot else {}
        diff = _loads(row["diff_json"])
        if not diff:
            diff = _build_hardware_diff(baseline_payload, current_payload)
        notes = {int(note["item_index"]): str(note["note"] or "")
                 for note in note_rows}
        items = []
        for index, item in enumerate(diff.get("items") or []):
            entry = dict(item)
            entry["note"] = notes.get(index, "")
            items.append(entry)
        diff = dict(diff)
        diff["items"] = items
        return {
            "id": int(row["id"]),
            "employee": {
                "id": int(row["employee_id"]),
                "name": str(row["employee_name"] or ""),
                "position": str((employee["position"] if employee else "") or ""),
            },
            "machine": {
                "hostname": str(row["hostname"] or ""),
                "fingerprint": str(row["fingerprint"] or ""),
                "device_serial": str(row["device_serial"] or ""),
            },
            "baseline": {
                "collected_at": str((baseline["collected_at"] if baseline else "") or ""),
                "hardware": _hardware_display(baseline_payload),
            },
            "current": {
                "collected_at": str((snapshot["collected_at"] if snapshot else "") or ""),
                "hardware": _hardware_display(current_payload),
            },
            "diff": diff,
            "remark": str(row["remark"] or ""),
            "summary": str(row["summary"] or ""),
            "created_at": str(row["created_at"] or ""),
            "export_xlsx": "/api/hardware-reports/%d/export.xlsx" % int(row["id"]),
        }

    def set_hardware_report_notes(self, report_id: int, remark: Any = "",
                                  items: list[dict] | None = None) -> dict | None:
        """全量覆盖报告的差异项人工备注与管理员备注；报告不存在返回 None。

        - items：[{"index": 差异项下标, "note": 备注}]，index 必须落在 diff.items 范围内；
        - note/remark 长度 ≤500；未传的项备注清空（先删后插）。
        """
        remark = "" if remark is None else str(remark).strip()
        if len(remark) > 500:
            raise ValueError("管理员备注不能超过 500 字")
        with self.connect() as conn:
            row = conn.execute(
                "SELECT diff_json FROM hardware_reports WHERE id=?", (report_id,)
            ).fetchone()
            if not row:
                return None
            diff = _loads(row["diff_json"])
            total = len(diff.get("items") or [])
            prepared: dict[int, str] = {}
            for entry in items or []:
                if not isinstance(entry, dict):
                    raise ValueError("差异项备注格式错误")
                try:
                    index = int(entry.get("index"))
                except (TypeError, ValueError):
                    raise ValueError("差异项下标无效") from None
                if index < 0 or index >= total:
                    raise ValueError("差异项下标越界：%d（共 %d 项）" % (index, total))
                note = entry.get("note", "")
                note = "" if note is None else str(note).strip()
                if len(note) > 500:
                    raise ValueError("差异项备注不能超过 500 字")
                if note:
                    prepared[index] = note
            now = now_text()
            conn.execute(
                "DELETE FROM hardware_report_notes WHERE report_id=?", (report_id,)
            )
            for index, note in prepared.items():
                conn.execute(
                    """
                    INSERT INTO hardware_report_notes(report_id, item_index, note, updated_at)
                    VALUES (?,?,?,?)
                    """,
                    (report_id, index, note, now),
                )
            conn.execute(
                "UPDATE hardware_reports SET remark=? WHERE id=?", (remark, report_id)
            )
        return self.hardware_report(report_id)

    # --------------------------------------------------- 3.7 设备资产查询
    @staticmethod
    def _archived_asset_identity(conn, fingerprint: str) -> tuple[str, str]:
        """机器已删除时从归档报告/快照/基线兜底 hostname/device_serial。"""
        for table in ("hardware_reports", "departure_snapshots", "onboard_baselines"):
            row = conn.execute(
                "SELECT hostname, device_serial FROM %s "
                "WHERE fingerprint=? AND (hostname<>'' OR device_serial<>'') "
                "ORDER BY id DESC LIMIT 1" % table,
                (fingerprint,),
            ).fetchone()
            if row:
                return str(row["hostname"] or ""), str(row["device_serial"] or "")
        return "", ""

    @staticmethod
    def _archived_asset_payload(conn, fingerprint: str) -> dict:
        """机器已删除时从归档离职快照/入职基线兜底硬件 payload。

        同一机器可能有多份归档（如换绑后新基线硬件为空），跳过空硬件取最近一份有效记录。
        """
        for table in ("departure_snapshots", "onboard_baselines"):
            rows = conn.execute(
                "SELECT payload_json FROM %s WHERE fingerprint=? "
                "ORDER BY id DESC LIMIT 10" % table,
                (fingerprint,),
            ).fetchall()
            for row in rows:
                payload = _loads(row["payload_json"])
                if payload and Store._has_hardware(payload):
                    return payload
        return {}

    def employee_asset_history(self, employee_id: int) -> dict | None:
        """3.7 设备资产查询：人员信息 + 正在使用设备 + 全部领用/归还租约。

        - active：binding_status='已绑定' 且租约未释放（使用中）的机器；
        - leases：该员工全部租约（使用中优先、assigned_at 倒序），每项附
          changes（changes 表中该 fingerprint 且 detected_at ∈ [assigned_at,
          released_at 或 now] 的配件类变更，按 detected_at 倒序）；
        - 机器已删除时租约仍返回，hostname/device_serial/hardware 从租约与归档兜底。
        """
        with self.connect() as conn:
            employee = conn.execute(
                "SELECT * FROM employees WHERE id=?", (employee_id,)
            ).fetchone()
            if not employee or str(employee["status"] or "") == "已删除":
                return None
            lease_rows = conn.execute(
                """
                SELECT * FROM device_leases WHERE employee_id=?
                ORDER BY CASE WHEN status='使用中' THEN 0 ELSE 1 END,
                         assigned_at DESC, id DESC
                """,
                (employee_id,),
            ).fetchall()
            fingerprints = [str(row["fingerprint"] or "") for row in lease_rows]
            machines: dict[str, sqlite3.Row] = {}
            changes_by_fp: dict[str, list[dict]] = {}
            if fingerprints:
                placeholders = ",".join("?" * len(fingerprints))
                for row in conn.execute(
                    "SELECT * FROM machines WHERE fingerprint IN (%s)" % placeholders,
                    fingerprints,
                ).fetchall():
                    machines[str(row["fingerprint"] or "")] = row
                fields = tuple(PART_FIELD_CATEGORY)
                field_placeholders = ",".join("?" * len(fields))
                change_rows = conn.execute(
                    "SELECT * FROM changes WHERE fingerprint IN (%s) "
                    "AND field IN (%s) ORDER BY detected_at DESC, id DESC"
                    % (placeholders, field_placeholders),
                    fingerprints + list(fields),
                ).fetchall()
                for row in change_rows:
                    changes_by_fp.setdefault(
                        str(row["fingerprint"] or ""), []
                    ).append(dict(row))
            now = now_text()
            leases: list[dict] = []
            active: list[dict] = []
            for lease in lease_rows:
                fingerprint = str(lease["fingerprint"] or "")
                machine = machines.get(fingerprint)
                hostname = str(lease["hostname"] or "")
                device_serial = str(lease["device_serial"] or "")
                if machine is not None:
                    hostname = str(machine["hostname"] or "") or hostname
                    device_serial = str(machine["device_serial"] or "") or device_serial
                else:
                    archived_host, archived_serial = self._archived_asset_identity(
                        conn, fingerprint
                    )
                    hostname = hostname or archived_host
                    device_serial = device_serial or archived_serial
                hardware_payload = self._latest_snapshot_payload(conn, fingerprint)
                if not self._has_hardware(hardware_payload):
                    archived = self._archived_asset_payload(conn, fingerprint)
                    if archived:
                        hardware_payload = archived
                hardware = _asset_hardware(hardware_payload)
                assigned_at = str(lease["assigned_at"] or "")
                released_at = str(lease["released_at"] or "")
                window_end = released_at or now
                changes = []
                for change in changes_by_fp.get(fingerprint, []):
                    detected_at = str(change["detected_at"] or "")
                    if not detected_at or not assigned_at:
                        continue
                    # 只保留本次领用租约期间内的配件变更（左闭右闭）
                    if detected_at < assigned_at or detected_at > window_end:
                        continue
                    changes.append({
                        "id": int(change["id"]),
                        "part": PART_FIELD_CATEGORY.get(
                            str(change["field"] or ""), ""
                        ),
                        "field": str(change["field"] or ""),
                        "old_value": str(change["old_value"] or ""),
                        "new_value": str(change["new_value"] or ""),
                        "detected_at": detected_at,
                    })
                leases.append({
                    "lease_id": int(lease["id"]),
                    "fingerprint": fingerprint,
                    "hostname": hostname,
                    "device_serial": device_serial,
                    "assigned_at": assigned_at,
                    "released_at": released_at,
                    "release_kind": str(lease["release_kind"] or ""),
                    "status": ("使用中"
                               if str(lease["status"] or "") == "使用中" else "已归还"),
                    "hardware": hardware,
                    "changes": changes,
                })
                if (machine is not None
                        and str(machine["binding_status"] or "") == "已绑定"
                        and str(lease["status"] or "") == "使用中"):
                    active.append({
                        "lease_id": int(lease["id"]),
                        "fingerprint": fingerprint,
                        "hostname": hostname,
                        "device_serial": device_serial,
                        "assigned_at": assigned_at,
                        "last_seen": str(machine["last_seen"] or ""),
                        "hardware": hardware,
                        "changes_count": len(changes),
                    })
        return {
            "employee": {
                "id": int(employee["id"]),
                "name": str(employee["name"] or ""),
                "department": str(employee["department"] or ""),
                "position": str(employee["position"] or ""),
                "onboard_date": str(employee["onboard_date"] or ""),
                "first_login_at": str(employee["first_login_at"] or ""),
                "status": str(employee["status"] or ""),
            },
            "active": active,
            "leases": leases,
        }

    # ----------------------------------------------------------- 部门主数据（3.5）
    _DEPARTMENT_SQL = """
        SELECT d.id, d.name, d.sort_order,
               (SELECT COUNT(*) FROM employees e
                 WHERE e.department=d.name AND e.status<>'已删除')
                   AS employee_count,
               (SELECT COUNT(*) FROM machines m WHERE m.department=d.name)
                   AS machine_count
        FROM departments d
    """

    @staticmethod
    def _validate_department_name(name: str) -> str:
        value = (name or "").strip()
        if not value:
            raise ValueError("部门名称不能为空")
        if len(value) > 32:
            raise ValueError("部门名称不能超过 32 个字符")
        return value

    @staticmethod
    def _parse_sort_order(sort_order: Any) -> int:
        try:
            return int(sort_order if sort_order not in (None, "") else 0)
        except (TypeError, ValueError):
            raise ValueError("排序号必须是整数") from None

    def department_names(self) -> list[str]:
        """部门名称列表（按 sort_order, name 排序，供下拉/报表归并）。"""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT name FROM departments ORDER BY sort_order, name"
            ).fetchall()
        return [row["name"] for row in rows]

    def departments(self) -> list[dict]:
        """部门列表：含人员数/设备数统计（按 sort_order, name 排序）。"""
        with self.connect() as conn:
            rows = conn.execute(
                self._DEPARTMENT_SQL + " ORDER BY d.sort_order, d.name"
            ).fetchall()
        return [dict(r) for r in rows]

    def _department_item(self, department_id: int) -> dict | None:
        with self.connect() as conn:
            row = conn.execute(
                self._DEPARTMENT_SQL + " WHERE d.id=? ORDER BY d.sort_order, d.name",
                (department_id,),
            ).fetchone()
        return _row_dict(row)

    def add_department(self, name: str, sort_order: int = 0) -> dict:
        """新增部门；名称 trim 后入库，重复/空/超长抛 ValueError。"""
        value = self._validate_department_name(name)
        order = self._parse_sort_order(sort_order)
        now = now_text()
        with self.connect() as conn:
            exists = conn.execute(
                "SELECT id FROM departments WHERE name=? COLLATE NOCASE", (value,)
            ).fetchone()
            if exists:
                raise ValueError("部门已存在：%s" % value)
            try:
                cursor = conn.execute(
                    "INSERT INTO departments(name, sort_order, created_at, updated_at) "
                    "VALUES (?,?,?,?)",
                    (value, order, now, now),
                )
            except sqlite3.IntegrityError:
                raise ValueError("部门已存在：%s" % value) from None
            item = conn.execute(
                self._DEPARTMENT_SQL + " WHERE d.id=?", (cursor.lastrowid,)
            ).fetchone()
        return dict(item)

    def rename_department(self, department_id: int, name: str | None = None,
                          sort_order: int | None = None) -> dict | None:
        """改名/改排序；改名级联更新 machines/employees/device_leases 的 department。

        不存在返回 None；重名或空名称抛 ValueError。
        """
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, name, sort_order FROM departments WHERE id=?",
                (department_id,),
            ).fetchone()
            if not row:
                return None
            new_name = row["name"]
            if name is not None:
                new_name = self._validate_department_name(name)
            new_sort = row["sort_order"]
            if sort_order is not None:
                new_sort = self._parse_sort_order(sort_order)
            if new_name != row["name"]:
                duplicate = conn.execute(
                    "SELECT id FROM departments WHERE name=? COLLATE NOCASE AND id<>?",
                    (new_name, department_id),
                ).fetchone()
                if duplicate:
                    raise ValueError("部门已存在：%s" % new_name)
                old_name = row["name"]
                try:
                    for table in ("machines", "employees", "device_leases"):
                        conn.execute(
                            "UPDATE %s SET department=? WHERE department=?" % table,
                            (new_name, old_name),
                        )
                    conn.execute(
                        "UPDATE departments SET name=?, sort_order=?, updated_at=? "
                        "WHERE id=?",
                        (new_name, new_sort, now_text(), department_id),
                    )
                except sqlite3.IntegrityError as exc:
                    # 目标名与历史脏数据（如孤儿 employees.department）撞唯一约束：
                    # 回滚并给出可理解的 409，避免 500。
                    raise ValueError(
                        "部门名称与历史人员数据冲突，请先合并重复人员档案"
                    ) from exc
            else:
                conn.execute(
                    "UPDATE departments SET sort_order=?, updated_at=? WHERE id=?",
                    (new_sort, now_text(), department_id),
                )
            item = conn.execute(
                self._DEPARTMENT_SQL + " WHERE d.id=?", (department_id,)
            ).fetchone()
        return dict(item) if item else None

    def delete_department(self, department_id: int) -> tuple[bool, str]:
        """删除部门；仍有人员/设备引用时返回 (False, 说明)，成功返回 (True, "已删除")。"""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT name FROM departments WHERE id=?", (department_id,)
            ).fetchone()
            if not row:
                return False, "部门不存在"
            name = row["name"]
            employee_count = conn.execute(
                "SELECT COUNT(*) n FROM employees "
                "WHERE department=? AND status<>'已删除'", (name,)
            ).fetchone()["n"]
            machine_count = conn.execute(
                "SELECT COUNT(*) n FROM machines WHERE department=?", (name,)
            ).fetchone()["n"]
            if employee_count or machine_count:
                return (False, "该部门下还有 %d 名人员 / %d 台设备，不能删除"
                        % (employee_count, machine_count))
            conn.execute("DELETE FROM departments WHERE id=?", (department_id,))
        return True, "已删除"

    def normalize_department(self, raw: str) -> str:
        """上报部门归一：命中部门表（去空格/大小写不敏感/别名）→ 标准名，否则返回清洗后原值。"""
        value = (raw or "").strip()
        if not value:
            return ""
        names = self.department_names()
        lookup = {name.casefold(): name for name in names}
        cleaned = C.clean_dept(value)
        for candidate in (value, cleaned):
            if candidate and candidate.casefold() in lookup:
                return lookup[candidate.casefold()]
        for candidate in (value, cleaned):
            target = C.DEPT_ALIAS.get(candidate.upper()) if candidate else None
            if target and target.casefold() in lookup:
                return lookup[target.casefold()]
        normalized = C.norm_dept(value)
        if normalized.casefold() in lookup:
            return lookup[normalized.casefold()]
        return cleaned or value

    def set_machine_enabled(self, fingerprint: str, enabled: bool) -> dict | None:
        now = now_text()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT fingerprint FROM machines WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
            if not row:
                return None
            conn.execute(
                "UPDATE machines SET enabled=?, disabled_at=?, updated_at=? "
                "WHERE fingerprint=?",
                (1 if enabled else 0, "" if enabled else now, now, fingerprint),
            )
            self._push_log(
                conn, fingerprint, "manage",
                "enabled" if enabled else "disabled",
                "管理员启用机器" if enabled else "管理员禁用机器，保留采集但排除导出",
            )
        return self.machine(fingerprint)

    def delete_machine(self, fingerprint: str) -> bool:
        now = now_text()
        with self.connect() as conn:
            machine = conn.execute(
                "SELECT token FROM machines WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
            if not machine:
                return False
            token_hash = hashlib.sha256(machine["token"].encode("utf-8")).hexdigest()
            conn.execute(
                "INSERT INTO deleted_machines(fingerprint, token_hash, deleted_at) "
                "VALUES (?,?,?) ON CONFLICT(fingerprint) DO UPDATE SET "
                "token_hash=excluded.token_hash, deleted_at=excluded.deleted_at",
                (fingerprint, token_hash, now),
            )
            conn.execute("DELETE FROM changes WHERE fingerprint=?", (fingerprint,))
            conn.execute("DELETE FROM snapshots WHERE fingerprint=?", (fingerprint,))
            conn.execute("DELETE FROM pushes WHERE fingerprint=?", (fingerprint,))
            conn.execute(
                "DELETE FROM return_requests WHERE fingerprint=?", (fingerprint,)
            )
            # 3.7 增强（契约 C / 设备资产查询）：入职基线 / 离职快照 / 硬件差异报告 /
            # 备注 / 领用租约属于资产追溯归档数据，删除机器时不级联删除；租约仍可在
            # 「设备资产查询」中按人员查到（hostname/serial/hardware 从租约与归档兜底）。
            conn.execute("DELETE FROM machines WHERE fingerprint=?", (fingerprint,))
        return True

    def changes(self, limit: int = 100) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT c.*, m.hostname, m.employee_name, m.department
                FROM changes c JOIN machines m USING(fingerprint)
                ORDER BY c.detected_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def records(self, limit: int = 100) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT p.*, m.hostname, m.employee_name, m.department
                FROM pushes p LEFT JOIN machines m USING(fingerprint)
                ORDER BY p.received_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def month_records(self, month: str) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT s.payload_json, m.employee_name, m.department, m.position,
                       m.hostname
                FROM snapshots s JOIN machines m USING(fingerprint)
                WHERE s.day>=? AND s.day<=? AND m.enabled=1
                ORDER BY s.day, m.department, m.employee_name
                """,
                (month + "-01", month + "-31"),
            ).fetchall()
        out = []
        for row in rows:
            rec = _loads(row["payload_json"])
            rec.setdefault("姓名", row["employee_name"])
            rec.setdefault("部门", row["department"])
            rec.setdefault("职务", row["position"])
            rec.setdefault("计算机名", row["hostname"])
            out.append(rec)
        return out

    def month_latest_records(self, month: str) -> list[dict]:
        """本月每台设备最新一条快照（按机器指纹去重），enabled=1，按部门/姓名/计算机名排序。

        报表预览与 Excel 导出共用（3.4 契约 1.3）：同一台设备本月多次上报只保留
        「采集时间」最大的一条，避免总表出现重复设备行。字段口径与 month_records 一致
        （快照 payload 优先，缺失时用 machines 上的姓名/部门/职务/计算机名兜底）。
        """
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT s.fingerprint, s.payload_json, s.collected_at,
                       m.employee_name, m.department, m.position, m.hostname
                FROM snapshots s JOIN machines m USING(fingerprint)
                WHERE s.day>=? AND s.day<=? AND m.enabled=1
                ORDER BY s.collected_at, s.id
                """,
                (month + "-01", month + "-31"),
            ).fetchall()
        latest: dict[str, dict] = {}
        for row in rows:
            rec = _loads(row["payload_json"])
            rec.setdefault("姓名", row["employee_name"])
            rec.setdefault("部门", row["department"])
            rec.setdefault("职务", row["position"])
            rec.setdefault("计算机名", row["hostname"])
            # 按 collected_at/id 升序遍历，后写覆盖 -> 留下最新一条
            latest[row["fingerprint"]] = rec
        out = list(latest.values())
        out.sort(key=lambda rec: (
            str(rec.get("部门") or ""),
            str(rec.get("姓名") or ""),
            str(rec.get("计算机名") or ""),
        ))
        return out

    def snapshot_months(self, limit: int = 24) -> list[str]:
        """近 N 个有快照的月份（YYYY-MM，倒序）+ 当前月，去重倒序（3.4 契约 1.3）。"""
        try:
            limit = max(1, int(limit or 24))
        except (TypeError, ValueError):
            limit = 24
        current = dt.datetime.now().strftime("%Y-%m")
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT substr(day, 1, 7) AS month
                FROM snapshots
                WHERE day<>''
                ORDER BY month DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        months = {str(row["month"]) for row in rows if row["month"]}
        months.add(current)
        return sorted(months, reverse=True)

    @staticmethod
    def _machine_row(row: sqlite3.Row, cutoff: str) -> dict:
        item = dict(row)
        item.pop("token", None)
        item["online"] = bool(item.get("last_seen") and item["last_seen"] >= cutoff)
        item["enabled"] = bool(item.get("enabled", 1))
        item["config"] = _loads(item.pop("config_json", "{}"))
        # 3.7.1 T1：机器列表与 /api/agent/state 统一状态口径（保留旧字段兼容）
        binding = str(item.get("binding_status") or "")
        name = str(item.get("employee_name") or "").strip()
        department = str(item.get("department") or "").strip()
        onboard_date = str(item.get("onboard_date") or "").strip()
        item["待验收"] = str(item.get("return_state") or "") == RETURN_STATUS_PENDING
        item["需要重新登录"] = bool(
            binding in RECYCLED_BINDING_STATUSES
            or (binding == "已绑定" and not name)
        )
        item["资料完整"] = bool(
            binding == "已绑定" and name and department and onboard_date
        )
        return item

    @staticmethod
    def new_token() -> str:
        return uuid.uuid4().hex + uuid.uuid4().hex


def _first_ip(net: Any) -> str:
    if not isinstance(net, dict):
        return ""
    addresses = net.get("IP地址") or net.get("addresses") or []
    if isinstance(addresses, str):
        return addresses.split(",")[0].strip()
    for address in addresses:
        if isinstance(address, dict):
            value = address.get("IP") or address.get("ip") or address.get("address")
            if value:
                return str(value).strip()
        elif address:
            return str(address).strip()
    return str(net.get("IPv4") or net.get("ip") or "").strip()
