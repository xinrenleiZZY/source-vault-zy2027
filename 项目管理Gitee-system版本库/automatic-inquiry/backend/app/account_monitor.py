"""按浏览器账户启动和停止常驻消息监听。"""

from __future__ import annotations

import asyncio
import os
import shutil
import signal
import subprocess
import sys

from . import accounts, config
from .proc import pid_alive


def _paths(account: accounts.BrowserAccount) -> tuple:
    base = account.profile_dir / "monitor"
    base.mkdir(parents=True, exist_ok=True)
    return (
        base / "monitor.pid",
        base / "monitor.out.log",
        base / "monitor.err.log",
    )


def _pid(account: accounts.BrowserAccount) -> int | None:
    pid_file, _out, _err = _paths(account)
    try:
        return int(pid_file.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None


def _tail(path, count: int = 8) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[-count:]
    except OSError:
        return []


def _local_status(account: accounts.BrowserAccount) -> dict:
    pid = _pid(account)
    pid_file, out_log, err_log = _paths(account)
    # NO1 兼容旧版单账户监听：没有新的账户级 pid 时沿用原 monitor.pid。
    if (
        account.id == accounts.default_account_id()
        and not (pid and pid_alive(pid))
        and config.MONITOR_PID_FILE.exists()
    ):
        try:
            legacy_pid = int(
                config.MONITOR_PID_FILE.read_text(encoding="ascii").strip()
            )
        except (OSError, ValueError):
            legacy_pid = None
        if legacy_pid and pid_alive(legacy_pid):
            pid = legacy_pid
            pid_file = config.MONITOR_PID_FILE
            out_log = config.MONITOR_OUT_LOG
            err_log = config.MONITOR_ERR_LOG
    alive = bool(pid and pid_alive(pid))
    return {
        "ok": alive,
        "action": "status",
        "account_id": account.id,
        "pid": pid,
        "alive": alive,
        "pid_file": str(pid_file),
        "out_log": str(out_log),
        "err_log": str(err_log),
        "tail": _tail(out_log),
        "stderr_tail": [] if alive else _tail(err_log),
    }


def status(account: accounts.BrowserAccount) -> dict:
    current = _local_status(account)
    if current.get("alive"):
        return current
    # 同一 1688 账户只允许一个主监听。其他浏览器通道共享该监听结果，
    # 避免同一入站消息被多个 monitor 重复感知、重复入队。
    for owner in accounts.list_accounts():
        if owner.id == account.id or owner.username != account.username:
            continue
        shared = _local_status(owner)
        if shared.get("alive"):
            return {
                **current,
                "ok": True,
                "alive": True,
                "pid": shared.get("pid"),
                "pid_file": shared.get("pid_file"),
                "out_log": shared.get("out_log"),
                "err_log": shared.get("err_log"),
                "tail": shared.get("tail") or [],
                "shared_from": owner.id,
                "note": f"同一账号共享 {owner.name} 的主监听",
            }
    return current


async def get_status(account: accounts.BrowserAccount) -> dict:
    if config.HOST_AGENT_REMOTE:
        from .hostcontrol import host_agent
        return await host_agent.monitor_account_action(account.id, "status")
    return status(account)


async def start(
    account: accounts.BrowserAccount,
    interval_ms: int,
    refresh_min: int = 0,
) -> dict:
    if config.HOST_AGENT_REMOTE:
        from .hostcontrol import host_agent
        return await host_agent.monitor_account_action(
            account.id, "start",
            interval_ms=interval_ms,
            refresh_min=refresh_min,
        )
    if sys.platform != "win32":
        return {"ok": False, "error": "监听启停目前只支持 Windows"}
    current = status(account)
    if current["alive"]:
        return {
            **current,
            "note": (
                f"同一账号共享 {current.get('shared_from')} 的监听"
                if current.get("shared_from")
                else "already running, start skipped"
            ),
        }

    im_mjs = config.QIANNIU_DIR / "im.mjs"
    if not im_mjs.is_file():
        return {"ok": False, "error": f"找不到 {im_mjs}"}
    node = shutil.which(config.NODE_BIN) or config.NODE_BIN
    args = [node, str(im_mjs), "monitor", "--interval", str(int(interval_ms))]
    if int(refresh_min) > 0:
        args += ["--refresh-min", str(int(refresh_min))]
    env = {
        **os.environ,
        "CDP_BASE": account.cdp_base,
        "BROWSER_LOCK_FILE": str(account.lock_file),
        "IM_DB": str(account.im_db),
        "EVENT_LOG": str(account.event_log),
    }
    pid_file, out_log, err_log = _paths(account)
    flags = 0
    if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
        flags |= subprocess.CREATE_NEW_PROCESS_GROUP
    if hasattr(subprocess, "DETACHED_PROCESS"):
        flags |= subprocess.DETACHED_PROCESS
    try:
        with out_log.open("wb") as out, err_log.open("wb") as err:
            process = await asyncio.create_subprocess_exec(
                *args,
                cwd=str(config.QIANNIU_DIR),
                env=env,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                creationflags=flags,
            )
        pid_file.write_text(str(process.pid), encoding="ascii")
    except OSError as exc:
        return {"ok": False, "error": f"拉起监听失败：{exc}"}

    await asyncio.sleep(4)
    alive = pid_alive(process.pid)
    return {
        "ok": alive,
        "action": "start",
        "account_id": account.id,
        "pid": process.pid,
        "alive": alive,
        "pid_file": str(pid_file),
        "out_log": str(out_log),
        "err_log": str(err_log),
        "tail": _tail(out_log),
        "stderr_tail": [] if alive else _tail(err_log),
        "error": None if alive else "监听进程 4 秒内退出",
    }


async def stop(account: accounts.BrowserAccount) -> dict:
    if config.HOST_AGENT_REMOTE:
        from .hostcontrol import host_agent
        return await host_agent.monitor_account_action(account.id, "stop")
    current = status(account)
    if current.get("shared_from"):
        return {
            **current,
            "ok": True,
            "note": f"当前通道共享 {current['shared_from']} 的主监听，不停止共享监听",
        }
    pid = current.get("pid")
    if not pid or not current.get("alive"):
        try:
            _paths(account)[0].unlink(missing_ok=True)
        except OSError:
            pass
        return {**current, "ok": True, "note": "monitor is not running"}
    try:
        os.kill(int(pid), signal.SIGTERM)
    except OSError as exc:
        return {**current, "ok": False, "error": f"停止监听失败：{exc}"}
    for _ in range(25):
        if not pid_alive(int(pid)):
            break
        await asyncio.sleep(0.2)
    alive = pid_alive(int(pid))
    if not alive:
        try:
            account_pid, _out, _err = _paths(account)
            account_pid.unlink(missing_ok=True)
            if account.id == accounts.default_account_id():
                config.MONITOR_PID_FILE.unlink(missing_ok=True)
        except OSError:
            pass
    return {
        **status(account),
        "ok": not alive,
        "note": "monitor stopped" if not alive else "monitor still running",
    }

