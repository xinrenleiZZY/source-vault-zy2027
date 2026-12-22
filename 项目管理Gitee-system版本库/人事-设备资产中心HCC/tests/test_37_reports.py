# -*- coding: utf-8 -*-
"""HCC 3.7.1 离职确认 / 入职基线 / 离职快照 / 硬件差异报告验收测试。

契约 docs/HCC-3.7-离职确认与硬件差异契约.md C/D/E 节：
- 离职确认 API：批量解绑、员工 status=离职、待验收终态、leaver 动作、404/401/403；
- 入职基线：register 生成 baseline（每个租约一条、同租约重复 register 不覆盖、重绑新增）；
- 离职快照/报告：离职设备归还 → snapshot + report（report_id/status），设备归还不生成，
  无基线时 report_id=null 但仍写快照，无硬件快照回退该机器最新 push；
- 差异算法：CPU/内存/硬盘/显卡 的 缺失/更换/新增/一致 分类、diff_json、summary；
- API：员工/机器报告列表、详情字段、导出 xlsx 4 sheet、404/401/403；
- Web：离职确认按钮/接口、报告列表/详情/导出/打印 CSS、?v=3.7.1。

全部 TestClient + fake PortalAuth + 临时 SQLite，不联网。
"""
import io
import json
import pathlib

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from server import store as store_module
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
    """构造 原始摘要 结构化硬件（Processors/Memory/Disks/GPUs）。"""
    raw = {
        "Processors": ([{"Name": cpu}] if cpu else []),
        "Memory": [{"CapacityGB": size, "SpeedMHz": 3200} for size in mem],
        "Disks": [{"Model": model, "SizeGB": size} for model, size in disks],
        "GPUs": [{"Name": name, "VideoRAMGB": ram} for name, ram in gpu],
    }
    return raw


def hw_payload(raw):
    return {"原始摘要": json.dumps(raw, ensure_ascii=False)}


def register(client, fingerprint, name="张三", department="开发部",
             position="开发工程师", serial=None, raw=None, token=None):
    payload = {
        "机器指纹": fingerprint,
        "计算机名": "PC-" + fingerprint,
        "操作系统": "Windows 11 专业版",
        "姓名": name,
        "部门": department,
        "职务": position,
        "入职时间": "2024-03-15",
        "设备序列号": serial or ("SN-" + fingerprint),
        "托盘版本": "3.7.1",
        "网络": {"IP地址": [{"IP": "192.168.0.37"}]},
    }
    payload.update(hw_payload(raw or hardware()))
    headers = {"X-Agent-Token": token} if token else None
    body = ok(client.post("/api/agent/register", json=payload, headers=headers))
    return body, payload


def push(client, token, payload, day="2026-11-17", **overrides):
    body = dict(payload)
    body.update({"采集时间": day + " 09:30:00"})
    body.update(overrides)
    return client.post("/api/agent/push", json=body,
                       headers={"X-Agent-Token": token})


def submit_return(client, token, fingerprint, kind="离职设备归还",
                  snapshot=None, name="张三", department="开发部"):
    payload = {
        "机器指纹": fingerprint,
        "类型": kind,
        "姓名": name,
        "部门": department,
        "计算机名": "PC-" + fingerprint,
    }
    if snapshot is not None:
        payload["硬件快照"] = snapshot
    return client.post("/api/agent/return-request", json=payload,
                       headers={"X-Agent-Token": token})


def employee_id(client, name):
    items = ok(client.get("/api/employees"))["items"]
    return next(item["id"] for item in items if item["employee_name"] == name)


def machine(client, fingerprint):
    return ok(client.get("/api/machines/" + fingerprint))


def rows(app, sql, args=()):
    with app.state.store.connect() as conn:
        return conn.execute(sql, args).fetchall()


# ---------------------------------------------------------------- C. 离职确认
def test_resign_batch_unbind_and_terminal_states(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    register(client, "FP-R1", "张三", "开发部")
    register(client, "FP-R2", "张三", "开发部")
    # 遗留待验收申请：离职确认后必须置终态
    token = register(client, "FP-R3", "张三", "开发部")[0]["agent_token"]
    assert submit_return(client, token, "FP-R3", "设备归还").status_code == 200

    eid = employee_id(client, "张三")
    result = ok(client.post("/api/employees/%d/resign" % eid))
    assert result["status"] == "resigned"
    assert result["employee_id"] == eid
    assert result["name"] == "张三"
    assert result["unbound_count"] == 3
    assert {item["fingerprint"] for item in result["machines"]} == {
        "FP-R1", "FP-R2", "FP-R3"}

    for fingerprint in ("FP-R1", "FP-R2", "FP-R3"):
        item = machine(client, fingerprint)
        assert item["binding_status"] == "设备回收"
        assert item["employee_name"] == ""

    employees = {row["employee_name"]: row for row in ok(client.get("/api/employees"))["items"]}
    assert employees["张三"]["status"] == "离职"
    assert employees["张三"]["machine_count"] == 0

    # 遗留待验收申请终态（已取消），不阻塞后续
    assert app.state.store.pending_return_request("FP-R3")["status"] == "已取消"

    leaver = rows(app, "SELECT kind, result, message FROM pushes WHERE kind='leaver'")
    assert leaver and leaver[0]["result"] == "resigned"
    assert "3 台设备" in leaver[0]["message"]


def test_resign_api_auth_and_missing(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    eid = None
    login_admin(client)
    register(client, "FP-AUTH", "王五")
    eid = employee_id(client, "王五")

    # 未登录 401
    client.cookies.clear()
    assert client.post("/api/employees/%d/resign" % eid).status_code == 401

    # 非授权角色 403
    app2, client2 = build_app(tmp_path / "denied", monkeypatch, roles=["user"])
    login_admin(client2)
    denied = client2.post("/api/employees/%d/resign" % eid)
    assert denied.status_code == 403
    assert "无权" in denied.json()["detail"]

    # 不存在 404
    login_admin(client)
    assert client.post("/api/employees/999999/resign").status_code == 404

    # 已软删除人员 404
    assert client.post("/api/machines/FP-AUTH/unbind").status_code == 200
    assert client.delete("/api/employees/%d" % eid).status_code == 200
    assert client.post("/api/employees/%d/resign" % eid).status_code == 404


# ---------------------------------------------------------------- D1. 入职基线
def test_onboard_baseline_created_scoped_by_lease(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    raw_a = hardware(cpu="BASE-CPU", mem=(16, 16), disks=(("Disk-A", 512),),
                     gpu=(("GPU-A", 8),))
    first = register(client, "FP-BASE", "张三", "开发部", raw=raw_a)
    token = first[0]["agent_token"]

    baselines = rows(app, "SELECT * FROM onboard_baselines WHERE fingerprint='FP-BASE'")
    assert len(baselines) == 1
    baseline = baselines[0]
    assert baseline["employee_name"] == "张三"
    assert baseline["collected_at"]
    stored = json.loads(baseline["payload_json"])
    assert "BASE-CPU" in json.dumps(stored, ensure_ascii=False)
    lease_id = baseline["lease_id"]

    # 同一租约重复 register 不覆盖首次基线
    register(client, "FP-BASE", "张三", "开发部", raw=raw_a, token=token)
    again = rows(app, "SELECT * FROM onboard_baselines WHERE fingerprint='FP-BASE'")
    assert len(again) == 1 and again[0]["lease_id"] == lease_id

    # 重绑：新租约 → 新增基线
    assert client.post("/api/machines/FP-BASE/unbind").status_code == 200
    raw_b = hardware(cpu="REBIND-CPU", mem=(32, 32), disks=(("Disk-B", 1024),),
                     gpu=(("GPU-B", 12),))
    register(client, "FP-BASE", "李四", "财务部", raw=raw_b, token=token)
    baselines = rows(
        app, "SELECT * FROM onboard_baselines WHERE fingerprint='FP-BASE' ORDER BY id")
    assert len(baselines) == 2
    assert baselines[0]["lease_id"] != baselines[1]["lease_id"]
    assert baselines[1]["employee_name"] == "李四"
    assert "REBIND-CPU" in json.dumps(json.loads(baselines[1]["payload_json"]),
                                      ensure_ascii=False)


# ---------------------------------------------------------------- D1/D2. 离职快照 + 报告
def test_departure_snapshot_report_detail_and_xlsx(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    base_raw = hardware(cpu="BASE-CPU", mem=(16, 16), disks=(("Disk-A", 512),),
                        gpu=(("GPU-A", 8),))
    token = register(client, "FP-RPT", "张三", "开发部", raw=base_raw)[0]["agent_token"]
    current_raw = hardware(cpu="CUR-CPU", mem=(16,), disks=(("Disk-B", 1024),),
                           gpu=())
    response = ok(submit_return(client, token, "FP-RPT", "离职设备归还",
                                snapshot=hw_payload(current_raw)))
    report_id = response["report_id"]
    assert isinstance(report_id, int) and report_id > 0
    assert response["report_status"] == "有差异"

    # 快照/报告落库
    snapshots = rows(app, "SELECT * FROM departure_snapshots WHERE fingerprint='FP-RPT'")
    assert len(snapshots) == 1
    reports = rows(app, "SELECT * FROM hardware_reports WHERE id=?", (report_id,))
    assert len(reports) == 1
    assert reports[0]["employee_name"] == "张三"
    assert reports[0]["status"] == "有差异"

    # 列表：员工 / 机器
    eid = employee_id(client, "张三")
    employee_reports = ok(client.get("/api/employees/%d/hardware-reports" % eid))["items"]
    assert len(employee_reports) == 1
    item = employee_reports[0]
    for key in ("id", "employee_name", "hostname", "device_serial", "status",
                "summary", "created_at"):
        assert key in item
    machine_reports = ok(client.get("/api/machines/FP-RPT/hardware-reports"))["items"]
    assert [row["id"] for row in machine_reports] == [report_id]

    # 详情字段与差异内容
    detail = ok(client.get("/api/hardware-reports/%d" % report_id))
    assert detail["employee"]["id"] == eid
    assert detail["employee"]["name"] == "张三"
    assert detail["machine"]["fingerprint"] == "FP-RPT"
    assert detail["machine"]["device_serial"] == "SN-FP-RPT"
    assert "BASE-CPU" in detail["baseline"]["hardware"]["处理器"]
    assert "CUR-CPU" in detail["current"]["hardware"]["处理器"]
    assert detail["baseline"]["collected_at"] and detail["current"]["collected_at"]
    assert detail["diff"]["status"] == "有差异"
    changes = {(row["category"], row["change"]) for row in detail["diff"]["items"]}
    assert ("CPU", "配件更换") in changes
    assert ("内存", "配件缺失") in changes
    assert ("硬盘", "配件更换") in changes
    assert ("显卡", "配件缺失") in changes
    assert detail["export_xlsx"] == "/api/hardware-reports/%d/export.xlsx" % report_id

    # 导出 Excel：4 个 sheet + 员工/序列号/差异内容
    exported = client.get(detail["export_xlsx"])
    assert exported.status_code == 200
    assert "spreadsheetml" in exported.headers["content-type"]
    assert "filename*=UTF-8''" in exported.headers.get("content-disposition", "")
    workbook = load_workbook(io.BytesIO(exported.content))
    assert workbook.sheetnames == ["报告信息", "入职基线", "离职当前", "差异清单"]
    info_rows = list(workbook["报告信息"].iter_rows(values_only=True))
    flat = json.dumps(info_rows, ensure_ascii=False)
    assert "张三" in flat and "SN-FP-RPT" in flat and "有差异" in flat
    diff_rows = list(workbook["差异清单"].iter_rows(values_only=True))
    assert diff_rows[0] == ("分类", "变更类型", "入职基线", "离职当前",
                            "说明", "备注")
    assert any(row[1] in ("配件缺失", "配件更换") for row in diff_rows[1:])
    assert len(diff_rows[0]) == 6
    # PDF 由浏览器打印，服务端无 pdf 接口
    assert client.get("/api/hardware-reports/%d/export.pdf" % report_id).status_code == 404


def test_device_return_has_no_snapshot_or_report(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    token = register(client, "FP-NORM", "张三")[0]["agent_token"]
    response = ok(submit_return(client, token, "FP-NORM", "设备归还"))
    assert response["report_id"] is None
    assert response["report_status"] == ""
    assert rows(app, "SELECT * FROM departure_snapshots WHERE fingerprint='FP-NORM'") == []
    assert [row for row in rows(app, "SELECT * FROM hardware_reports")] == []


def test_departure_without_baseline_keeps_snapshot_only(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    token = register(client, "FP-NOBASE", "张三")[0]["agent_token"]
    # 模拟 3.7 前老租约：删除该租约的入职基线
    with app.state.store.connect() as conn:
        conn.execute("DELETE FROM onboard_baselines WHERE fingerprint='FP-NOBASE'")
    response = ok(submit_return(client, token, "FP-NOBASE", "离职设备归还",
                                snapshot=hw_payload(hardware(cpu="CUR-CPU"))))
    assert response["report_id"] is None
    assert response["report_status"] == ""
    assert len(rows(app, "SELECT * FROM departure_snapshots WHERE fingerprint='FP-NOBASE'")) == 1
    assert rows(app, "SELECT * FROM hardware_reports") == []


def test_departure_falls_back_to_latest_push_snapshot(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    base_raw = hardware(cpu="BASE-CPU", mem=(16, 16))
    first = register(client, "FP-FB", "张三", raw=base_raw)
    token = first[0]["agent_token"]
    payload = first[1]
    push_raw = hardware(cpu="PUSH-CPU", mem=(16,))
    pushed = push(client, token, payload, **hw_payload(push_raw))
    assert pushed.status_code == 200

    response = ok(submit_return(client, token, "FP-FB", "离职设备归还"))  # 不带硬件快照
    assert isinstance(response["report_id"], int)
    detail = ok(client.get("/api/hardware-reports/%d" % response["report_id"]))
    assert "PUSH-CPU" in detail["current"]["hardware"]["处理器"]
    assert "BASE-CPU" in detail["baseline"]["hardware"]["处理器"]
    assert detail["diff"]["status"] == "有差异"


def test_reports_list_order_and_fields(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    first = register(client, "FP-M1", "张三", raw=hardware(cpu="CPU-1"))
    second = register(client, "FP-M2", "张三", raw=hardware(cpu="CPU-2"))
    r1 = ok(submit_return(client, first[0]["agent_token"], "FP-M1",
                          "离职设备归还", snapshot=hw_payload(hardware(cpu="CPU-1X"))))
    r2 = ok(submit_return(client, second[0]["agent_token"], "FP-M2",
                          "离职设备归还", snapshot=hw_payload(hardware(cpu="CPU-2X"))))
    assert r1["report_id"] and r2["report_id"]

    eid = employee_id(client, "张三")
    items = ok(client.get("/api/employees/%d/hardware-reports" % eid))["items"]
    assert len(items) == 2
    assert [row["id"] for row in items] == sorted(
        [row["id"] for row in items], reverse=True)
    for row in items:
        assert row["employee_name"] == "张三"
        assert row["hostname"].startswith("PC-")
        assert row["status"] in ("一致", "有差异")
        assert row["summary"]


# ---------------------------------------------------------------- D1. 差异算法
@pytest.mark.parametrize("case_id,current_raw,expected_changes,status", [
    ("consistent", hardware(cpu="CPU-A", mem=(16, 16), disks=(("Disk-A", 512),),
                            gpu=(("GPU-A", 8),)),
     set(), "一致"),
    ("missing", hardware(cpu="", mem=(16,), disks=(), gpu=()),
     {("CPU", "配件缺失"), ("内存", "配件缺失"), ("硬盘", "配件缺失"), ("显卡", "配件缺失")},
     "有差异"),
    ("changed", hardware(cpu="CPU-B", mem=(32, 32), disks=(("Disk-B", 1024),),
                         gpu=(("GPU-B", 8),)),
     {("CPU", "配件更换"), ("内存", "配件更换"), ("硬盘", "配件更换"), ("显卡", "配件更换")},
     "有差异"),
    ("added", hardware(cpu="CPU-A", mem=(16, 16, 16), disks=(("Disk-A", 512), ("Disk-B", 256)),
                       gpu=(("GPU-A", 8), ("GPU-B", 4))),
     {("内存", "新增硬件"), ("硬盘", "新增硬件"), ("显卡", "新增硬件")},
     "有差异"),
])
def test_hardware_diff_classification(case_id, current_raw, expected_changes, status):
    baseline_raw = hardware(cpu="CPU-A", mem=(16, 16), disks=(("Disk-A", 512),),
                            gpu=(("GPU-A", 8),))
    diff = store_module._build_hardware_diff(hw_payload(baseline_raw),
                                             hw_payload(current_raw))
    assert diff["status"] == status
    changes = {(item["category"], item["change"]) for item in diff["items"]}
    assert changes == expected_changes
    assert set(diff["baseline"]) == {"处理器", "内存", "硬盘", "显卡"}
    assert set(diff["current"]) == {"处理器", "内存", "硬盘", "显卡"}
    if case_id == "consistent":
        assert diff["items"] == []
        assert store_module._diff_summary(diff) == "硬件一致"
    else:
        assert diff["items"]
        summary = store_module._diff_summary(diff)
        assert "配件缺失" in summary or "配件更换" in summary or "新增硬件" in summary


def test_hardware_diff_cpu_added_with_second_processor():
    base = hw_payload(hardware(cpu="CPU-A"))
    current = {"原始摘要": json.dumps({
        "Processors": [{"Name": "CPU-A"}, {"Name": "CPU-B"}],
        "Memory": [{"CapacityGB": 16, "SpeedMHz": 3200}] * 2,
        "Disks": [{"Model": "Disk-A", "SizeGB": 512}],
        "GPUs": [{"Name": "GPU-A", "VideoRAMGB": 8}],
    }, ensure_ascii=False)}
    diff = store_module._build_hardware_diff(base, current)
    changes = {(item["category"], item["change"]) for item in diff["items"]}
    assert ("CPU", "新增硬件") in changes


# ---------------------------------------------------------------- D2. 权限/404
def test_reports_permissions_and_missing(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    # 未登录 401
    assert client.get("/api/employees/1/hardware-reports").status_code == 401
    assert client.get("/api/machines/FP/hardware-reports").status_code == 401
    assert client.get("/api/hardware-reports/1").status_code == 401
    assert client.get("/api/hardware-reports/1/export.xlsx").status_code == 401

    # 非授权角色 403
    app2, client2 = build_app(tmp_path / "denied", monkeypatch, roles=["user"])
    login_admin(client2)
    for path in ("/api/employees/1/hardware-reports",
                 "/api/machines/FP/hardware-reports",
                 "/api/hardware-reports/1",
                 "/api/hardware-reports/1/export.xlsx"):
        assert client2.get(path).status_code == 403, path

    # 管理员：不存在的报告 404；不存在的员工/机器列表为空
    login_admin(client)
    assert client.get("/api/hardware-reports/999999").status_code == 404
    assert client.get("/api/hardware-reports/999999/export.xlsx").status_code == 404
    assert ok(client.get("/api/employees/999999/hardware-reports"))["items"] == []
    assert ok(client.get("/api/machines/FP-UNKNOWN/hardware-reports"))["items"] == []


# ---------------------------------------------------------------- D4. Web 静态契约
def test_web_resign_reports_print_and_versions():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")

    # 离职确认入口/接口/状态徽标
    assert "data-employee-resign" in app_js
    assert "/resign" in app_js
    assert "离职确认" in app_js
    assert "离职" in app_js and 'value === "离职"' in app_js

    # 报告入口/列表/详情/导出/打印
    assert 'id="hardwareReportModal"' in index
    assert 'id="hardwareReportContent"' in index
    assert 'id="reportListModal"' in index
    assert "data-hardware-employee-reports" in app_js
    assert "data-hardware-machine-reports" in app_js
    assert "openHardwareReportList" in app_js
    assert "openHardwareReportDetail" in app_js
    assert "renderHardwareReportDetail" in app_js
    assert "export.xlsx" in app_js
    assert "window.print()" in app_js
    assert "printing-report" in app_js

    # 打印 CSS：隐藏导航/按钮，仅保留报告
    assert "@media print" in css
    assert "body.printing-report" in css
    for selector in (".main", ".sidebar", ".ambient", "#hardwareReportModal"):
        assert selector in css
    assert ".hw-report-actions" in css

    # 版本
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert "?v=3.7.1-boot" not in index

