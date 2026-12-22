# -*- coding: utf-8 -*-
"""领星浏览器（谷歌 16600）保障统一入口

在任何「登录/打开领星」前调用 ensure_lx_browser_ready()，确保 16600 端口上存在
可用的 Chrome 调试浏览器，并完成多用户登录态管理（自动登录 + 捕获 auth-token /
company_id / uid + 保存到 data/output_2/lingxing_login_state.json +
刷新 .env 的 AK_FULL_COOKIE）。

3 阶段判定逻辑：
    [1] 启动前清场：kill_process_on_port(16600)
                  + kill_processes_using_profile(~/.chrome-with-login)
                 ▼
    [2] start_chrome(16600, profile=~/.chrome-with-login) → wait_debug_port(16600)
                 ▼
    [3] auto_login_lx() 多用户登录态管理（自动登录 + 捕获 + 保存 + 刷新 .env）

清场策略（用户决策）：启动前无条件清掉 16600 端口占用 + 占用目标 profile 的 Chrome 进程。
原因：Chrome 单例机制下，同一 user-data-dir 只允许一个实例；若已有实例占着该目录（无论
是否监听调试端口），新进程会先短暂监听端口、再把 URL 转交旧实例并自退，表现为
「端口闪现 2~3 秒即消失」→ connect_over_cdp 随即 ECONNREFUSED。

使用：
    from login_logic.lingxing_api.browser_guard import ensure_lx_browser_ready
    state = ensure_lx_browser_ready(16600)
    # 异步环境：await asyncio.to_thread(ensure_lx_browser_ready, 16600)
"""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

# 项目根目录（login_logic/lingxing_api/ 上溯三级），确保 `from scripts.chrome_cdp import ...` 可导入
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from scripts.chrome_cdp import (
    port_in_use,
    is_chrome_debug_port,
    start_chrome,
    wait_debug_port,
    PROFILE_DIR as LX_PROFILE_DIR,
)
from .constants import HOME_URL

LX_CDP_PORT = 16600
LX_CDP_URL = f"http://127.0.0.1:{LX_CDP_PORT}"


def kill_process_on_port(port: int) -> list[int]:
    """强制杀掉占用指定端口的所有进程。

    由 ensure_lx_browser_ready() 在启动浏览器前无条件调用，释放端口（含残留的
    Chrome 调试实例），确保以干净环境重新启动。
    优先使用 psutil，不可用时回退 netstat + taskkill（Windows）。

    Returns:
        被关闭的 PID 列表
    """
    pids = _pids_on_port(port)
    for pid in pids:
        _kill_pid(pid)
    print(f"[领星保障] 已结束占用端口 {port} 的进程: PID {pids}")
    return pids


def _pids_on_port(port: int) -> list[int]:
    """列出占用指定端口的 PID 列表"""
    try:
        import psutil
        pids = set()
        for conn in psutil.net_connections(kind="inet"):
            try:
                if conn.laddr and conn.laddr.port == port and conn.pid:
                    pids.add(int(conn.pid))
            except Exception:
                continue
        if pids:
            return sorted(pids)
    except Exception:
        pass
    return _pids_on_port_netstat(port)


def _pids_on_port_netstat(port: int) -> list[int]:
    """用 netstat -ano 回退解析占用端口的 PID（Windows）"""
    pids = set()
    try:
        out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return []
    for line in out.splitlines():
        parts = line.split()
        # TCP 行的形如: TCP  0.0.0.0:18800  0.0.0.0:0  LISTENING  12345
        if len(parts) < 5 or parts[0].upper() != "TCP":
            continue
        local = parts[1]
        if local.endswith(f":{port}") and parts[-1].isdigit():
            pids.add(int(parts[-1]))
    return sorted(pids)


def _kill_pid(pid: int) -> None:
    """结束单个 PID（优先 psutil，回退 taskkill）"""
    try:
        import psutil
        psutil.Process(pid).kill()
        return
    except Exception:
        pass
    try:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                       capture_output=True, text=True, timeout=10)
    except Exception:
        pass


# 浏览器进程名关键字（启动脚本在找不到 Chrome 时会回退 Edge，故一并匹配）
_BROWSER_NAMES = ("chrome", "msedge", "chromium")


def _is_browser_name(name) -> bool:
    n = (str(name) if name else "").lower()
    return any(b in n for b in _BROWSER_NAMES)


def _profile_match_tokens(profile_dir: Path) -> list[str]:
    """匹配用关键字：全路径 + 目录名，兼容相对路径/大小写/正反斜杠等不同写法"""
    return [str(profile_dir).lower(), profile_dir.name.lower()]


def _cmdline_matches(cmdline, tokens: list[str]) -> bool:
    joined = " ".join(str(a) for a in cmdline).lower().replace("/", "\\")
    return any(t in joined for t in tokens)


def _wait_port_release(port: int, timeout: int = 10) -> bool:
    """等待端口从占用状态释放（强杀后有短暂延迟）"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not port_in_use(port):
            return True
        time.sleep(0.5)
    return False


def kill_processes_using_profile(profile_dir: Path) -> list[int]:
    """强制结束所有以指定目录为 --user-data-dir 的 Chrome 进程。

    Chrome 单例机制：同一 user-data-dir 只允许一个实例。若已有实例（无论是否监听
    调试端口）占着该目录，新启动的进程会先短暂监听端口，再把 URL 转发给旧实例并
    自行退出 → 「端口闪现即消失」。故启动前必须先清掉这些进程。

    Returns:
        被结束的 PID 列表
    """
    pids = _chrome_pids_using_profile(profile_dir)
    for pid in pids:
        _kill_pid(pid)
    if pids:
        print(f"[领星保障] 已结束占用 profile 的 Chrome 进程: PID {pids}")
        _wait_pids_exit(pids, timeout=5)  # 等进程真正退出，释放 profile 句柄
    return pids


def _chrome_pids_using_profile(profile_dir: Path) -> list[int]:
    """列出以该目录为用户目录的浏览器进程 PID（优先 psutil，回退 PowerShell）"""
    tokens = _profile_match_tokens(profile_dir)
    try:
        import psutil
        pids: list[int] = []
        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                if not _is_browser_name(proc.info.get("name")):
                    continue
                if _cmdline_matches(proc.info.get("cmdline") or [], tokens):
                    pids.append(int(proc.info["pid"]))
            except Exception:
                continue
        return pids
    except Exception:
        pass
    return _chrome_pids_using_profile_win(profile_dir)


def _chrome_pids_using_profile_win(profile_dir: Path) -> list[int]:
    """无 psutil 时的回退（Windows）：用 PowerShell 枚举命令行含该 profile 的浏览器进程。

    requirements.txt 中 psutil 是可选依赖，运行机可能未安装，故必须有此回退，
    否则「清场」会因缺 psutil 静默失效。
    """
    tokens = _profile_match_tokens(profile_dir)
    script = (
        "Get-CimInstance Win32_Process -Filter "
        "\"Name='chrome.exe' OR Name='msedge.exe' OR Name='chromium.exe'\" | "
        "ForEach-Object { \"$($_.ProcessId)|$($_.CommandLine)\" }"
    )
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=20,
        ).stdout
    except Exception:
        return []
    pids: list[int] = []
    for line in out.splitlines():
        pid_str, sep, cmdline = line.partition("|")
        if sep and pid_str.strip().isdigit() and _cmdline_matches([cmdline], tokens):
            pids.append(int(pid_str.strip()))
    return pids


def _wait_pids_exit(pids: list[int], timeout: int = 5) -> None:
    """等待进程退出（优先 psutil，回退 sleep）"""
    try:
        import psutil
        psutil.wait_procs([psutil.Process(p) for p in pids], timeout=timeout)
    except Exception:
        time.sleep(1)


def _clean_profile_locks(profile_dir: Path) -> None:
    """清理 profile 目录下的单例锁文件（Singleton*，主要存在于 macOS/Linux，Windows 上一般无）"""
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        p = profile_dir / name
        try:
            if p.exists() or p.is_symlink():
                p.unlink()
        except Exception:
            pass


def _start_lx_browser(port: int, profile_dir: Path = None, startup_url: str = "") -> subprocess.Popen:
    """启动 16600 领星调试浏览器（profile 统一 ~/.chrome-with-login）"""
    profile_dir = profile_dir or LX_PROFILE_DIR
    urls = [startup_url] if startup_url else [HOME_URL]
    print(f"[领星保障] 启动 Chrome: 端口={port} profile={profile_dir} url={urls[0]}")
    return start_chrome(port, profile_dir=profile_dir, urls=urls)


def _login_and_capture(cdp_port: int, username: str, password: str,
                       save_path: Path = None, update_env: bool = True) -> dict:
    """登录态管理：CDP 接入 → 自动登录（必要时） + 捕获 auth-token 等 + 保存 + 刷新 .env"""
    from .auto_login import auto_login_lx
    return auto_login_lx(
        f"http://127.0.0.1:{cdp_port}",
        username, password,
        save_path=save_path,
        update_env=update_env,
    )


def ensure_lx_browser_ready(
    cdp_port: int = LX_CDP_PORT,
    *,
    profile_dir: Path = None,
    startup_url: str = "",
    username: str = "",
    password: str = "",
    save_path: Path = None,
    update_env: bool = True,
) -> dict:
    """统一保障入口：确保 16600 领星浏览器在线 + 完成多用户登录态管理。

    Args:
        cdp_port: 领星浏览器 CDP 调试端口（固定 16600）
        profile_dir: 浏览器用户目录，默认 ~/.chrome-with-login（LX_PROFILE_DIR 可覆盖）
        startup_url: 启动时打开的领星页面，默认领星首页
        username/password: 领星账号密码，空则用 LingxingConfig 默认值
        save_path: 登录态保存路径，默认 data/output_2/lingxing_login_state.json
        update_env: 是否用新 cookie 刷新 .env 的 AK_FULL_COOKIE

    Returns:
        登录态 dict（含 token/company_id/uid/cookie_string 等）

    Raises:
        RuntimeError: 端口被占用无法释放、启动超时或登录未捕获到登录态
    """
    print(f"\n===== [领星浏览器保障] 端口 {cdp_port} =====")
    profile_dir = profile_dir or LX_PROFILE_DIR

    # [1] 启动前清场：先结束占用该 profile 的 Chrome（单例会导致新实例自退），再释放端口
    kill_processes_using_profile(profile_dir)
    if port_in_use(cdp_port):
        print(f"[领星保障] 端口 {cdp_port} 已被占用，启动前强制结束占用进程")
        kill_process_on_port(cdp_port)
        if not _wait_port_release(cdp_port, timeout=10):
            raise RuntimeError(f"端口 {cdp_port} 被占用且强杀后未释放，请手动处理占用进程")
    _clean_profile_locks(profile_dir)

    # [2] 启动 + 等待调试端口就绪
    _start_lx_browser(cdp_port, profile_dir, startup_url)
    if not wait_debug_port(cdp_port, timeout=30):
        raise RuntimeError(
            f"等待端口 {cdp_port} 调试服务就绪超时，请手动运行 启动浏览器调试.bat 后重试")

    # [3] 多用户登录态管理
    return _login_and_capture(cdp_port, username, password, save_path, update_env)


def port_online(cdp_port: int = LX_CDP_PORT) -> bool:
    """便捷探测：16600 是否已在线的 Chrome 调试服务"""
    return is_chrome_debug_port(cdp_port)
