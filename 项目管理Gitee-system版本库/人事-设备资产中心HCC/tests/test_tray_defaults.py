# -*- coding: utf-8 -*-
import json

import admin_tray
from collector import api_client, config, profile_store
from collector.agent import Agent


def test_agent_empty_config_falls_back_to_vm_server(tmp_path, monkeypatch):
    appdata = tmp_path / "roaming"
    profile_dir = appdata / "HostCollector"
    profile_dir.mkdir(parents=True)
    (profile_dir / "profile.json").write_text(
        json.dumps({"服务器地址": "", "姓名": "张三"}, ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setenv("APPDATA", str(appdata))
    assert config.app_dir() == str(profile_dir)
    loaded = profile_store.load()
    assert loaded["服务器地址"] == "http://192.168.0.193:7700"
    assert loaded["兜底服务器地址"] == "http://192.168.40.194:7700"


def test_admin_empty_config_falls_back_to_vm_addresses(tmp_path, monkeypatch):
    local = tmp_path / "local"
    config_dir = local / "HCCAdminTray"
    config_dir.mkdir(parents=True)
    (config_dir / "config.json").write_text(
        json.dumps({"server": "", "web_url": "", "portal_api_url": ""}),
        encoding="utf-8",
    )
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    loaded = admin_tray.load_config()
    assert loaded["server"] == "http://192.168.0.193:7700"
    assert loaded["server_fallback"] == "http://192.168.40.194:7700"
    assert loaded["web_url"] == "http://192.168.0.193:7700"
    assert loaded["web_url_fallback"] == "http://192.168.40.194:7700"
    assert loaded["portal_api_url"] == "http://192.168.40.194:6681"


def test_agent_uses_fallback_only_when_primary_is_unreachable(monkeypatch):
    agent = Agent.__new__(Agent)
    agent.profile = {}
    profile = {
        "服务器地址": "http://192.168.0.193:7700",
        "兜底服务器地址": "http://192.168.40.194:7700",
        "机器令牌": "",
        "注册令牌": "",
        "姓名": "测试",
        "部门": "IT部",
        "职务": "测试",
    }
    calls = []

    def register(server, _payload, _token, _register_token):
        calls.append(("register", server))
        if server.endswith(":7700") and "192.168.0.193" in server:
            raise api_client.ApiError("primary down", status=0)
        return {"agent_token": "fallback-token"}

    monkeypatch.setattr(api_client, "register", register)
    monkeypatch.setattr(api_client, "push", lambda server, _payload, _token: {
        "status": "ok", "采集日": "2026-11-05"
    })
    monkeypatch.setattr(profile_store, "save", lambda _profile: None)

    result = agent._publish(profile, {"机器指纹": "FP"})
    assert result["status"] == "ok"
    assert profile["当前服务器地址"] == "http://192.168.40.194:7700"
    assert [server for _, server in calls] == [
        "http://192.168.0.193:7700",
        "http://192.168.40.194:7700",
    ]


def test_admin_uses_fallback_when_primary_is_unreachable(monkeypatch):
    tray = admin_tray.AdminTray.__new__(admin_tray.AdminTray)
    tray.active_server = ""
    tray.config = {
        "server": "http://192.168.0.193:7700",
        "server_fallback": "http://192.168.40.194:7700",
    }

    def overview(server, _token):
        if "192.168.0.193" in server:
            raise api_client.ApiError("primary down", status=0)
        return {"total": 1}

    monkeypatch.setattr(api_client, "overview", overview)
    assert tray.fetch_overview("token")["total"] == 1
    assert tray.active_server == "http://192.168.40.194:7700"
