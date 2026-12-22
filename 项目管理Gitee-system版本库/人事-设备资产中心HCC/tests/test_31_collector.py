# -*- coding: utf-8 -*-
"""HCC 3.1 员工端（collector）验收测试。

覆盖契约第 5 节：
- collector.serial_number.read_serial()：wmic 优先、失败走 PowerShell CIM 兜底、
  过滤 BIOS 占位值/无效值，任何异常都不抛出（subprocess 全部 monkeypatch，不真调 wmic；
  也不要求测试机存在 wmic / powershell）；
- profile_store.DEFAULTS 新增 3.1 默认键与版本号；
- Agent 收到 409（设备已回收）时清空姓名/部门/职务/入职时间、暂停采集、清空 outbox 旧快照，
  保留服务器地址与机器令牌（不创建 Tk 窗口，profile_store/config 走临时目录）。
"""
import json
import types

from collector import agent as agent_module
from collector import api_client, profile_store, serial_number

RECYCLED_DETAIL = "设备已回收，请重新填写人员信息"


def completed(stdout: bytes = b"", returncode: int = 0):
    return types.SimpleNamespace(returncode=returncode, stdout=stdout)


class ImmediateThread:
    """把后台线程改成同步执行，保证测试断言确定（正常运行时是 daemon 线程）。"""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target = target
        self._args = args
        self._kwargs = kwargs or {}

    def start(self):
        if self._target:
            self._target(*self._args, **self._kwargs)


# ---------------------------------------------------------------- 设备序列号
def test_read_serial_falls_back_to_cim_when_wmic_fails(monkeypatch):
    """wmic 抛异常时走 PowerShell CIM 兜底，并带上契约要求的超时。"""
    calls = []

    def fake_run(command, **kwargs):
        calls.append((list(command), kwargs))
        if command[0] == "wmic":
            raise OSError("wmic 不存在")
        return completed(b"PF3XY9Z\r\n")

    monkeypatch.setattr(serial_number.subprocess, "run", fake_run)

    assert serial_number.read_serial() == "PF3XY9Z"
    assert len(calls) == 2
    wmic_command, wmic_kwargs = calls[0]
    cim_command, cim_kwargs = calls[1]
    assert wmic_command[:3] == ["wmic", "bios", "get"]
    assert "Get-CimInstance Win32_BIOS" in cim_command[-1]
    assert "-NoProfile" in cim_command
    assert wmic_kwargs["timeout"] == 15
    assert cim_kwargs["timeout"] == 15
    assert wmic_kwargs["capture_output"] is True


def test_read_serial_filters_bios_placeholder_values(monkeypatch):
    """wmic 与 CIM 都只给出 BIOS 占位值时，返回空字符串而不是脏数据。"""

    def fake_run(command, **kwargs):
        if command[0] == "wmic":
            return completed(b"SerialNumber  \r\nTo be filled by O.E.M.\r\n")
        return completed(b"Default string\r\n")

    monkeypatch.setattr(serial_number.subprocess, "run", fake_run)
    assert serial_number.read_serial() == ""


def test_read_serial_prefers_wmic_when_it_succeeds(monkeypatch):
    """wmic 能读到时只调用一次，并去掉 BOM/空白。"""
    calls = []

    def fake_run(command, **kwargs):
        calls.append(list(command))
        return completed("\ufeff  SN-ABC-123  \r\n".encode("utf-8"))

    monkeypatch.setattr(serial_number.subprocess, "run", fake_run)

    assert serial_number.read_serial() == "SN-ABC-123"
    assert len(calls) == 1
    assert calls[0][0] == "wmic"


def test_read_serial_never_raises(monkeypatch):
    """两条命令都失败时返回空字符串，不影响采集主流程。"""

    def fake_run(command, **kwargs):
        raise serial_number.subprocess.SubprocessError("执行失败")

    monkeypatch.setattr(serial_number.subprocess, "run", fake_run)
    assert serial_number.read_serial() == ""


# ---------------------------------------------------------------- 本地资料默认值
def test_profile_defaults_include_31_keys(tmp_path, monkeypatch):
    for key in ("入职时间", "设备序列号", "归还申请时间", "归还类型", "归还状态"):
        assert key in profile_store.DEFAULTS
    assert profile_store.DEFAULTS["托盘版本"] == "3.7.1"
    assert profile_store.DEFAULTS["入职时间"] == ""
    assert profile_store.DEFAULTS["设备序列号"] == ""
    assert profile_store.DEFAULTS["归还状态"] == ""

    # 磁盘上没有 profile.json 时，load() 也必须补全这些键
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    loaded = profile_store.load()
    for key in ("入职时间", "设备序列号", "归还申请时间", "归还类型", "归还状态"):
        assert key in loaded
    assert loaded["托盘版本"] == "3.7.1"
    assert loaded["暂停采集"] is False


def test_normalize_onboard_date_formats():
    """入职时间兼容 2026-11-16 / 2026/11/16 / 2026.11.16 / 2026年11月16日。"""
    assert profile_store.normalize_date("2026-11-16") == "2026-11-16"
    assert profile_store.normalize_date("2026/11/16") == "2026-11-16"
    assert profile_store.normalize_date("2026.11.16") == "2026-11-16"
    assert profile_store.normalize_date("2026年11月16日") == "2026-11-16"
    assert profile_store.normalize_date("2026-1-6") == "2026-01-06"
    assert profile_store.normalize_date("2026-02-30") == ""
    assert profile_store.normalize_date("") == ""
    assert profile_store.normalize_date("不是日期") == ""


# ---------------------------------------------------------------- 409 回收处理
def test_agent_409_clears_person_pauses_collection_and_outbox(tmp_path, monkeypatch):
    """正常「已绑定」状态下心跳收到 409：清空人员四字段、暂停采集、清空 outbox 快照、保留地址与令牌。"""
    appdata = tmp_path / "roaming"
    profile_dir = appdata / "HostCollector"
    outbox = profile_dir / "outbox"
    outbox.mkdir(parents=True)
    old_snapshot = outbox / "snapshot_20261116_093000_000001.json"
    old_snapshot.write_text(
        json.dumps({"kind": "snapshot", "payload": {"机器指纹": "FP-C-409"}},
                   ensure_ascii=False),
        encoding="utf-8",
    )
    keep_file = outbox / "return_request_20261116_100000_000001.json"
    keep_file.write_text("{}", encoding="utf-8")

    profile = dict(profile_store.DEFAULTS)
    profile.update({
        "服务器地址": "http://192.168.0.193:7700",
        "机器令牌": "token-409",
        "机器指纹": "FP-C-409",
        "计算机名": "PC-C-409",
        "姓名": "张三",
        "部门": "开发部",
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
        "设备序列号": "SN-C-409",
        "绑定状态": "已绑定",   # 正常在线态：服务端事后被管理员解绑
        "暂停采集": False,
        "归还状态": "待验收",
        "归还类型": "离职设备归还",
        "归还申请时间": "2026-11-16 09:00:00",
    })
    (profile_dir / "profile.json").write_text(
        json.dumps(profile, ensure_ascii=False), encoding="utf-8"
    )
    monkeypatch.setenv("APPDATA", str(appdata))

    # 不弹 Tk/pystray：把界面相关方法换成空实现，只验证状态处理
    monkeypatch.setattr(agent_module.Agent, "_refresh_icon", lambda self: None)
    monkeypatch.setattr(agent_module.Agent, "notify", lambda self, *a, **k: None)
    opened = []
    monkeypatch.setattr(
        agent_module.Agent, "edit_profile",
        lambda self, *a, **k: opened.append(True),
    )

    def fake_heartbeat(server, payload, token):
        raise api_client.ApiError("HTTP 409", status=409, detail=RECYCLED_DETAIL)

    monkeypatch.setattr(api_client, "heartbeat", fake_heartbeat)

    agent = agent_module.Agent.__new__(agent_module.Agent)
    agent.profile = profile_store.load()
    agent.recycled_this_run = False

    success, message = agent.heartbeat()
    assert success is False
    assert message == RECYCLED_DETAIL

    saved = profile_store.load()
    for key in ("姓名", "部门", "职务", "入职时间"):
        assert saved[key] == "", key
    assert saved["暂停采集"] is True
    assert saved["绑定状态"] == "设备回收"
    assert saved["归还申请时间"] == ""
    assert saved["归还类型"] == ""
    assert saved["归还状态"] == ""
    # 保留服务器地址与令牌，员工可重新填资料后继续用原令牌注册
    assert saved["服务器地址"] == "http://192.168.0.193:7700"
    assert saved["机器令牌"] == "token-409"

    # 旧员工快照被清空，非快照文件不受影响
    assert not old_snapshot.exists()
    assert keep_file.exists()


def test_agent_409_triggers_profile_dialog_once_per_process(tmp_path, monkeypatch):
    """重复收到 409 时只弹一次资料框（避免无限弹窗），但每次都会保持清空/暂停状态。"""
    appdata = tmp_path / "roaming"
    profile_dir = appdata / "HostCollector"
    (profile_dir / "outbox").mkdir(parents=True)
    profile = dict(profile_store.DEFAULTS)
    profile.update({
        "服务器地址": "http://192.168.0.193:7700",
        "机器令牌": "token-409",
        "机器指纹": "FP-C-409",
        "计算机名": "PC-C-409",
        "姓名": "张三",
        "部门": "开发部",
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
    })
    (profile_dir / "profile.json").write_text(
        json.dumps(profile, ensure_ascii=False), encoding="utf-8"
    )
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setattr(agent_module.Agent, "_refresh_icon", lambda self: None)
    monkeypatch.setattr(agent_module.Agent, "notify", lambda self, *a, **k: None)
    opened = []
    monkeypatch.setattr(
        agent_module.Agent, "edit_profile",
        lambda self, *a, **k: opened.append(True),
    )

    # 让资料框线程同步执行，断言才确定（正常运行时是后台线程）
    monkeypatch.setattr(agent_module.threading, "Thread", ImmediateThread)

    agent = agent_module.Agent.__new__(agent_module.Agent)
    agent.profile = profile_store.load()
    agent.recycled_this_run = False
    agent._handle_recycled()
    agent._handle_recycled()

    assert len(opened) == 1  # 每次进程只弹一次资料框
    saved = profile_store.load()
    assert saved["姓名"] == ""
    assert saved["暂停采集"] is True
    assert saved["绑定状态"] == "设备回收"


def test_recycled_device_can_register_again_after_refill(tmp_path, monkeypatch):
    """回收后员工重新填写资料并保存：跳过采集前心跳探测，register 重绑成功且不再清空资料。

    回归 Lead 分派的 P0 缺陷（collector/agent.py _probe_binding_before_collect）：
    本地处于回收重登态时直接 register 重绑，心跳探测只在正常启动/日常保留。
    """
    appdata = tmp_path / "roaming"
    profile_dir = appdata / "HostCollector"
    (profile_dir / "outbox").mkdir(parents=True)
    profile = dict(profile_store.DEFAULTS)
    profile.update({
        "服务器地址": "http://192.168.0.193:7700",
        "机器令牌": "old-token",
        "机器指纹": "FP-C-REBIND",
        "计算机名": "PC-C-REBIND",
        # 用户刚在资料框里重新填写完并保存（保存后 暂停采集=False、绑定状态仍是设备回收）
        "姓名": "李四",
        "部门": "财务部",
        "职务": "会计",
        "入职时间": "2025-01-02",
        "绑定状态": "设备回收",
        "归还类型": "离职设备归还",
        "归还状态": "待验收",
        "暂停采集": False,
    })
    (profile_dir / "profile.json").write_text(
        json.dumps(profile, ensure_ascii=False), encoding="utf-8"
    )
    monkeypatch.setenv("APPDATA", str(appdata))

    calls = {"register": 0, "push": 0, "collect": 0, "heartbeat": 0}
    opened = []

    def fake_register(server, payload, agent_token="", register_token=""):
        calls["register"] += 1
        return {"agent_token": "old-token", "绑定状态": "已绑定"}

    def fake_push(server, payload, token):
        calls["push"] += 1
        return {"status": "ok", "采集日": "2026-11-16", "绑定状态": "已绑定"}

    def fake_heartbeat(server, payload, token):
        calls["heartbeat"] += 1
        raise api_client.ApiError("HTTP 409", status=409, detail=RECYCLED_DETAIL)

    def fake_collect():
        calls["collect"] += 1
        return ({
            "机器指纹": "FP-C-REBIND", "计算机名": "PC-C-REBIND",
            "采集时间": "2026-11-16 09:30:00", "设备序列号": "SN-REBIND",
        }, {"seconds": 1})

    monkeypatch.setattr(agent_module.api_client, "register", fake_register)
    monkeypatch.setattr(agent_module.api_client, "push", fake_push)
    monkeypatch.setattr(agent_module.api_client, "heartbeat", fake_heartbeat)
    monkeypatch.setattr(agent_module.native_collect, "collect", fake_collect)
    monkeypatch.setattr(agent_module.Agent, "_refresh_icon", lambda self: None)
    monkeypatch.setattr(agent_module.Agent, "notify", lambda self, *a, **k: None)
    monkeypatch.setattr(
        agent_module.Agent, "edit_profile",
        lambda self, *a, **k: opened.append(True),
    )
    monkeypatch.setattr(agent_module.threading, "Thread", ImmediateThread)

    agent = agent_module.Agent.__new__(agent_module.Agent)
    agent.profile = profile_store.load()
    agent.recycled_this_run = True  # 同一进程内已弹过资料框

    ok_flag, _note = agent.collect_now(background=True)

    assert ok_flag is True
    assert calls["heartbeat"] == 0, "回收重登态应跳过采集前心跳探测"
    assert calls["register"] == 1, "重新填写资料后应调用 register 重新绑定"
    assert calls["push"] == 1
    assert calls["collect"] == 1
    assert not opened, "重绑成功不应再弹资料框"
    saved = profile_store.load()
    assert saved["姓名"] == "李四", "重新登录后的资料不能再被 409 清空"
    assert saved["部门"] == "财务部"
    assert saved["入职时间"] == "2025-01-02"
    assert saved["绑定状态"] == "已绑定"
    assert saved["暂停采集"] is False
    assert saved["归还状态"] == ""
    assert saved["归还类型"] == ""


def test_normal_binding_state_still_probes_and_handles_recycle(tmp_path, monkeypatch):
    """正常「本地已绑定、服务端已解绑」：采集前心跳探测保留，409 后清空人员+暂停+弹资料框。"""
    appdata = tmp_path / "roaming"
    profile_dir = appdata / "HostCollector"
    (profile_dir / "outbox").mkdir(parents=True)
    profile = dict(profile_store.DEFAULTS)
    profile.update({
        "服务器地址": "http://192.168.0.193:7700",
        "机器令牌": "normal-token",
        "机器指纹": "FP-C-NORMAL",
        "计算机名": "PC-C-NORMAL",
        "姓名": "张三",
        "部门": "开发部",
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
        "设备序列号": "SN-NORMAL",
        "绑定状态": "已绑定",   # 本地仍显示正常绑定，服务端已被管理员解绑
        "暂停采集": False,
    })
    (profile_dir / "profile.json").write_text(
        json.dumps(profile, ensure_ascii=False), encoding="utf-8"
    )
    monkeypatch.setenv("APPDATA", str(appdata))

    calls = {"register": 0, "push": 0, "collect": 0, "heartbeat": 0}
    opened = []

    def fake_register(server, payload, agent_token="", register_token=""):
        calls["register"] += 1
        return {"agent_token": "normal-token", "绑定状态": "已绑定"}

    def fake_push(server, payload, token):
        calls["push"] += 1
        return {"status": "ok", "采集日": "2026-11-16", "绑定状态": "已绑定"}

    def fake_heartbeat(server, payload, token):
        calls["heartbeat"] += 1
        raise api_client.ApiError("HTTP 409", status=409, detail=RECYCLED_DETAIL)

    def fake_collect():
        calls["collect"] += 1
        return ({"机器指纹": "FP-C-NORMAL"}, {"seconds": 1})

    monkeypatch.setattr(agent_module.api_client, "register", fake_register)
    monkeypatch.setattr(agent_module.api_client, "push", fake_push)
    monkeypatch.setattr(agent_module.api_client, "heartbeat", fake_heartbeat)
    monkeypatch.setattr(agent_module.native_collect, "collect", fake_collect)
    monkeypatch.setattr(agent_module.Agent, "_refresh_icon", lambda self: None)
    monkeypatch.setattr(agent_module.Agent, "notify", lambda self, *a, **k: None)
    monkeypatch.setattr(
        agent_module.Agent, "edit_profile",
        lambda self, *a, **k: opened.append(True),
    )
    monkeypatch.setattr(agent_module.threading, "Thread", ImmediateThread)

    agent = agent_module.Agent.__new__(agent_module.Agent)
    agent.profile = profile_store.load()
    agent.recycled_this_run = False

    ok_flag, note = agent.collect_now(background=True)

    assert ok_flag is False
    assert note == RECYCLED_DETAIL
    assert calls["heartbeat"] == 1, "正常态必须先心跳探测，不能跳过"
    assert calls["register"] == 0 and calls["push"] == 0 and calls["collect"] == 0
    saved = profile_store.load()
    assert saved["姓名"] == ""
    assert saved["部门"] == ""
    assert saved["职务"] == ""
    assert saved["入职时间"] == ""
    assert saved["暂停采集"] is True
    assert saved["绑定状态"] == "设备回收"
    assert saved["上次状态"] == agent_module.RECYCLED_STATUS
    assert len(opened) == 1, "首次发现回收应弹资料框要求重新登录"



