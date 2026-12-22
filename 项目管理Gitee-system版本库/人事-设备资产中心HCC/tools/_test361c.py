# -*- coding: utf-8 -*-
"""临时脚本：验证 3.6.1 回收态启动（正确以 agent.run 启动）清理旧信息并强制重登。"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMP = Path(tempfile.mkdtemp(prefix="hcc-361c-"))
PD = TEMP / "HostCollector"
PD.mkdir(parents=True, exist_ok=True)
real = Path(os.environ["APPDATA"]) / "HostCollector" / "profile.json"
prof = json.loads(real.read_text(encoding="utf-8"))
prof.update({
    "姓名": "", "部门": "", "职务": "", "入职时间": "",
    "绑定状态": "离职设备回收", "暂停采集": True, "等待验收状态": "否",
    "上次状态": "设备已回收，待重新登录",
    "设备序列号": "OLD-SERIAL-9999",
    "上次采集时间": "2026-11-16 19:05:01",
    "最后上传时间": "2026-11-16 15:42:43",
    "最后成功日期": "2026-11-16",
    "上次异常": "旧异常信息",
    "上次记录": {"计算机名": "OLD-PC", "处理器": "OLD CPU", "内存": "OLD RAM"},
})
(PD / "profile.json").write_text(json.dumps(prof, ensure_ascii=False, indent=2), encoding="utf-8")

user32 = ctypes.windll.user32


def find(title_part):
    out = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(h, _):
        n = user32.GetWindowTextLengthW(h)
        if n:
            b = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(h, b, n + 1)
            if title_part in b.value:
                out.append((h, b.value))
        return True
    user32.EnumWindows(cb, 0)
    return out[0] if out else None


def grab(hwnd):
    from ctypes import wintypes
    from PIL import Image
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    gdi32 = ctypes.windll.gdi32
    dc = user32.GetWindowDC(hwnd)
    mem = gdi32.CreateCompatibleDC(dc)
    bmp = gdi32.CreateCompatibleBitmap(dc, w, h)
    old = gdi32.SelectObject(mem, bmp)

    class HDR(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                    ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    class INFO(ctypes.Structure):
        _fields_ = [("bmiHeader", HDR), ("bmiColors", wintypes.DWORD * 3)]
    info = INFO()
    info.bmiHeader.biSize = ctypes.sizeof(HDR)
    info.bmiHeader.biWidth = w
    info.bmiHeader.biHeight = -h
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 32
    for _ in range(3):
        user32.PrintWindow(hwnd, mem, 2)
        time.sleep(0.4)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(info), 0)
    gdi32.SelectObject(mem, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, dc)
    return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)


def main():
    env = dict(os.environ)
    env["APPDATA"] = str(TEMP)
    env["HCC_AGENT_INSTANCE_SUFFIX"] = "-test361c"
    env["PYTHONPATH"] = str(ROOT)
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.Popen([sys.executable, str(ROOT / "main.py")],
                            env=env, cwd=str(ROOT),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.time() + 45
        hit = None
        while time.time() < deadline:
            hit = find("HCC 首次配置") or find("HCC 人员资料")
            if hit:
                break
            time.sleep(0.4)
        if not hit:
            print("NO_RELOGIN_WINDOW")
            log = PD / "collector.log"
            if log.is_file():
                print(log.read_text(encoding="utf-8", errors="replace")[-2000:])
            return 1
        hwnd, title = hit
        print("relogin window:", title)
        time.sleep(4)
        out = ROOT / "build" / "screenshots" / "after" / "client-relogin-361.png"
        image = grab(hwnd)
        image.save(out)
        print("SAVED", out, image.size)
        user32.PostMessageW(hwnd, 0x0010, 0, 0)
        time.sleep(2)
        after = json.loads((PD / "profile.json").read_text(encoding="utf-8"))
        fields = ["姓名", "部门", "职务", "入职时间", "设备序列号", "上次记录",
                  "上次采集时间", "最后上传时间", "最后成功日期", "上次异常"]
        cleaned = all(not after.get(k) for k in fields)
        for k in fields:
            print("%s = %r" % (k, after.get(k)))
        print("CLEANED:", cleaned)
        print("KEEP: 指纹=%r 令牌=%s 服务器=%r 绑定状态=%r" % (
            after.get("机器指纹"), bool(after.get("机器令牌")),
            after.get("服务器地址"), after.get("绑定状态")))
        print("status window:", bool(find("HCC 主机资产托盘")))
        return 0 if cleaned else 2
    finally:
        try:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           capture_output=True, timeout=15)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)
        shutil.rmtree(TEMP, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
