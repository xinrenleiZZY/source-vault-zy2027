# -*- coding: utf-8 -*-
"""HCC 托盘自动更新真机演练（Lead 集成验证用）。

为避免误杀本机已安装的真实托盘，演练把发布包里的 HostCollector.exe 重命名为
HostCollectorDrill.exe（PyInstaller onedir 与 exe 名无关，仍可运行），
更新脚本也只会终止 HostCollectorDrill 进程。

流程：
1. 复制发布包 → 临时 artifacts 目录，包内 exe 改名 HostCollectorDrill.exe；
2. 解压到临时安装目录，写入“旧版标记” agent_seed.json + 应保留的 keepme.txt；
3. 起临时服务端（manifest 版本伪造成 9.9.9，包仍为本发布包），托盘以为有新版本；
4. 启动 HostCollectorDrill.exe（临时 APPDATA、独立单实例后缀），等待
   自动下载→SHA256 校验→退出→更新脚本覆盖安装目录→重启；
5. 校验 update.log、安装目录被覆盖（旧标记消失）、配置保留、新进程已重启；
6. 结束演练进程与临时服务端，清理临时目录。

用法：python tools/e2e_update_drill.py [--zip server/artifacts/HostCollector.zip]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PORT = 7798
EXE_NEW = "HostCollectorDrill.exe"
EXE_ORIGINAL = "HostCollector.exe"


def port_free(port: int) -> bool:
    sock = socket.socket()
    try:
        return sock.connect_ex(("127.0.0.1", port)) != 0
    finally:
        sock.close()


def wait_port(deadline: float) -> bool:
    while time.time() < deadline:
        if not port_free(PORT):
            return True
        time.sleep(0.3)
    return False


def build_drill_zip(source: Path, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / "HostCollector.zip"
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        for info in src.infolist():
            data = src.read(info.filename)
            name = info.filename
            if name == EXE_ORIGINAL:
                name = EXE_NEW
            out.writestr(name, data)
    return target


def fake_server(work: Path, artifacts: Path) -> subprocess.Popen:
    script = work / "fake_manifest_server.py"
    script.write_text(
        "import uvicorn\n"
        "import server.api as api\n"
        "api.APP_VERSION = '9.9.9'\n"
        "app = api.create_app()\n"
        "uvicorn.run(app, host='127.0.0.1', port=%d, log_level='warning')\n" % PORT,
        encoding="utf-8",
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    env["PYTHONIOENCODING"] = "utf-8"
    env["HCC_DATA_DIR"] = str(work / "server-data")
    env["HCC_ARTIFACT_DIR"] = str(artifacts)
    return subprocess.Popen(
        [sys.executable, str(script)], env=env, cwd=str(ROOT),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def drill_pids(install_dir: Path) -> list[int]:
    pattern = str(install_dir).replace("'", "''")
    command = (
        'powershell -NoProfile -Command "Get-CimInstance Win32_Process '
        "-Filter \\\"Name='%s'\\\" | Where-Object { $_.ExecutablePath -like '*%s*' } | "
        'Select-Object -ExpandProperty ProcessId"' % (EXE_NEW, pattern)
    )
    pids = []
    for item in os.popen(command).read().split():
        if item.strip().isdigit():
            pids.append(int(item))
    return pids


def kill_drill(install_dir: Path) -> None:
    for pid in drill_pids(install_dir):
        subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                       capture_output=True, timeout=20)


def read_log(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", default=str(ROOT / "server" / "artifacts" / "HostCollector.zip"))
    parser.add_argument("--timeout", type=int, default=240)
    args = parser.parse_args()

    source = Path(args.zip)
    if not source.is_file():
        print("FAIL: 发布包不存在：%s（先运行 build_release.ps1 -SkipInstall）" % source)
        return 2
    if not port_free(PORT):
        print("FAIL: 端口 %d 被占用，先停止临时实例" % PORT)
        return 2

    work = Path(tempfile.mkdtemp(prefix="hcc-update-drill-"))
    install = work / "install"
    appdata = work / "appdata"
    artifacts = work / "artifacts"
    install.mkdir(parents=True, exist_ok=True)
    (appdata / "HostCollector").mkdir(parents=True, exist_ok=True)
    server = None
    try:
        drill_zip = build_drill_zip(source, artifacts)
        with zipfile.ZipFile(drill_zip) as package:
            package.extractall(install)
        exe = install / EXE_NEW
        if not exe.is_file():
            print("FAIL: 演练包内没有 %s" % EXE_NEW)
            return 2

        # 旧版标记：更新后 agent_seed.json 应被注入服务器地址的新版覆盖
        (install / "agent_seed.json").write_text('{"marker": "OLD-VERSION"}', encoding="utf-8")
        (install / "keepme.txt").write_text("should survive update", encoding="utf-8")

        profile = {
            "服务器地址": "http://127.0.0.1:%d" % PORT,
            "兜底服务器地址": "http://127.0.0.1:%d" % (PORT + 1),
            "姓名": "升级演练",
            "部门": "IT部",
            "职务": "测试",
            "入职时间": "2025-01-01",
            "设备序列号": "DRILL-SN-001",
            "采集时间": "23:59",
            "自动采集": False,
            "暂停采集": True,
            "开机自启": False,
            "自动更新": True,
            "托盘版本": "3.2.0",
            "最后采集日期": time.strftime("%Y-%m-%d"),
            "上次状态": "等待首次采集",
            "上次记录": {},
        }
        (appdata / "HostCollector" / "profile.json").write_text(
            json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        log_path = appdata / "HostCollector" / "update.log"

        server = fake_server(work, artifacts)
        if not wait_port(time.time() + 30):
            print("FAIL: 伪造清单服务端未启动")
            return 2
        import urllib.request
        with urllib.request.urlopen(
            "http://127.0.0.1:%d/api/source/version?target=agent" % PORT, timeout=30
        ) as response:
            manifest = json.loads(response.read().decode("utf-8"))
        print("伪造清单:", json.dumps(manifest, ensure_ascii=False))

        env = dict(os.environ)
        env["APPDATA"] = str(appdata)
        env["HCC_AGENT_INSTANCE_SUFFIX"] = "-update-drill"
        env["HCC_NO_STARTUP_ROUTE"] = "1"   # 3.6.3+：演练跳过启动状态路由，直接走更新
        env.pop("HCC_NO_AUTO_UPDATE", None)
        proc = subprocess.Popen([str(exe)], env=env, cwd=str(install))
        pid_before = proc.pid

        deadline = time.time() + args.timeout
        done = False
        while time.time() < deadline:
            text = read_log(log_path)
            if "更新完成" in text or "更新失败，回退" in text:
                done = True
                break
            time.sleep(1)
        # 更新完成后立即停掉重启出来的托盘，避免 9.9.9 触发第二轮更新
        kill_drill(install)
        time.sleep(4)
        text = read_log(log_path)
        print("update.log:\n" + (text or "(空)"))
        pids = drill_pids(install)
        print("演练托盘进程:", pids, "初始 PID:", pid_before)

        seed_text = ""
        try:
            seed_text = (install / "agent_seed.json").read_text(encoding="utf-8")
        except OSError:
            pass
        checks = [
            ("update.log 有“开始更新”", "开始更新" in text),
            ("update.log 有“更新完成”", "更新完成" in text),
            ("安装目录已被覆盖（旧标记消失）", "OLD-VERSION" not in seed_text),
            ("配置/额外文件被保留", (install / "keepme.txt").is_file()),
        ]
        ok = True
        for name, passed in checks:
            print(("  OK  " if passed else "  FAIL") + "  " + name)
            ok = ok and passed
        if not done:
            print("FAIL: 等待更新完成超时（%ds）" % args.timeout)
            return 1
        if not ok:
            print("FAIL: 更新链路校验未全部通过")
            return 1
        print("\nDRILL PASSED")
        return 0
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.kill()
        kill_drill(install)
        time.sleep(1)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
