# -*- coding: utf-8 -*-
"""
HCC 托盘启动动画 · 离线预览（Tk 单文件 · 零依赖）
=====================================================
这是「方案 B：托盘启动动画」的可运行原型，不是产品代码，不修改 admin_tray.py。

真实实现的位置（设计见 docs/HCC-启动动画改造方案.md §5）：
    admin_tray.py → main() → single_instance() 之后、AdminTray().run() 之前
    起一个 daemon 线程跑本文件的 TraySplash，on_ready 后淡出；
    托盘图标优先就绪，--check 模式永不弹。

本预览演示：
    · 无边框窗口（overrideredirect）+ 圆角 + 透明键控（Windows）
    · 0→0.98 淡入 → 波形一笔画 → 三行状态依次点亮 → 在线结果 → 淡出
    · 约 3.2s 全程；Esc / 点击 / 「跳过」可提前结束
    · 结束后回到一个小窗口，可反复「重播启动动画」

运行：
    双击「打开托盘预览.cmd」，或命令行 `python docs\\demo\\tray-splash-demo.py`
    需要 Python 3.12（自带 tkinter），无第三方依赖。
"""

import sys
import tkinter as tk

# ---- 视觉令牌（与 web 启动层 / ui_kit 对齐） ----
W, H = 520, 320
KEY = "#010203"          # 透明键控色（Windows -transparentcolor）
CARD = "#0b1524"
CARD_LINE = "#22395a"
GRID = "#12233a"
TEXT = "#eef5ff"
SUB = "#a3b8d1"
MUTED = "#6e86a3"
GREEN = "#3ddc97"
BLUE = "#5294ff"
AMBER = "#f6bb54"

FONT_ZH = ("Microsoft YaHei UI", 10)
FONT_ZH_B = ("Microsoft YaHei UI", 10, "bold")
FONT_BRAND = ("Microsoft YaHei UI", 20, "bold")
FONT_MONO = ("Consolas", 8)
FONT_MONO_S = ("Consolas", 7)

TIMELINE = [
    # (ms, kind)
    (0, "fade_in"),
    (400, "wave"),
    (1200, "line1"),
    (1600, "line2"),
    (2200, "line3"),
    (2700, "fade_out"),
]


def _round_rect(canvas, x1, y1, x2, y2, r, **kw):
    """圆角矩形（smooth polygon），用于卡片底板。"""
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, **kw)


class TraySplash(tk.Toplevel):
    """托盘启动画面：无边框、置顶、淡入淡出、可跳过。"""

    def __init__(self, master, on_done=None):
        super().__init__(master)
        self.on_done = on_done
        self._done = False
        self._skipping = False
        self._timers = []
        self._wave_points = []
        self._wave_index = 0

        self.withdraw()                       # 先藏起，属性设好再显示，避免首帧闪白
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        try:
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        try:
            self.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass  # 非 Windows 或 Tk 不支持：退化为深色直角窗口
        self.configure(bg=KEY)

        self._center()
        self.canvas = tk.Canvas(self, width=W, height=H, bg=KEY,
                                highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self._draw_static()
        self._build_wave_points()

        self.bind("<Escape>", lambda _e: self._skip())
        self.canvas.bind("<Button-1>", lambda _e: self._skip())
        self.bind("<Button-1>", lambda _e: self._skip())

        self.after(0, self._show)             # 映射后再淡入
        self._schedule()

    # ---------- 布局 ----------
    def _center(self):
        try:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
        except tk.TclError:
            sw, sh = 1920, 1080
        x = max(0, (sw - W) // 2)
        y = max(0, int(sh * 0.40))
        self.geometry("%dx%d+%d+%d" % (W, H, x, y))

    def _draw_static(self):
        c = self.canvas
        _round_rect(c, 1, 1, W - 1, H - 1, 18, fill=CARD, outline=CARD_LINE, width=1)

        # 网格（只画在卡片内部，避免压到圆角外）
        for x in range(40, W - 24, 44):
            c.create_line(x, 20, x, H - 20, fill=GRID)
        for y in range(36, H - 20, 44):
            c.create_line(20, y, W - 20, y, fill=GRID)

        # 品牌
        c.create_text(28, 34, text="HCC", anchor="w",
                      fill=TEXT, font=FONT_BRAND)
        c.create_text(28, 62, text="A S S E T   T R A Y", anchor="w",
                      fill=MUTED, font=FONT_MONO_S)
        c.create_text(W - 26, 34, text="v3.6.0", anchor="e",
                      fill=MUTED, font=FONT_MONO_S)

        # 波形基线
        c.create_line(60, 128, W - 60, 128, fill=GRID)

        # 三行状态（先隐藏，等时间线点亮）
        self._lines = []
        rows = [
            ("正在连接资产中心…", "CONNECTING"),
            ("正在核验门户身份…", "VERIFYING IDENTITY"),
            ("服务在线 · 共 128 台资产", "SERVICE ONLINE"),
        ]
        for i, (zh, en) in enumerate(rows):
            y = 196 + i * 26
            dot = c.create_oval(30, y - 3, 36, y + 3, fill=GRID, outline="")
            zt = c.create_text(46, y, text=zh, anchor="w", fill=SUB,
                               font=FONT_ZH, state="hidden")
            et = c.create_text(W - 26, y, text=en, anchor="e", fill=MUTED,
                               font=FONT_MONO_S, state="hidden")
            self._lines.append({"dot": dot, "zh": zt, "en": et})

        # 进度条
        self._prog_bg = c.create_line(28, H - 34, W - 28, H - 34,
                                      fill=CARD_LINE, width=1)
        self._prog = c.create_line(28, H - 34, 28, H - 34,
                                   fill=GREEN, width=1)

        # 底部提示
        c.create_text(W - 26, H - 18, text="ESC / CLICK TO SKIP", anchor="e",
                      fill=MUTED, font=FONT_MONO_S)

    def _build_wave_points(self):
        """心跳/波形折线，先算好整条，再逐段描出。"""
        base = 128
        pts = [
            (60, base), (150, base), (160, base - 12), (168, base - 34),
            (176, base), (190, base), (198, base - 10), (206, base),
            (268, base), (276, base - 26), (286, base), (350, base),
            (360, base - 44), (372, base), (460, base),
        ]
        self._wave_points = pts

    # ---------- 时间线 ----------
    def _show(self):
        if self._done:
            return
        try:
            self.deiconify()
            self.lift()
        except tk.TclError:
            pass
        self._fade(0.98, 380)

    def _schedule(self):
        for ms, kind in TIMELINE:
            self._timers.append(self.after(ms, lambda k=kind: self._play(k)))

    def _play(self, kind):
        if self._done or self._skipping:
            return
        if kind == "fade_in":
            pass                              # 由 _show() 负责（映射后再淡入）
        elif kind == "wave":
            self._animate_wave()
        elif kind == "line1":
            self._light_line(0, GREEN)
            self._progress(0.22)
        elif kind == "line2":
            self._light_line(1, GREEN)
            self._progress(0.52)
        elif kind == "line3":
            self._light_line(2, GREEN)
            self._progress(1.0)
        elif kind == "fade_out":
            self._finish()

    def _fade(self, target, duration):
        try:
            start = float(self.attributes("-alpha"))
        except tk.TclError:
            start = 0.0
        steps = max(1, int(duration / 30))

        def step(i=1):
            if self._done or (self._skipping and target > 0):
                return
            a = start + (target - start) * i / steps
            try:
                self.attributes("-alpha", a)
            except tk.TclError:
                pass
            if i < steps:
                self._timers.append(self.after(30, lambda: step(i + 1)))

        step()

    def _animate_wave(self):
        c = self.canvas
        self._wave_item = c.create_line(self._wave_points[0][0],
                                        self._wave_points[0][1],
                                        self._wave_points[0][0],
                                        self._wave_points[0][1],
                                        fill=GREEN, width=2,
                                        capstyle=tk.ROUND, joinstyle=tk.ROUND)
        steps = len(self._wave_points) - 2

        def grow(i=1):
            if self._done or self._skipping or i > steps:
                return
            coords = []
            for p in self._wave_points[: i + 2]:
                coords.extend(p)
            c.coords(self._wave_item, *coords)
            self._timers.append(self.after(45, lambda: grow(i + 1)))

        grow()

    def _light_line(self, index, color):
        if index >= len(self._lines):
            return
        item = self._lines[index]
        self.canvas.itemconfig(item["dot"], fill=color)
        self.canvas.itemconfig(item["zh"], state="normal", fill=TEXT if index < 2 else color)
        self.canvas.itemconfig(item["en"], state="normal")

    def _progress(self, ratio):
        x2 = 28 + (W - 56) * ratio
        self.canvas.coords(self._prog, 28, H - 34, x2, H - 34)

    # ---------- 退出 ----------
    def _skip(self):
        if self._done or self._skipping:
            return
        self._skipping = True
        self._fade(0.0, 130)
        self._timers.append(self.after(140, self._close))

    def _finish(self):
        if self._done or self._skipping:
            return
        self._skipping = True
        self._fade_out_then_close()

    def _fade_out_then_close(self):
        def close():
            self._timers.append(self.after(420, self._close))

        self._fade(0.0, 380)
        close()

    def _close(self):
        if self._done:
            return
        self._done = True
        for t in self._timers:
            try:
                self.after_cancel(t)
            except tk.TclError:
                pass
        self._timers = []
        try:
            self.destroy()
        except tk.TclError:
            pass
        if self.on_done:
            try:
                self.on_done()
            except Exception:
                pass


class PreviewApp(object):
    """预览外壳：启动时自动播一次 splash，之后留一个小窗口可重播。"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("HCC 托盘启动动画 · 预览")
        self.root.configure(bg="#0f1b2c")
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._quit)
        self._build_ui()
        self.root.withdraw()                 # 先藏起主窗口，直接播 splash
        self.root.after(120, self.play)

    def _build_ui(self):
        wrap = tk.Frame(self.root, bg="#0f1b2c", padx=22, pady=18)
        wrap.pack(fill="both", expand=True)
        tk.Label(wrap, text="HCC 托盘启动动画 · 预览",
                 fg="#eef5ff", bg="#0f1b2c",
                 font=("Microsoft YaHei UI", 13, "bold")).pack(anchor="w")
        tk.Label(wrap,
                 text="真实实现：admin_tray.py 启动时先起 splash，约 3.2s 淡出，托盘图标就绪。\n"
                      "--check 模式、更新重启、单实例二次启动都不会弹。",
                 fg="#8ea1ba", bg="#0f1b2c", justify="left",
                 font=("Microsoft YaHei UI", 9)).pack(anchor="w", pady=(8, 14))
        btns = tk.Frame(wrap, bg="#0f1b2c")
        btns.pack(anchor="w")
        tk.Button(btns, text="重播启动动画", command=self.play,
                  bg="#3277e8", fg="white", activebackground="#4a8bf5",
                  activeforeground="white", relief="flat", bd=0,
                  padx=14, pady=6, font=("Microsoft YaHei UI", 9)).pack(side="left")
        tk.Button(btns, text="退出", command=self._quit,
                  bg="#14243a", fg="#c6d7e9", activebackground="#1a2f4e",
                  activeforeground="white", relief="flat", bd=0,
                  padx=14, pady=6, font=("Microsoft YaHei UI", 9)).pack(side="left", padx=8)

    def play(self):
        self.root.withdraw()
        TraySplash(self.root, on_done=self._back)

    def _back(self):
        try:
            self.root.deiconify()
            self.root.lift()
        except tk.TclError:
            pass

    def _quit(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main():
    try:
        # 与 admin_tray.py 一致：进程级 DPI 感知，避免高分屏发虚
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
    except Exception:
        pass
    app = PreviewApp()
    app.root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # 预览失败时给出可读提示，不静默
        sys.stderr.write("tray-splash-demo 启动失败: %r\n" % (exc,))
        raise
