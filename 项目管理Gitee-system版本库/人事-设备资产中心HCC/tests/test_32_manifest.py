# -*- coding: utf-8 -*-
"""HCC 3.2 服务端自动更新清单测试（契约第 2 节；3.7.1 迭代版本号同步 3.7.1）。

覆盖：
- GET /api/source/version?target=agent|admin 免认证 200，version=3.7.1；
  sha256/size 必须与 GET /api/source/download 本次返回字节完全一致；
- agent 清单基于动态注入 agent_seed.json 后的字节（与下载同一份）；
- admin 清单基于 artifacts/HCCAdminTray.zip 文件字节；
- 缺产物 503、非法 target 404；缓存/发布说明行为一致；
- GET /api/version 追加 sha256/size/date 字段且与清单一致（web 不要求）。

全部 TestClient + fake PortalAuth + 临时 artifacts，不联网。
"""
import datetime as dt
import hashlib
import io
import json
import pathlib
import zipfile

from fastapi.testclient import TestClient

from server.api import create_app
from server.portal_auth import PortalAuth

REMOTE_VERSION = "3.7.1"
DEFAULT_NOTES = "3.6 启动动画（系统页面 + 管理端托盘）"
AGENT_NAME = "HCC HostCollector"
ADMIN_NAME = "HCC AdminTray"


def fake_portal():
    return PortalAuth(
        api_url="http://portal-api.test",
        web_url="http://portal-web.test",
        allowed_roles={"admin", "gm", "IT"},
        me_provider=lambda token: {
            "id": 1,
            "username": "tester",
            "display_name": "测试管理员",
            "roles": ["admin"],
        },
        exchange_provider=lambda code: {"access_token": "portal-jwt"},
    )


def _zip_bytes(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def make_artifacts(tmp_path) -> dict[str, pathlib.Path]:
    """构造小型假产物：HostCollector.zip / HCCAdminTray.zip。"""
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)
    agent_path = artifacts / "HostCollector.zip"
    agent_path.write_bytes(_zip_bytes({
        "HostCollector.exe": b"fake-agent-exe",
        "_internal/base_library.zip": b"x" * 64,
        "agent_seed.json": json.dumps(
            {"server": "http://old-server", "collect_time": "09:30"},
            ensure_ascii=False,
        ).encode("utf-8"),
    }))
    admin_path = artifacts / "HCCAdminTray.zip"
    admin_path.write_bytes(_zip_bytes({
        "HCCAdminTray.exe": b"fake-admin-exe",
        "config.json": b'{"server": "http://old-server"}',
    }))
    return {"agent": agent_path, "admin": admin_path, "dir": artifacts}


def build_client(tmp_path, artifacts_dir):
    import os

    os.environ.pop("HCC_PUBLIC_URL", None)
    os.environ.pop("HCC_RELEASE_NOTES", None)
    os.environ.setdefault("HCC_REGISTER_TOKEN", "")
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(artifacts_dir),
        static_dir=str(tmp_path / "static"),
        portal_auth=fake_portal(),
    )
    return TestClient(app)


def manifest_of(client, target):
    response = client.get("/api/source/version", params={"target": target})
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------- 清单与下载字节一致
def test_agent_manifest_matches_injected_download_bytes(tmp_path, monkeypatch):
    monkeypatch.delenv("HCC_PUBLIC_URL", raising=False)
    monkeypatch.delenv("HCC_RELEASE_NOTES", raising=False)
    files = make_artifacts(tmp_path)
    client = build_client(tmp_path, files["dir"])

    manifest = manifest_of(client, "agent")
    assert manifest["version"] == REMOTE_VERSION
    assert manifest["target"] == "agent"
    assert manifest["name"] == AGENT_NAME
    assert manifest["download"] == "/api/source/download?target=agent"
    assert manifest["notes"] == DEFAULT_NOTES
    assert manifest["date"] == dt.datetime.fromtimestamp(
        files["agent"].stat().st_mtime).strftime("%Y-%m-%d")

    download = client.get(manifest["download"])
    assert download.status_code == 200
    data = download.content
    assert manifest["size"] == len(data)
    assert manifest["sha256"] == hashlib.sha256(data).hexdigest()
    # agent 清单必须是动态注入 agent_seed.json 后的字节，而非源码 zip 原始字节
    assert data != files["agent"].read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        seed = json.loads(archive.read("agent_seed.json").decode("utf-8"))
    assert seed["server"] == "http://testserver"


def test_admin_manifest_matches_artifact_file_bytes(tmp_path, monkeypatch):
    monkeypatch.delenv("HCC_PUBLIC_URL", raising=False)
    monkeypatch.delenv("HCC_RELEASE_NOTES", raising=False)
    files = make_artifacts(tmp_path)
    client = build_client(tmp_path, files["dir"])

    manifest = manifest_of(client, "admin")
    assert manifest["version"] == REMOTE_VERSION
    assert manifest["target"] == "admin"
    assert manifest["name"] == ADMIN_NAME
    assert manifest["download"] == "/api/source/download?target=admin"
    raw = files["admin"].read_bytes()
    assert manifest["size"] == len(raw)
    assert manifest["sha256"] == hashlib.sha256(raw).hexdigest()

    download = client.get(manifest["download"])
    assert download.status_code == 200
    assert download.content == raw


def test_manifest_cache_consistency_and_release_notes(tmp_path, monkeypatch):
    monkeypatch.delenv("HCC_PUBLIC_URL", raising=False)
    monkeypatch.delenv("HCC_RELEASE_NOTES", raising=False)
    files = make_artifacts(tmp_path)
    client = build_client(tmp_path, files["dir"])

    for target in ("agent", "admin"):
        monkeypatch.delenv("HCC_RELEASE_NOTES", raising=False)
        first = manifest_of(client, target)
        second = manifest_of(client, target)
        assert first == second, "连续两次清单必须一致（缓存生效）"
        assert first["notes"] == DEFAULT_NOTES

        # notes 每次按环境变量取，sha256/size/date 不应变化
        monkeypatch.setenv("HCC_RELEASE_NOTES", "3.2 自定义发布说明")
        third = manifest_of(client, target)
        assert third["notes"] == "3.2 自定义发布说明"
        for key in ("version", "sha256", "size", "date", "download", "target"):
            assert third[key] == first[key]


def test_agent_manifest_deterministic_across_app_restarts(tmp_path, monkeypatch):
    """跨容器重启/清空清单缓存后，同一发布包的 sha256 与下载字节必须完全一致。

    回归：注入 agent_seed.json 曾用当前时间作为 ZIP 时间戳，导致同一发布包跨重启
    sha256 变化（清单与下载单次运行内一致，但重启后不同）。修复为固定时间戳
    (1980,1,1) 后，两个独立 app 实例（等价于重启 + 冷缓存）必须得到相同字节。
    """
    monkeypatch.delenv("HCC_PUBLIC_URL", raising=False)
    monkeypatch.delenv("HCC_RELEASE_NOTES", raising=False)
    files = make_artifacts(tmp_path)

    client1 = build_client(tmp_path / "boot1", files["dir"])
    first = manifest_of(client1, "agent")
    first_bytes = client1.get(first["download"]).content

    # 第二个 create_app 实例 = 模拟服务重启 / 进程级缓存清空后重新计算
    client2 = build_client(tmp_path / "boot2", files["dir"])
    second = manifest_of(client2, "agent")
    second_bytes = client2.get(second["download"]).content

    assert second == first
    assert second["sha256"] == first["sha256"]
    assert second["size"] == first["size"] == len(first_bytes)
    assert hashlib.sha256(first_bytes).hexdigest() == first["sha256"]
    assert second_bytes == first_bytes, "同一发布包跨重启下载字节必须完全一致"

    # 注入的 agent_seed.json 使用固定 ZIP 时间戳，保证包字节可复现
    with zipfile.ZipFile(io.BytesIO(first_bytes)) as archive:
        seed_info = archive.getinfo("agent_seed.json")
        assert seed_info.date_time == (1980, 1, 1, 0, 0, 0)


# ---------------------------------------------------------------- 缺产物 / 非法 target
def test_missing_artifacts_return_503(tmp_path, monkeypatch):
    monkeypatch.delenv("HCC_PUBLIC_URL", raising=False)
    empty = tmp_path / "empty-artifacts"
    empty.mkdir()
    client = build_client(tmp_path, empty)

    for target in ("agent", "admin"):
        response = client.get("/api/source/version", params={"target": target})
        assert response.status_code == 503
        assert "安装包尚未生成" in response.json()["detail"]
    assert client.get("/api/source/download?target=agent").status_code == 503
    assert client.get("/api/source/download?target=admin").status_code == 503

    # 产物缺失时 /api/version 保持可用，新字段返回空值（不 500）
    version = client.get("/api/version?target=agent")
    assert version.status_code == 200
    body = version.json()
    assert body["version"] == REMOTE_VERSION
    assert body["sha256"] == "" and body["size"] == 0 and body["date"] == ""


def test_partially_missing_artifacts(tmp_path, monkeypatch):
    monkeypatch.delenv("HCC_PUBLIC_URL", raising=False)
    files = make_artifacts(tmp_path)
    files["admin"].unlink()
    client = build_client(tmp_path, files["dir"])

    assert manifest_of(client, "agent")["target"] == "agent"
    response = client.get("/api/source/version", params={"target": "admin"})
    assert response.status_code == 503


def test_invalid_targets_return_404(tmp_path, monkeypatch):
    monkeypatch.delenv("HCC_PUBLIC_URL", raising=False)
    files = make_artifacts(tmp_path)
    client = build_client(tmp_path, files["dir"])

    for target in ("web", "source", "bad-target", ""):
        response = client.get("/api/source/version", params={"target": target})
        assert response.status_code == 404, target
    assert client.get("/api/source/download?target=bad-target").status_code == 404


# ---------------------------------------------------------------- /api/version 新字段
def test_api_version_exposes_manifest_fields(tmp_path, monkeypatch):
    monkeypatch.delenv("HCC_PUBLIC_URL", raising=False)
    monkeypatch.delenv("HCC_RELEASE_NOTES", raising=False)
    files = make_artifacts(tmp_path)
    client = build_client(tmp_path, files["dir"])

    agent_manifest = manifest_of(client, "agent")
    admin_manifest = manifest_of(client, "admin")

    agent_version = client.get("/api/version?target=agent").json()
    assert agent_version["version"] == REMOTE_VERSION
    assert agent_version["target"] == "agent"
    assert agent_version["download"].endswith("target=agent")
    assert agent_version["sha256"] == agent_manifest["sha256"]
    assert agent_version["size"] == agent_manifest["size"]
    assert agent_version["date"] == agent_manifest["date"]
    # 旧字段保持兼容
    assert "notes" in agent_version

    admin_version = client.get("/api/version?target=admin").json()
    assert admin_version["sha256"] == admin_manifest["sha256"]
    assert admin_version["size"] == admin_manifest["size"]
    assert admin_version["date"] == admin_manifest["date"]

    web_version = client.get("/api/version?target=web").json()
    assert web_version["version"] == REMOTE_VERSION
    assert web_version["target"] == "web"
    assert web_version["download"] == ""
    assert web_version["sha256"] == "" and web_version["size"] == 0
    assert web_version["date"] == ""

    # /api/agent/version 是 /api/version?target=agent 的别名
    alias = client.get("/api/agent/version").json()
    assert alias == agent_version

    assert client.get("/api/version?target=unknown").status_code == 404

