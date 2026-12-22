# -*- coding: utf-8 -*-
"""
测试 pyautogui 关闭操作系统级文件对话框
先识别 Chrome 窗口 → 点击获得焦点 → 再 ESC 关闭

用法:
    python test_close_dialog.py
    python test_close_dialog.py --cdp http://127.0.0.1:18800
"""
import sys
import os
import time
import argparse
import pyautogui

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def get_chrome_window():
    """通过 win32gui 找到 Chrome 浏览器窗口，返回其屏幕坐标"""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32

        # 枚举所有窗口，找标题包含"Chrome"且不是空的窗口
        windows = []

        def enum_callback(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    title = buf.value
                    if title and ("Chrome" in title or "Google Chrome" in title or "领星" in title or "ERP" in title):
                        rect = wintypes.RECT()
                        user32.GetWindowRect(hwnd, ctypes.byref(rect))
                        windows.append({
                            "hwnd": hwnd,
                            "title": title,
                            "left": rect.left,
                            "top": rect.top,
                            "right": rect.right,
                            "bottom": rect.bottom,
                        })

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)
        user32.EnumWindows(WNDENUMPROC(enum_callback), 0)

        if not windows:
            return None

        # 优先找"领星"或"ERP"的窗口
        for w in windows:
            if "领星" in w["title"] or "ERP" in w["title"]:
                return w

        # 兜底：找含"Chrome"的窗口
        for w in windows:
            if "Chrome" in w["title"]:
                return w

        return windows[0] if windows else None

    except Exception as e:
        print(f"  win32gui 查找窗口异常: {e}")
        return None


def click_chrome_center(window_info: dict = None):
    """点击 Chrome 窗口中心区域，获取焦点，然后按 ESC"""
    if window_info:
        cx = (window_info["left"] + window_info["right"]) // 2
        cy = (window_info["top"] + window_info["bottom"]) // 2
        print(f"  Chrome 窗口: {window_info['title'][:50]}")
        print(f"  位置: ({window_info['left']}, {window_info['top']}) -> ({window_info['right']}, {window_info['bottom']})")
        print(f"  点击中心: ({cx}, {cy})")
    else:
        # 兜底：点击屏幕左上区域（1920x1080 的中心偏上）
        cx, cy = 960, 400
        print(f"  未找到 Chrome 窗口，默认点击: ({cx}, {cy})")

    # 移动鼠标到目标位置并点击
    pyautogui.moveTo(cx, cy, duration=0.2)
    time.sleep(0.2)
    pyautogui.click()
    time.sleep(0.3)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cdp", default="http://127.0.0.1:18800", help="CDP地址")
    args = parser.parse_args()

    from utils.logger import setup_logger, log_info, log_error
    setup_logger()

    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    browser = pw.chromium.connect_over_cdp(args.cdp)
    page = None
    for ctx in browser.contexts:
        for p in ctx.pages:
            if "editListing" in (p.url or ""):
                page = p
                break
    if page is None:
        page = browser.contexts[0].pages[0]

    log_info(f"页面: {page.url}")

    # ====== 找到 Chrome 窗口 ======
    print("\n" + "=" * 60)
    print("查找 Chrome 窗口")
    print("=" * 60)

    win = get_chrome_window()
    if win:
        log_info(f"找到窗口: {win['title'][:60]}")
    else:
        log_warn("未找到 Chrome 窗口，使用默认坐标")

    # ====== 测试方法: 点击窗口 → ESC ======
    print("\n" + "=" * 60)
    print("点击 Chrome 窗口获取焦点 → pyautogui ESC")
    print("=" * 60)

    for attempt in range(1, 4):
        log_info(f"尝试 {attempt}/3")

        # 1. 点击 Chrome 窗口
        click_chrome_center(win)

        # 2. ESC
        pyautogui.press("escape")
        time.sleep(0.5)

        # 3. 检查弹窗是否已关闭（检查系统弹窗窗口）
        log_info(f"  已执行 ESC")
        time.sleep(0.3)

    # ====== 再次点击 + 双 ESC ======
    print("\n" + "=" * 60)
    print("最后：点击窗口 + 双 ESC")
    print("=" * 60)
    click_chrome_center(win)
    pyautogui.press("escape")
    time.sleep(0.3)
    pyautogui.press("escape")
    time.sleep(0.3)
    log_info("完成")

    # ====== 截图 ======
    from config import LOG_DIR
    path = os.path.join(LOG_DIR, "debug_dialog_after_pyautogui.png")
    page.screenshot(path=path)
    log_info(f"截图已保存: {path}")

    log_info("\n测试完成")
    input("按回车退出...")
    pw.stop()


if __name__ == "__main__":
    main()
