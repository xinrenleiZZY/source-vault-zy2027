# -*- coding: utf-8 -*-
"""HCC 员工端入口：默认启动常驻托盘，兼容旧版单次采集界面。"""
import ctypes
import sys
import tkinter as tk
from tkinter import messagebox

from collector import config
from collector.gui import CollectorApp, TITLE


def main():
    if "--watchdog" in sys.argv:
        from collector import guardian
        args = [arg for arg in sys.argv[1:] if arg != "--watchdog"]
        return guardian.main(args)
    if "--selftest" in sys.argv:
        from collector import selftest
        return selftest.run()
    if "--self-check" in sys.argv:
        from collector import native_selftest
        return native_selftest.run()
    if "--collect-json" in sys.argv:
        import json
        from collector import native_collect
        rec, _ = native_collect.collect()
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(rec, ensure_ascii=False, indent=2))
        return 0
    if "--version" in sys.argv:
        print("HCC Agent 3.7.1")
        return 0
    if "--legacy-gui" not in sys.argv and "--tray" not in sys.argv:
        from collector import agent
        return agent.run()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:                              # noqa: BLE001 - 老系统没有这个 API
        pass
    root = tk.Tk()
    try:
        CollectorApp(root)
    except Exception as e:                         # noqa: BLE001
        config.log("界面启动失败：%r" % e)
        messagebox.showerror(TITLE, "启动失败：%s\n日志：%s" % (e, config.log_path()))
        raise
    root.mainloop()


if __name__ == "__main__":
    sys.exit(main())
