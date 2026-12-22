# -*- coding: utf-8 -*-
"""HCC 3.4 月度报表在线展示验收测试（契约 docs/HCC-3.4-报表展示契约.md）。

覆盖：
- 结构：/api/report/preview 200、month/generated_at/stats/ledger/months/sections 齐全；
  六块 section（summary/departments/master/missing/abnormal/extra）key 与顺序、headers 与
  `server.config.*_HDR` 一致、rows JSON 可序列化、空表 rows=[] + empty_message/note；
- 同源：preview 与 `build_month_xlsx` 解析结果逐表一致（表名/表头/行数/单元格，None→""；
  xlsx 空态占位行属例外）；
- 去重：同设备同月多次快照取最新一条（姓名/采集时间/内存），总表行数 = 设备数；
- 禁用设备排除；异常统计；
- 台账：HCC_LEDGER_PATH 临时 xlsx → missing/extra/ledger.configured/include_probation/
  排除名单；损坏台账 → 200 + configured=false + note；未配置 → 空 + note；
- 月份：非法 month 422（2026-13 / 2026-1 / abc / 2026/11 等）、缺省当前月、
  /api/report/months 与 preview.months 一致；
- 鉴权：未登录 401、非授权角色 403；
- 静态契约：?v=3.7.1、报表页关键 DOM id、app.js 含 preview 接口；
- build/screenshots/after/web-report-*.png 存在且尺寸合理（只读）。

全部 TestClient + fake PortalAuth + 临时 SQLite/APPDATA/台账，不联网。
"""
import datetime as dt
import io
import json
import pathlib
import re

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from server import config as C
from server import report as report_module
from server.api import create_app
from server.portal_auth import PortalAuth
from server.report import build_month_xlsx, LEDGER_MISSING_NOTE

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"
SCREENSHOT_DIR = ROOT / "build" / "screenshots" / "after"
MONTH = "2026-11"


# ---------------------------------------------------------------- 测试环境/种子数据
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


def build_app(tmp_path, monkeypatch, roles=None, seed=True):
    """建 app/client + 隔离 APPDATA + 清空台账环境变量。"""
    monkeypatch.delenv("HCC_LEDGER_PATH", raising=False)
    appdata = tmp_path / "appdata"
    appdata.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("APPDATA", str(appdata))
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(tmp_path / "artifacts"),
        static_dir=str(STATIC_DIR),
        portal_auth=fake_portal(roles),
    )
    if seed:
        seed_store(app.state.store)
    return app, TestClient(app)


def seed_store(store):
    """固定 2026-11 报表数据：

    - FP-RPT-A 张三/开发部：本月两次快照（11-05 内存 64GB、11-12 内存 32GB）→ 取最新；
    - FP-RPT-B 李四/IT部：11-06 一条；
    - FP-RPT-C 王五/开发部：11-07 数据状态=异常（异常说明非空）；
    - FP-RPT-D 赵六/开发部：11-08 一条，随后禁用（应排除）；
    - FP-RPT-E 钱七/运营部：2026-10 一条（只进 months，不进 2026-11 报表）。
    """
    def payload(fingerprint, name, department, position, hostname, **overrides):
        record = {
            "机器指纹": fingerprint,
            "计算机名": hostname,
            "操作系统": "Windows 11 专业版",
            "姓名": name,
            "部门": department,
            "职务": position,
            "入职时间": "2024-03-15",
            "处理器": "英特尔 酷睿i5-10600 @ 3.31GHz 六核",
            "主板": "华硕 D500TC",
            "内存": "威刚 16GB DDR4 3200MHz（8GB×2）",
            "核显": "Intel UHD Graphics 630",
            "独显": "NVIDIA GeForce GT 740（2GB）",
            "显示器": "AOC 27 英寸",
            "磁盘1": "致态 Ti600 1TB",
            "设备类型": "台式",
            "采集源": "Windows CIM（原生）",
            "数据状态": "正常",
            "上报来源": "collector",
        }
        record.update(overrides)
        return record

    a = payload("FP-RPT-A", "张三", "开发部", "开发工程师", "HCC-A")
    store.register_machine(a, "tok-a")
    store.push_snapshot({**a, "采集时间": "2026-11-05 09:30:00",
                         "内存": "金百达 64GB DDR4 2666MHz（32GB×2）"})
    store.push_snapshot({**a, "采集时间": "2026-11-12 09:30:00",
                         "内存": "金百达 32GB DDR4 2666MHz（16GB×2）"})

    b = payload("FP-RPT-B", "李四", "IT部", "测试员", "HCC-B")
    store.register_machine(b, "tok-b")
    store.push_snapshot({**b, "采集时间": "2026-11-06 09:30:00"})

    c = payload("FP-RPT-C", "王五", "开发部", "开发工程师", "HCC-C",
                数据状态="异常", 异常说明="硬盘健康异常")
    store.register_machine(c, "tok-c")
    store.push_snapshot({**c, "采集时间": "2026-11-07 09:30:00"})

    d = payload("FP-RPT-D", "赵六", "开发部", "开发工程师", "HCC-D")
    store.register_machine(d, "tok-d")
    store.push_snapshot({**d, "采集时间": "2026-11-08 09:30:00"})
    store.set_machine_enabled("FP-RPT-D", False)

    e = payload("FP-RPT-E", "钱七", "运营部", "运营专员", "HCC-E")
    store.register_machine(e, "tok-e")
    store.push_snapshot({**e, "采集时间": "2026-10-20 09:30:00"})


def login_admin(client):
    client.cookies.set("hcc_portal_token", "portal-jwt")
    return client


def preview(client, month=MONTH):
    response = client.get("/api/report/preview", params={"month": month})
    assert response.status_code == 200, response.text
    return response.json()


def sections_by_key(data):
    return {section["key"]: section for section in data["sections"]}


def make_ledger(path, rows):
    """造人员台账 xlsx：表头 姓名/部门/职务/状态/试用。"""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "人员台账"
    sheet.append(["姓名", "部门", "职务", "状态", "试用"])
    for row in rows:
        sheet.append(list(row))
    workbook.save(str(path))
    workbook.close()
    return path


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


# ---------------------------------------------------------------- 结构
def test_preview_structure_sections_headers_and_json(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    data = preview(client)

    assert data["month"] == MONTH
    assert re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", data["generated_at"])
    assert isinstance(data["months"], list) and data["months"]
    assert isinstance(data["stats"], dict) and isinstance(data["sections"], list)
    assert isinstance(data["ledger"], dict)
    assert set(data["ledger"]) == {"configured", "source", "include_probation", "note"}

    keys = [section["key"] for section in data["sections"]]
    assert keys == ["summary", "departments", "master", "missing", "abnormal", "extra"]
    sections = sections_by_key(data)
    expected_headers = {
        "summary": C.SUMMARY_HDR,
        "master": C.MASTER_HDR,
        "missing": C.MISSING_HDR,
        "abnormal": C.ABNORMAL_HDR,
        "extra": C.EXTRA_HDR,
    }
    for key, expected in expected_headers.items():
        assert sections[key]["headers"] == list(expected), key
        assert isinstance(sections[key]["rows"], list), key
        assert isinstance(sections[key]["count"], int)
        assert isinstance(sections[key]["empty_message"], str) and sections[key]["empty_message"]
        assert isinstance(sections[key]["note"], str)

    departments = sections["departments"]
    assert "groups" in departments and isinstance(departments["groups"], list)
    for group in departments["groups"]:
        assert group["headers"] == list(C.DEPT_HDR)
        assert isinstance(group["dept"], str) and group["dept"]
        assert isinstance(group["rows"], list)

    # 全部为可 JSON 序列化的展示用字符串/数字
    encoded = json.dumps(data, ensure_ascii=False)
    assert "张三" in encoded
    json.loads(encoded)


def test_preview_stats_and_dedup_latest_snapshot(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    data = preview(client)
    sections = sections_by_key(data)

    # 3 台在用设备（A/B/C）；D 禁用排除；E 属于 10 月
    assert data["stats"]["departments"] == 2
    assert data["stats"]["devices"] == 3
    assert data["stats"]["abnormal"] == 1
    assert data["stats"]["missing"] == 0
    assert data["stats"]["extra"] == 0
    assert data["stats"]["changes"] == 0

    master_rows = sections["master"]["rows"]
    assert len(master_rows) == data["stats"]["devices"] == 3
    # 表头：序号,采集时间,姓名,部门,职务,设备类型,操作系统,处理器,主板,内存,...
    by_name = {row[2]: row for row in master_rows}
    assert set(by_name) == {"张三", "李四", "王五"}
    assert "赵六" not in by_name          # 禁用设备排除
    zhang = by_name["张三"]
    assert zhang[1] == "2026-11-12 09:30:00"      # 取本月最新快照
    assert zhang[9] == "金百达 32GB DDR4 2666MHz（16GB×2）"
    assert all("64GB" not in str(cell) for row in master_rows for cell in row)
    assert by_name["王五"][19] == "异常"

    # 汇总：2 个部门 + 合计行，合计=3
    summary_rows = sections["summary"]["rows"]
    assert len(summary_rows) == 3
    assert summary_rows[-1][1] == "合计"
    assert summary_rows[-1][2] == 3
    assert summary_rows[-1][3] == "统计月份 %s" % MONTH
    assert sum(row[2] for row in summary_rows[:-1]) == 3

    # 部门明细：开发部 2（张三/王五），IT信息技术部门 1（李四）
    groups = {group["dept"]: group["rows"] for group in sections["departments"]["groups"]}
    assert set(groups) == {"开发部", "IT信息技术部门"}
    assert len(groups["开发部"]) == 2
    assert len(groups["IT信息技术部门"]) == 1
    assert sections["departments"]["count"] == 3

    # 异常清单
    abnormal_rows = sections["abnormal"]["rows"]
    assert len(abnormal_rows) == 1
    assert abnormal_rows[0][2] == "王五"
    assert abnormal_rows[0][5] == "硬盘健康异常"


# ---------------------------------------------------------------- 同源
def test_preview_and_xlsx_are_same_source_with_ledger(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    ledger_path = make_ledger(tmp_path / "ledger.xlsx", [
        ("张三", "开发部", "开发工程师", "在职", ""),
        ("孙八", "开发部", "开发工程师", "在职", ""),
        ("周九", "IT部", "测试员", "在职", "是"),   # 试用期（默认不计未采集）
    ])
    monkeypatch.setenv("HCC_LEDGER_PATH", str(ledger_path))

    data = preview(client)
    assert data["ledger"]["configured"] is True
    assert data["ledger"]["source"] == "env"
    sections = sections_by_key(data)

    content = build_month_xlsx(app.state.store, MONTH)
    tables = parse_xlsx(content)
    assert list(tables) == [
        "汇总", "IT信息技术部门", "开发部", "总表", "未采集清单", "异常设备清单", "台账外人员",
    ]

    def assert_table(sheet_name, headers, section):
        rows = tables[sheet_name]
        assert norm_rows(rows[0:1]) == [list(headers)], sheet_name
        assert norm_rows(rows[1:]) == norm_rows(section["rows"]), sheet_name
        assert len(rows) - 1 == len(section["rows"]), sheet_name

    assert_table("汇总", C.SUMMARY_HDR, sections["summary"])
    for group, sheet_name in zip(sections["departments"]["groups"],
                                 ["IT信息技术部门", "开发部"]):
        assert group["dept"] == sheet_name
        assert_table(sheet_name, C.DEPT_HDR, group)
    assert_table("总表", C.MASTER_HDR, sections["master"])
    assert_table("未采集清单", C.MISSING_HDR, sections["missing"])
    assert_table("异常设备清单", C.ABNORMAL_HDR, sections["abnormal"])
    assert_table("台账外人员", C.EXTRA_HDR, sections["extra"])

    # 台账相关：孙八未采集、周九试用不计、李四/王五台账外
    missing_names = {row[2] for row in sections["missing"]["rows"]}
    extra_names = {row[2] for row in sections["extra"]["rows"]}
    assert missing_names == {"孙八"}
    assert extra_names == {"李四", "王五"}
    assert data["stats"]["missing"] == 1
    assert data["stats"]["extra"] == 2


def test_preview_empty_month_and_xlsx_placeholders(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    data = preview(client, month="2025-01")
    sections = sections_by_key(data)
    assert data["stats"] == {
        "departments": 0, "devices": 0, "abnormal": 0,
        "missing": 0, "extra": 0, "changes": 0,
    }
    for key in ("departments", "master", "missing", "abnormal", "extra"):
        if key == "departments":
            assert sections[key]["groups"] == []
        else:
            assert sections[key]["rows"] == [], key
    # 汇总即使无数据也有「合计」行
    assert sections["summary"]["rows"] == [["", "合计", 0, "统计月份 2025-01"]]
    assert sections["missing"]["empty_message"] == "本月无未采集人员"
    assert sections["extra"]["empty_message"] == "台账与采集人员完全一致"
    assert sections["abnormal"]["empty_message"] == "本月无异常设备"

    tables = parse_xlsx(build_month_xlsx(app.state.store, "2025-01"))
    assert list(tables) == ["汇总", "总表", "未采集清单", "异常设备清单", "台账外人员"]
    assert norm_rows(tables["汇总"][1:]) == norm_rows(sections["summary"]["rows"])
    # xlsx 空态占位行属契约例外：preview 用 empty_message 渲染
    assert tables["总表"][1:] == []
    assert norm_rows(tables["未采集清单"][1:2]) == [
        ["", "—", "—", "本月无未采集人员", ""]
    ]
    assert norm_rows(tables["异常设备清单"][1:2]) == [
        ["", "—", "—", "—", "—", "本月无异常设备", ""]
    ]
    assert norm_rows(tables["台账外人员"][1:2]) == [
        ["", "—", "—", "—", "—", "—", "台账与采集人员完全一致"]
    ]


# ---------------------------------------------------------------- 台账
def test_ledger_missing_extra_and_include_probation(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    ledger_path = make_ledger(tmp_path / "ledger.xlsx", [
        ("张三", "开发部", "开发工程师", "在职", ""),
        ("孙八", "开发部", "开发工程师", "在职", ""),
        ("周九", "IT部", "测试员", "在职", "是"),
    ])
    monkeypatch.setenv("HCC_LEDGER_PATH", str(ledger_path))

    data = preview(client)
    sections = sections_by_key(data)
    assert data["ledger"]["configured"] is True
    assert data["ledger"]["source"] == "env"
    assert data["ledger"]["include_probation"] is False
    assert data["ledger"]["note"] == ""
    assert [row[2] for row in sections["missing"]["rows"]] == ["孙八"]
    assert sorted(row[2] for row in sections["extra"]["rows"]) == ["李四", "王五"]
    # 未采集行格式：序号/部门/姓名/设备/备注
    assert sections["missing"]["rows"][0] == [1, "开发部", "孙八", "—", ""]

    # include_probation=True（settings 试用期计入未采集）→ 周九进入未采集清单
    monkeypatch.setattr(
        report_module.settings, "load",
        lambda: {"台账路径": "", "试用期计入未采集": True, "排除名单": ""},
    )
    data = preview(client)
    sections = sections_by_key(data)
    assert data["ledger"]["include_probation"] is True
    assert {row[2] for row in sections["missing"]["rows"]} == {"孙八", "周九"}
    assert data["stats"]["missing"] == 2

    # 排除名单 json（settings「排除名单」）→ 孙八不计未采集
    excluded_path = tmp_path / "excluded.json"
    excluded_path.write_text(json.dumps(["孙八"], ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(
        report_module.settings, "load",
        lambda: {"台账路径": "", "试用期计入未采集": False,
                 "排除名单": str(excluded_path)},
    )
    data = preview(client)
    sections = sections_by_key(data)
    assert sections["missing"]["rows"] == []
    assert data["stats"]["missing"] == 0


def test_ledger_corrupted_and_unconfigured(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)

    # 损坏台账：接口仍 200，configured=false + note
    broken = tmp_path / "broken-ledger.xlsx"
    broken.write_bytes(b"this-is-not-an-xlsx")
    monkeypatch.setenv("HCC_LEDGER_PATH", str(broken))
    data = preview(client)
    sections = sections_by_key(data)
    assert data["ledger"]["configured"] is False
    assert "台账读取失败" in data["ledger"]["note"]
    assert sections["missing"]["rows"] == []
    assert sections["extra"]["rows"] == []
    assert sections["missing"]["note"] == data["ledger"]["note"]

    # 未配置台账：200 + 空清单 + 提示 note
    monkeypatch.delenv("HCC_LEDGER_PATH", raising=False)
    monkeypatch.setattr(report_module.settings, "load",
                        lambda: dict(report_module.settings.DEFAULTS))
    data = preview(client)
    sections = sections_by_key(data)
    assert data["ledger"] == {
        "configured": False, "source": "", "include_probation": False,
        "note": LEDGER_MISSING_NOTE,
    }
    assert sections["missing"]["rows"] == []
    assert sections["extra"]["rows"] == []
    assert sections["missing"]["note"] == LEDGER_MISSING_NOTE
    assert sections["extra"]["note"] == LEDGER_MISSING_NOTE


# ---------------------------------------------------------------- 月份 / 鉴权
def test_months_and_default_month(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)

    data = preview(client)
    months = client.get("/api/report/months")
    assert months.status_code == 200
    items = months.json()["items"]
    assert items == data["months"]
    assert items == sorted(set(items), reverse=True)
    assert MONTH in items and "2026-10" in items
    assert dt.date.today().strftime("%Y-%m") in items

    # 缺省 month -> 当前月
    response = client.get("/api/report/preview")
    assert response.status_code == 200
    assert response.json()["month"] == dt.date.today().strftime("%Y-%m")


@pytest.mark.parametrize(
    "bad_month", ["2026-13", "2026-1", "abc", "2026/11", "2026-00", "2026-1a", "26-11"]
)
def test_invalid_month_returns_422(tmp_path, monkeypatch, bad_month):
    app, client = build_app(tmp_path, monkeypatch, seed=False)
    login_admin(client)
    response = client.get("/api/report/preview", params={"month": bad_month})
    assert response.status_code == 422
    assert "YYYY-MM" in response.json()["detail"]


def test_report_auth_401_and_403(tmp_path, monkeypatch):
    # 未登录 → 401
    app, client = build_app(tmp_path / "unauth", monkeypatch, seed=False)
    assert client.get("/api/report/preview").status_code == 401
    assert client.get("/api/report/months").status_code == 401
    assert client.get("/api/export/xlsx").status_code == 401

    # 登录但角色无权 → 403
    app2, client2 = build_app(tmp_path / "denied", monkeypatch, roles=["user"], seed=False)
    login_admin(client2)
    denied = client2.get("/api/report/preview")
    assert denied.status_code == 403
    assert "无权" in denied.json()["detail"]
    assert client2.get("/api/report/months").status_code == 403


# ---------------------------------------------------------------- 静态契约 / 截图
def test_static_report_page_contract():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert 'id="view-reports"' in index
    assert "月度报表" in index

    for dom_id in (
        "reportTabs", "reportMonth", "reportMonths", "reportMeta",
        "reportRefreshBtn", "exportBtn", "reportNote", "reportLoading",
        "reportError", "reportRetryBtn", "reportSection",
        "reportKpiDepartments", "reportKpiDevices", "reportKpiMissing",
        "reportKpiAbnormal", "reportKpiExtra",
    ):
        assert 'id="%s"' % dom_id in index, "缺少报表页 DOM id：%s" % dom_id
    for tab in ("summary", "departments", "master", "missing", "abnormal", "extra"):
        assert 'data-report-tab="%s"' % tab in index
    assert "下载 Excel" in index

    assert "/api/report/preview" in app_js
    assert "/api/export/xlsx" in app_js
    assert "data-report-tab" in app_js


def test_report_screenshots_exist():
    from PIL import Image

    screenshot_dir = SCREENSHOT_DIR
    assert screenshot_dir.is_dir()
    required = (
        "web-report-1366x768.png",
        "web-report-1920x1080.png",
        "web-report-departments-1366x768.png",
        "web-report-missing-1366x768.png",
        "web-report-summary-1366x768.png",
        "web-report-error-1366x768.png",
    )
    for name in required:
        path = screenshot_dir / name
        assert path.is_file(), "缺少 3.4 报表截图：%s" % name
        with Image.open(path) as image:
            width, height = image.size
        assert width >= 1000 and height >= 600, (name, width, height)
        if "1366x768" in name:
            assert (width, height) == (1366, 768), (name, width, height)
        if "1920x1080" in name:
            assert (width, height) == (1920, 1080)
    assert len(list(screenshot_dir.glob("web-report-*.png"))) >= len(required)

