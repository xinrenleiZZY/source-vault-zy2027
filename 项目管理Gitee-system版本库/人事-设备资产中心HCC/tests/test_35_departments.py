# -*- coding: utf-8 -*-
"""HCC 3.5 部门主数据与配置页验收测试（契约 docs/HCC-3.5-部门主数据契约.md）。

覆盖：
- 迁移/播种：空库播种契约九部门（顺序 10..90）、重复 init 幂等；老库（无 departments 表）
  迁移后 machines/employees/device_leases 旧部门写法归一、employees UNIQUE 冲突合并、
  租约 employee_id 无悬空、空值/未知部门保留、迁移幂等；
- CRUD API：GET 计数、POST 201/重名 409/空与超长 422、PATCH 改名级联三表/重名 409/
  不存在 404/排序号更新、DELETE 被引用 409（数据不变）/不存在 404/无引用成功；
- 权限：未登录 401、非授权角色 403；/api/public/departments 免认证、只返回名称数组、顺序一致；
- 报表归并：新增「市场部」独立分组；历史「IT部/it部」快照仍归「IT信息技术部门」；xlsx 同源；
- 上报归一：register/push 的 部门 it部→IT信息技术部门、人力资源部→人事部、未知保留；
- 客户端：api_client.public_departments 成功/失败、profile_store 默认部门/options、
  agent.department_allowed、ui_kit.Select（Tk 可用时 withdraw 验证；不可用自动 skip）；
- 静态契约：人员配对页无变更记录/无 /api/changes；部门配置页 DOM/导航；?v=3.7.1；
  机器档案/人员配对部门筛选来自 /api/departments；
- conftest 的 HCC_DATA_DIR 隔离生效。

全部 TestClient + fake PortalAuth + 临时 SQLite/APPDATA，不联网。
"""
import io
import os
import pathlib
import sqlite3

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from collector import agent as agent_module
from collector import api_client, profile_store, ui_kit
from server import config as C
from server.api import create_app
from server.portal_auth import PortalAuth
from server.report import build_month_xlsx
from server.store import Store

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"
EXPECTED_DEPARTMENTS = [
    "IT信息技术部门", "JIT运营部", "TEMU运营部", "亚马逊", "人事部",
    "开发部", "财务部", "运营部", "采购部",
]


# ---------------------------------------------------------------- 测试环境
def fake_portal(roles=None):
    role_names = roles or ["admin"]
    return PortalAuth(
        api_url="http://portal-api.test",
        web_url="http://portal-web.test",
        allowed_roles={"admin", "gm", "IT"},
        me_provider=lambda token: {
            "id": 1,
            "username": "tester",
            "display_name": "测试管理员",
            "roles": role_names,
        },
        exchange_provider=lambda code: {"access_token": "portal-jwt"},
    )


def build_client(tmp_path, monkeypatch, roles=None):
    monkeypatch.delenv("HCC_LEDGER_PATH", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(tmp_path / "artifacts"),
        static_dir=str(STATIC_DIR),
        portal_auth=fake_portal(roles),
    )
    return app, TestClient(app)


def login_admin(client):
    client.cookies.set("hcc_portal_token", "portal-jwt")
    return client


def ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


def department_names(client):
    return [item["name"] for item in ok(client.get("/api/departments"))["items"]]


def norm_rows(rows):
    return [[("" if value is None else value) for value in row] for row in rows]


def parse_xlsx(content):
    workbook = load_workbook(io.BytesIO(content), data_only=True)
    try:
        return {
            sheet.title: [list(row) for row in sheet.iter_rows(values_only=True)]
            for sheet in workbook.worksheets
        }
    finally:
        workbook.close()


# ---------------------------------------------------------------- 播种 / 迁移
def test_seed_departments_and_idempotent_init(tmp_path):
    store = Store(str(tmp_path / "hcc.db"))
    assert store.department_names() == EXPECTED_DEPARTMENTS
    items = store.departments()
    assert [item["name"] for item in items] == EXPECTED_DEPARTMENTS
    assert [item["sort_order"] for item in items] == list(range(10, 100, 10))
    for item in items:
        assert set(item) == {"id", "name", "sort_order", "employee_count", "machine_count"}
        assert item["employee_count"] == 0 and item["machine_count"] == 0
    first_ids = [item["id"] for item in items]

    # 重复 init 幂等：不重复播种、id 不变
    store.init_db()
    store.init_db()
    again = store.departments()
    assert [item["name"] for item in again] == EXPECTED_DEPARTMENTS
    assert [item["id"] for item in again] == first_ids
    assert len(again) == 9


LEGACY_SCHEMA = """
CREATE TABLE machines (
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
    updated_at       TEXT NOT NULL,
    device_serial    TEXT NOT NULL DEFAULT '',
    onboard_date     TEXT NOT NULL DEFAULT '',
    first_login_at   TEXT NOT NULL DEFAULT '',
    binding_status   TEXT NOT NULL DEFAULT '已绑定',
    unbound_at       TEXT NOT NULL DEFAULT '',
    return_state     TEXT NOT NULL DEFAULT '',
    return_kind      TEXT NOT NULL DEFAULT ''
);
CREATE TABLE employees (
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
CREATE TABLE device_leases (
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
"""


def _make_legacy_db(path):
    """造一个 3.4 老库：无 departments 表，machines/employees/leases 含旧部门写法。"""
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(LEGACY_SCHEMA)
        now = "2026-01-01 00:00:00"
        machines = [
            ("FP-LEG-IT", "IT部"),
            ("FP-LEG-IT2", "it部"),
            ("FP-LEG-IT3", "IT"),
            ("FP-LEG-HR", "人力资源部"),
            ("FP-LEG-AMZ", "亚马逊运营部"),
            ("FP-LEG-EMPTY", ""),
            ("FP-LEG-UNKNOWN", "外部协作部"),
        ]
        for fingerprint, department in machines:
            conn.execute(
                "INSERT INTO machines(fingerprint, hostname, department, employee_name,"
                " first_seen, last_seen, token, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (fingerprint, "PC-" + fingerprint, department, "", now, now,
                 "tok-" + fingerprint, now),
            )
        employees = [
            (1, "张三", "IT部"),
            (2, "张三", "IT信息技术部门"),   # 迁移后与 1 冲突 -> 合并保留这条
            (3, "王五", "it部"),
            (4, "李四", "IT"),
            (5, "赵六", "人力资源部"),
            (6, "钱七", "亚马逊运营部"),
            (7, "孙八", "外部协作部"),
            (8, "空部", ""),
        ]
        for employee_id, name, department in employees:
            conn.execute(
                "INSERT INTO employees(id, name, department, created_at, updated_at)"
                " VALUES (?,?,?,?,?)",
                (employee_id, name, department, now, now),
            )
        leases = [
            ("FP-LEG-IT", 1, "张三", "IT部"),
            ("FP-LEG-IT2", 2, "张三", "IT信息技术部门"),
            ("FP-LEG-IT3", 3, "王五", "it部"),
            ("FP-LEG-HR", 5, "赵六", "人力资源部"),
            ("FP-LEG-AMZ", 6, "钱七", "亚马逊运营部"),
            ("FP-LEG-UNKNOWN", 7, "孙八", "外部协作部"),
        ]
        for fingerprint, employee_id, name, department in leases:
            conn.execute(
                "INSERT INTO device_leases(fingerprint, employee_id, employee_name,"
                " department, hostname, assigned_at) VALUES (?,?,?,?,?,?)",
                (fingerprint, employee_id, name, department, "PC-" + fingerprint, now),
            )
        conn.commit()
    finally:
        conn.close()
    return path


def test_legacy_db_migrates_aliases_and_merges_employee(tmp_path, capsys):
    db_path = _make_legacy_db(tmp_path / "legacy.db")
    store = Store(str(db_path))
    output = capsys.readouterr().out
    assert "[部门主数据]" in output            # 启动日志可排查
    assert "已初始化" in output and "归一" in output

    # 空库后播种九个部门
    assert store.department_names() == EXPECTED_DEPARTMENTS

    # machines：旧写法归一、空值/未知保留
    expected_machine_depts = {
        "FP-LEG-IT": "IT信息技术部门",
        "FP-LEG-IT2": "IT信息技术部门",
        "FP-LEG-IT3": "IT信息技术部门",
        "FP-LEG-HR": "人事部",
        "FP-LEG-AMZ": "亚马逊",
        "FP-LEG-EMPTY": "",
        "FP-LEG-UNKNOWN": "外部协作部",
    }
    for fingerprint, department in expected_machine_depts.items():
        assert store.machine(fingerprint)["department"] == department, fingerprint

    # employees：张三角色迁移后只保留一条（唯一约束冲突合并），其余旧写法归标准名
    employees = {}
    for row in store.employees():
        employees.setdefault(row["employee_name"], []).append(row["department"])
    assert employees["张三"] == ["IT信息技术部门"]
    assert employees["王五"] == ["IT信息技术部门"]
    assert employees["李四"] == ["IT信息技术部门"]
    assert employees["赵六"] == ["人事部"]
    assert employees["钱七"] == ["亚马逊"]
    assert employees["孙八"] == ["外部协作部"]
    assert employees["空部"] == [""]

    # 租约无悬空：合并后旧 employee_id 已指向保留档案
    with store.connect() as conn:
        dangling = conn.execute(
            "SELECT COUNT(*) n FROM device_leases l "
            "LEFT JOIN employees e ON e.id = l.employee_id WHERE e.id IS NULL"
        ).fetchone()["n"]
        assert dangling == 0
        zhang_ids = [row["employee_id"] for row in conn.execute(
            "SELECT employee_id FROM device_leases WHERE employee_name='张三'"
        ).fetchall()]
        assert len(set(zhang_ids)) == 1
        lease_depts = {row["department"] for row in conn.execute(
            "SELECT department FROM device_leases"
        ).fetchall()}
    assert "IT部" not in lease_depts and "人力资源部" not in lease_depts
    assert "IT信息技术部门" in lease_depts and "人事部" in lease_depts

    # 迁移幂等：再次 init 不再有变更日志、数据不变
    capsys.readouterr()
    store.init_db()
    assert "[部门主数据]" not in capsys.readouterr().out
    assert store.department_names() == EXPECTED_DEPARTMENTS
    assert sorted(employees) == sorted(row["employee_name"] for row in store.employees())


# ---------------------------------------------------------------- CRUD
def test_department_crud_and_cascade(tmp_path, monkeypatch):
    app, client = build_client(tmp_path, monkeypatch)
    login_admin(client)

    items = ok(client.get("/api/departments"))["items"]
    assert len(items) == 9
    assert [item["name"] for item in items] == EXPECTED_DEPARTMENTS

    created = ok(client.post("/api/departments",
                             json={"name": "测试新部门", "sort_order": 95}), 201)
    assert created["name"] == "测试新部门"
    assert created["sort_order"] == 95
    assert created["employee_count"] == 0 and created["machine_count"] == 0
    department_id = created["id"]
    assert department_names(client)[-1] == "测试新部门"

    # 重名（含大小写/前后空格）→ 409
    duplicate = client.post("/api/departments", json={"name": "测试新部门"})
    assert duplicate.status_code == 409
    assert "已存在" in duplicate.json()["detail"]

    # 空名 / 超 32 字 → 422
    assert client.post("/api/departments", json={"name": ""}).status_code == 422
    assert client.post("/api/departments", json={"name": "   "}).status_code == 422
    assert client.post("/api/departments", json={"name": "部" * 33}).status_code == 422

    # 在该部门下注册设备/人员/租约（用于改名级联与删除保护）
    register_payload = {
        "机器指纹": "FP-DEPT-1", "计算机名": "PC-DEPT-1",
        "姓名": "张三", "部门": "测试新部门", "职务": "开发工程师",
        "入职时间": "2024-03-15", "设备序列号": "SN-DEPT-1",
        "托盘版本": "3.7.1",
    }
    ok(client.post("/api/agent/register", json=register_payload))
    machine = ok(client.get("/api/machines/FP-DEPT-1"))
    assert machine["department"] == "测试新部门"
    assert machine["leases"][0]["department"] == "测试新部门"
    assert any(row["employee_name"] == "张三" and row["department"] == "测试新部门"
               for row in ok(client.get("/api/employees"))["items"])

    # PATCH 改名：级联 machines/employees/device_leases
    renamed = ok(client.patch("/api/departments/%d" % department_id,
                              json={"name": "测试改名部"}))
    assert renamed["name"] == "测试改名部"
    machine = ok(client.get("/api/machines/FP-DEPT-1"))
    assert machine["department"] == "测试改名部"
    assert machine["leases"][0]["department"] == "测试改名部"
    assert any(row["employee_name"] == "张三" and row["department"] == "测试改名部"
               for row in ok(client.get("/api/employees"))["items"])
    assert "测试新部门" not in department_names(client)

    # PATCH 只改排序号
    reordered = ok(client.patch("/api/departments/%d" % department_id,
                                json={"sort_order": 5}))
    assert reordered["sort_order"] == 5
    assert department_names(client)[0] == "测试改名部"

    # PATCH 重名 → 409；不存在 → 404
    conflict = client.patch("/api/departments/%d" % department_id,
                            json={"name": "开发部"})
    assert conflict.status_code == 409
    assert client.patch("/api/departments/999999", json={"name": "X"}).status_code == 404

    # DELETE 被引用 → 409，detail 含人员/设备，数据不变
    blocked = client.delete("/api/departments/%d" % department_id)
    assert blocked.status_code == 409
    detail = blocked.json()["detail"]
    assert "人员" in detail and "设备" in detail
    assert "测试改名部" in department_names(client)
    assert ok(client.get("/api/machines/FP-DEPT-1"))["department"] == "测试改名部"

    # DELETE 不存在 → 404；无引用 → 成功
    assert client.delete("/api/departments/999999").status_code == 404
    solo = ok(client.post("/api/departments", json={"name": "独立部门"}), 201)
    deleted = ok(client.delete("/api/departments/%d" % solo["id"]))
    assert deleted == {"status": "deleted", "name": "独立部门"}
    assert "独立部门" not in department_names(client)


# ---------------------------------------------------------------- 权限 / 公开接口
def test_department_permissions_and_public_api(tmp_path, monkeypatch):
    app, client = build_client(tmp_path, monkeypatch)

    # 未登录：管理接口全部 401
    assert client.get("/api/departments").status_code == 401
    assert client.post("/api/departments", json={"name": "X"}).status_code == 401
    assert client.patch("/api/departments/1", json={"name": "X"}).status_code == 401
    assert client.delete("/api/departments/1").status_code == 401

    # 公开接口免认证，只返回名称数组且顺序与部门表一致
    public = ok(client.get("/api/public/departments"))
    assert public == {"items": EXPECTED_DEPARTMENTS}
    assert all(isinstance(name, str) for name in public["items"])

    app2, client2 = build_client(tmp_path / "denied", monkeypatch, roles=["user"])
    login_admin(client2)
    denied = client2.get("/api/departments")
    assert denied.status_code == 403
    assert "无权" in denied.json()["detail"]
    # 公开接口对任何角色都免认证可用
    assert ok(client2.get("/api/public/departments"))["items"] == EXPECTED_DEPARTMENTS


# ---------------------------------------------------------------- 报表归并
def _snapshot(payload, collected_at):
    return {
        **payload,
        "采集时间": collected_at,
        "处理器": "英特尔 酷睿i5-10600 @ 3.31GHz 六核",
        "主板": "华硕 D500TC",
        "内存": "威刚 16GB DDR4 3200MHz（8GB×2）",
        "操作系统": "Windows 11 专业版",
        "设备类型": "台式",
        "数据状态": "正常",
        "采集源": "Windows CIM（原生）",
    }


def test_report_merges_new_department_and_legacy_alias(tmp_path, monkeypatch):
    app, client = build_client(tmp_path, monkeypatch)
    login_admin(client)
    ok(client.post("/api/departments", json={"name": "市场部", "sort_order": 100}), 201)

    store = app.state.store
    for fingerprint, name, department, day in (
        ("FP-RPT-MKT", "市场员", "市场部", "2026-11-05 09:30:00"),
        ("FP-RPT-IT", "历史甲", "IT部", "2026-11-06 09:30:00"),
        ("FP-RPT-IT2", "历史乙", "it部", "2026-11-07 09:30:00"),
    ):
        payload = {
            "机器指纹": fingerprint, "计算机名": "HCC-" + fingerprint,
            "姓名": name, "部门": department, "职务": "工程师",
            "入职时间": "2024-03-15", "设备序列号": "SN-" + fingerprint,
        }
        store.register_machine(payload, "tok-" + fingerprint)
        store.push_snapshot(_snapshot(payload, day))

    preview = ok(client.get("/api/report/preview", params={"month": "2026-11"}))
    departments_section = next(
        section for section in preview["sections"] if section["key"] == "departments"
    )
    groups = {group["dept"]: group["rows"] for group in departments_section["groups"]}
    assert set(groups) == {"市场部", "IT信息技术部门"}
    assert len(groups["市场部"]) == 1
    assert groups["市场部"][0][2] == "市场员"
    assert len(groups["IT信息技术部门"]) == 2
    assert {row[2] for row in groups["IT信息技术部门"]} == {"历史甲", "历史乙"}
    assert preview["stats"]["departments"] == 2

    # xlsx 同源：表名/表头/行数与 preview 部门分组一致
    tables = parse_xlsx(build_month_xlsx(store, "2026-11"))
    assert "市场部" in tables and "IT信息技术部门" in tables
    for dept, rows in groups.items():
        sheet = tables[dept]
        assert norm_rows(sheet[0:1]) == [list(C.DEPT_HDR)]
        assert norm_rows(sheet[1:]) == norm_rows(rows)
        assert len(sheet) - 1 == len(rows)


# ---------------------------------------------------------------- 上报归一
def test_register_and_push_normalize_department(tmp_path, monkeypatch):
    app, client = build_client(tmp_path, monkeypatch)
    register_payload = {
        "机器指纹": "FP-NORM", "计算机名": "PC-NORM",
        "姓名": "归一甲", "部门": "it部", "职务": "工程师",
        "入职时间": "2024-03-15", "设备序列号": "SN-NORM",
        "托盘版本": "3.7.1",
    }
    registered = ok(client.post("/api/agent/register", json=register_payload))
    token = registered["agent_token"]
    login_admin(client)

    machine = ok(client.get("/api/machines/FP-NORM"))
    assert machine["department"] == "IT信息技术部门"
    assert machine["leases"][0]["department"] == "IT信息技术部门"
    assert any(row["employee_name"] == "归一甲" and row["department"] == "IT信息技术部门"
               for row in ok(client.get("/api/employees"))["items"])

    # push 携带 人力资源部 → 归一为 人事部，并同步 machines/租约/员工档案
    pushed = client.post(
        "/api/agent/push",
        json={**_snapshot(register_payload, "2026-11-05 09:30:00"),
              "部门": "人力资源部"},
        headers={"X-Agent-Token": token},
    )
    assert pushed.status_code == 200
    machine = ok(client.get("/api/machines/FP-NORM"))
    assert machine["department"] == "人事部"
    assert machine["leases"][0]["department"] == "人事部"
    assert any(row["employee_name"] == "归一甲" and row["department"] == "人事部"
               for row in ok(client.get("/api/employees"))["items"])

    # 部门表里没有的写法保留原值（兼容旧托盘/不丢数据）
    unknown = {**register_payload, "机器指纹": "FP-NORM-2",
               "计算机名": "PC-NORM-2", "部门": "外部协作部"}
    ok(client.post("/api/agent/register", json=unknown))
    assert ok(client.get("/api/machines/FP-NORM-2"))["department"] == "外部协作部"


# ---------------------------------------------------------------- 客户端
def test_public_departments_api_client(monkeypatch):
    calls = []

    def fake_request(server, path, payload=None, headers=None, timeout=15):
        calls.append((server, path, timeout))
        return {"items": [{"name": "开发部"}, {"name": "人事部"},
                          "财务部", "开发部", "  "]}

    monkeypatch.setattr(api_client, "_request", fake_request)
    names = api_client.public_departments("http://hcc.test:7700", timeout=5)
    assert names == ["开发部", "人事部", "财务部"]
    assert calls == [("http://hcc.test:7700", "/api/public/departments", 5)]

    # 服务端无部门 → []
    monkeypatch.setattr(api_client, "_request", lambda *a, **k: {"items": []})
    assert api_client.public_departments("http://hcc.test") == []

    # 网络/接口错误 → ApiError（由调用方用缓存兜底）
    def failing_request(*args, **kwargs):
        raise api_client.ApiError("网络不可达", status=0)

    monkeypatch.setattr(api_client, "_request", failing_request)
    with pytest.raises(api_client.ApiError):
        api_client.public_departments("http://hcc.test")

    # 返回格式异常 → ApiError
    monkeypatch.setattr(api_client, "_request", lambda *a, **k: {"items": "bad"})
    with pytest.raises(api_client.ApiError):
        api_client.public_departments("http://hcc.test")


def test_profile_department_defaults_and_options():
    assert profile_store.DEFAULT_DEPARTMENTS == EXPECTED_DEPARTMENTS
    assert profile_store.DEFAULTS["部门列表"] == []
    assert profile_store.department_options({}) == EXPECTED_DEPARTMENTS
    assert profile_store.department_options({"部门列表": []}) == EXPECTED_DEPARTMENTS
    assert profile_store.department_options(
        {"部门列表": [" 开发部 ", "", "开发部", "人事部"]}
    ) == ["开发部", "人事部"]
    assert profile_store.DEFAULT_DEPARTMENTS == C.DEPT_CANON


def test_agent_department_allowed():
    options = ["开发部", "人事部"]
    assert agent_module.department_allowed("开发部", options) is True
    assert agent_module.department_allowed(" 开发部 ", options) is True
    assert agent_module.department_allowed("市场部", options) is False
    assert agent_module.department_allowed("", options) is False
    assert agent_module.department_allowed(None, options) is False


@pytest.fixture(scope="module")
def tk_root():
    """隐藏 Tk 根窗口；无 Tk/无桌面环境自动 skip 两个 Tk 用例。"""
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        root.update_idletasks()
    except Exception as exc:  # noqa: BLE001
        pytest.skip("当前环境 Tk 不可用：%r" % exc)
    yield root
    try:
        root.destroy()
    except Exception:  # noqa: BLE001
        pass


def test_ui_kit_select_with_hidden_tk(tk_root):
    assert hasattr(ui_kit, "Select")
    for name in ("get", "set", "set_options", "focus", "set_error"):
        assert hasattr(ui_kit.Select, name), name

    select = ui_kit.Select(
        tk_root, "部门", ["开发部", "人事部"], value="开发部", required=True,
    )
    select.pack()
    tk_root.update_idletasks()

    assert select.options == ["开发部", "人事部"]
    assert select.get() == "开发部"
    select.set("人事部")
    assert select.get() == "人事部"

    select.set_options(["财务部", "采购部"], value="财务部")
    assert select.options == ["财务部", "采购部"]
    assert select.get() == "财务部"

    # 选项更新：当前值仍存在则保留；不存在则清空（避免提交非法部门）
    select.set_options(["财务部"])
    assert select.get() == "财务部"
    select.set_options(["采购部"])
    assert select.get() == ""

    select.focus()
    select.set_error(True)
    select.set_error(False)
    select.destroy()


# ---------------------------------------------------------------- 静态契约 / conftest
def test_static_department_page_contract():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    # 人员配对页已删除「配置变更记录」面板与相关接口调用
    assert "changeRows" not in index
    assert "配置变更记录" not in index
    assert "HARDWARE CHANGES" not in index
    assert "changeRows" not in app_js
    assert "/api/changes" not in app_js
    assert "配置变更记录" not in app_js

    # 部门配置页：导航 + DOM + CRUD 接口
    assert 'data-view="departments"' in index
    assert "部门配置" in index
    assert 'id="view-departments"' in index
    for dom_id in ("deptRows", "deptAddBtn", "deptModal", "deptModalTitle",
                   "deptModalSub"):
        assert 'id="%s"' % dom_id in index, "缺少部门页 DOM id：%s" % dom_id
    assert "/api/departments" in app_js
    assert "/api/departments/" in app_js
    assert "deptRows" in app_js and "deptAddBtn" in app_js and "deptModal" in app_js

    # 机器档案 / 人员配对部门筛选统一来自 /api/departments
    assert "#departmentFilter" in app_js
    assert "#employeeDepartmentFilter" in app_js
    assert 'id="departmentFilter"' in index
    assert 'id="employeeDepartmentFilter"' in index

    # 版本串
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index


def test_conftest_isolates_hcc_data_dir():
    configured = (os.environ.get("HCC_DATA_DIR") or "").strip()
    assert configured, "tests/conftest.py 应在测试导入前设置 HCC_DATA_DIR 临时目录"
    path = pathlib.Path(configured)
    assert path.is_dir()
    assert path.resolve() != (ROOT / "server" / "data").resolve()

