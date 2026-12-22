# -*- coding: utf-8 -*-
"""HCC 3.5 启动动画服务端配置验收测试（boot_config + /api/boot-config + / 注入）。

覆盖：
- normalize：未知键丢弃、mode 非法回落 daily、bool 常见写法归一、非 dict 回落默认；
- load/save/BootStore：文件缺失/损坏回落默认、原子落盘、patch 合并、reset；
- /api/boot-config：未登录 401、非授权角色 403、GET 默认值、POST patch 生效并落盘、
  非 dict（JSON 数组）400；
- GET /：在 </head> 前注入 window.__HCC_BOOT_CFG__（仅一次）、Cache-Control: no-store、
  已含标记的 HTML 不重复注入、_safe_json 转义 "<" 并剥离 U+2028/U+2029；
- 版本号保持 3.7.1。

说明：本机 pwsh 已损坏，无法运行 pytest；本文件与 tests/test_api.py /
tests/test_35_departments.py 保持同一套 TestClient + fake PortalAuth + 临时目录写法，
提交前只做静态自查。
"""
import json
import pathlib

from fastapi.testclient import TestClient

from server.api import _safe_json, create_app
from server.boot_config import DEFAULTS, MODES, STYLES, BootStore, load, normalize, save
from server.portal_auth import PortalAuth

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"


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


def build_client(tmp_path, monkeypatch, roles=None, static_dir=None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("HCC_DATA_DIR", str(tmp_path))
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(tmp_path / "artifacts"),
        static_dir=str(static_dir or STATIC_DIR),
        portal_auth=fake_portal(roles),
    )
    return app, TestClient(app)


def login(client):
    client.cookies.set("hcc_portal_token", "portal-jwt")
    return client


# ---------------------------------------------------------------- 模块契约
def test_boot_config_defaults_and_normalize():
    assert DEFAULTS == {"enabled": True, "mode": "daily", "style": "full",
                        "allowSkip": True}
    assert MODES == ("daily", "session", "always")
    assert STYLES == ("full", "light")

    # 空值 / 非 dict 一律回落默认
    assert normalize({}) == DEFAULTS
    assert normalize(None) == DEFAULTS
    assert normalize("bad") == DEFAULTS
    assert normalize([1, 2]) == DEFAULTS

    # 未知键丢弃，已知键保留
    assert normalize({"enabled": False, "unknown": "x"}) == {
        "enabled": False,
        "mode": "daily",
        "style": "full",
        "allowSkip": True,
    }

    # mode 非法回落 daily；合法值忽略大小写/空格
    assert normalize({"mode": "off"})["mode"] == "daily"
    assert normalize({"mode": 1})["mode"] == "daily"
    assert normalize({"mode": " ALWAYS "})["mode"] == "always"
    assert normalize({"mode": "session"})["mode"] == "session"

    # style 非法回落 full；合法值忽略大小写/空格
    assert normalize({"style": "light"})["style"] == "light"
    assert normalize({"style": " LIGHT "})["style"] == "light"
    assert normalize({"style": "fancy"})["style"] == "full"
    assert normalize({"style": 1})["style"] == "full"

    # bool 常见写法归一：真值
    for value in (True, 1, "true", "TRUE", "1", "on", " yes ", "y"):
        assert normalize({"enabled": value})["enabled"] is True, value
    # 假值：false 写法与无法识别的值都按 false
    for value in (False, 0, "false", "0", "off", "no", "?"):
        assert normalize({"allowSkip": value})["allowSkip"] is False, value


def test_boot_config_file_io_and_store(tmp_path):
    path = tmp_path / "data" / "boot.json"

    # 文件不存在 → 默认
    assert load(path) == DEFAULTS
    path.parent.mkdir()
    # JSON 损坏 / 内容非对象 → 默认
    path.write_text("{not json", encoding="utf-8")
    assert load(path) == DEFAULTS
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert load(path) == DEFAULTS

    # save：归一后原子落盘，不留 .tmp
    saved = save(path, {"mode": "session", "enabled": "false"})
    assert saved == {"enabled": False, "mode": "session", "style": "full",
                     "allowSkip": True}
    assert load(path) == saved
    assert not (path.parent / (path.name + ".tmp")).exists()

    # BootStore：patch 合并、reset 恢复默认
    store = BootStore(tmp_path / "data")
    assert store.path == path
    assert store.load() == saved
    assert store.save({"mode": "always"}) == {
        "enabled": False,
        "mode": "always",
        "style": "full",
        "allowSkip": True,
    }
    assert load(path)["mode"] == "always"
    assert store.reset() == DEFAULTS
    assert store.load() == DEFAULTS
    assert load(path) == DEFAULTS


# ---------------------------------------------------------------- API
def test_boot_config_api_permissions_and_persistence(tmp_path, monkeypatch):
    app, client = build_client(tmp_path, monkeypatch)
    assert isinstance(app.state.boot, BootStore)
    assert app.version == "3.7.1"          # 3.7.1 版本串

    # 未登录：读写都 401，且不落盘
    assert client.get("/api/boot-config").status_code == 401
    assert client.post("/api/boot-config", json={"mode": "always"}).status_code == 401
    assert not (tmp_path / "boot.json").exists()

    login(client)
    first = client.get("/api/boot-config")
    assert first.status_code == 200
    assert first.json() == {"ok": True, "config": DEFAULTS, "defaults": DEFAULTS}

    # POST patch → 生效 + 落盘
    updated = client.post("/api/boot-config", json={"mode": "always", "enabled": False})
    assert updated.status_code == 200
    assert updated.json()["config"] == {
        "enabled": False,
        "mode": "always",
        "style": "full",
        "allowSkip": True,
    }
    path = tmp_path / "boot.json"
    assert path.is_file()
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "enabled": False,
        "mode": "always",
        "style": "full",
        "allowSkip": True,
    }
    assert client.get("/api/boot-config").json()["config"] == {
        "enabled": False,
        "mode": "always",
        "style": "full",
        "allowSkip": True,
    }

    # 非 dict（JSON 数组）→ 400
    assert client.post("/api/boot-config", json=[]).status_code == 400

    # 非法 mode 回落 daily；未知键丢弃；字符串 bool 仍生效
    mixed = client.post("/api/boot-config", json={
        "mode": "off",
        "allowSkip": "true",
        "unknown": 1,
    })
    assert mixed.status_code == 200
    assert mixed.json()["config"] == {
        "enabled": False,
        "mode": "daily",
        "style": "full",
        "allowSkip": True,
    }
    assert "unknown" not in json.loads(path.read_text(encoding="utf-8"))

    # 非授权角色：GET/POST 都 403
    app2, client2 = build_client(tmp_path / "denied", monkeypatch, roles=["user"])
    login(client2)
    assert client2.get("/api/boot-config").status_code == 403
    assert client2.post("/api/boot-config", json={"mode": "always"}).status_code == 403


# ---------------------------------------------------------------- / 注入
def test_index_injects_boot_config_and_no_store(tmp_path, monkeypatch):
    app, client = build_client(tmp_path, monkeypatch)
    login(client)
    client.post("/api/boot-config", json={"mode": "always", "enabled": False})

    response = client.get("/")
    assert response.status_code == 200
    assert response.headers.get("cache-control") == "no-store"

    text = response.text
    assert text.count("<script>window.__HCC_BOOT_CFG__=") == 1   # 只注入一次
    assert text.index("<script>window.__HCC_BOOT_CFG__=") < text.index("</head>")
    assert (
        '<script>window.__HCC_BOOT_CFG__='
        '{"enabled": false, "mode": "always", "style": "full", "allowSkip": true};'
        '</script>'
    ) in text


def test_index_injection_is_idempotent(tmp_path, monkeypatch):
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text(
        '<!doctype html><html><head>'
        '<script>window.__HCC_BOOT_CFG__=null;</script>'
        "</head><body>已注入</body></html>",
        encoding="utf-8",
    )
    app, client = build_client(tmp_path / "app", monkeypatch, static_dir=static_dir)

    response = client.get("/")
    assert response.status_code == 200
    assert response.headers.get("cache-control") == "no-store"
    assert response.text.count("<script>window.__HCC_BOOT_CFG__=") == 1


# ---------------------------------------------------------------- 安全序列化
def test_safe_json_escapes_script_breakout():
    value = {"mode": "always", "note": '</script><script>alert("x")</script>'}
    text = _safe_json(value)

    assert "<" not in text                     # 不会再出现可被 HTML 解析的 "<"
    assert "\\u003c" in text                   # 已替换为 JSON 的 \u003c 转义
    assert json.loads(text) == value           # 转义不改变 JSON 语义

    # U+2028 / U+2029 被剥离（旧浏览器里等同于换行）
    text = _safe_json({"line": "a\u2028b\u2029c"})
    assert "\u2028" not in text and "\u2029" not in text
    assert json.loads(text) == {"line": "abc"}

