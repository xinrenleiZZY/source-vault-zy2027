# -*- coding: utf-8 -*-
"""HCC 3.7.x 人员「设备资产查询」验收测试。

契约 docs/HCC-3.7-设备资产查询契约.md：
- `GET /api/employees/{id}/asset-history`：employee 字段、active（仅已绑定+租约未释放）、
  leases（全部领用/归还、状态文案、hardware、changes 租约时间窗过滤/part 映射/倒序）；
  多设备/已归还/换绑/无变更/无租约、机器删除后租约仍返回、404/401/403；
- Web：人员配对「设备资产查询」按钮、#assetHistoryModal、头部 meta、正在使用卡片、
  领用/归还历史与展开、配件变更分组/空态、加载/错误重试、escapeHtml、关闭/Esc/遮罩、?v=3.7.1。

全部 TestClient + fake PortalAuth + 临时 SQLite，不联网。
"""
import json
import pathlib

from fastapi.testclient import TestClient

from server.api import create_app
from server.portal_auth import PortalAuth

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"


# ---------------------------------------------------------------- 环境/辅助
def fake_portal(roles=None):
    role_names = roles or ["admin"]
    return PortalAuth(
        api_url="http://portal-api.test",
        web_url="http://portal-web.test",
        allowed_roles={"admin", "gm", "IT"},
        me_provider=lambda token: {
            "id": 1, "username": "tester", "display_name": "测试管理员",
            "roles": role_names,
        },
        exchange_provider=lambda code: {"access_token": "portal-jwt"},
    )


def build_app(tmp_path, monkeypatch, roles=None):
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


def hardware(cpu="CPU-BASE", mem=(16, 16), disks=(("Disk-A", 512),),
             gpu=(("GPU-A", 8),)):
    return {
        "Processors": ([{"Name": cpu}] if cpu else []),
        "Memory": [{"CapacityGB": size, "SpeedMHz": 3200} for size in mem],
        "Disks": [{"Model": model, "SizeGB": size} for model, size in disks],
        "GPUs": [{"Name": name, "VideoRAMGB": ram} for name, ram in gpu],
    }


def hw_payload(raw):
    return {"原始摘要": json.dumps(raw, ensure_ascii=False)}


def register(client, fingerprint, name="张三", department="开发部",
             position="开发工程师", hostname=None, serial=None, raw=None,
             token=None, onboard_date="2024-03-15"):
    payload = {
        "机器指纹": fingerprint,
        "计算机名": hostname or ("PC-" + fingerprint),
        "操作系统": "Windows 11 专业版",
        "姓名": name,
        "部门": department,
        "职务": position,
        "入职时间": onboard_date,
        "设备序列号": serial or ("SN-" + fingerprint),
        "托盘版本": "3.7.1",
        "网络": {"IP地址": [{"IP": "192.168.0.45"}]},
    }
    payload.update(hw_payload(raw or hardware()))
    headers = {"X-Agent-Token": token} if token else None
    body = ok(client.post("/api/agent/register", json=payload, headers=headers))
    return body, payload


def push(client, token, payload, day="2026-11-17"):
    body = dict(payload)
    body["采集时间"] = day + " 09:30:00"
    return client.post("/api/agent/push", json=body,
                       headers={"X-Agent-Token": token})


def employee_id(client, name="张三"):
    items = ok(client.get("/api/employees"))["items"]
    return next(item["id"] for item in items if item["employee_name"] == name)


def asset_history(client, eid):
    return ok(client.get("/api/employees/%d/asset-history" % eid))


def set_lease_window(app, fingerprint, assigned_at, released_at=""):
    with app.state.store.connect() as conn:
        conn.execute(
            """
            UPDATE device_leases SET assigned_at=?, released_at=?
            WHERE id=(SELECT MAX(id) FROM device_leases WHERE fingerprint=?)
            """,
            (assigned_at, released_at, fingerprint),
        )


def add_change(app, fingerprint, field, old_value, new_value, detected_at):
    with app.state.store.connect() as conn:
        conn.execute(
            "INSERT INTO changes(fingerprint, field, old_value, new_value, detected_at)"
            " VALUES (?,?,?,?,?)",
            (fingerprint, field, old_value, new_value, detected_at),
        )


# ---------------------------------------------------------------- A. 人员信息/active/leases
def test_asset_history_employee_active_and_leases(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)

    # 两台在用
    first = register(client, "FP-A1", hostname="PC-A1", serial="SN-A1")
    push(client, first[0]["agent_token"], first[1])
    register(client, "FP-A2", hostname="PC-A2", serial="SN-A2")
    # 已归还（设备正常归还）
    register(client, "FP-HIST", hostname="PC-HIST", serial="SN-HIST")
    assert client.post("/api/machines/FP-HIST/unbind",
                       json={"kind": "设备正常归还"}).status_code == 200
    # 换绑：旧租约归还 + 新租约在用
    reb = register(client, "FP-REB", hostname="PC-REB", serial="SN-REB")
    assert client.post("/api/machines/FP-REB/unbind").status_code == 200
    register(client, "FP-REB", hostname="PC-REB", serial="SN-REB",
             token=reb[0]["agent_token"])

    eid = employee_id(client)
    data = asset_history(client, eid)

    employee = data["employee"]
    assert employee["id"] == eid
    assert employee["name"] == "张三"
    assert employee["department"] == "开发部"
    assert employee["position"] == "开发工程师"
    assert employee["onboard_date"] == "2024-03-15"
    assert employee["first_login_at"]
    assert employee["status"] == "在职"

    # active：仅已绑定 + 租约使用中（3 台），FP-HIST 已归还不在 active
    active = data["active"]
    assert {row["fingerprint"] for row in active} == {"FP-A1", "FP-A2", "FP-REB"}
    for row in active:
        for key in ("lease_id", "fingerprint", "hostname", "device_serial",
                    "assigned_at", "last_seen", "hardware", "changes_count"):
            assert key in row, key
        assert set(row["hardware"]) == {"CPU", "内存", "硬盘", "显卡"}
        assert row["assigned_at"]
    a1 = next(row for row in active if row["fingerprint"] == "FP-A1")
    assert "CPU-BASE" in a1["hardware"]["CPU"]
    assert a1["hostname"] == "PC-A1" and a1["device_serial"] == "SN-A1"
    assert a1["changes_count"] == 0

    # leases：全部 5 条（A1/A2/HIST/REB旧/REB新），使用中在前，其余倒序
    leases = data["leases"]
    assert len(leases) == 5
    statuses = [row["status"] for row in leases]
    assert statuses.count("使用中") == 3
    assert statuses.count("已归还") == 2
    # 使用中必须全部排在已归还之前
    assert statuses == sorted(statuses, key=lambda value: 0 if value == "使用中" else 1)
    for row in leases:
        for key in ("lease_id", "fingerprint", "hostname", "device_serial",
                    "assigned_at", "released_at", "release_kind", "status",
                    "hardware", "changes"):
            assert key in row, key
    hist = next(row for row in leases if row["fingerprint"] == "FP-HIST")
    assert hist["status"] == "已归还"
    assert hist["released_at"] and hist["release_kind"] == "设备正常归还"
    reb_old = [row for row in leases
               if row["fingerprint"] == "FP-REB" and row["status"] == "已归还"]
    assert len(reb_old) == 1 and reb_old[0]["release_kind"] == "设备回收"


# ---------------------------------------------------------------- A. changes 时间窗/part/倒序
def test_asset_changes_window_part_mapping_and_order(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    first = register(client, "FP-C1", hostname="PC-C1")
    register(client, "FP-C2", hostname="PC-C2")
    eid = employee_id(client)

    set_lease_window(app, "FP-C1", "2026-11-10 09:00:00")
    add_change(app, "FP-C1", "内存", "8GB×2", "8GB×1", "2026-11-11 10:00:00")
    add_change(app, "FP-C1", "磁盘1", "512GB", "1TB", "2026-11-12 11:00:00")
    add_change(app, "FP-C1", "处理器", "i5", "i7", "2026-11-13 12:00:00")
    add_change(app, "FP-C1", "独显", "GTX", "RTX", "2026-11-14 13:00:00")
    # 租约外：assign 前、now 后、非配件字段 → 均不返回
    add_change(app, "FP-C1", "内存", "old", "old2", "2026-11-09 10:00:00")
    add_change(app, "FP-C1", "内存", "old", "future", "2099-01-01 00:00:00")
    add_change(app, "FP-C1", "IP地址", "a", "b", "2026-11-11 10:30:00")

    data = asset_history(client, eid)
    active = next(row for row in data["active"] if row["fingerprint"] == "FP-C1")
    assert active["changes_count"] == 4
    lease = next(row for row in data["leases"] if row["fingerprint"] == "FP-C1")
    changes = lease["changes"]
    assert len(changes) == 4
    assert [row["detected_at"] for row in changes] == sorted(
        [row["detected_at"] for row in changes], reverse=True)
    parts = {row["field"]: row["part"] for row in changes}
    assert parts == {"内存": "内存", "磁盘1": "硬盘", "处理器": "CPU", "独显": "显卡"}
    for row in changes:
        assert set(row) == {"id", "part", "field", "old_value", "new_value",
                            "detected_at"}

    # 已归还租约：只保留 [assigned_at, released_at] 内变更
    assert client.post("/api/machines/FP-C2/unbind").status_code == 200
    set_lease_window(app, "FP-C2", "2026-10-01 09:00:00", "2026-10-10 09:00:00")
    add_change(app, "FP-C2", "内存", "8GB", "16GB", "2026-10-05 10:00:00")
    add_change(app, "FP-C2", "内存", "16GB", "32GB", "2026-10-20 10:00:00")
    data = asset_history(client, eid)
    hist = next(row for row in data["leases"] if row["fingerprint"] == "FP-C2")
    assert [row["detected_at"] for row in hist["changes"]] == ["2026-10-05 10:00:00"]
    assert hist["status"] == "已归还"


def test_asset_no_changes_and_no_leases(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    register(client, "FP-NC", hostname="PC-NC")
    eid = employee_id(client)
    data = asset_history(client, eid)
    assert data["active"][0]["changes_count"] == 0
    assert data["leases"][0]["changes"] == []

    # 无租约人员（直接建人员档案，模拟从未领用设备）
    with app.state.store.connect() as conn:
        cursor = conn.execute(
            """
            INSERT INTO employees(name, department, position, onboard_date,
                                  first_login_at, status, created_at, updated_at)
            VALUES ('无租约', '开发部', '工程师', '2024-01-01', '', '在职',
                    '2026-11-17 10:00:00', '2026-11-17 10:00:00')
            """
        )
        no_lease_id = cursor.lastrowid
    data = asset_history(client, no_lease_id)
    assert data["employee"]["name"] == "无租约"
    assert data["active"] == []
    assert data["leases"] == []


# ---------------------------------------------------------------- A. 机器删除后租约/归档兜底
def test_asset_lease_preserved_after_machine_delete(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    first = register(client, "FP-ARC", hostname="PC-ARC", serial="SN-ARC",
                     raw=hardware(cpu="ARC-CPU"))
    # 生成离职快照归档（服务端保留），随后删除机器
    ok(client.post("/api/agent/return-request",
                   json={"机器指纹": "FP-ARC", "类型": "离职设备归还",
                         "姓名": "张三", "部门": "开发部",
                         "计算机名": "PC-ARC",
                         "硬件快照": hw_payload(hardware(cpu="ARC-CPU"))},
                   headers={"X-Agent-Token": first[0]["agent_token"]}))
    assert client.delete("/api/machines/FP-ARC").status_code == 200

    eid = employee_id(client)
    data = asset_history(client, eid)
    leases = [row for row in data["leases"] if row["fingerprint"] == "FP-ARC"]
    assert len(leases) == 1
    lease = leases[0]
    assert lease["hostname"] == "PC-ARC"
    assert lease["device_serial"] == "SN-ARC"
    # 机器不存在 → 不在 active，但租约仍返回
    assert data["active"] == []
    # 硬件从归档快照兜底（机器 push 快照随删除清理）
    assert "ARC-CPU" in lease["hardware"]["CPU"]


# ---------------------------------------------------------------- A. 权限/404
def test_asset_history_auth_and_404(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    register(client, "FP-DEL", "李四", "财务部")
    eid = employee_id(client, "李四")

    # 未登录 401
    client.cookies.clear()
    assert client.get(
        "/api/employees/%d/asset-history" % eid).status_code == 401

    # 非授权角色 403
    app2, client2 = build_app(tmp_path / "denied", monkeypatch, roles=["user"])
    login_admin(client2)
    denied = client2.get("/api/employees/%d/asset-history" % eid)
    assert denied.status_code == 403
    assert "无权" in denied.json()["detail"]

    login_admin(client)
    assert client.get(
        "/api/employees/999999/asset-history").status_code == 404
    # 软删除人员 404
    assert client.post("/api/machines/FP-DEL/unbind").status_code == 200
    assert client.delete("/api/employees/%d" % eid).status_code == 200
    assert client.get(
        "/api/employees/%d/asset-history" % eid).status_code == 404


# ---------------------------------------------------------------- B. Web 静态契约
def test_web_asset_history_contract():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")

    # 入口按钮/MODAL DOM
    assert "data-asset-history" in app_js
    assert "设备资产查询" in app_js
    assert 'id="assetHistoryModal"' in index
    assert 'id="assetHistoryContent"' in index
    assert "data-close-asset-history" in index
    assert ".asset-history-modal" in css

    # 接口 URL 与打开/渲染/关闭/展开函数
    assert "/asset-history" in app_js
    assert "function openAssetHistory" in app_js
    assert "function renderAssetHistory" in app_js
    assert "function closeAssetHistory" in app_js
    assert "function toggleAssetLease" in app_js
    assert "data-asset-history-retry" in app_js

    # 头部 meta
    for label in ("员工姓名", "工号", "部门", "职务", "首次登录（激活）"):
        assert label in app_js, label

    # 正在使用区块
    assert "正在使用" in app_js
    assert "asset-active-card" in app_js
    for label in ("领用时间", "最近在线", "配件变更"):
        assert label in app_js, label
    assert "当前没有正在使用的设备。" in app_js

    # 领用/归还历史表 + 展开
    for header in ("设备", "序列号", "领用时间", "归还时间", "归还类型",
                   "状态", "配件变更"):
        assert header in app_js, header
    assert "data-asset-lease-toggle" in app_js
    assert "data-asset-lease-detail" in app_js
    assert "展开" in app_js and "收起" in app_js
    assert "暂无领用 / 归还记录。" in app_js

    # 配件变更分组/空态
    assert "配件变更记录" in app_js
    assert "在岗期间未检测到配件变更。" in app_js
    assert "asset-change-group" in app_js
    assert "该次领用期间未检测到配件变更。" in app_js

    # 空态 / 加载 / 错误重试
    assert "暂无该人员的设备资产记录。" in app_js
    assert "正在读取设备资产记录…" in app_js
    assert "设备资产记录读取失败" in app_js

    # escapeHtml（动态文本）
    assert "${escapeHtml(employee.name || \"—\")}" in app_js
    assert "${escapeHtml(lease.hostname || \"—\")}" in app_js
    assert "${escapeHtml(machine.hostname || \"未命名设备\")}" in app_js
    assert "${escapeHtml(change.part || \"—\")}" in app_js

    # 关闭：×按钮 / Esc / 遮罩
    assert "data-close-asset-history" in app_js
    assert 'event.key === "Escape"' in app_js
    assert "closeAssetHistory();" in app_js
    assert '$("#assetHistoryModal").addEventListener("click"' in app_js

    # 版本保持 3.7.1
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert "?v=3.7.1-boot" not in index

