# -*- coding: utf-8 -*-
"""Compiled-agent smoke test against the local Docker service."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from collector import api_client  # noqa: E402

EXE = ROOT / "build" / "release" / "HostCollector" / "HostCollector.exe"
TEST_ROOT = ROOT / "build" / "agent-e2e"
PROFILE_DIR = TEST_ROOT / "HostCollector"
SERVER = "http://127.0.0.1:7700"
PORTAL_ENV = (
    ROOT.parents[1]
    / "系统风格统一"
    / "应用门户系统"
    / "应用门户系统"
    / "saas_jx_system"
    / ".env"
)


def admin_token() -> str:
    values = {}
    for line in PORTAL_ENV.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    login = api_client.portal_login(
        "http://192.168.40.194:6681",
        "admin",
        values.get("ADMIN_DEFAULT_PASSWORD", ""),
    )
    return login["access_token"]


def api(path: str, token: str):
    request = urllib.request.Request(
        SERVER + path, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def main():
    if not EXE.is_file():
        raise SystemExit("Compiled agent missing. Run build_release.ps1 -SkipInstall")
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    profile = {
        "姓名": "联调测试",
        "部门": "IT信息技术部门",
        "职务": "桌面运维",
        "入职时间": "2025-01-01",
        "设备序列号": "",
        "服务器地址": SERVER,
        "注册令牌": "",
        "机器令牌": "",
        "采集时间": "09:30",
        "自动采集": True,
        "暂停采集": False,
        "开机自启": False,
        "托盘版本": "3.1.0",
        "上次记录": {},
        "上次状态": "等待首次采集",
    }
    (PROFILE_DIR / "profile.json").write_text(
        json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    env = dict(os.environ)
    env["APPDATA"] = str(TEST_ROOT)
    env["HCC_AGENT_INSTANCE_SUFFIX"] = "-e2e"
    process = subprocess.Popen([str(EXE)], env=env)
    try:
        deadline = time.time() + 35
        result = None
        while time.time() < deadline:
            time.sleep(4)
            token = admin_token()
            machines = api("/api/machines", token).get("items", [])
            match = [m for m in machines if m.get("employee_name") == "联调测试"]
            if match and match[0].get("last_push_at"):
                result = match[0]
                break
        if not result:
            raise RuntimeError("Compiled agent did not appear in the dashboard within 35 seconds")
        if process.poll() is not None:
            raise RuntimeError("Compiled agent exited during tray initialization")
        config = result.get("config") or {}
        print(json.dumps({
            "hostname": result.get("hostname"),
            "employee": result.get("employee_name"),
            "department": result.get("department"),
            "ip": result.get("last_ip"),
            "cpu": config.get("处理器"),
            "memory": config.get("内存"),
            "disk": config.get("磁盘1"),
            "source": config.get("采集源"),
            "tray_alive": True,
        }, ensure_ascii=False, indent=2))
    finally:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()


if __name__ == "__main__":
    main()
