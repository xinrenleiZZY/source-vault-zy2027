# -*- coding: utf-8 -*-
"""HCC 3.7.x 硬件差异报告独立页面 + 服务端列表/聚合导出增量验收测试。

契约 docs/HCC-3.7-差异报告页面契约.md：
- `GET /api/hardware-reports?employee_id=&status=&q=`：无过滤/组合过滤/倒序/空态/401/403；
- `GET /api/employees/{id}/hardware-reports/export.xlsx`：汇总 sheet + 每报告一个 sheet、
  汇总表头/行、sheet 名非法字符替换/超长/唯一、文件名、404（人员不存在/暂无报告）；
- 单份详情/导出、员工/机器列表回归；
- Web：独立导航/view、人员下拉、状态筛选、关键字、按人员分组（多员工/多机器）、
  单份下载 URL、组头「下载全部机器」、loading/empty/error、escapeHtml、?v=3.7.1。

全部 TestClient + fake PortalAuth + 临时 SQLite，不联网。
"""
import io
import json
import pathlib
import re

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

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
             token=None):
    payload = {
        "机器指纹": fingerprint,
        "计算机名": hostname or ("PC-" + fingerprint),
        "操作系统": "Windows 11 专业版",
        "姓名": name,
        "部门": department,
        "职务": position,
        "入职时间": "2024-03-15",
        "设备序列号": serial or ("SN-" + fingerprint),
        "托盘版本": "3.7.1",
        "网络": {"IP地址": [{"IP": "192.168.0.39"}]},
    }
    payload.update(hw_payload(raw or hardware()))
    headers = {"X-Agent-Token": token} if token else None
    body = ok(client.post("/api/agent/register", json=payload, headers=headers))
    return body, payload


def submit_return(client, token, fingerprint, kind="离职设备归还", snapshot=None):
    body = {
        "机器指纹": fingerprint, "类型": kind,
        "姓名": "张三", "部门": "开发部", "计算机名": "PC-" + fingerprint,
    }
    if snapshot is not None:
        body["硬件快照"] = snapshot
    return client.post("/api/agent/return-request", json=body,
                       headers={"X-Agent-Token": token})


def make_report(client, fingerprint, name="张三", department="开发部",
                hostname=None, current_raw=None):
    """注册（基线硬件 A）+ 提交离职归还（当前硬件 current_raw）生成报告。"""
    baseline = hardware()
    body, _payload = register(client, fingerprint, name, department,
                              hostname=hostname, raw=baseline)
    token = body["agent_token"]
    current = current_raw if current_raw is not None else baseline
    response = ok(submit_return(client, token, fingerprint,
                                snapshot=hw_payload(current)))
    assert isinstance(response["report_id"], int)
    return response["report_id"]


def changed_hardware():
    return hardware(cpu="CPU-CHANGED", mem=(16,), disks=(("Disk-B", 1024),),
                    gpu=())


def employee_id(client, name):
    items = ok(client.get("/api/employees"))["items"]
    return next(item["id"] for item in items if item["employee_name"] == name)


def reports(client, **params):
    response = client.get("/api/hardware-reports", params=params)
    assert response.status_code == 200, response.text
    return response.json()["items"]


def seed_reports(client):
    """两名员工、多台机器、混合「有差异/一致」。"""
    zhang = employee_id(client, "张三") if any(
        item["employee_name"] == "张三" for item in ok(client.get("/api/employees"))["items"]) else None
    r1 = make_report(client, "FP-HW-1", "张三", "开发部",
                     hostname="PC-HW-1", current_raw=changed_hardware())
    r2 = make_report(client, "FP-HW-2", "张三", "开发部",
                     hostname="PC-HW-2")  # 一致
    r3 = make_report(client, "FP-HW-3", "李四", "财务部",
                     hostname="PC-HW-3", current_raw=changed_hardware())
    r4 = make_report(client, "FP-HW-4", "王五", "运营部",
                     hostname="PC-HW-4")  # 一致
    return {
        "zhang_report_ids": [r1, r2],
        "li_report_id": r3,
        "wang_report_id": r4,
        "ids": [r1, r2, r3, r4],
    }


# ---------------------------------------------------------------- A1. 列表接口
def test_list_no_filter_order_and_fields(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    seeded = seed_reports(client)

    items = reports(client)
    assert len(items) == 4
    assert [row["id"] for row in items] == sorted(
        [row["id"] for row in items], reverse=True)
    for row in items:
        for key in ("id", "employee_id", "employee_name", "hostname",
                    "device_serial", "fingerprint", "status", "summary",
                    "created_at"):
            assert key in row, key
        assert row["status"] in ("一致", "有差异")
        assert row["employee_name"] in ("张三", "李四", "王五")

    zhang_id = employee_id(client, "张三")
    zhang_employee_rows = [row for row in items if row["employee_id"] == zhang_id]
    assert len(zhang_employee_rows) == 2
    assert {row["hostname"] for row in zhang_employee_rows} == {"PC-HW-1", "PC-HW-2"}


def test_list_filters_employee_status_and_keyword(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    seeded = seed_reports(client)
    zhang_id = employee_id(client, "张三")
    li_id = employee_id(client, "李四")

    # 按人员
    zhang_rows = reports(client, employee_id=zhang_id)
    assert len(zhang_rows) == 2
    assert all(row["employee_id"] == zhang_id for row in zhang_rows)

    # 按状态
    diff_rows = reports(client, status="有差异")
    same_rows = reports(client, status="一致")
    assert len(diff_rows) == 2 and len(same_rows) == 2
    assert all(row["status"] == "有差异" for row in diff_rows)
    assert all(row["status"] == "一致" for row in same_rows)

    # 关键字：员工姓名 / 主机名 / 设备序列号
    assert len(reports(client, q="张三")) == 2
    assert [row["id"] for row in reports(client, q="PC-HW-3")] == [seeded["li_report_id"]]
    assert [row["id"] for row in reports(client, q="SN-FP-HW-4")] == [seeded["wang_report_id"]]
    assert reports(client, q="不存在的人") == []

    # 组合过滤：张三 + 有差异 + 关键字
    combined = reports(client, employee_id=zhang_id, status="有差异", q="PC-HW-1")
    assert len(combined) == 1
    assert combined[0]["id"] == seeded["zhang_report_ids"][0]

    # 组合无匹配
    assert reports(client, employee_id=li_id, status="一致") == []
    assert reports(client, employee_id=999999) == []


def test_list_auth_permissions(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    # 未登录 401
    assert client.get("/api/hardware-reports").status_code == 401

    app2, client2 = build_app(tmp_path / "denied", monkeypatch, roles=["user"])
    login_admin(client2)
    denied = client2.get("/api/hardware-reports")
    assert denied.status_code == 403
    assert "无权" in denied.json()["detail"]


def test_list_empty_state(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    assert reports(client) == []
    assert client.get("/api/hardware-reports", params={"q": "x"}).json()["items"] == []


# ---------------------------------------------------------------- A2. 人员聚合导出
def _sheet_cell_text(sheet) -> str:
    return json.dumps(list(sheet.iter_rows(values_only=True)), ensure_ascii=False)


def test_employee_aggregate_export(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    seeded = seed_reports(client)
    zhang_id = employee_id(client, "张三")

    response = client.get(
        "/api/employees/%d/hardware-reports/export.xlsx" % zhang_id)
    assert response.status_code == 200, response.text
    assert "spreadsheetml" in response.headers["content-type"]
    disposition = response.headers.get("content-disposition", "")
    assert "filename*=UTF-8''" in disposition
    assert "%E5%BC%A0%E4%B8%89" in disposition          # 张三
    assert "%E5%85%A8%E9%83%A8%E8%AE%BE%E5%A4%87" in disposition  # 全部设备

    workbook = load_workbook(io.BytesIO(response.content))
    assert workbook.sheetnames[0] == "汇总"
    assert len(workbook.sheetnames) == 3  # 汇总 + 2 份报告
    for name in workbook.sheetnames[1:]:
        assert name.startswith("PC-HW-")
        assert len(name) <= 31
        assert not re.search(r"[\[\]:*?/\\]", name)

    summary = workbook["汇总"]
    summary_rows = list(summary.iter_rows(values_only=True))
    assert summary_rows[0] == ("序号", "员工姓名", "工号", "主机名",
                               "设备序列号", "状态", "摘要", "管理员备注",
                               "报告时间")
    assert len(summary_rows[0]) == 9
    assert len(summary_rows) == 3
    assert {row[1] for row in summary_rows[1:]} == {"张三"}
    assert {row[3] for row in summary_rows[1:]} == {"PC-HW-1", "PC-HW-2"}
    assert {row[2] for row in summary_rows[1:]} == {zhang_id}
    assert {row[5] for row in summary_rows[1:]} == {"有差异", "一致"}
    assert all(row[6] for row in summary_rows[1:])      # 摘要非空
    assert all(row[7] in (None, "") or isinstance(row[7], str)
               for row in summary_rows[1:])              # 管理员备注列（默认空）
    assert all(row[8] for row in summary_rows[1:])      # 报告时间

    # 每个报告 sheet 含 4 个分块标题
    for name in workbook.sheetnames[1:]:
        text = _sheet_cell_text(workbook[name])
        for title in ("报告信息", "入职基线", "离职当前", "差异清单"):
            assert title in text, (name, title)
        assert "张三" in text


def test_aggregate_export_sheet_name_sanitized_and_unique(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    # 非法字符主机名 + 超长主机名 + 同名主机名（验证替换/截断/去重）
    make_report(client, "FP-ILL-1", "张三", "开发部",
                hostname="PC[非法]:*?/\\A", current_raw=changed_hardware())
    make_report(client, "FP-LONG-2", "张三", "开发部",
                hostname="超长主机名" * 8, current_raw=changed_hardware())
    make_report(client, "FP-DUP-3", "张三", "开发部",
                hostname="PC-HW-1", current_raw=changed_hardware())
    make_report(client, "FP-DUP-4", "张三", "开发部",
                hostname="PC-HW-1", current_raw=changed_hardware())
    zhang_id = employee_id(client, "张三")

    response = client.get(
        "/api/employees/%d/hardware-reports/export.xlsx" % zhang_id)
    assert response.status_code == 200
    workbook = load_workbook(io.BytesIO(response.content))
    assert len(workbook.sheetnames) == 5  # 汇总 + 4 份报告
    assert len(set(workbook.sheetnames)) == 5
    for name in workbook.sheetnames:
        assert len(name) <= 31, name
        assert not re.search(r"[\[\]:*?/\\]", name), name
    # 同名主机名生成唯一 sheet（带序号后缀）
    dup_names = [name for name in workbook.sheetnames if name.startswith("PC-HW-1_")]
    assert len(dup_names) == 2
    assert dup_names[0] != dup_names[1]


def test_aggregate_export_404_and_permissions(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    # 人员不存在 404
    missing = client.get("/api/employees/999999/hardware-reports/export.xlsx")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "人员不存在"

    # 人员存在但暂无报告 404
    register(client, "FP-NORPT", "赵六")
    zhao = employee_id(client, "赵六")
    empty = client.get("/api/employees/%d/hardware-reports/export.xlsx" % zhao)
    assert empty.status_code == 404
    assert "暂无硬件差异报告" in empty.json()["detail"]

    # 未登录 401 / 非授权角色 403
    client.cookies.clear()
    assert client.get(
        "/api/employees/%d/hardware-reports/export.xlsx" % zhao).status_code == 401
    app2, client2 = build_app(tmp_path / "denied", monkeypatch, roles=["user"])
    login_admin(client2)
    assert client2.get(
        "/api/employees/%d/hardware-reports/export.xlsx" % zhao).status_code == 403


# ---------------------------------------------------------------- A3. 单份接口回归
def test_single_report_endpoints_regression(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    seeded = seed_reports(client)
    report_id = seeded["zhang_report_ids"][0]

    detail = ok(client.get("/api/hardware-reports/%d" % report_id))
    assert detail["id"] == report_id
    assert detail["employee"]["name"] == "张三"
    assert detail["machine"]["hostname"] == "PC-HW-1"
    assert detail["diff"]["status"] == "有差异"

    single = client.get("/api/hardware-reports/%d/export.xlsx" % report_id)
    assert single.status_code == 200
    workbook = load_workbook(io.BytesIO(single.content))
    assert workbook.sheetnames == ["报告信息", "入职基线", "离职当前", "差异清单"]

    zhang_id = employee_id(client, "张三")
    employee_rows = ok(client.get(
        "/api/employees/%d/hardware-reports" % zhang_id))["items"]
    assert len(employee_rows) == 2
    machine_rows = ok(client.get(
        "/api/machines/FP-HW-1/hardware-reports"))["items"]
    assert [row["id"] for row in machine_rows] == [report_id]


# ---------------------------------------------------------------- B. Web 独立页面静态契约
def test_web_independent_page_contract():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    # 独立导航/view
    assert 'data-view="hardware-reports"' in index
    assert '<span>硬件差异报告</span>' in index
    assert 'id="view-hardware-reports"' in index
    assert 'id="view-hardware-reports"' in index and "hw-reports-toolbar" in index

    # 筛选 DOM
    for dom_id in ("hwReportEmployee", "hwReportStatus", "hwReportSearch",
                   "hwReportRefreshBtn", "hwReportsError", "hwReportsErrorText",
                   "hwReportsRetryBtn", "hwReportsLoading", "hwReportsList",
                   "hwReportSummary"):
        assert 'id="%s"' % dom_id in index, dom_id
    assert '<option value="">全部人员</option>' in index
    for status in ("全部状态", "有差异", "一致"):
        assert status in index

    # 人员下拉数据来自 /api/employees；状态/关键字参与查询
    assert "function renderHardwareReportEmployeeOptions" in app_js
    assert 'api("/api/employees")' in app_js
    assert "ensureHardwareReportEmployees" in app_js
    assert 'params.set("employee_id"' in app_js
    assert 'params.set("status"' in app_js
    assert 'params.set("q"' in app_js
    assert "/api/hardware-reports${query" in app_js

    # 按人员分组 + 组头 + 下载全部机器
    assert "function renderHardwareReportsPage" in app_js
    assert "const groups = new Map();" in app_js
    assert "groups.set(key," in app_js
    assert "共 ${items.length} 份报告 · ${groupList.length} 名人员" in app_js
    assert "工号" in app_js and "部门" in app_js and "份报告" in app_js
    assert "下载全部机器" in app_js
    assert "/hardware-reports/export.xlsx" in app_js
    assert "encodeURIComponent(group.employeeId)" in app_js

    # 单份「查看」（复用详情弹窗）+「下载 Excel」
    assert 'data-hardware-report-id=' in app_js
    assert "openHardwareReportDetail" in app_js
    assert "下载 Excel" in app_js
    assert "/export.xlsx" in app_js
    assert 'href="${escapeHtml(`/api/hardware-reports/${encodeURIComponent(item.id)}/export.xlsx`)}"' in app_js

    # loading / empty / error 态（3.7.1 文案：离职确认也会自动生成）
    assert "hw-reports-loading" in index and "hw-reports-error" in index
    assert "正在读取硬件差异报告" in index
    assert "HARDWARE_REPORTS_EMPTY_TEXT" in app_js
    assert "员工提交「离职设备归还」或管理员执行「离职确认」后" in app_js
    assert "function renderHardwareReportsError" in app_js
    assert "hwReportsErrorText" in app_js and "hwReportsRetryBtn" in app_js

    # 3.7.1 报告行固定列头 + 资料不完整徽标
    assert "hw-report-colhead" in app_js
    for label in ("设备序列号", "报告时间", "hw-col-actions"):
        assert label in app_js, label
    assert "hardwareIncompleteBadge" in app_js
    assert "资料不完整" in app_js

    # 动态文本 escapeHtml
    assert "${escapeHtml(name)}" in app_js
    assert "${escapeHtml(item.hostname || \"未命名设备\")}" in app_js
    assert "${escapeHtml(serial)}" in app_js
    assert "${escapeHtml(item.summary || \"—\")}" in app_js

    # 筛选事件绑定 + 视图切换
    assert '$("#hwReportEmployee").addEventListener("change"' in app_js
    assert '$("#hwReportStatus").addEventListener("change"' in app_js
    assert '$("#hwReportSearch").addEventListener("input"' in app_js
    assert '$("#hwReportRefreshBtn").addEventListener("click"' in app_js
    assert '$("#hwReportsRetryBtn").addEventListener("click"' in app_js
    assert 'view === "hardware-reports"' in app_js
    assert "loadHardwareReportsPage" in app_js

    # 版本保持 3.7.1（本轮不升版本）
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert "?v=3.7.1-boot" not in index

