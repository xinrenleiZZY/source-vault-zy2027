# -*- coding: utf-8 -*-
"""读取设备（BIOS）序列号：优先 wmic，失败退回 PowerShell CIM。

设计要点：
- 模块导入阶段不做任何系统调用，非 Windows 环境（测试）可安全 import；
- 任何异常都吞掉并返回空字符串，序列号读取失败不能影响采集主流程。
"""
from __future__ import annotations

import os
import shutil
import subprocess

# 两条命令的超时（秒），契约要求 15 秒
WMIC_TIMEOUT = 15
CIM_TIMEOUT = 15

# BIOS 里常见的“没有序列号”占位值（统一转小写后比较）
_INVALID_VALUES = {
    "",
    "0",
    "none",
    "null",
    "n/a",
    "na",
    "unknown",
    "default",
    "default string",
    "to be filled by o.e.m.",
    "to be filled by o.e.m",
    "to be filled by oem",
    "to be filled by oem.",
    "to be filled by o.e.m. by oem",
    "o.e.m.",
    "oem",
    "not specified",
    "not applicable",
    "not available",
    "no asset tag",
    "invalid",
    "system serial number",
    "base board serial number",
    "chassis serial number",
    "no instance(s) available.",
}

# wmic 的表头行 / 错误行不算序列号
_HEADER_VALUES = ("serialnumber", "serial number", "序列号", "serialnumber=")


def _decode(raw: bytes) -> str:
    """把命令输出解码成文本：UTF-8 优先，其次 GBK（中文 Windows 控制台）。"""
    if not raw:
        return ""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _clean(value: str) -> str:
    """去掉引号/多余空白，统一成一行。"""
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    text = text.strip('"').strip("'").strip()
    return " ".join(text.split())


def _is_invalid(value: str) -> bool:
    """判断序列号是否为 BIOS 占位值/无效值。"""
    low = _clean(value).lower()
    if not low:
        return True
    if low in _INVALID_VALUES or low.rstrip(".") in _INVALID_VALUES:
        return True
    if "to be filled" in low:
        return True
    # 纯 0（如 0、00000000）视为无效
    if not low.replace("0", "").strip():
        return True
    # 明显是报错文本
    if low.startswith(("error", "无法", "拒绝", "警告")) or "not recognized" in low:
        return True
    if len(low) > 128:
        return True
    return False


def _parse(output: str) -> str:
    """从 wmic / PowerShell 输出里挑出第一行有效序列号。"""
    for line in (output or "").splitlines():
        value = _clean(line)
        if not value:
            continue
        low = value.lower()
        if low in _HEADER_VALUES or low.startswith(_HEADER_VALUES):
            continue
        # wmic /value 形式：SerialNumber=XXXX
        if low.startswith("serialnumber="):
            value = _clean(value.split("=", 1)[1])
            if not value:
                continue
        if _is_invalid(value):
            continue
        return value
    return ""


def _windows_kwargs(timeout: int) -> dict:
    """Windows 下隐藏控制台窗口；其他平台不传 creationflags。"""
    kwargs = {"capture_output": True, "timeout": timeout}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return kwargs


def _run(command: list[str], timeout: int) -> str:
    """执行命令并返回解码后的 stdout；失败返回空字符串。"""
    try:
        result = subprocess.run(command, **_windows_kwargs(timeout))
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return ""
    if result.returncode != 0:
        return ""
    return _decode(result.stdout or b"")


def _wmic_command() -> list[str]:
    return ["wmic", "bios", "get", "serialnumber"]


def _powershell() -> str:
    return shutil.which("powershell.exe") or shutil.which("powershell") or "powershell"


def _cim_command() -> list[str]:
    return [_powershell(), "-NoProfile", "-Command",
            "(Get-CimInstance Win32_BIOS).SerialNumber"]


def read_serial() -> str:
    """读取设备序列号：wmic 优先，PowerShell CIM 兜底，全程不抛异常。"""
    for command, timeout in (
        (_wmic_command(), WMIC_TIMEOUT),
        (_cim_command(), CIM_TIMEOUT),
    ):
        try:
            value = _parse(_run(command, timeout))
        except Exception:  # noqa: BLE001 - 序列号读取失败必须降级为空
            value = ""
        if value:
            return value
    return ""


if __name__ == "__main__":  # 手动排查用：python -m collector.serial_number
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    print(read_serial())
