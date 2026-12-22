"""进程存活判断（Windows 上没有 psutil 时的最小实现）。"""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes


def pid_alive(pid: int | str | None) -> bool:
    """判断进程是否存活。

    注意：Windows 上不能写 os.kill(pid, 0) —— 那会真的把进程杀掉。
    """
    try:
        n = int(pid)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    if n <= 0:
        return False
    if sys.platform == "win32":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        kernel32.OpenProcess.argtypes = [
            wintypes.DWORD, wintypes.BOOL, wintypes.DWORD,
        ]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.GetExitCodeProcess.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        handle = kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, n,
        )
        if not handle:
            return False
        try:
            exit_code = wintypes.DWORD()
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            # STILL_ACTIVE = 259。仅拿到可查询句柄还不够：失效 PID、
            # 复用 PID 和退出中的进程都必须返回 False。
            return bool(ok) and exit_code.value == 259
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(n, 0)
        return True
    except OSError:
        return False
