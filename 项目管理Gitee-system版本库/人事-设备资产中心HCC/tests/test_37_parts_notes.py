# -*- coding: utf-8 -*-
"""HCC 3.7.x 配件更换备注审计 / 时间范围导出 / 机器档案列宽验收测试。

契约 docs/HCC-3.7-配件备注与列宽契约.md：
- GET /api/parts-changes：from/to 按 detected_at 日期含首尾、非法/from>to 422、
  items 默认 note/note_operator/note_updated_at 空；part 过滤；不传时间兼容；
- PUT /api/parts-changes/{id}/note：写入/覆盖/清除、操作人=display_name（无则 username）、
  500/501 边界、404、401/403；
- GET /api/parts-changes/export.xlsx：12 列、行数与筛选一致、备注/操作人/备注时间、
  文件名（范围/全部）、无记录仅表头、非法日期 422、权限；
- change_notes 建表幂等；
- Web：配件页日期筛选/导出按钮/备注列/备注弹窗/PUT 请求体/操作人、机器档案列宽 CSS、?v=3.7.1。

全部 TestClient + fake PortalAuth + 临时 SQLite，不联网。
"""
import io
import json
import pathlib
import re

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from server.api import create_app
from server.portal_auth import PortalAuth

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"


# ---------------------------------------------------------------- 环境/辅助
def fake_portal(roles=None, display_name="测试管理员", username="tester"):
    role_names = roles or ["admin"]
    return PortalAuth(
        api_url="http://portal-api.test",
        web_url="http://portal-web.test",
        allowed_roles={"admin", "gm", "IT"},
        me_provider=lambda token: {
            "id": 1, "username": username, "display_name": display_name,
            "roles": role_names,
        },
        exchange_provider=lambda code: {"access_token": "portal-jwt"},
    )


def build_app(tmp_path, monkeypatch, roles=None, display_name="测试管理员",
              username="tester"):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(tmp_path / "artifacts"),
        static_dir=str(STATIC_DIR),
        portal_auth=fake_portal(roles, display_name, username),
    )
    return app, TestClient(app)


def login_admin(client):
    client.cookies.set("hcc_portal_token", "portal-jwt")
    return client


def ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


def register(client, fingerprint="FP-P1", name="张三", hostname="PC-P1"):
    payload = {
        "机器指纹": fingerprint,
        "计算机名": hostname,
        "操作系统": "Windows 11 专业版",
        "姓名": name,
        "部门": "开发部",
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
        "设备序列号": "SN-" + fingerprint,
        "托盘版本": "3.7.1",
        "网络": {"IP地址": [{"IP": "192.168.0.48"}]},
    }
    return ok(client.post("/api/agent/register", json=payload))


def add_change(app, fingerprint, field, old_value, new_value, detected_at,
               hostname=""):
    with app.state.store.connect() as conn:
        cursor = conn.execute(
            "INSERT INTO changes(fingerprint, field, old_value, new_value, detected_at)"
            " VALUES (?,?,?,?,?)",
            (fingerprint, field, old_value, new_value, detected_at),
        )
        return int(cursor.lastrowid)


def seed_changes(app, client):
    """四条配件变更（不同字段/时间）+ 一条非配件字段（不应出现在 parts 列表）。"""
    register(client)
    memory = add_change(app, "FP-P1", "内存", "8GB×2", "8GB×1", "2026-11-10 10:00:00")
    disk = add_change(app, "FP-P1", "磁盘1", "512GB", "1TB", "2026-11-11 11:00:00")
    cpu = add_change(app, "FP-P1", "处理器", "i5", "i7", "2026-11-12 12:00:00")
    gpu = add_change(app, "FP-P1", "独显", "GTX", "RTX", "2026-11-13 13:00:00")
    add_change(app, "FP-P1", "IP地址", "10.0.0.1", "10.0.0.2", "2026-11-11 09:00:00")
    return {"memory": memory, "disk": disk, "cpu": cpu, "gpu": gpu}


def parts(client, **params):
    response = client.get("/api/parts-changes", params=params)
    assert response.status_code == 200, response.text
    return response.json()["items"]


def put_note(client, change_id, note):
    return client.put("/api/parts-changes/%d/note" % change_id,
                      json={"note": note})


# ---------------------------------------------------------------- A. 列表时间过滤/备注字段
def test_parts_default_note_fields_and_compat(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    seed_changes(app, client)

    items = parts(client)
    assert len(items) == 4  # 非配件字段 IP地址 不返回
    assert [row["detected_at"] for row in items] == sorted(
        [row["detected_at"] for row in items], reverse=True)
    for row in items:
        for key in ("id", "fingerprint", "hostname", "employee_name", "department",
                    "field", "old_value", "new_value", "detected_at", "part",
                    "note", "note_operator", "note_updated_at"):
            assert key in row, key
        assert row["note"] == ""
        assert row["note_operator"] == ""
        assert row["note_updated_at"] == ""
    parts_by_field = {row["field"]: row["part"] for row in items}
    assert parts_by_field == {"内存": "内存", "磁盘1": "硬盘",
                              "处理器": "CPU", "独显": "显卡"}

    # 不传时间与传空时间一致（兼容旧行为）
    assert parts(client, **{"from": "", "to": ""}) == items
    assert parts(client, limit=1) and len(parts(client, limit=1)) == 1
    # 类别过滤 + 未知类别空
    assert [row["field"] for row in parts(client, part="内存")] == ["内存"]
    assert parts(client, part="不存在类别") == []


def test_parts_time_filter_inclusive_and_exclusive(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    seed_changes(app, client)

    # 单日边界：start=end=2026-11-10，含当天首尾（造一条 00:00:00 / 23:59:59）
    add_change(app, "FP-P1", "内存", "a", "b", "2026-11-10 00:00:00")
    add_change(app, "FP-P1", "内存", "b", "c", "2026-11-10 23:59:59")
    same_day = parts(client, **{"from": "2026-11-10", "to": "2026-11-10"})
    assert {row["detected_at"] for row in same_day} == {
        "2026-11-10 00:00:00", "2026-11-10 10:00:00", "2026-11-10 23:59:59"}

    # 区间含首尾，区间外排除
    ranged = parts(client, **{"from": "2026-11-11", "to": "2026-11-12"})
    assert {row["detected_at"] for row in ranged} == {
        "2026-11-11 11:00:00", "2026-11-12 12:00:00"}
    assert all("2026-11-10" not in row["detected_at"] for row in ranged)
    assert all("2026-11-13" not in row["detected_at"] for row in ranged)

    # 仅 from / 仅 to
    assert {row["detected_at"] for row in parts(client, **{"from": "2026-11-12"})} == {
        "2026-11-12 12:00:00", "2026-11-13 13:00:00"}
    assert {row["detected_at"] for row in parts(client, **{"to": "2026-11-11"})} == {
        "2026-11-10 10:00:00", "2026-11-10 23:59:59",
        "2026-11-10 00:00:00", "2026-11-11 11:00:00"}


def test_parts_invalid_date_and_range_422(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    seed_changes(app, client)

    for params in (
        {"from": "2026-13-01"},
        {"to": "abc"},
        {"from": "2026-11-12", "to": "2026-11-10"},
    ):
        response = client.get("/api/parts-changes", params=params)
        assert response.status_code == 422, params

    # 3.7 修复：日期严格 YYYY-MM-DD（strptime 曾接受 2026-1-1，会导致范围比较错位）
    assert client.get("/api/parts-changes",
                      params={"from": "2026-1-1"}).status_code == 422
    assert client.get("/api/parts-changes",
                      params={"from": "2026-11-01"}).status_code == 200


# ---------------------------------------------------------------- A. 备注写入/覆盖/清除/操作人
def test_note_write_overwrite_clear_and_operator(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    ids = seed_changes(app, client)
    change_id = ids["memory"]

    created = ok(put_note(client, change_id, "公司允许更换内存"))
    assert created["change_id"] == change_id
    assert created["note"] == "公司允许更换内存"
    assert created["note_operator"] == "测试管理员"
    assert created["note_updated_at"]

    row = next(item for item in parts(client) if item["id"] == change_id)
    assert row["note"] == "公司允许更换内存"
    assert row["note_operator"] == "测试管理员"
    assert row["note_updated_at"] == created["note_updated_at"]

    # 覆盖
    updated = ok(put_note(client, change_id, "已报修更换"))
    assert updated["note"] == "已报修更换"
    assert updated["note_operator"] == "测试管理员"
    row = next(item for item in parts(client) if item["id"] == change_id)
    assert row["note"] == "已报修更换"

    # 清除（空字符串/纯空格）
    cleared = ok(put_note(client, change_id, "   "))
    assert cleared == {"change_id": change_id, "note": "",
                       "note_operator": "", "note_updated_at": ""}
    row = next(item for item in parts(client) if item["id"] == change_id)
    assert row["note"] == row["note_operator"] == row["note_updated_at"] == ""


def test_note_operator_fallback_to_username(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch,
                            display_name="", username="fallback_user")
    login_admin(client)
    ids = seed_changes(app, client)
    created = ok(put_note(client, ids["cpu"], "由用户名审计"))
    assert created["note_operator"] == "fallback_user"
    row = next(item for item in parts(client) if item["id"] == ids["cpu"])
    assert row["note_operator"] == "fallback_user"


def test_note_length_boundaries_and_errors(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    ids = seed_changes(app, client)
    change_id = ids["disk"]

    assert put_note(client, change_id, "备" * 501).status_code == 422
    ok(put_note(client, change_id, "备" * 500))
    assert next(item for item in parts(client)
                if item["id"] == change_id)["note"] == "备" * 500

    # 不存在 404
    assert put_note(client, 999999, "x").status_code == 404
    # 请求体非对象 422
    assert client.put("/api/parts-changes/%d/note" % change_id,
                      json=["x"]).status_code == 422

    # 401/403
    client.cookies.clear()
    assert put_note(client, change_id, "x").status_code == 401
    app2, client2 = build_app(tmp_path / "denied", monkeypatch, roles=["user"])
    login_admin(client2)
    denied = put_note(client2, change_id, "x")
    assert denied.status_code == 403
    assert "无权" in denied.json()["detail"]


# ---------------------------------------------------------------- A. 导出
def test_parts_export_columns_rows_notes_and_filename(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    ids = seed_changes(app, client)
    ok(put_note(client, ids["memory"], "公司允许更换"))
    ok(put_note(client, ids["disk"], "已报修"))

    exported = client.get("/api/parts-changes/export.xlsx")
    assert exported.status_code == 200
    assert "spreadsheetml" in exported.headers["content-type"]
    disposition = exported.headers.get("content-disposition", "")
    assert "filename*=UTF-8''" in disposition
    assert "%E5%85%A8%E9%83%A8" in disposition  # 全部
    workbook = load_workbook(io.BytesIO(exported.content))
    sheet = workbook["配件更换记录"]
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0] == ("序号", "检测时间", "设备名", "姓名", "部门", "配件类别",
                       "字段", "变更前", "变更后", "备注", "操作人", "备注时间")
    assert len(rows[0]) == 12
    assert len(rows) == 1 + 4  # 表头 + 4 条配件变更
    body = rows[1:]
    assert [row[1] for row in body] == sorted(
        [row[1] for row in body], reverse=True)
    by_field = {row[6]: row for row in body}
    assert by_field["内存"][9] == "公司允许更换"
    assert by_field["内存"][10] == "测试管理员"
    assert by_field["内存"][11]
    assert by_field["磁盘1"][9] == "已报修"
    assert by_field["处理器"][9] is None  # 无备注为空单元格
    assert by_field["内存"][5] == "内存"
    assert by_field["磁盘1"][5] == "硬盘"

    # 时间范围 + 类别过滤：文件名带范围，行数一致
    ranged = client.get("/api/parts-changes/export.xlsx",
                        params={"part": "内存", "from": "2026-11-10",
                                "to": "2026-11-10"})
    assert ranged.status_code == 200
    disposition = ranged.headers.get("content-disposition", "")
    assert "%E9%85%8D%E4%BB%B6%E6%9B%B4%E6%8D%A2%E8%AE%B0%E5%BD%95" in disposition
    assert "2026-11-10_2026-11-10" in disposition
    rows = list(load_workbook(io.BytesIO(ranged.content))["配件更换记录"]
                .iter_rows(values_only=True))
    assert len(rows) == 2  # 表头 + 当天 1 条内存
    assert rows[1][6] == "内存"
    assert rows[1][9] == "公司允许更换"


def test_parts_export_empty_and_permissions(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    seed_changes(app, client)

    # 无匹配记录：仍 200，仅表头
    empty = client.get("/api/parts-changes/export.xlsx",
                       params={"part": "显示器"})
    assert empty.status_code == 200
    rows = list(load_workbook(io.BytesIO(empty.content))["配件更换记录"]
                .iter_rows(values_only=True))
    assert len(rows) == 1 and rows[0][0] == "序号"

    # 非法日期/范围 422
    assert client.get("/api/parts-changes/export.xlsx",
                      params={"from": "bad"}).status_code == 422
    assert client.get("/api/parts-changes/export.xlsx",
                      params={"from": "2026-11-12",
                              "to": "2026-11-10"}).status_code == 422

    # 401/403
    client.cookies.clear()
    assert client.get("/api/parts-changes/export.xlsx").status_code == 401
    app2, client2 = build_app(tmp_path / "denied", monkeypatch, roles=["user"])
    login_admin(client2)
    assert client2.get("/api/parts-changes/export.xlsx").status_code == 403


def test_change_notes_table_idempotent_init(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    ids = seed_changes(app, client)
    ok(put_note(client, ids["memory"], "幂等"))
    with app.state.store.connect() as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table'"
            " AND name='change_notes'").fetchone()[0] == 1
    app.state.store.init_db()
    app.state.store.init_db()
    row = next(item for item in parts(client) if item["id"] == ids["memory"])
    assert row["note"] == "幂等"


# ---------------------------------------------------------------- B. Web 配件页/备注/导出
def test_web_parts_notes_and_export_contract():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    # 类别 / 使用人可搜索选择器 / 日期区间选择器 / 导出按钮（3.7.1 新组件）
    for dom_id in ("partEmployeePicker", "partEmployeeInput", "partEmployeeList",
                   "partEmployeePop", "partEmployeeClear", "partEmployeeHint",
                   "partDateRange", "partDateRangeTrigger", "partDateRangeText",
                   "partDateRangePop", "partDateRangeShortcuts",
                   "partDateRangeCalendars", "partDateRangeTitle",
                   "partDateRangeStatus", "partDateRangeClear",
                   "partDateRangeCancel", "partDateRangeApply",
                   "partExportBtn", "partRefreshBtn", "partError",
                   "partErrorText", "partRetryBtn", "partLoading", "partRows",
                   "partsCount"):
        assert 'id="%s"' % dom_id in index, dom_id
    assert "全部使用人" in index
    assert "data-range-shortcut" in index
    assert "data-range-nav" in index
    assert 'type="range"' not in index
    assert "导出 Excel" in index
    assert 'api(`/api/parts-changes?${params.toString()}`)' in app_js
    assert 'params.set("part", part)' in app_js
    assert 'params.set("employee_id", employeeId)' in app_js
    assert 'params.set("from", from)' in app_js
    assert 'params.set("to", to)' in app_js
    assert "/api/parts-changes/export.xlsx" in app_js
    assert "function exportPartChanges" in app_js
    assert 'params.set("limit", "200")' in app_js

    # 备注列/操作人/备注弹窗/保存 PUT 请求体
    assert "<th>时间</th><th>设备</th><th>使用人</th><th>部门</th><th>配件</th>" in index
    assert "<th>备注</th>" in index
    for dom_id in ("partNoteModal", "partNoteSub", "partNoteInput",
                   "partNoteMeta", "partNoteClearBtn", "partNoteSaveBtn"):
        assert 'id="%s"' % dom_id in index, dom_id
    assert 'maxlength="500"' in index
    assert "data-part-note" in app_js
    assert "function openPartNoteModal" in app_js
    assert "async function savePartNote" in app_js
    assert "/api/parts-changes/${encodeURIComponent(item.id)}/note" in app_js
    assert 'method: "PUT"' in app_js
    assert "JSON.stringify({ note: trimmed })" in app_js
    assert "part-note-operator" in app_js
    assert "${escapeHtml(operator)}" in app_js
    assert "备注已保存" in app_js and "备注已清空" in app_js
    assert 'savePartNote("")' in app_js
    # 空/加载/错误态
    assert "暂无配件更换记录" in app_js
    assert "正在读取配件更换记录…" in index
    assert "配件更换记录读取失败" in index
    assert "function showPartError" in app_js and "function setPartLoading" in app_js
    # escapeHtml 动态字段
    assert "${escapeHtml(item.hostname || \"未命名设备\")}" in app_js
    assert "${escapeHtml(item.employee_name || \"未配对\")}" in app_js
    assert "${escapeHtml(item.department || \"—\")}" in app_js
    assert "${escapeHtml(item.part || item.field || \"—\")}" in app_js
    # 版本
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert "?v=3.7.1-boot" not in index


# ---------------------------------------------------------------- C. 机器档案列宽
def _col_width(css: str, selector: str) -> int:
    match = re.search(re.escape(selector) + r"\s*\{\s*width:\s*(\d+)px", css)
    assert match, selector
    return int(match.group(1))


def test_machine_table_column_widths_css():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")

    # colgroup 结构
    assert '<table class="wide-table table-machines">' in index
    assert "<colgroup>" in index
    for col in ("col-m-name", "col-m-serial", "col-m-last", "col-m-actions"):
        assert 'class="%s"' % col in index, col

    # fixed 布局 + 姓名/序列号/最近采集/操作宽度
    assert ".table-machines { min-width: 1436px; table-layout: fixed; }" in css
    name_w = _col_width(css, ".table-machines .col-m-name")
    serial_w = _col_width(css, ".table-machines .col-m-serial")
    config_w = _col_width(css, ".table-machines .col-m-config")
    last_w = _col_width(css, ".table-machines .col-m-last")
    actions_w = _col_width(css, ".table-machines .col-m-actions")
    assert name_w >= 60, "姓名列至少约 5 个汉字宽（≥5em≈60px）"
    assert serial_w <= config_w * 0.8, "序列号列约为原配置列宽的一半/更窄"
    assert last_w >= 120 and actions_w >= 180
    # 姓名不折行、序列号省略号、最近采集不折行
    assert ".table-machines td:nth-child(3) { white-space: nowrap; }" in css
    assert "overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" in css
    assert ".table-machines td:nth-child(10) { white-space: nowrap; }" in css
    # 窄屏仍可横向滚动（table-wrap large / min-width 保留）
    assert "@media (max-width: 1600px)" in css

