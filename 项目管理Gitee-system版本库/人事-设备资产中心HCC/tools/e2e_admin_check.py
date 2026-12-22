# -*- coding: utf-8 -*-
"""Compiled admin-tray smoke test against the local Docker service."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from collector.secure_store import protect  # noqa: E402

EXE = ROOT / "build" / "release" / "HCCAdminTray" / "HCCAdminTray.exe"
SOURCE_MODE = os.environ.get("HCC_ADMIN_E2E_SOURCE") == "1"
TEST_ROOT = ROOT / "build" / "admin-e2e"
CONFIG_DIR = TEST_ROOT / "HCCAdminTray"
PORTAL_ENV = (
    ROOT.parents[1]
    / "系统风格统一"
    / "应用门户系统"
    / "应用门户系统"
    / "saas_jx_system"
    / ".env"
)


def portal_env() -> dict[str, str]:
    values = {}
    for line in PORTAL_ENV.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def main():
    if not SOURCE_MODE and not EXE.is_file():
        raise SystemExit("Compiled admin tray missing. Run build_release.ps1 -SkipInstall")
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    portal = portal_env()
    (CONFIG_DIR / "config.json").write_text(json.dumps({
        "server": "http://127.0.0.1:7700",
        "web_url": "http://127.0.0.1:7700",
        "portal_api_url": portal.get("PORTAL_PUBLIC_BASE_URL", "http://192.168.40.194:6681"),
        "portal_username": "admin",
        "portal_password_enc": protect(portal.get("ADMIN_DEFAULT_PASSWORD", "")),
        "portal_token_enc": "",
        "poll_seconds": 10,
        "autostart": False,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    env = dict(os.environ)
    env["LOCALAPPDATA"] = str(TEST_ROOT)
    command = [sys.executable, str(ROOT / "admin_tray.py")] if SOURCE_MODE else [str(EXE)]
    process = subprocess.Popen(command + ["--check"], env=env)
    try:
        process.wait(timeout=20)
    except subprocess.TimeoutExpired:
        process.kill()
        raise RuntimeError("Admin tray check timed out") from None
    log_path = CONFIG_DIR / "admin-tray.log"
    if process.returncode != 0 or not log_path.is_file() or "刷新成功" not in log_path.read_text(
        encoding="utf-8", errors="replace"
    ):
        raise RuntimeError("Admin tray check failed; see %s" % log_path)
    tray = subprocess.Popen(command, env=env)
    try:
        time.sleep(5)
        if tray.poll() is not None:
            raise RuntimeError("Admin tray exited during window initialization")
    finally:
        tray.terminate()
        try:
            tray.wait(timeout=8)
        except subprocess.TimeoutExpired:
            tray.kill()
    print("Admin tray API polling and tray window verified.")


if __name__ == "__main__":
    main()
