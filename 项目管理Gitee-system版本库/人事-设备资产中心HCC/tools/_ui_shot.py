# -*- coding: utf-8 -*-
"""临时脚本：批量截取客户端各窗口（改造前基线 / 改造后对比）。

只读运行：APPDATA/LOCALAPPDATA 指向临时目录，不碰真实配置。
用法：python tools/_ui_shot.py <输出子目录名>
"""
import ctypes
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

TEMP = tempfile.mkdtemp(prefix="hcc-uishot-")
os.environ["APPDATA"] = TEMP
os.environ["LOCALAPPDATA"] = TEMP

PROFILE_DIR = Path(TEMP) / "HostCollector"
PROFILE_DIR.mkdir(parents=True, exist_ok=True)
(Path(TEMP) / "HCCAdminTray").mkdir(parents=True, exist_ok=True)
(Path(TEMP) / "HCCAdminTray" / "config.json").write_text(json.dumps({
    "server": "http://192.168.0.193:7700",
    "server_fallback": "http://192.168.40.194:7700",
    "web_url": "http://192.168.0.193:7700",
    "web_url_fallback": "http://192.168.40.194:7700",
    "portal_api_url": "http://192.168.40.194:6681",
    "portal_username": "admin",
    "portal_password_enc": "",
    "portal_token_enc": "",
    "poll_seconds": 30,
    "autostart": True,
}, ensure_ascii=False), encoding="utf-8")
(PROFILE_DIR / "profile.json").write_text(json.dumps({
    "服务器地址": "http://192.168.0.193:7700",
    "兜底服务器地址": "http://192.168.40.194:7700",
    "姓名": "钟正洋", "部门": "IT信息技术部门", "职务": "后端开发工程师",
    "入职时间": "2025-03-01", "设备序列号": "VMware-42 38 2a 9c 32 7f 25 b0-f3",
    "采集时间": "09:30", "自动采集": True, "开机自启": True, "自动更新": True,
    "机器指纹": "845112A889E4None", "计算机名": "T01",
    "上次采集时间": "2026-11-16 09:30:02", "最后上传时间": "2026-11-16 09:30:05",
    "最后成功日期": "2026-11-16", "最后心跳时间": "2026-11-16 13:40:00",
    "上次状态": "今日已采集",
    "上次记录": {
        "计算机名": "T01", "处理器": "英特尔 酷睿i5-10600 @ 3.31GHz 六核",
        "内存": "金百达 32GB DDR4 2666MHz（16GB×2）", "磁盘1": "致态 Ti600 1TB",
        "操作系统": "Windows 11 专业版", "IP地址": ["192.168.0.188"],
    },
}, ensure_ascii=False), encoding="utf-8")

OUT = Path(__file__).resolve().parents[1] / "build" / "screenshots" / (sys.argv[1] if len(sys.argv) > 1 else "ui")
OUT.mkdir(parents=True, exist_ok=True)

user32 = ctypes.windll.user32


def find_window(title):
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def callback(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if buf.value.strip() == title:
                found.append(hwnd)
        return True

    user32.EnumWindows(callback, 0)
    return found[0] if found else None


def grab_window(hwnd):
    """用 PrintWindow 直接抓取窗口内容（不受遮挡/前台影响）。"""
    from ctypes import wintypes
    from PIL import Image

    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width = rect.right - rect.left
    height = rect.bottom - rect.top
    if width <= 0 or height <= 0:
        raise RuntimeError("窗口尺寸异常")

    gdi32 = ctypes.windll.gdi32
    window_dc = user32.GetWindowDC(hwnd)
    mem_dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    old = gdi32.SelectObject(mem_dc, bitmap)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

    info = BITMAPINFO()
    info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    info.bmiHeader.biWidth = width
    info.bmiHeader.biHeight = -height
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 32
    info.bmiHeader.biCompression = 0

    user32.PrintWindow(hwnd, mem_dc, 2)  # PW_RENDERFULLCONTENT
    buf = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(mem_dc, bitmap, 0, height, buf, ctypes.byref(info), 0)
    gdi32.SelectObject(mem_dc, old)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(mem_dc)
    user32.ReleaseDC(hwnd, window_dc)
    return Image.frombuffer("RGB", (width, height), buf, "raw", "BGRX", 0, 1), (width, height)


def capture(title, name, timeout=25):
    deadline = time.time() + timeout
    hwnd = None
    while time.time() < deadline:
        hwnd = find_window(title)
        if hwnd:
            break
        time.sleep(0.2)
    if not hwnd:
        print("WINDOW_NOT_FOUND", title)
        return False
    time.sleep(4.0)
    try:
        image, size = grab_window(hwnd)
    except Exception as exc:  # noqa: BLE001
        print("GRAB_FAIL", exc)
        user32.PostMessageW(hwnd, 0x0010, 0, 0)
        return False
    path = OUT / (name + ".png")
    image.save(path)
    print("SAVED", path, image.size)
    user32.PostMessageW(hwnd, 0x0010, 0, 0)
    time.sleep(0.8)
    return True


def main():
    from collector.agent import Agent

    agent = Agent.__new__(Agent)
    from collector import profile_store
    agent.profile = profile_store.load()
    agent.gui_lock = threading.Lock()
    agent.stop_event = threading.Event()
    agent.icon = None
    agent.recycled_this_run = False
    agent.remote_removal_started = False
    agent.last_error = ""
    agent.configured_this_run = False

    cases = [
        ("HCC 首次配置", "01-first-config",
         lambda: Agent.edit_profile(agent, first_time=True)),
        ("HCC 人员资料", "02-profile",
         lambda: Agent.edit_profile(agent, first_time=False)),
        ("HCC 主机资产托盘", "03-status",
         lambda: Agent.show_status(agent)),
        ("确认离职设备归还", "04-return-confirm",
         lambda: Agent._return_confirm_dialog(agent, "离职设备归还")),
    ]
    for title, name, call in cases:
        threading.Thread(target=call, daemon=True).start()
        capture(title, name)

    threading.Thread(target=Agent._notice_dialog, args=(
        agent, "归还申请提交失败", "无法连接服务器，请检查网络后重试。", "#ff7187"),
        daemon=True).start()
    capture("归还申请提交失败", "05-notice")

    try:
        import admin_tray
        tray = admin_tray.AdminTray.__new__(admin_tray.AdminTray)
        tray.config = admin_tray.load_config()
        tray.gui_lock = threading.Lock()
        tray.icon = None
        threading.Thread(target=admin_tray.AdminTray.edit_config,
                         args=(tray,), kwargs={"first_time": False}, daemon=True).start()
        capture("HCC 管理端连接设置", "06-admin-config")
    except Exception as exc:  # noqa: BLE001
        print("ADMIN_SHOT_FAIL", repr(exc))


if __name__ == "__main__":
    main()
    time.sleep(4.0)


