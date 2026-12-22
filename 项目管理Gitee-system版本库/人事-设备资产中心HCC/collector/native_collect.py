# -*- coding: utf-8 -*-
"""Windows 原生硬件采集：CIM/SMBIOS -> HCC schema 2。无 AIDA64 依赖。"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
from typing import Any

from . import serial_number
from .normalize import BRAND_MAP, _brand, norm_board, norm_cpu, norm_disk, norm_gpu, norm_os


def read_serial() -> str:
    """设备序列号（转发到 serial_number.read_serial，便于单独替换/测试）。"""
    return serial_number.read_serial()


def script_path() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = os.path.join(sys._MEIPASS, "collect_native.ps1")
        if os.path.isfile(bundled):
            return bundled
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "collect_native.ps1")


def _powershell() -> str:
    return shutil.which("powershell.exe") or shutil.which("powershell") or "powershell.exe"


def collect_raw(timeout: int = 40) -> dict[str, Any]:
    path = script_path()
    if not os.path.isfile(path):
        raise RuntimeError("原生采集脚本缺失：%s" % path)
    started = time.time()
    result = subprocess.run(
        [_powershell(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", path],
        capture_output=True,
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError("Windows CIM 采集失败（%s）：%s"
                           % (result.returncode, detail[-500:]))
    output = result.stdout.decode("ascii", "ignore").strip().splitlines()
    if not output:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError("Windows CIM 没有返回数据：%s" % detail[-500:])
    try:
        raw = base64.b64decode("".join(output))
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError("Windows CIM 返回格式异常") from exc
    data["_seconds"] = round(time.time() - started, 2)
    return data


def _memory_text(sticks: list[dict], total_gb: float) -> str:
    valid = [s for s in sticks if float(s.get("CapacityGB") or 0) > 0]
    if not valid:
        return ("%.0fGB" % total_gb) if total_gb else ""
    sizes = [int(round(float(s.get("CapacityGB") or 0))) for s in valid]
    total = sum(sizes)
    speed = max(int(s.get("SpeedMHz") or 0) for s in valid)
    code = int(valid[0].get("SMBIOSType") or 0)
    ddr = {20: "DDR", 21: "DDR2", 24: "DDR3", 26: "DDR4", 34: "DDR5"}.get(code, "")
    raw_brand = str(valid[0].get("Manufacturer") or "").strip()
    hex_brand = re.sub(r"(?i)^0x", "", raw_brand).upper()
    brand = BRAND_MAP.get(hex_brand) or (_brand(raw_brand) if raw_brand and raw_brand not in (
        "Unknown", "Not Specified", "Default string"
    ) else "")
    part = str(valid[0].get("PartNumber") or "").strip()
    if not brand and part and part not in ("Unknown", "None"):
        brand = part.split()[0][:12]
    head = " ".join(x for x in [
        brand, "%dGB" % total, ddr, ("%dMHz" % speed) if speed else ""
    ] if x)
    if len(set(sizes)) == 1:
        layout = "（%dGB×%d）" % (sizes[0], len(sizes))
    else:
        layout = "（%s）" % "+".join("%dGB" % n for n in sizes)
    return head + layout


def _monitor_text(monitors: list[dict]) -> str:
    if not monitors:
        return ""
    item = monitors[0]
    name = str(item.get("Name") or item.get("ProductCode") or "").strip()
    maker = str(item.get("Manufacturer") or "").strip()
    maker_cn = _brand(maker) if maker else ""
    tag = " ".join(x for x in (maker_cn, maker, item.get("ProductCode")) if x)
    left = "%s [%s]" % (name or "显示器", tag) if tag else (name or "显示器")
    size = item.get("SizeInch")
    if size:
        return "%s（%.1f 英寸）" % (left, float(size))
    return left


def _gpu_fields(gpus: list[dict]) -> tuple[str, str]:
    integrated = dedicated = ""
    for gpu in gpus:
        name = str(gpu.get("Name") or "").strip()
        if not name or re.search(
            r"Microsoft|Basic|Oray|Sunlogin|ToDesk|Virtual|虚拟|Remote|Parsec",
            name, re.I,
        ):
            continue
        ram = float(gpu.get("VideoRAMGB") or 0)
        normalized = norm_gpu(name + ((" (%.1f GB)" % ram) if ram else ""))
        if re.search(
            r"Intel.*(UHD|Iris|Graphics)|AMD.*(Radeon.*Graphics)|Vega.*Graphics",
            name, re.I,
        ) and not integrated:
            integrated = normalized
        elif not dedicated:
            dedicated = normalized
        elif not integrated:
            integrated = normalized
    return integrated, dedicated


def build_record(raw: dict) -> dict[str, Any]:
    comp = raw.get("Computer") or {}
    os_info = raw.get("OperatingSystem") or {}
    processors = raw.get("Processors") or [{}]
    cpu = processors[0] if processors else {}
    board = raw.get("Board") or {}
    memory = raw.get("Memory") or []
    monitors = raw.get("Monitors") or []
    disks = raw.get("Disks") or []
    network = raw.get("Network") or {}
    identity = raw.get("SystemIdentity") or {}

    cpu_text = norm_cpu(
        str(cpu.get("Name") or ""),
        float(cpu.get("MaxClockMHz") or 0) or None,
    )
    board_raw = " ".join(
        x for x in (str(board.get("Manufacturer") or ""), str(board.get("Product") or ""))
        if x
    )
    board_text = norm_board(board_raw)
    memory_text = _memory_text(memory, float(comp.get("TotalMemoryGB") or 0))
    integrated, dedicated = _gpu_fields(raw.get("GPUs") or [])
    monitor_text = _monitor_text(monitors)

    rec: dict[str, Any] = {
        "schema": 2,
        "采集时间": raw.get("CollectedAt") or time.strftime("%Y-%m-%d %H:%M:%S"),
        "计算机名": comp.get("Name") or os.environ.get("COMPUTERNAME", ""),
        "当前用户": comp.get("CurrentUser") or "",
        "操作系统": norm_os(str(os_info.get("Caption") or "")),
        "处理器": cpu_text,
        "主板": board_text,
        "内存": memory_text,
        "核显": integrated,
        "独显": dedicated,
        "显示器": monitor_text,
        "磁盘1": "", "磁盘2": "", "磁盘3": "",
        "设备类型": {"laptop": "笔记本", "desktop": "台式"}.get(
            str(comp.get("Type") or "").lower(), comp.get("Type") or "台式"
        ),
        "采集源": "Windows CIM（原生）",
        "耗时秒": raw.get("_seconds", 0),
        "系统版本": " ".join(
            x for x in (str(os_info.get("Version") or ""), str(os_info.get("Build") or ""))
            if x
        ),
    }
    for index, disk in enumerate(disks[:3]):
        model = str(disk.get("Model") or "").strip()
        size = float(disk.get("SizeGB") or 0)
        rec["磁盘%d" % (index + 1)] = norm_disk(
            model + ((" (%.0f GB)" % size) if size else "")
        )

    addresses = network.get("Addresses") or []
    ipv4 = [a for a in addresses if a.get("Family") == "IPv4" and a.get("IP")]
    rec["IP地址"] = [str(a.get("IP")) for a in ipv4]
    rec["MAC"] = [str(item.get("MAC")) for item in network.get("MACs") or []
                  if item.get("MAC")]
    rec["网络"] = {
        "IP地址": addresses,
        "网关": network.get("Gateways") or [],
        "DNS": network.get("DNS") or [],
        "MAC": network.get("MACs") or [],
        "WiFi": network.get("WiFiSSID") or "",
    }
    rec["制造商"] = str(comp.get("Manufacturer") or "").strip()
    rec["设备型号"] = str(comp.get("Model") or "").strip()
    uuid = str(identity.get("UUID") or "").strip()
    board_serial = str(identity.get("BoardSerial") or "").strip()
    system_serial = str(identity.get("Serial") or "").strip()
    machine_uuid = "" if uuid.lower() in (
        "00000000-0000-0000-0000-000000000000", "default string"
    ) else uuid
    rec["机器UUID"] = machine_uuid
    rec["主板序列号"] = board_serial
    rec["整机序列号"] = system_serial
    # 设备序列号：优先 SMBIOS 直读，读不到再退回整机/主板序列号；任何异常都不影响采集
    try:
        device_serial = str(read_serial() or "").strip()
    except Exception:  # noqa: BLE001 - 序列号读取失败必须降级
        device_serial = ""
    rec["设备序列号"] = device_serial or system_serial or board_serial
    rec["机器指纹"] = (
        (machine_uuid[-12:].replace("-", "") if machine_uuid else "")
        + (board_serial[-8:] if board_serial else "")
        + (system_serial[-6:] if not machine_uuid and system_serial else "")
    ) or "%s-%s" % (comp.get("Name") or "", str(comp.get("Manufacturer") or "")[-8:])

    flags = []
    for key in ("处理器", "主板", "内存", "磁盘1"):
        if not rec.get(key):
            flags.append("缺%s" % key)
    bad_disks = [
        str(d.get("Model") or "磁盘") for d in disks
        if str(d.get("Health") or "").lower() not in ("", "healthy", "ok", "normal")
    ]
    if bad_disks:
        flags.append("硬盘健康异常：" + "、".join(bad_disks))
    rec["数据状态"] = "异常" if flags else "正常"
    rec["异常说明"] = "；".join(flags)
    rec["原始摘要"] = json.dumps(raw, ensure_ascii=False)[:4000]
    return rec


def collect() -> tuple[dict[str, Any], dict[str, Any]]:
    raw = collect_raw()
    return build_record(raw), {
        "引擎": "Windows CIM（原生）",
        "seconds": raw.get("_seconds", 0),
    }
