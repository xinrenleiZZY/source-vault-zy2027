# -*- coding: utf-8 -*-
"""HCC 3.2 自动更新：updater 单元测试与两端托盘自动更新策略测试。

覆盖契约 docs/HCC-3.2-自动更新契约.md 第 3/5 节：
- sha256_file / download_package（成功、size 不符、SHA 不符、HTTP 失败清理）；
- fetch_manifest（成功、HTTPError、URLError、无 version、非法 JSON）；
- build_update_script（关键命令、路径单引号转义、parent pid、expected sha）；
- apply_update（frozen 下 -EncodedCommand 启动隐藏 PowerShell、非 frozen 抛错、失败写日志）；
- 自动更新策略：员工端 Agent / 管理端 AdminTray 在 自动更新=False、HCC_NO_AUTO_UPDATE=1、
  无新版本、--check 时不得自动应用；手动确认、自动开启时调用更新并退出托盘。

全部使用 monkeypatch，不联网、不启动真实 PowerShell/托盘。
"""
import base64
import hashlib
import io
import json
import pathlib
import sys
import threading
import urllib.error

import pytest

import admin_tray as admin_module
from collector import agent as agent_module
from collector import profile_store, updater

REMOTE_VERSION = "9.9.9"
PACKAGE_BYTES = b"PK\x03\x04hcc-fake-package-bytes"


# ---------------------------------------------------------------- 测试替身
class FakeResponse:
    """模拟 urllib.request.urlopen 的上下文管理器响应。"""

    def __init__(self, data: bytes):
        self._data = data
        self._pos = 0

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = len(self._data) - self._pos
        chunk = self._data[self._pos:self._pos + size]
        self._pos += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


def http_error(code: int = 404,
               body: bytes = '{"detail":"安装包尚未生成"}'.encode("utf-8")):
    return urllib.error.HTTPError(
        "http://hcc.test/api/source/version", code, "error", None, io.BytesIO(body)
    )


class FakeIcon:
    def __init__(self):
        self.stop_calls = 0

    def stop(self):
        self.stop_calls += 1


def manifest(**overrides) -> dict:
    data = {
        "version": REMOTE_VERSION,
        "target": "agent",
        "download": "/api/source/download?target=agent",
        "sha256": hashlib.sha256(PACKAGE_BYTES).hexdigest(),
        "size": len(PACKAGE_BYTES),
    }
    data.update(overrides)
    return data


# ---------------------------------------------------------------- sha256 / 下载
def test_sha256_file_matches_hashlib(tmp_path):
    path = tmp_path / "pkg.bin"
    path.write_bytes(PACKAGE_BYTES)
    assert updater.sha256_file(str(path)) == hashlib.sha256(PACKAGE_BYTES).hexdigest()


def test_download_package_success_writes_file_and_reports_progress(tmp_path, monkeypatch):
    requests = []

    def fake_urlopen(request, timeout=None):
        requests.append((request.get_full_url(), timeout))
        return FakeResponse(PACKAGE_BYTES)

    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    progress = []
    dest = tmp_path / "downloads" / "hcc-update.zip"

    updater.download_package(
        "http://hcc.test/", manifest(), str(dest),
        progress=lambda done, total: progress.append((done, total)),
    )

    assert requests == [("http://hcc.test/api/source/download?target=agent",
                         updater.DOWNLOAD_TIMEOUT)]
    assert dest.read_bytes() == PACKAGE_BYTES
    assert not (tmp_path / "downloads" / "hcc-update.zip.part").exists()
    assert progress and progress[-1][0] == len(PACKAGE_BYTES)


def test_download_package_size_mismatch_raises_and_cleans(tmp_path, monkeypatch):
    monkeypatch.setattr(
        updater.urllib.request, "urlopen",
        lambda request, timeout=None: FakeResponse(PACKAGE_BYTES),
    )
    dest = tmp_path / "pkg.zip"
    dest.write_bytes(b"old-content")  # 目标已有旧文件，也要被清理
    broken = manifest(size=len(PACKAGE_BYTES) + 10)

    with pytest.raises(updater.UpdateError, match="大小不一致"):
        updater.download_package("http://hcc.test", broken, str(dest))

    assert not dest.exists()
    assert not pathlib.Path(str(dest) + ".part").exists()


def test_download_package_sha_mismatch_raises_and_cleans(tmp_path, monkeypatch):
    monkeypatch.setattr(
        updater.urllib.request, "urlopen",
        lambda request, timeout=None: FakeResponse(PACKAGE_BYTES),
    )
    dest = tmp_path / "pkg.zip"
    broken = manifest(sha256="0" * 64)

    with pytest.raises(updater.UpdateError, match="SHA256"):
        updater.download_package("http://hcc.test", broken, str(dest))

    assert not dest.exists()
    assert not pathlib.Path(str(dest) + ".part").exists()


def test_download_package_http_error_wrapped_and_cleaned(tmp_path, monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise http_error(404, '{"detail":"安装包尚未生成"}'.encode("utf-8"))

    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    dest = tmp_path / "pkg.zip"
    with pytest.raises(updater.UpdateError, match="HTTP 404"):
        updater.download_package("http://hcc.test", manifest(), str(dest))
    assert not dest.exists()
    assert not pathlib.Path(str(dest) + ".part").exists()


def test_download_package_requires_sha256(tmp_path):
    with pytest.raises(updater.UpdateError, match="sha256"):
        updater.download_package("http://hcc.test", {"version": "9.9.9"},
                                 str(tmp_path / "pkg.zip"))


# ---------------------------------------------------------------- fetch_manifest
def test_fetch_manifest_success(monkeypatch):
    captured = {}
    payload = json.dumps({
        "version": "3.7.1", "date": "2026-11-16", "target": "admin",
        "name": "HCC AdminTray", "size": 123, "sha256": "f" * 64,
        "download": "/api/source/download?target=admin",
        "notes": "3.6 启动动画（系统页面 + 管理端托盘）",
    }).encode("utf-8")

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.get_full_url()
        captured["timeout"] = timeout
        captured["headers"] = dict(request.header_items())
        return FakeResponse(payload)

    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    data = updater.fetch_manifest("hcc.test:7700", "admin")

    assert data["version"] == "3.7.1"
    assert data["target"] == "admin"
    assert data["sha256"] == "f" * 64
    assert captured["url"] == "http://hcc.test:7700/api/source/version?target=admin"
    assert captured["timeout"] == updater.MANIFEST_TIMEOUT
    headers = {key.lower(): value for key, value in captured["headers"].items()}
    assert headers.get("user-agent") == updater.USER_AGENT


def test_fetch_manifest_http_error_and_network_error(monkeypatch):
    monkeypatch.setattr(
        updater.urllib.request, "urlopen",
        lambda request, timeout=None: (_ for _ in ()).throw(http_error()),
    )
    with pytest.raises(updater.UpdateError, match="HTTP 404"):
        updater.fetch_manifest("http://hcc.test")

    monkeypatch.setattr(
        updater.urllib.request, "urlopen",
        lambda request, timeout=None: (_ for _ in ()).throw(
            urllib.error.URLError("网络不可达")),
    )
    with pytest.raises(updater.UpdateError, match="无法连接服务器"):
        updater.fetch_manifest("http://hcc.test")


def test_fetch_manifest_rejects_invalid_payloads(monkeypatch):
    # 缺少 version
    monkeypatch.setattr(
        updater.urllib.request, "urlopen",
        lambda request, timeout=None: FakeResponse(b'{"target":"agent"}'),
    )
    with pytest.raises(updater.UpdateError, match="版本号"):
        updater.fetch_manifest("http://hcc.test")

    # 非法 JSON
    monkeypatch.setattr(
        updater.urllib.request, "urlopen",
        lambda request, timeout=None: FakeResponse(b"not-json"),
    )
    with pytest.raises(updater.UpdateError, match="格式异常"):
        updater.fetch_manifest("http://hcc.test")

    # JSON 不是对象
    monkeypatch.setattr(
        updater.urllib.request, "urlopen",
        lambda request, timeout=None: FakeResponse(b'["x"]'),
    )
    with pytest.raises(updater.UpdateError, match="格式异常"):
        updater.fetch_manifest("http://hcc.test")


def test_fetch_manifest_requires_server():
    with pytest.raises(updater.UpdateError, match="未配置服务器地址"):
        updater.fetch_manifest("")


# ---------------------------------------------------------------- build_update_script
def test_build_update_script_contains_required_commands_and_escapes(tmp_path):
    install_dir = tmp_path / "O'Brien 安装目录"
    zip_path = tmp_path / "update.zip"
    log_path = install_dir / "update.log"
    script = updater.build_update_script(
        str(zip_path), str(install_dir), "HostCollector.exe", 4321,
        str(log_path), "A1B2C3D4", version="9.9.9",
    )

    assert isinstance(script, str)
    assert "$parentPid = 4321" in script
    assert "Wait-Process -Id $parentPid" in script
    assert "Get-FileHash" in script
    assert "robocopy" in script
    assert "/E /NFL /NDL /NJH /NJS /R:2 /W:1" in script
    assert "Start-Process" in script
    assert "Expand-Archive" in script
    assert "tar.exe" in script
    assert "HostCollector.exe" in script
    # 路径单引号转义：O'Brien -> O''Brien
    assert "O''Brien" in script
    assert str(install_dir).replace("'", "''") in script
    assert str(log_path).replace("'", "''") in script
    # expected sha 统一小写
    assert "a1b2c3d4" in script
    assert "9.9.9" in script
    assert "开始更新" in script and "更新完成" in script
    assert "更新失败，回退启动旧版本" in script
    # 不加 /MIR，保证安装目录既有配置不被删除（注释里允许出现 /MIR 字样）
    robocopy_lines = [
        line for line in script.splitlines()
        if "robocopy" in line and "$robocopyExe" in line
    ]
    assert robocopy_lines and "/MIR" not in robocopy_lines[0]


def test_build_update_script_handles_missing_parent_pid(tmp_path):
    script = updater.build_update_script(
        str(tmp_path / "u.zip"), str(tmp_path / "install"), "HCCAdminTray.exe",
        None, str(tmp_path / "update.log"), "deadbeef",
    )
    assert "$parentPid = 0" in script
    assert "HCCAdminTray.exe" in script


# ---------------------------------------------------------------- apply_update
def _prepare_apply_env(tmp_path, monkeypatch):
    monkeypatch.setattr(updater.sys, "frozen", True, raising=False)
    monkeypatch.setattr(updater.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(
        updater.shutil, "which",
        lambda name: "C:\\Windows\\powershell.exe" if "powershell" in name else None,
    )
    downloads = []

    def fake_download(server, remote_manifest, dest_path, timeout=None, progress=None):
        downloads.append({
            "server": server, "manifest": remote_manifest, "dest": dest_path,
        })
        pathlib.Path(dest_path).write_bytes(PACKAGE_BYTES)

    monkeypatch.setattr(updater, "download_package", fake_download)
    popen_calls = []

    class FakePopen:
        def __init__(self, command, **kwargs):
            popen_calls.append({"command": command, "kwargs": kwargs})

    monkeypatch.setattr(updater.subprocess, "Popen", FakePopen)
    return downloads, popen_calls


def test_apply_update_frozen_starts_hidden_encoded_powershell(tmp_path, monkeypatch):
    downloads, popen_calls = _prepare_apply_env(tmp_path, monkeypatch)
    install_dir = tmp_path / "install"
    log_path = tmp_path / "update.log"
    remote = manifest()

    updater.apply_update(
        "http://hcc.test", remote, str(install_dir), "HostCollector.exe",
        str(log_path), parent_pid=1234,
    )

    assert len(downloads) == 1
    assert downloads[0]["server"] == "http://hcc.test"
    assert downloads[0]["dest"].endswith(".zip")
    assert len(popen_calls) == 1
    command = popen_calls[0]["command"]
    kwargs = popen_calls[0]["kwargs"]
    assert command[0] == "C:\\Windows\\powershell.exe"
    assert "-WindowStyle" in command and "Hidden" in command
    assert "-NoProfile" in command and "-NonInteractive" in command
    assert "-EncodedCommand" in command
    encoded = command[command.index("-EncodedCommand") + 1]
    script = base64.b64decode(encoded).decode("utf-16le")
    assert "$parentPid = 1234" in script
    assert "Wait-Process -Id $parentPid" in script
    assert "robocopy" in script and "Start-Process" in script
    assert "Get-FileHash" in script
    assert str(install_dir) in script
    assert "HostCollector.exe" in script
    assert remote["sha256"] in script
    assert "9.9.9" in script
    assert kwargs["creationflags"] == getattr(updater.subprocess, "CREATE_NO_WINDOW", 0)
    assert kwargs["stdin"] is not None and kwargs["stdout"] is not None

    # Python 侧日志已写入
    log_text = log_path.read_text(encoding="utf-8")
    assert "开始更新" in log_text
    assert "已启动更新子进程" in log_text


def test_apply_update_requires_frozen_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(updater.sys, "frozen", False, raising=False)
    downloaded, popen_calls = [], []
    monkeypatch.setattr(updater, "download_package",
                        lambda *a, **k: downloaded.append(True))
    monkeypatch.setattr(updater.subprocess, "Popen",
                        lambda *a, **k: popen_calls.append(True))

    with pytest.raises(updater.UpdateError, match="仅打包版支持自动更新"):
        updater.apply_update(
            "http://hcc.test", manifest(), str(tmp_path / "install"),
            "HostCollector.exe", str(tmp_path / "update.log"), parent_pid=1,
        )
    assert not downloaded and not popen_calls


def test_apply_update_requires_version(tmp_path, monkeypatch):
    monkeypatch.setattr(updater.sys, "frozen", True, raising=False)
    with pytest.raises(updater.UpdateError, match="版本号"):
        updater.apply_update(
            "http://hcc.test", {"sha256": "a" * 64}, str(tmp_path / "install"),
            "HostCollector.exe", str(tmp_path / "update.log"),
        )


def test_apply_update_download_failure_logs_and_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(updater.sys, "frozen", True, raising=False)
    monkeypatch.setattr(updater.tempfile, "gettempdir", lambda: str(tmp_path))

    def failing_download(*args, **kwargs):
        raise updater.UpdateError("模拟下载失败")

    monkeypatch.setattr(updater, "download_package", failing_download)
    log_path = tmp_path / "update.log"

    with pytest.raises(updater.UpdateError, match="模拟下载失败"):
        updater.apply_update(
            "http://hcc.test", manifest(), str(tmp_path / "install"),
            "HostCollector.exe", str(log_path), parent_pid=1,
        )

    assert "下载或校验失败" in log_path.read_text(encoding="utf-8")


# ---------------------------------------------------------------- 员工端自动更新策略
def build_agent(tmp_path, monkeypatch, profile_overrides=None, patch_apply=True):
    """临时 APPDATA 下构造 Agent（不启动 pystray/Tk）。"""
    appdata = tmp_path / "roaming"
    profile_dir = appdata / "HostCollector"
    profile_dir.mkdir(parents=True)
    profile = dict(profile_store.DEFAULTS)
    profile.update({
        "服务器地址": "http://hcc.test:7700",
        "兜底服务器地址": "",
        "机器令牌": "token-32",
        "机器指纹": "FP-UPD",
        "计算机名": "PC-UPD",
        "姓名": "张三",
        "部门": "开发部",
        "入职时间": "2024-03-15",
    })
    profile.update(profile_overrides or {})
    (profile_dir / "profile.json").write_text(
        json.dumps(profile, ensure_ascii=False), encoding="utf-8"
    )
    monkeypatch.setenv("APPDATA", str(appdata))

    agent = agent_module.Agent.__new__(agent_module.Agent)
    agent.profile = profile_store.load()
    agent.stop_event = threading.Event()
    agent.icon = FakeIcon()
    agent._update_guard = threading.Lock()
    agent._update_manifest = None
    notes = []
    monkeypatch.setattr(agent_module.Agent, "_refresh_icon", lambda self: None)
    monkeypatch.setattr(
        agent_module.Agent, "notify",
        lambda self, title, message: notes.append((title, message)),
    )
    monkeypatch.setattr(agent_module.Agent, "_set_status", lambda self, *a, **k: None)
    applies = []
    if patch_apply:
        monkeypatch.setattr(
            agent_module.Agent, "apply_update_now",
            lambda self, manifest=None: (
                applies.append(manifest) or (True, REMOTE_VERSION)
            ),
        )
    return agent, notes, applies


def patch_agent_manifest(monkeypatch, version=REMOTE_VERSION):
    monkeypatch.setattr(
        agent_module.updater, "fetch_manifest",
        lambda server, target="agent", timeout=0: {
            "version": version,
            "target": "agent",
            "download": "/api/source/download?target=agent",
            "sha256": "a" * 64,
            "size": 10,
        },
    )


def test_agent_auto_update_disabled_does_not_apply(tmp_path, monkeypatch):
    agent, notes, applies = build_agent(
        tmp_path, monkeypatch, {"自动更新": False}
    )
    patch_agent_manifest(monkeypatch)

    ok, latest = agent.check_update(silent=True)

    assert ok is True and latest == REMOTE_VERSION
    assert applies == []
    assert agent.stop_event.is_set() is False
    assert any("发现新版本" in title for title, _ in notes)
    saved = profile_store.load()
    assert saved["可用新版本"] == REMOTE_VERSION
    assert saved["已提醒版本"] == REMOTE_VERSION


def test_agent_auto_update_env_flag_does_not_apply(tmp_path, monkeypatch):
    agent, notes, applies = build_agent(tmp_path, monkeypatch, {"自动更新": True})
    monkeypatch.setenv("HCC_NO_AUTO_UPDATE", "1")
    patch_agent_manifest(monkeypatch)

    agent.check_update(silent=True)

    assert applies == []
    assert agent.stop_event.is_set() is False
    assert any("发现新版本" in title for title, _ in notes)


def test_agent_auto_update_enabled_applies_and_exits(tmp_path, monkeypatch):
    agent, notes, applies = build_agent(tmp_path, monkeypatch, {"自动更新": True})
    monkeypatch.delenv("HCC_NO_AUTO_UPDATE", raising=False)
    patch_agent_manifest(monkeypatch)

    ok, latest = agent.check_update(silent=True)

    assert ok is True and latest == REMOTE_VERSION
    assert len(applies) == 1
    assert agent.stop_event.is_set() is True
    assert agent.icon.stop_calls == 1
    assert any("正在自动更新" in title for title, _ in notes)


def test_agent_no_new_version_does_not_apply(tmp_path, monkeypatch):
    agent, notes, applies = build_agent(tmp_path, monkeypatch, {"自动更新": True})
    patch_agent_manifest(monkeypatch, version=agent_module.VERSION)

    ok, latest = agent.check_update(silent=True)

    assert ok is False and latest == agent_module.VERSION
    assert applies == []
    assert profile_store.load()["可用新版本"] == ""


def test_agent_manifest_failure_keeps_running(tmp_path, monkeypatch):
    agent, notes, applies = build_agent(tmp_path, monkeypatch, {"自动更新": True})

    def failing_fetch(*args, **kwargs):
        raise updater.UpdateError("无法连接服务器")

    monkeypatch.setattr(agent_module.updater, "fetch_manifest", failing_fetch)

    ok, message = agent.check_update(silent=True)

    assert ok is False and "无法连接服务器" in message
    assert applies == []
    assert agent.stop_event.is_set() is False


def test_agent_manual_update_allowed_when_auto_update_off(tmp_path, monkeypatch):
    agent, notes, applies = build_agent(
        tmp_path, monkeypatch, {"自动更新": False}
    )
    patch_agent_manifest(monkeypatch)
    monkeypatch.setattr(agent_module.messagebox, "askyesno", lambda *a, **k: True)

    agent.check_update(silent=False)

    assert len(applies) == 1
    assert agent.stop_event.is_set() is True


def test_agent_manual_update_can_be_cancelled(tmp_path, monkeypatch):
    agent, notes, applies = build_agent(tmp_path, monkeypatch, {"自动更新": True})
    patch_agent_manifest(monkeypatch)
    monkeypatch.setattr(agent_module.messagebox, "askyesno", lambda *a, **k: False)

    agent.check_update(silent=False)

    assert applies == []
    assert agent.stop_event.is_set() is False


def test_agent_apply_update_failure_keeps_tray_usable(tmp_path, monkeypatch):
    agent, notes, applies = build_agent(
        tmp_path, monkeypatch, {"自动更新": True}, patch_apply=False
    )

    def failing_apply(*args, **kwargs):
        raise updater.UpdateError("模拟下载失败")

    monkeypatch.setattr(agent_module.updater, "apply_update", failing_apply)

    ok, message = agent.apply_update_now({"version": REMOTE_VERSION})

    assert ok is False and "模拟下载失败" in message
    assert agent.stop_event.is_set() is False
    assert any("自动更新失败" in title for title, _ in notes)


# ---------------------------------------------------------------- 管理端自动更新策略
def build_admin(tmp_path, monkeypatch, config_overrides=None, patch_apply=True):
    """临时 LOCALAPPDATA 下构造 AdminTray（不启动 pystray/Tk）。"""
    local = tmp_path / "local"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    tray = admin_module.AdminTray.__new__(admin_module.AdminTray)
    config = admin_module.defaults()
    config.update({
        "server": "http://hcc.test:7700",
        "server_fallback": "",
        "portal_api_url": "http://portal.test:6681",
        "portal_username": "tester",
        "portal_password_enc": "enc",
        "auto_update": True,
    })
    config.update(config_overrides or {})
    tray.config = config
    tray.active_server = config["server"]
    tray.latest_version = ""
    tray._update_manifest = None
    tray._update_guard = threading.Lock()
    tray.stop_event = threading.Event()
    tray.icon = FakeIcon()
    notes = []
    monkeypatch.setattr(tray, "notify", lambda title, message: notes.append((title, message)))
    monkeypatch.setattr(tray, "refresh_icon", lambda: None)
    applies = []
    if patch_apply:
        monkeypatch.setattr(
            tray, "apply_update_now",
            lambda manifest=None: (applies.append(manifest) or (True, REMOTE_VERSION)),
        )
    return tray, notes, applies


def patch_admin_manifest(monkeypatch, version=REMOTE_VERSION):
    monkeypatch.setattr(
        admin_module.updater, "fetch_manifest",
        lambda server, target="agent", timeout=0: {
            "version": version,
            "target": "admin",
            "download": "/api/source/download?target=admin",
            "sha256": "b" * 64,
            "size": 10,
        },
    )


def test_admin_auto_update_disabled_does_not_apply(tmp_path, monkeypatch):
    tray, notes, applies = build_admin(
        tmp_path, monkeypatch, {"auto_update": False}
    )
    patch_admin_manifest(monkeypatch)

    ok, latest = tray.check_update(silent=True)

    assert ok is True and latest == REMOTE_VERSION
    assert applies == []
    assert tray.stop_event.is_set() is False
    assert tray.config["last_update_notice"] == REMOTE_VERSION
    assert any("发现新版本" in title for title, _ in notes)


def test_admin_auto_update_env_flag_does_not_apply(tmp_path, monkeypatch):
    tray, notes, applies = build_admin(tmp_path, monkeypatch, {"auto_update": True})
    monkeypatch.setenv("HCC_NO_AUTO_UPDATE", "1")
    patch_admin_manifest(monkeypatch)

    tray.check_update(silent=True)

    assert applies == []
    assert tray.stop_event.is_set() is False


def test_admin_auto_update_enabled_applies_and_exits(tmp_path, monkeypatch):
    tray, notes, applies = build_admin(tmp_path, monkeypatch, {"auto_update": True})
    monkeypatch.delenv("HCC_NO_AUTO_UPDATE", raising=False)
    patch_admin_manifest(monkeypatch)

    ok, latest = tray.check_update(silent=True)

    assert ok is True and latest == REMOTE_VERSION
    assert len(applies) == 1
    assert tray.stop_event.is_set() is True
    assert tray.icon.stop_calls == 1
    assert any("正在自动更新" in title for title, _ in notes)


def test_admin_no_new_version_does_not_apply(tmp_path, monkeypatch):
    tray, notes, applies = build_admin(tmp_path, monkeypatch, {"auto_update": True})
    patch_admin_manifest(monkeypatch, version=admin_module.VERSION)

    ok, latest = tray.check_update(silent=True)

    assert ok is False and latest == admin_module.VERSION
    assert applies == []


def test_admin_check_mode_never_triggers_update(monkeypatch):
    """`--check` 自检模式只做一次连通性检查，不得检查/应用更新。"""
    polled = []

    class DummyTray:
        def __init__(self):
            self.current_status = "服务在线"

        def poll_once(self, silent=True):
            polled.append(silent)

    monkeypatch.setattr(admin_module, "AdminTray", DummyTray)

    def forbidden_fetch(*args, **kwargs):
        raise AssertionError("--check 模式不得调用 fetch_manifest")

    monkeypatch.setattr(admin_module.updater, "fetch_manifest", forbidden_fetch)
    monkeypatch.setattr(sys, "argv", ["admin_tray.py", "--check"])

    assert admin_module.main() == 0
    assert polled == [True]


def test_admin_apply_update_failure_keeps_tray_usable(tmp_path, monkeypatch):
    tray, notes, _applies = build_admin(
        tmp_path, monkeypatch, {"auto_update": True}, patch_apply=False
    )
    # 使用真实 apply_update_now，只让底层 apply_update 抛错
    monkeypatch.setattr(
        admin_module.updater, "apply_update",
        lambda *a, **k: (_ for _ in ()).throw(updater.UpdateError("模拟下载失败")),
    )

    ok, message = tray.apply_update_now({"version": REMOTE_VERSION})

    assert ok is False and "模拟下载失败" in message
    assert tray.stop_event.is_set() is False
    assert any("自动更新失败" in title for title, _ in notes)


# ---------------------------------------------------------------- 版本号（契约 §0）
def test_all_versions_are_363(capsys, monkeypatch):
    from server.api import APP_VERSION

    assert APP_VERSION == "3.7.1"
    assert agent_module.VERSION == "3.7.1"
    assert admin_module.VERSION == "3.7.1"
    assert profile_store.DEFAULTS["托盘版本"] == "3.7.1"
    # updater 客户端代码未改（USER_AGENT 仍 3.3，不参与版本断言）
    assert updater.USER_AGENT.startswith("HCC-Updater/")

    import main as main_module

    monkeypatch.setattr(sys, "argv", ["main.py", "--version"])
    assert main_module.main() == 0
    assert "HCC Agent 3.7.1" in capsys.readouterr().out

