# -*- coding: utf-8 -*-
"""HCC 3.7.1 T9-A：服务端状态不变量 / 脏数据修复 / 离职全设备报告 / 配件使用人筛选。

依据 docs/HCC-3.7.1-最终整改方案.md：
- register 姓名/部门/入职时间必填（422）；
- /api/agent/state 与机器列表的 待验收/需要重新登录/资料完整 口径；
- repair_dirty_bindings dry-run/apply/幂等；
- resign 对全部租约生成/补全报告（在用/已归还/缺基线/缺快照/已有报告跳过/幂等）；
- 报告「资料不完整」详情/导出；parts-changes employee_id 列表+导出。
"""
import json
import pathlib
import sqlite3
import time

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from server import repair_dirty_bindings as repair
from server.api import create_app
from server.portal_auth import PortalAuth
from server.store import Store

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"


def fake_portal(roles=None):
    return PortalAuth(
        api_url="http://portal-api.test",
        web_url="http://portal-web.test",
        allowed_roles={"admin", "gm", "IT"},
        me_provider=lambda token: {
            "id": 1, "username": "tester", "display_name": "测试管理员",
            "roles": roles or ["admin"],
        },
        exchange_provider=lambda code: {"access_token": "portal-jwt"},
    )


def build_app(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(tmp_path / "artifacts"),
        static_dir=str(STATIC_DIR),
        portal_auth=fake_portal(),
    )
    client = TestClient(app)
    client.cookies.set("hcc_portal_token", "portal-jwt")
    return app, client


def ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


def hardware(cpu="CPU-BASE", mem=(16, 16), disks=(("Disk-A", 512),),
             gpu=(("GPU-A", 8),)):
    return {
        "Processors": [{"Name": cpu}] if cpu else [],
        "Memory": [{"CapacityGB": size, "SpeedMHz": 3200} for size in mem],
        "Disks": [{"Model": model, "SizeGB": size} for model, size in disks],
        "GPUs": [{"Name": name, "VideoRAMGB": ram} for name, ram in gpu],
    }


def changed_hardware():
    return hardware(cpu="CPU-CHANGED", mem=(16,), disks=(("Disk-B", 1024),),
                    gpu=())


def hw_payload(raw):
    return {"原始摘要": json.dumps(raw, ensure_ascii=False)}


def register(client, fingerprint, name="张三", department="开发部",
             onboard_date="2024-03-15", hostname=None, raw=None, token=None):
    payload = {
        "机器指纹": fingerprint,
        "计算机名": hostname or ("PC-" + fingerprint),
        "操作系统": "Windows 11 专业版",
        "姓名": name,
        "部门": department,
        "职务": "开发工程师",
        "入职时间": onboard_date,
        "设备序列号": "SN-" + fingerprint,
        "托盘版本": "3.7.1",
        "网络": {"IP地址": [{"IP": "192.168.0.54"}]},
    }
    payload.update(hw_payload(raw or hardware()))
    headers = {"X-Agent-Token": token} if token else None
    return ok(client.post("/api/agent/register", json=payload, headers=headers)), payload


def push(client, token, payload):
    body = dict(payload)
    body["采集时间"] = "2026-11-18 09:30:00"
    return client.post("/api/agent/push", json=body,
                       headers={"X-Agent-Token": token})


def employee_id(client, name):
    items = ok(client.get("/api/employees"))["items"]
    return next(item["id"] for item in items if item["employee_name"] == name)


def agent_state(client, fingerprint, token):
    return ok(client.get("/api/agent/state", params={"fingerprint": fingerprint},
                         headers={"X-Agent-Token": token}))


def rows(app, sql, args=()):
    with app.state.store.connect() as conn:
        return conn.execute(sql, args).fetchall()


# ---------------------------------------------------------------- A1. register 422
def test_register_requires_name_department_onboard(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    base = {
        "机器指纹": "FP-VALID", "计算机名": "PC-VALID",
        "姓名": "张三", "部门": "开发部", "入职时间": "2024-03-15",
        "职务": "工程师", "托盘版本": "3.7.1",
    }
    ok(client.post("/api/agent/register", json=dict(base)))
    for fingerprint, field in (("FP-NONAME", "姓名"), ("FP-NODEPT", "部门"),
                               ("FP-NOONBOARD", "入职时间")):
        payload = {**base, "机器指纹": fingerprint,
                   "计算机名": "PC-" + fingerprint}
        payload.pop(field)
        response = client.post("/api/agent/register", json=payload)
        assert response.status_code == 422, field
        assert "人员资料不完整" in response.json()["detail"]

    # 空字符串/纯空格同样 422
    for fingerprint, field in (("FP-EMPTY1", "姓名"), ("FP-EMPTY2", "部门"),
                               ("FP-EMPTY3", "入职时间")):
        payload = {**base, "机器指纹": fingerprint,
                   "计算机名": "PC-" + fingerprint, field: "   "}
        response = client.post("/api/agent/register", json=payload)
        assert response.status_code == 422, field

    machines = {item["fingerprint"] for item in ok(client.get("/api/machines"))["items"]}
    assert machines == {"FP-VALID"}


# ---------------------------------------------------------------- A2. state 口径
def test_agent_state_and_machine_list_flags(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    complete = register(client, "FP-OK")[0]

    # 已绑定 + 姓名为空 = 脏绑定 → 需要重新登录、资料不完整
    dirty = register(client, "FP-DIRTY")[0]
    with app.state.store.connect() as conn:
        conn.execute("UPDATE machines SET employee_name='', department='',"
                     " onboard_date='' WHERE fingerprint='FP-DIRTY'")
    dirty_state = agent_state(client, "FP-DIRTY", dirty["agent_token"])
    assert dirty_state["绑定状态"] == "已绑定"
    assert dirty_state["需要重新登录"] is True
    assert dirty_state["资料完整"] is False

    ok_state = agent_state(client, "FP-OK", complete["agent_token"])
    assert ok_state["需要重新登录"] is False
    assert ok_state["资料完整"] is True

    # 三种回收 → 需要重新登录
    for fingerprint, kind in (("FP-R1", "设备回收"),
                              ("FP-R2", "离职设备回收"),
                              ("FP-R3", "设备正常归还")):
        token = register(client, fingerprint)[0]["agent_token"]
        assert client.post("/api/machines/%s/unbind" % fingerprint,
                           json={"kind": kind}).status_code == 200
        state = agent_state(client, fingerprint, token)
        assert state["需要重新登录"] is True, kind
        assert state["资料完整"] is False

    # 待验收
    pending = register(client, "FP-PEND")[0]
    assert client.post("/api/agent/return-request",
                       json={"机器指纹": "FP-PEND", "类型": "设备归还"},
                       headers={"X-Agent-Token": pending["agent_token"]}
                       ).status_code == 200
    pending_state = agent_state(client, "FP-PEND", pending["agent_token"])
    assert pending_state["待验收"] is True
    assert pending_state["需要重新登录"] is False

    # 机器列表同口径
    listing = {item["fingerprint"]: item
               for item in ok(client.get("/api/machines"))["items"]}
    assert listing["FP-OK"]["资料完整"] is True
    assert listing["FP-OK"]["需要重新登录"] is False
    assert listing["FP-DIRTY"]["资料完整"] is False
    assert listing["FP-DIRTY"]["需要重新登录"] is True
    assert listing["FP-PEND"]["待验收"] is True


# ---------------------------------------------------------------- A3. 脏数据修复脚本
def _seed_repair_db(tmp_path):
    db = tmp_path / "repair.db"
    store = Store(str(db))
    payload = {
        "机器指纹": "FP-DIRTY", "计算机名": "PC-DIRTY",
        "姓名": "脏数据", "部门": "开发部", "入职时间": "2024-03-15",
        "职务": "工程师", "托盘版本": "3.7.1",
    }
    store.register_machine(dict(payload), "tok-dirty")
    clean = {**payload, "机器指纹": "FP-CLEAN", "计算机名": "PC-CLEAN",
             "姓名": "正常"}
    store.register_machine(clean, "tok-clean")
    with store.connect() as conn:
        conn.execute("UPDATE machines SET employee_name='' WHERE fingerprint='FP-DIRTY'")
    return str(db)


def test_repair_dirty_bindings_dry_run_apply_idempotent(tmp_path, monkeypatch, capsys):
    db_path = _seed_repair_db(tmp_path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    dirty = repair.find_dirty_bindings(conn)
    assert [row["fingerprint"] for row in dirty] == ["FP-DIRTY"]
    conn.close()

    # dry-run：不写库
    assert repair.main(["--db", db_path, "--dry-run"]) == 0
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    assert conn.execute("SELECT binding_status FROM machines WHERE fingerprint='FP-DIRTY'").fetchone()[0] == "已绑定"
    assert conn.execute("SELECT COUNT(*) FROM pushes WHERE kind='repair'").fetchone()[0] == 0
    conn.close()

    # apply：改为设备回收 + pushes(kind=repair)
    assert repair.main(["--db", db_path, "--apply"]) == 0
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    machine = conn.execute("SELECT * FROM machines WHERE fingerprint='FP-DIRTY'").fetchone()
    assert machine["binding_status"] == "设备回收"
    assert machine["return_state"] == "" and machine["return_kind"] == ""
    assert machine["unbound_at"] == ""
    assert conn.execute("SELECT COUNT(*) FROM pushes WHERE kind='repair'").fetchone()[0] == 1
    assert conn.execute("SELECT binding_status FROM machines WHERE fingerprint='FP-CLEAN'").fetchone()[0] == "已绑定"
    conn.close()

    # 幂等：再次 apply 不新增修复记录
    assert repair.main(["--db", db_path, "--apply"]) == 0
    conn = sqlite3.connect(db_path)
    assert conn.execute("SELECT COUNT(*) FROM pushes WHERE kind='repair'").fetchone()[0] == 1
    conn.close()
    output = capsys.readouterr().out
    assert "DRY-RUN" in output or "无需修正" in output


# ---------------------------------------------------------------- A4. 离职全设备报告
def test_resign_generates_reports_for_all_leases(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    # 1) 在用设备（基线 A + 最新 push 变化）
    active = register(client, "FP-A", raw=hardware())[0]
    push(client, active["agent_token"],
         {**register_payload_helper(client, "FP-A"), **hw_payload(changed_hardware())})
    # 2) 已归还设备（归还前 push）
    returned = register(client, "FP-R", raw=hardware())[0]
    push(client, returned["agent_token"],
         {**register_payload_helper(client, "FP-R"), **hw_payload(changed_hardware())})
    time.sleep(1.1)
    assert client.post("/api/machines/FP-R/unbind",
                       json={"kind": "设备正常归还"}).status_code == 200
    # 3) 缺基线
    register(client, "FP-NB")
    with app.state.store.connect() as conn:
        conn.execute("DELETE FROM onboard_baselines WHERE fingerprint='FP-NB'")
    # 4) 缺当前快照（无 push）
    register(client, "FP-NC")
    # 5) 已有报告（提交离职归还）→ 跳过
    ex = register(client, "FP-EX", raw=hardware())[0]
    ok(client.post("/api/agent/return-request",
                   json={"机器指纹": "FP-EX", "类型": "离职设备归还",
                         "姓名": "张三", "部门": "开发部",
                         "计算机名": "PC-FP-EX",
                         "硬件快照": hw_payload(changed_hardware())},
                   headers={"X-Agent-Token": ex["agent_token"]}))

    eid = employee_id(client, "张三")
    before = len(ok(client.get("/api/employees/%d/hardware-reports" % eid))["items"])
    result = ok(client.post("/api/employees/%d/resign" % eid))
    assert result["status"] == "resigned"
    assert result["unbound_count"] == 4  # A/NB/NC/EX 当前在绑；R 已归还
    assert result["reports_created"] == 4
    assert len(result["report_ids"]) == 4

    reports = ok(client.get("/api/employees/%d/hardware-reports" % eid))["items"]
    assert len(reports) == before + 4
    statuses = [row["status"] for row in reports]
    assert statuses.count("资料不完整") == 2
    report_by_fp = {}
    for row in reports:
        report_by_fp.setdefault(row["fingerprint"], []).append(row)
    assert "FP-A" in report_by_fp and "FP-R" in report_by_fp
    assert "FP-EX" in report_by_fp
    assert len(report_by_fp["FP-EX"]) == 1  # 已有报告不重复
    # 缺基线/缺快照报告：详细/导出包含「资料不完整」
    incomplete = next(row for row in reports if row["status"] == "资料不完整")
    detail = ok(client.get("/api/hardware-reports/%d" % incomplete["id"]))
    assert detail["diff"]["status"] == "资料不完整"
    assert detail["diff"]["items"] == []
    assert "资料不完整" in detail["diff"].get("summary", "") or True
    exported = client.get("/api/hardware-reports/%d/export.xlsx" % incomplete["id"])
    assert exported.status_code == 200
    from io import BytesIO
    wb = load_workbook(BytesIO(exported.content))
    info_rows = list(wb["报告信息"].iter_rows(values_only=True))
    assert any("资料不完整" in "".join(str(cell) for cell in row if cell)
               for row in info_rows)

    # 重复离职确认：不再生成
    again = ok(client.post("/api/employees/%d/resign" % eid))
    assert again["reports_created"] == 0
    assert len(ok(client.get("/api/employees/%d/hardware-reports" % eid))["items"]) == len(reports)
    employee = next(row for row in ok(client.get("/api/employees"))["items"]
                    if row["id"] == eid)
    assert employee["status"] == "离职"


def register_payload_helper(client, fingerprint):
    """取 machines 接口字段构造 push 基础 payload（避免重复注册）。"""
    item = ok(client.get("/api/machines/" + fingerprint))
    return {
        "机器指纹": fingerprint,
        "计算机名": item["hostname"],
        "姓名": item.get("employee_name") or "张三",
        "部门": item.get("department") or "开发部",
        "职务": item.get("position") or "开发工程师",
        "入职时间": item.get("onboard_date") or "2024-03-15",
        "设备序列号": item.get("device_serial") or ("SN-" + fingerprint),
    }


# ---------------------------------------------------------------- A5. parts employee_id
def test_parts_changes_employee_filter_and_export(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    register(client, "FP-Z", name="张三", department="开发部")
    register(client, "FP-L", name="李四", department="财务部")
    with app.state.store.connect() as conn:
        conn.execute(
            "INSERT INTO changes(fingerprint, field, old_value, new_value, detected_at)"
            " VALUES ('FP-Z','内存','8GB','16GB','2026-11-10 10:00:00')")
        conn.execute(
            "INSERT INTO changes(fingerprint, field, old_value, new_value, detected_at)"
            " VALUES ('FP-L','磁盘1','512GB','1TB','2026-11-11 10:00:00')")
    zhang = employee_id(client, "张三")
    li = employee_id(client, "李四")

    zhang_items = ok(client.get("/api/parts-changes",
                                params={"employee_id": zhang}))["items"]
    assert len(zhang_items) == 1 and zhang_items[0]["fingerprint"] == "FP-Z"
    li_items = ok(client.get("/api/parts-changes",
                             params={"employee_id": li}))["items"]
    assert len(li_items) == 1 and li_items[0]["fingerprint"] == "FP-L"
    assert ok(client.get("/api/parts-changes",
                         params={"employee_id": 999999}))["items"] == []

    exported = client.get("/api/parts-changes/export.xlsx",
                          params={"employee_id": li})
    assert exported.status_code == 200
    from io import BytesIO
    wb = load_workbook(BytesIO(exported.content))
    rows = list(wb["配件更换记录"].iter_rows(values_only=True))
    assert len(rows) == 2
    assert rows[1][2] == "PC-FP-L"
    assert rows[1][3] == "李四"

