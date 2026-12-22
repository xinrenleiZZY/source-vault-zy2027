# -*- coding: utf-8 -*-
"""HCC 管理端托盘启动动画（托盘 splash，方案 B / M3）。

设计依据：docs/HCC-启动动画改造方案.md §5（形态 / 时间线 / Tk 要点 / 触发策略）。

工程纪律：
1. 模块导入时**不创建** Tk 对象或窗口（便于无显示环境 / 单测安全 import）；
2. 只依赖标准库（tkinter 属于标准库），不 import pystray / PIL / collector.ui_kit，
   颜色与字体令牌在本模块内自包含，避免与 ui_kit 循环依赖；
3. 播放全程在 daemon 线程里跑独立 mainloop：托盘图标先就绪、动画并行，绝不阻塞托盘；
4. 任何异常（Tk 创建失败、线程异常、超时）一律静默降级：不弹错误框、不影响托盘；
5. on_done 保证「只调用一次」，供调用方记录“已播标记”（config 的 splash_last_day 等）。

时间线（约 3.2s，全部可跳过）：
    0–0.38s   淡入（-alpha 0 → 0.98）
    0.40s     开始逐段描出品牌波形
    1.20s     点亮「正在连接资产中心…」
    1.60s     点亮「正在核验门户身份…」
    2.20s     点亮「资产中心已就绪」
    2.80s     淡出（约 380ms）
    3.2s      关闭窗口 → 触发 on_done（只一次）
    5.00s     硬 failsafe：无论处于哪一阶段都强制关窗（§5.6）
"""
from __future__ import annotations

import datetime as dt
import threading

try:  # tkinter 是标准库，但极简发行版/损坏的 Python 可能没有：缺失时静默降级为“不播”
    import tkinter as tk
except Exception:  # noqa: BLE001 - import 阶段绝不允许影响托盘
    tk = None


# --------------------------------------------------------------------------- 对外契约
#: 触发模式：daily=每天第一次；always=每次；first=仅首次安装后；off=不播
MODES = ("daily", "always", "first", "off")
DEFAULT_MODE = "daily"

#: 菜单/日志用中文标签（first 保留给“仅首次安装”，菜单默认不循环到）
MODE_LABELS = {
    "daily": "每天",
    "always": "总是",
    "first": "仅首次",
    "off": "关闭",
}


# --------------------------------------------------------------------------- 视觉令牌
#: 与 docs §6 的启动专用三色规范对齐；自包含，不 import collector.ui_kit
BG = "#0b1524"       # 深底卡片
ACCENT = "#3ddc97"   # 品牌绿
TEXT = "#eef5ff"     # 主文字
SUB = "#a3b8d1"      # 次级文字
LINE = "#22395a"     # 描边
MUTED = "#6e86a3"    # 更弱的辅助文字
GRID = "#12233a"     # 背景网格
KEY = "#010203"      # 透明键控色（Windows -transparentcolor）

W, H = 520, 320      # 卡片尺寸（§5.1：约 520×320）
RADIUS = 18

# --------------------------------------------------------------------------- 时间线（毫秒）
FADE_IN_MS = 380
WAVE_START_MS = 400
LINE1_MS = 1200
LINE2_MS = 1600
LINE3_MS = 2200
FADE_OUT_MS = 2800
CLOSE_MS = 3200
FAILSAFE_MS = 5000   # §5.6：5s 硬上限，超时强制关窗
WATCHDOG_MS = 120    # 跨线程 stop() 的轮询间隔

TIMELINE = (
    (0, "fade_in"),
    (WAVE_START_MS, "wave"),
    (LINE1_MS, "line1"),
    (LINE2_MS, "line2"),
    (LINE3_MS, "line3"),
    (FADE_OUT_MS, "fade_out"),
)

#: 三行状态（中文, 英文）；第三行为结果行，托盘就绪即“已就绪”
STATUS_ROWS = (
    ("正在连接资产中心…", "CONNECTING"),
    ("正在核验门户身份…", "VERIFYING IDENTITY"),
    ("资产中心已就绪", "READY"),
)

FONT_ZH = ("Microsoft YaHei UI", 10)
FONT_BRAND = ("Microsoft YaHei UI", 20, "bold")
FONT_MONO = ("Consolas", 8)
FONT_MONO_S = ("Consolas", 7)


# --------------------------------------------------------------------------- 纯函数
def normalize_mode(value) -> str:
    """归一化触发模式：大小写/空白容错，非法值回落 DEFAULT_MODE（daily）。"""
    try:
        mode = str(value or "").strip().lower()
    except Exception:  # noqa: BLE001 - __str__ 异常也不应影响托盘
        return DEFAULT_MODE
    return mode if mode in MODES else DEFAULT_MODE


def today_str() -> str:
    """本地日期字符串 YYYY-MM-DD（用于 daily 去重）。"""
    return dt.date.today().isoformat()


def should_play(mode, last_day="", today="", first_done=False) -> bool:
    """按模式判定本次是否播放启动动画（纯函数，不做任何 IO）。

    - off    → 永不播放；
    - always → 每次都播；
    - first  → 未标记 first_done 时播放一次；
    - daily  → 当天还没播过才播；
    - 未知值 → 按 daily 处理（与 normalize_mode 的回落一致）。
    未传 today 时取本地当天日期，避免调用方漏传导致“永远不播”。
    """
    current = normalize_mode(mode)
    if current == "off":
        return False
    if current == "always":
        return True
    if current == "first":
        return not bool(first_done)
    day = str(today or "").strip() or today_str()
    return str(last_day or "").strip() != day


# --------------------------------------------------------------------------- 绘图助手
def _round_rect(canvas, x1, y1, x2, y2, radius, **kwargs):
    """Canvas 圆角矩形（smooth polygon），用于卡片底板。"""
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class SplashController:
    """托盘启动动画控制器：start() 起 daemon 线程建窗播放，stop() 可随时中止。

    线程模型：窗口与所有 Tk 调用只发生在 _run 所在线程；其它线程只置
    threading.Event 或读取受锁保护的状态，绝不直接操作 Tk 控件。
    生命周期状态（_started / _done / on_done）由 threading.Lock 串行化，
    on_done 从 Tk 线程回调且保证只回调一次。
    """

    def __init__(self, mode=DEFAULT_MODE, on_done=None, sound=False):
        self.mode = normalize_mode(mode)
        self.on_done = on_done
        self.sound = bool(sound)  # 预留：TODO(M3) 音频，当前不播放任何声音
        self._lock = threading.Lock()
        self._done = False
        self._started = False
        self._skipping = False
        self._closed = False
        self._stop_event = threading.Event()
        self._thread = None
        self._root = None
        self._win = None
        self._canvas = None
        self._timers = []
        self._lines = []
        self._wave_item = None
        self._prog_item = None

    # ---------------------------------------------------------------- 公共 API
    def start(self):
        """启动播放线程（幂等）；返回自身，便于 start_splash 直接返回。"""
        with self._lock:
            if self._started:
                return self
            self._started = True
        if tk is None:  # 没有 tkinter：直接完成（on_done 仍只回调一次）
            self._finish_once()
            return self
        try:
            self._thread = threading.Thread(
                target=self._run, name="hcc-tray-splash", daemon=True)
            self._thread.start()
        except Exception:  # noqa: BLE001 - 线程起不来就静默跳过动画
            self._finish_once()
        return self

    def stop(self):
        """请求停止（线程安全、幂等）：只置 Event，Tk 关闭由播放线程执行。"""
        try:
            self._stop_event.set()
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ 线程生命周期
    def _run(self):
        """（播放线程）建窗 → mainloop → 清理 → on_done（只一次）。"""
        try:
            if self._stop_event.is_set():
                return
            self._create_windows()
            if self._win is None:
                return
            if self._stop_event.is_set():
                self._close()
                return
            self._win.mainloop()
        except Exception:  # noqa: BLE001 - 任何 Tk 异常都不能外溢
            pass
        finally:
            self._destroy_windows()
            self._finish_once()

    def _create_windows(self):
        """（Tk 线程）建隐藏 root + 无边框 Toplevel；不支持的属性逐项降级。"""
        root = tk.Tk()
        self._root = root
        root.withdraw()  # 只留 splash，不出空白主窗
        try:
            root.overrideredirect(True)
        except Exception:  # noqa: BLE001
            pass
        try:
            root.attributes("-topmost", True)
        except Exception:  # noqa: BLE001
            pass

        win = tk.Toplevel(root)
        self._win = win
        win.withdraw()  # 属性设好再显示，避免首帧闪白
        try:
            win.overrideredirect(True)  # 去标题栏/边框，也不产生任务栏按钮
        except Exception:  # noqa: BLE001
            pass
        try:
            win.attributes("-topmost", True)  # 置顶但绝不 focus_force（不抢焦点）
        except Exception:  # noqa: BLE001
            pass
        try:
            win.attributes("-alpha", 0.0)
        except Exception:  # noqa: BLE001 - 平台不支持透明：直接显示
            pass
        try:
            win.attributes("-transparentcolor", KEY)  # Windows 键控透明 → 圆角
        except Exception:  # noqa: BLE001 - 非 Windows/旧 Tk：退化为深色直角卡
            pass
        win.configure(bg=KEY)

        self._center()
        canvas = tk.Canvas(win, width=W, height=H, bg=KEY,
                           highlightthickness=0, bd=0)
        self._canvas = canvas
        canvas.pack(fill="both", expand=True)
        self._draw_static()
        self._bind_events()
        for delay_ms, kind in TIMELINE:
            self._after(delay_ms, lambda k=kind: self._play(k))
        self._after(0, self._show)
        self._after(FAILSAFE_MS, self._force_close)
        self._after(WATCHDOG_MS, self._watch_stop)

    def _center(self):
        """主屏居中（多屏场景跟随主屏，§5.3）。"""
        win = self._win
        if win is None:
            return
        try:
            screen_w = win.winfo_screenwidth()
            screen_h = win.winfo_screenheight()
        except Exception:  # noqa: BLE001
            screen_w, screen_h = 1920, 1080
        x = max(0, (int(screen_w) - W) // 2)
        y = max(0, (int(screen_h) - H) // 2)
        try:
            win.geometry("%dx%d+%d+%d" % (W, H, x, y))
        except Exception:  # noqa: BLE001
            pass

    def _after(self, delay_ms, func):
        """（Tk 线程）注册 after 定时器；窗口已销毁时静默忽略。"""
        win = self._win
        if win is None or self._closed:
            return None
        try:
            timer = win.after(max(0, int(delay_ms)), func)
        except Exception:  # noqa: BLE001
            return None
        self._timers.append(timer)
        return timer

    def _cancel_timers(self):
        win = self._win
        timers, self._timers = self._timers, []
        if win is None:
            return
        for timer in timers:
            try:
                win.after_cancel(timer)
            except Exception:  # noqa: BLE001 - 已触发/已销毁的定时器忽略
                pass

    def _destroy_windows(self):
        for widget in (self._win, self._root):
            if widget is None:
                continue
            try:
                widget.destroy()
            except Exception:  # noqa: BLE001 - 已销毁再 destroy 会抛 TclError
                pass

    def _close(self):
        """（Tk 线程）销毁窗口并结束 mainloop；幂等。"""
        if self._closed:
            return
        self._closed = True
        self._cancel_timers()
        self._destroy_windows()

    def _finish_once(self):
        """（任意线程）保证 on_done 只被调用一次；回调异常也吞掉。"""
        with self._lock:
            if self._done:
                return
            self._done = True
            callback = self.on_done
        if callback is not None:
            try:
                callback()
            except Exception:  # noqa: BLE001 - 回调失败不能影响托盘
                pass

    # ---------------------------------------------------------------- 时间线动作
    def _show(self):
        """窗口映射后再淡入（避免首帧闪白），且不抢焦点。"""
        if self._done or self._closed or self._stop_event.is_set():
            return
        win = self._win
        if win is None:
            return
        try:
            win.deiconify()
            win.lift()
        except Exception:  # noqa: BLE001
            pass
        self._fade(0.98, FADE_IN_MS)

    def _play(self, kind):
        if self._done or self._closed or self._skipping:
            return
        if kind == "fade_in":
            return  # 由 _show() 在窗口映射后负责
        if kind == "wave":
            self._animate_wave()
        elif kind == "line1":
            self._light_line(0)
            self._progress(0.22)
        elif kind == "line2":
            self._light_line(1)
            self._progress(0.52)
        elif kind == "line3":
            self._light_line(2)
            self._progress(1.0)
        elif kind == "fade_out":
            self._finish()

    def _fade(self, target, duration_ms):
        """-alpha 渐变；平台不支持透明属性时直接跳过（窗口仍然正常显示）。"""
        win = self._win
        if win is None:
            return
        try:
            start = float(win.attributes("-alpha"))
        except Exception:  # noqa: BLE001
            return
        steps = max(1, int(duration_ms / 30))

        def step(index=1):
            if self._done or self._closed or (self._skipping and target > 0):
                return
            window = self._win
            if window is None:
                return
            ratio = index / float(steps)
            value = start + (target - start) * ratio
            try:
                window.attributes("-alpha", max(0.0, min(1.0, value)))
            except Exception:  # noqa: BLE001
                return
            if index < steps:
                self._after(30, lambda: step(index + 1))

        step()

    def _animate_wave(self):
        """波形“一笔画”：先算好整条折线，再逐段 coords 延伸。"""
        canvas = self._canvas
        if canvas is None:
            return
        points = self._wave_points()
        if len(points) < 2:
            return
        try:
            self._wave_item = canvas.create_line(
                points[0][0], points[0][1], points[0][0], points[0][1],
                fill=ACCENT, width=2, capstyle="round", joinstyle="round")
        except Exception:  # noqa: BLE001
            return
        total = len(points) - 1

        def grow(index=1):
            if self._done or self._closed or self._skipping:
                return
            if index > total:
                return
            coords = []
            for point in points[: index + 1]:
                coords.extend(point)
            try:
                canvas.coords(self._wave_item, *coords)
            except Exception:  # noqa: BLE001
                return
            if index < total:
                self._after(45, lambda: grow(index + 1))

        grow()

    def _light_line(self, index):
        """点亮第 index 行状态（绿点 + 文字），结果行用品牌绿。"""
        canvas = self._canvas
        if canvas is None or index >= len(self._lines):
            return
        item = self._lines[index]
        color = ACCENT if index == len(self._lines) - 1 else TEXT
        try:
            canvas.itemconfig(item["dot"], fill=ACCENT)
            canvas.itemconfig(item["zh"], state="normal", fill=color)
            canvas.itemconfig(item["en"], state="normal")
        except Exception:  # noqa: BLE001
            pass

    def _progress(self, ratio):
        canvas = self._canvas
        if canvas is None or self._prog_item is None:
            return
        try:
            x2 = 28 + (W - 56) * max(0.0, min(1.0, ratio))
            canvas.coords(self._prog_item, 28, H - 34, x2, H - 34)
        except Exception:  # noqa: BLE001
            pass

    # ---------------------------------------------------------------- 退出路径
    def _skip(self):
        """Esc / 点击：快速淡出后关闭（用户永远可跳过）。"""
        if self._done or self._closed or self._skipping:
            return
        self._skipping = True
        self._fade(0.0, 130)
        self._after(140, self._close)

    def _finish(self):
        """自然收尾（时间线 fade_out）。"""
        if self._done or self._closed or self._skipping:
            return
        self._skipping = True
        self._fade(0.0, FADE_IN_MS)
        self._after(FADE_IN_MS + 60, self._close)

    def _force_close(self):
        """5s 硬 failsafe：直接关窗（on_done 仍只回调一次）。"""
        self._skipping = True
        self._close()

    def _watch_stop(self):
        """看门狗：把跨线程 stop() 转成 Tk 线程内的关闭。"""
        if self._done or self._closed:
            return
        if self._stop_event.is_set():
            self._skipping = True
            self._close()
            return
        self._after(WATCHDOG_MS, self._watch_stop)

    # ---------------------------------------------------------------- 静态画面
    def _draw_static(self):
        canvas = self._canvas
        if canvas is None:
            return
        # 圆角卡片 + 内部网格（网格只画在卡片内，避免压到圆角外）
        _round_rect(canvas, 1, 1, W - 1, H - 1, RADIUS,
                    fill=BG, outline=LINE, width=1)
        for x in range(40, W - 24, 44):
            canvas.create_line(x, 20, x, H - 20, fill=GRID)
        for y in range(36, H - 20, 44):
            canvas.create_line(20, y, W - 20, y, fill=GRID)

        # 品牌区
        canvas.create_text(28, 34, text="HCC", anchor="w",
                           fill=TEXT, font=FONT_BRAND)
        canvas.create_text(28, 62, text="A S S E T   T R A Y", anchor="w",
                           fill=MUTED, font=FONT_MONO_S)
        canvas.create_text(W - 26, 34, text="HOST CONFIGURATION CENTER",
                           anchor="e", fill=MUTED, font=FONT_MONO_S)

        # 波形基线
        canvas.create_line(60, 128, W - 60, 128, fill=GRID)

        # 三行状态：点 + 中英文字，先隐藏，等时间线依次点亮
        self._lines = []
        for index, (zh, en) in enumerate(STATUS_ROWS):
            y = 196 + index * 26
            dot = canvas.create_oval(30, y - 3, 36, y + 3, fill=GRID, outline="")
            zh_item = canvas.create_text(46, y, text=zh, anchor="w", fill=SUB,
                                         font=FONT_ZH, state="hidden")
            en_item = canvas.create_text(W - 26, y, text=en, anchor="e",
                                         fill=MUTED, font=FONT_MONO_S,
                                         state="hidden")
            self._lines.append({"dot": dot, "zh": zh_item, "en": en_item})

        # 进度条
        canvas.create_line(28, H - 34, W - 28, H - 34, fill=LINE, width=1)
        self._prog_item = canvas.create_line(28, H - 34, 28, H - 34,
                                             fill=ACCENT, width=1)

        # 跳过提示
        canvas.create_text(W - 26, H - 18, text="ESC / 点击跳过", anchor="e",
                           fill=MUTED, font=FONT_MONO_S)

    @staticmethod
    def _wave_points():
        """品牌波形折线（与 ui_kit._draw_logo 同一视觉语言）。"""
        base = 128
        return [
            (60, base), (150, base), (160, base - 12), (168, base - 34),
            (176, base), (190, base), (198, base - 10), (206, base),
            (268, base), (276, base - 26), (286, base), (350, base),
            (360, base - 44), (372, base), (460, base),
        ]

    def _bind_events(self):
        win = self._win
        if win is None:
            return
        try:
            win.bind("<Escape>", lambda _event=None: self._skip())  # Esc 跳过
            win.bind("<Button-1>", lambda _event=None: self._skip())  # 点击跳过
        except Exception:  # noqa: BLE001
            pass
        # 窗口不抢焦点时 Esc 事件可能到不了 Toplevel：在应用级再绑一次兜底
        root = self._root
        if root is not None:
            try:
                root.bind_all("<Escape>", lambda _event=None: self._skip())
            except Exception:  # noqa: BLE001
                pass
        canvas = self._canvas
        if canvas is not None:
            try:
                canvas.bind("<Button-1>", lambda _event=None: self._skip())
            except Exception:  # noqa: BLE001
                pass


# --------------------------------------------------------------------------- 模块级入口
_current_lock = threading.Lock()
_current = None


def start_splash(mode=DEFAULT_MODE, on_done=None, sound=False):
    """异步播放托盘启动动画，返回 SplashController；不可用/失败返回 None（绝不抛出）。

    是否播放由调用方用 should_play() 决定（本函数只负责“播”）。
    sound 仅为未来扩展占位：TODO(M3) 音频默认关闭；如需提示音用标准库
    winsound.PlaySound(..., SND_ASYNC) 或 ctypes mciSendString，不引入新依赖（§5.5）。
    """
    global _current
    if sound:
        # TODO(M3)：音频默认不做；保留参数避免将来改签名（§5.5）
        pass
    if tk is None:  # 无 tkinter：静默不播
        return None
    controller = None
    try:
        controller = SplashController(mode=mode, on_done=on_done, sound=sound)
        controller.start()
    except Exception:  # noqa: BLE001 - 异常静默降级，直接进托盘
        return None
    try:
        with _current_lock:
            _current = controller
    except Exception:  # noqa: BLE001
        pass
    return controller


def stop(controller=None):
    """停止启动动画：不传参数时停最近一次 start_splash 的实例。线程安全、幂等。"""
    global _current
    target = controller
    try:
        with _current_lock:
            if target is None:
                target = _current
            if _current is target:
                _current = None
    except Exception:  # noqa: BLE001
        target = None
    if target is not None:
        try:
            target.stop()
        except Exception:  # noqa: BLE001
            pass
