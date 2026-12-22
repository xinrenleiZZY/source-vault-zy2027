# -*- coding: utf-8 -*-
"""HCC 3.7.x 差异报告增强（人工备注 / 打印签收单 / 基线归档保留）验收测试。

契约 docs/HCC-3.7-差异报告增强契约.md：
- A 备注：PUT /api/hardware-reports/{id}/notes（首次写入/全量覆盖/清空、一致报告仅 remark、
  index 越界/负数 422、note/remark 长度 500/501、404、items 非数组 422、401/403）；
  详情/列表合并 note+remark；单份/聚合导出含「管理员备注」与 6 列「差异清单」备注；
- B 打印签收单：按钮/DOM、A4 @page、隐藏导航/按钮、签字区；
- C 归档：删除机器后 baseline/snapshot/report/notes 不删，详情/单份导出/员工/机器指纹/聚合导出可用；
  无删除报告/基线 API；
- Web 备注输入/PUT 请求体、无差异报告备注、打印签收单、归档提示、?v=3.7.1。

全部 TestClient + fake PortalAuth + 临时 SQLite，不联网。
"""
import io
import json
import pathlib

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


def changed_hardware():
    return hardware(cpu="CPU-CHANGED", mem=(16,), disks=(("Disk-B", 1024),),
                    gpu=())


def register(client, fingerprint, name="张三", department="开发部",
             hostname=None, serial=None, raw=None, token=None):
    payload = {
        "机器指纹": fingerprint,
        "计算机名": hostname or ("PC-" + fingerprint),
        "操作系统": "Windows 11 专业版",
        "姓名": name,
        "部门": department,
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
        "设备序列号": serial or ("SN-" + fingerprint),
        "托盘版本": "3.7.1",
        "网络": {"IP地址": [{"IP": "192.168.0.42"}]},
    }
    payload.update(hw_payload(raw or hardware()))
    headers = {"X-Agent-Token": token} if token else None
    body = ok(client.post("/api/agent/register", json=payload, headers=headers))
    return body, payload


def make_report(client, fingerprint="FP-NOTE-1", name="张三",
                hostname="PC-NOTE-1", current_raw=None):
    baseline = hardware()
    body, _payload = register(client, fingerprint, name,
                              hostname=hostname, raw=baseline)
    token = body["agent_token"]
    snapshot = current_raw if current_raw is not None else baseline
    response = ok(client.post(
        "/api/agent/return-request",
        json={"机器指纹": fingerprint, "类型": "离职设备归还",
              "姓名": name, "部门": "开发部", "计算机名": hostname,
              "硬件快照": hw_payload(snapshot)},
        headers={"X-Agent-Token": token},
    ))
    assert isinstance(response["report_id"], int)
    return response["report_id"]


def employee_id(client, name="张三"):
    items = ok(client.get("/api/employees"))["items"]
    return next(item["id"] for item in items if item["employee_name"] == name)


def put_notes(client, report_id, body):
    return client.put("/api/hardware-reports/%d/notes" % report_id, json=body)


def counts(app, fingerprint):
    with app.state.store.connect() as conn:
        return {
            "baseline": conn.execute(
                "SELECT COUNT(*) FROM onboard_baselines WHERE fingerprint=?",
                (fingerprint,)).fetchone()[0],
            "snapshot": conn.execute(
                "SELECT COUNT(*) FROM departure_snapshots WHERE fingerprint=?",
                (fingerprint,)).fetchone()[0],
            "report": conn.execute(
                "SELECT COUNT(*) FROM hardware_reports WHERE fingerprint=?",
                (fingerprint,)).fetchone()[0],
            "note": conn.execute(
                "SELECT COUNT(*) FROM hardware_report_notes").fetchone()[0],
        }


# ---------------------------------------------------------------- A. 备注 API
def test_notes_first_write_and_merge(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    report_id = make_report(client, current_raw=changed_hardware())

    detail = ok(client.get("/api/hardware-reports/%d" % report_id))
    total = len(detail["diff"]["items"])
    assert total >= 2
    assert detail["remark"] == ""
    assert all(item["note"] == "" for item in detail["diff"]["items"])

    updated = ok(put_notes(client, report_id, {
        "remark": "差异均为正常损耗",
        "items": [{"index": 0, "note": "正常更换"},
                  {"index": 1, "note": "已报修更换"}],
    }))
    assert updated["remark"] == "差异均为正常损耗"
    assert updated["diff"]["items"][0]["note"] == "正常更换"
    assert updated["diff"]["items"][1]["note"] == "已报修更换"
    assert all(item["note"] == "" for item in updated["diff"]["items"][2:])

    # GET 详情/列表合并
    detail = ok(client.get("/api/hardware-reports/%d" % report_id))
    assert detail["remark"] == "差异均为正常损耗"
    assert detail["diff"]["items"][0]["note"] == "正常更换"
    listing = ok(client.get("/api/hardware-reports"))["items"]
    row = next(item for item in listing if item["id"] == report_id)
    assert row["remark"] == "差异均为正常损耗"


def test_notes_full_overwrite_and_clear(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    report_id = make_report(client, current_raw=changed_hardware())
    ok(put_notes(client, report_id, {
        "remark": "old", "items": [{"index": 0, "note": "旧备注0"},
                                   {"index": 1, "note": "旧备注1"}],
    }))

    # 全量覆盖：未传项清空；remark 覆盖
    updated = ok(put_notes(client, report_id, {
        "remark": "new", "items": [{"index": 2, "note": "仅第2项"}],
    }))
    notes = [item["note"] for item in updated["diff"]["items"]]
    assert updated["remark"] == "new"
    assert notes[0] == "" and notes[1] == ""
    assert notes[2] == "仅第2项"

    # 清空
    cleared = ok(put_notes(client, report_id, {"items": []}))
    assert cleared["remark"] == ""
    assert all(item["note"] == "" for item in cleared["diff"]["items"])

    # 一致报告：无差异项，仅整体 remark
    same_id = make_report(client, "FP-NOTE-SAME", hostname="PC-NOTE-SAME")
    same = ok(client.get("/api/hardware-reports/%d" % same_id))
    assert same["diff"]["status"] == "一致"
    assert same["diff"]["items"] == []
    updated = ok(put_notes(client, same_id, {"remark": "硬件一致，正常签收"}))
    assert updated["remark"] == "硬件一致，正常签收"
    assert updated["diff"]["items"] == []


def test_notes_validation_errors(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    report_id = make_report(client, current_raw=changed_hardware())

    # 不存在 404
    assert put_notes(client, 999999, {"items": []}).status_code == 404

    # index 越界/负数/非整数
    for bad_index in (99, -1, "x"):
        response = put_notes(client, report_id, {
            "items": [{"index": bad_index, "note": "x"}]})
        assert response.status_code == 422, bad_index

    # 长度边界：note 501 失败 / 500 成功；remark 同理
    assert put_notes(client, report_id, {
        "items": [{"index": 0, "note": "备" * 501}]}).status_code == 422
    assert put_notes(client, report_id, {
        "remark": "注" * 501}).status_code == 422
    ok(put_notes(client, report_id, {
        "remark": "注" * 500,
        "items": [{"index": 0, "note": "备" * 500}]}))
    detail = ok(client.get("/api/hardware-reports/%d" % report_id))
    assert detail["remark"] == "注" * 500
    assert detail["diff"]["items"][0]["note"] == "备" * 500

    # items 非数组 / 请求体非对象
    assert put_notes(client, report_id, {"items": "x"}).status_code == 422
    assert client.put("/api/hardware-reports/%d/notes" % report_id,
                      json=[1, 2]).status_code == 422

    # 401/403
    client.cookies.clear()
    assert put_notes(client, report_id, {"items": []}).status_code == 401
    app2, client2 = build_app(tmp_path / "denied", monkeypatch, roles=["user"])
    login_admin(client2)
    denied = put_notes(client2, report_id, {"items": []})
    assert denied.status_code == 403
    assert "无权" in denied.json()["detail"]


def test_notes_export_single_and_aggregate(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    report_id = make_report(client, current_raw=changed_hardware())
    ok(put_notes(client, report_id, {
        "remark": "管理员整体说明",
        "items": [{"index": 0, "note": "正常更换"},
                  {"index": 1, "note": "已报修"}],
    }))

    # 单份导出：报告信息含管理员备注；差异清单 6 列 + 备注内容
    single = client.get("/api/hardware-reports/%d/export.xlsx" % report_id)
    assert single.status_code == 200
    wb = load_workbook(io.BytesIO(single.content))
    info = json.dumps(list(wb["报告信息"].iter_rows(values_only=True)),
                      ensure_ascii=False)
    assert "管理员备注" in info and "管理员整体说明" in info
    diff_rows = list(wb["差异清单"].iter_rows(values_only=True))
    assert diff_rows[0] == ("分类", "变更类型", "入职基线", "离职当前",
                            "说明", "备注")
    notes = {row[5] for row in diff_rows[1:] if row[5]}
    assert {"正常更换", "已报修"} <= notes

    # 聚合导出：汇总 9 列 + 备注；报告 sheet 差异清单含备注
    eid = employee_id(client)
    aggregate = client.get(
        "/api/employees/%d/hardware-reports/export.xlsx" % eid)
    assert aggregate.status_code == 200
    wb = load_workbook(io.BytesIO(aggregate.content))
    summary_rows = list(wb["汇总"].iter_rows(values_only=True))
    assert summary_rows[0] == ("序号", "员工姓名", "工号", "主机名",
                               "设备序列号", "状态", "摘要", "管理员备注",
                               "报告时间")
    assert any(row[7] == "管理员整体说明" for row in summary_rows[1:])
    report_sheet = wb.sheetnames[1]
    sheet_text = json.dumps(list(wb[report_sheet].iter_rows(values_only=True)),
                            ensure_ascii=False)
    assert "管理员备注" in sheet_text and "管理员整体说明" in sheet_text
    assert "正常更换" in sheet_text and "已报修" in sheet_text


# ---------------------------------------------------------------- C. 基线/报告归档保留
def test_archive_retention_after_machine_delete(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    fingerprint = "FP-ARCHIVE"
    report_id = make_report(client, fingerprint, hostname="PC-ARCHIVE",
                            current_raw=changed_hardware())
    ok(put_notes(client, report_id, {
        "remark": "归档测试", "items": [{"index": 0, "note": "保留备注"}],
    }))
    eid = employee_id(client)
    before = counts(app, fingerprint)
    assert before["report"] == 1 and before["note"] >= 1

    assert client.delete("/api/machines/" + fingerprint).status_code == 200
    after = counts(app, fingerprint)
    assert after == before

    # 详情/单份导出/员工列表/机器指纹查询/聚合导出仍可用
    detail = ok(client.get("/api/hardware-reports/%d" % report_id))
    assert detail["machine"]["fingerprint"] == fingerprint
    assert detail["machine"]["hostname"] == "PC-ARCHIVE"
    assert detail["remark"] == "归档测试"
    assert detail["diff"]["items"][0]["note"] == "保留备注"
    assert client.get(
        "/api/hardware-reports/%d/export.xlsx" % report_id).status_code == 200
    employee_rows = ok(client.get(
        "/api/employees/%d/hardware-reports" % eid))["items"]
    assert [row["id"] for row in employee_rows] == [report_id]
    machine_rows = ok(client.get(
        "/api/machines/%s/hardware-reports" % fingerprint))["items"]
    assert [row["id"] for row in machine_rows] == [report_id]
    assert client.get(
        "/api/employees/%d/hardware-reports/export.xlsx" % eid).status_code == 200
    assert app.state.store.hardware_report(report_id) is not None


def test_no_delete_report_or_baseline_routes(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    report_id = make_report(client)
    eid = employee_id(client)

    # 已有路径不支持 DELETE（405），管理员无法随意删除报告/基线
    assert client.delete(
        "/api/hardware-reports/%d" % report_id).status_code == 405
    assert client.delete(
        "/api/hardware-reports/%d/notes" % report_id).status_code == 405
    assert client.delete(
        "/api/hardware-reports/%d/export.xlsx" % report_id).status_code == 405
    assert client.delete(
        "/api/employees/%d/hardware-reports/export.xlsx" % eid).status_code == 405
    assert client.delete("/api/hardware-reports").status_code == 405
    # 无基线/快照管理路由
    assert client.get("/api/hardware-baselines/1").status_code == 404
    assert client.get("/api/onboard-baselines/1").status_code == 404
    assert client.delete("/api/hardware-reports/%d/notes" % report_id).status_code == 405


# ---------------------------------------------------------------- B. Web 备注/签收单/归档
def test_web_notes_signoff_and_archive_contract():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")

    # 备注输入与保存
    assert 'class="hw-note-input"' in app_js
    assert 'data-note-index="${index}"' in app_js
    assert 'maxlength="500"' in app_js
    assert 'class="hw-remark-input"' in app_js
    assert "管理员备注" in app_js
    assert "function collectHardwareReportNotes" in app_js
    assert "async function saveHardwareReportNotes" in app_js
    assert "/notes`" in app_js or "/notes\"" in app_js
    assert 'method: "PUT"' in app_js
    assert "JSON.stringify({ remark, items })" in app_js
    assert "data-save-hardware-notes" in app_js
    assert "hw-note-status" in app_js and "备注已保存" in app_js
    assert "保存备注失败" in app_js
    assert "${escapeHtml(item.note || \"\")}" in app_js

    # 无差异报告仍可填整体 remark（render 中不依赖差异项）
    assert 'placeholder="可填写整份报告的说明' in app_js

    # 打印签收单按钮/DOM/内容
    assert "data-print-signoff" in app_js
    assert "打印签收单" in app_js
    assert 'id="hardwareSignoffSheet"' in index
    assert "function renderHardwareSignoff" in app_js
    assert "function printHardwareSignoff" in app_js
    assert "离职资产签收单" in app_js
    assert "硬件差异报告（入职基线 vs 离职当前）" in app_js
    assert "报告编号：" in app_js and "打印时间：" in app_js
    for label in ("员工姓名：", "工号：", "部门：", "职务：", "设备序列号：",
                  "主机名：", "入职基线采集时间：", "离职快照采集时间："):
        assert label in app_js, label
    assert "<th>项目</th><th>入职基线</th><th>离职当前</th>" in app_js
    assert "<th>类别</th><th>变更类型</th><th>基线</th><th>当前</th><th>备注</th>" in app_js
    for label in ("员工签字：", "管理员签字：", "日期：", "signoff-line"):
        assert label in app_js, label
    assert "硬件一致，无差异项" in app_js
    assert "window.print()" in app_js
    assert "printing-signoff" in app_js
    assert "function formatPrintTime" in app_js

    # 打印 CSS：A4 / 隐藏导航/按钮/分页
    assert "@page { size: A4;" in css
    assert "body.printing-signoff" in css
    for selector in (".app-shell", ".modal-backdrop", ".login-layer",
                     ".ambient", "#bootLayer", "#hardwareSignoffSheet"):
        assert selector in css, selector
    assert "page-break-inside: avoid" in css
    assert "break-inside: avoid" in css
    assert "display: table-header-group" in css

    # 归档提示
    assert "基线 / 差异报告归档保留，不随设备删除" in index
    assert "hw-archive-hint" in index and "hw-archive-hint" in css
    assert "基线 / 差异报告归档保留，不随设备删除。" in app_js

    # 版本保持 3.7.1
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert "?v=3.7.1-boot" not in index

