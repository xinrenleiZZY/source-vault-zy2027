# -*- coding: utf-8 -*-
"""HCC 客户端设计系统（3.3）：深色主题 + Canvas 自绘控件，两个托盘共用。

只依赖 tkinter 标准库；托盘图标用 PIL（已有依赖，缺失时安全降级）。
所有组件都用 Canvas 自绘圆角、悬停/按下/焦点/禁用态，避免 Tk 原生方块感。
"""
from __future__ import annotations

import ctypes
import os
import sys
import tkinter as tk

try:  # 托盘图标需要 PIL；缺依赖时不要崩溃（源码环境可能没装）
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - 依赖缺失兜底
    Image = None
    ImageDraw = None

COLORS = {
    "bg": "#080f19",          # 窗口底色（比旧版更暗，衬托卡片）
    "bg_soft": "#0b1524",
    "card": "#101c2e",        # 卡片
    "card_alt": "#14243a",    # 卡片内嵌/悬停
    "line": "#22395a",        # 卡片描边
    "line_soft": "#1a2c46",
    "text": "#eef5ff",
    "sub": "#a3b8d1",
    "muted": "#6e86a3",
    "accent": "#3ddc97",      # 品牌绿：状态/成功/选中
    "accent_dim": "#123a30",
    "primary": "#3277e8",     # 主按钮
    "primary_hover": "#4a8bf5",
    "primary_dim": "#14294a",
    "warn": "#f6bb54",
    "warn_dim": "#3a2d14",
    "danger": "#ff7187",
    "danger_dim": "#3a1a22",
}

FONT_FAMILY = "Microsoft YaHei UI"

CARD_RADIUS = 14
BUTTON_RADIUS = 9
FIELD_RADIUS = 8

_DPI_DONE = False


# --------------------------------------------------------------------------- 基础工具
def font(size=10, weight="normal") -> tuple:
    """统一样式字体元组。"""
    return (FONT_FAMILY, size, weight)


def enable_dpi_awareness() -> None:
    """进程级 DPI 感知（Windows）；失败静默，重复调用无副作用。"""
    global _DPI_DONE
    if _DPI_DONE:
        return
    _DPI_DONE = True
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        return
    except Exception:  # noqa: BLE001 - 老系统没有 shcore
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001 - 拿不到就算了
        pass


def window_icon_path() -> str:
    """窗口图标 assets/hcc.ico：frozen 用 sys._MEIPASS，源码用仓库根目录。"""
    rel = os.path.join("assets", "hcc.ico")
    if getattr(sys, "frozen", False) and getattr(sys, "_MEIPASS", None):
        return os.path.join(sys._MEIPASS, rel)
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), rel)


def _parent_bg(parent) -> str:
    try:
        value = parent.cget("bg")
        return str(value) if value else COLORS["bg"]
    except Exception:  # noqa: BLE001
        return COLORS["bg"]


def _font_size(font_tuple) -> int:
    try:
        return int(font_tuple[1])
    except (TypeError, IndexError, ValueError):
        return 10


def text_width(text: str, font_tuple) -> int:
    """测量文本像素宽（失败时按字符数估算）。"""
    try:
        import tkinter.font as tkfont

        return int(tkfont.Font(font=font_tuple).measure(str(text)))
    except Exception:  # noqa: BLE001 - 没有默认 root 等情况
        return len(str(text)) * 8


def _rounded_points(x1, y1, x2, y2, radius) -> list:
    """圆角矩形顶点（配合 create_polygon smooth=True 得到平滑圆角）。"""
    r = max(0, min(radius, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def round_rect(canvas, x1, y1, x2, y2, radius, **kwargs):
    """在 Canvas 上画圆角矩形（返回 item id）。"""
    return canvas.create_polygon(
        _rounded_points(x1, y1, x2, y2, radius), smooth=True, **kwargs)


def _dot(canvas, cx, cy, radius, **kwargs):
    return canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                              **kwargs)


# --------------------------------------------------------------------------- 窗口
def _apply_dark_titlebar(root) -> None:
    """Windows 10/11 深色标题栏（失败静默，不影响功能）。"""
    if os.name != "nt":
        return
    try:
        root.update_idletasks()
        hwnd = int(root.winfo_id())
        user32 = ctypes.windll.user32
        parent = user32.GetParent(hwnd)
        if parent:
            hwnd = parent
        dwmapi = ctypes.windll.dwmapi
        value = ctypes.c_int(1)
        for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE（Win11/Win10 不同编号）
            try:
                dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))
            except Exception:  # noqa: BLE001 - 老系统没有该属性
                pass
    except Exception:  # noqa: BLE001 - 标题栏美化失败不影响窗口
        pass


def apply_window(root, width, height, *, title=None, icon=True, min_height=None) -> None:
    """统一窗口外观：底色、居中、按屏幕钳制高度、窗口图标、ESC 关闭。"""
    root.configure(bg=COLORS["bg"])
    if title:
        root.title(str(title))
    root.resizable(False, False)
    try:
        screen_w = int(root.winfo_screenwidth())
        screen_h = int(root.winfo_screenheight())
    except Exception:  # noqa: BLE001 - 拿不到屏幕信息时按 1366×768 处理
        screen_w, screen_h = 1366, 768
    max_height = max(360, min(720, screen_h - 120))
    target = min(int(height), max_height)
    if min_height:
        target = min(max(target, int(min_height)), max_height)
    width = max(320, int(width))
    x = max(0, (screen_w - width) // 2)
    y = max(0, (screen_h - target) // 2 - 20)
    root.geometry("%dx%d+%d+%d" % (width, target, x, y))
    if icon:
        path = window_icon_path()
        if path and os.path.isfile(path):
            try:
                root.iconbitmap(path)
            except Exception:  # noqa: BLE001 - 图标格式/环境异常不影响窗口
                pass
    try:
        root.bind("<Escape>", lambda _event: root.destroy())
    except Exception:  # noqa: BLE001
        pass
    _apply_dark_titlebar(root)


# --------------------------------------------------------------------------- 品牌头
def _draw_logo(canvas, size=46):
    """品牌 logo：深色圆角方块 + 绿色波形线（与托盘图标同源）。"""
    canvas.delete("all")
    pad = 1
    round_rect(canvas, pad, pad, size - pad, size - pad, int(size * 0.28),
               fill="#122139", outline=COLORS["line"], width=1)
    # 外圈高光
    round_rect(canvas, pad + 2, pad + 2, size - pad - 2, size - pad - 2,
               int(size * 0.24), fill="", outline=COLORS["accent_dim"], width=1)
    sx = size / 64.0
    points = [(14, 36), (21, 36), (26, 25), (33, 43), (40, 29), (46, 36), (52, 36)]
    flat = []
    for x, y in points:
        flat.extend((x * sx, y * sx))
    canvas.create_line(*flat, fill=COLORS["accent"], width=max(2, int(3 * sx)),
                       smooth=True, capstyle="round")
    _dot(canvas, size * 0.79, size * 0.79, max(2, int(3.4 * sx)),
         fill=COLORS["accent"], outline=COLORS["bg"])


def brand_header(parent, title, subtitle="", *, badge="", version="") -> tk.Frame:
    """品牌头：logo + 标题 + 副标题 + 可选徽标/版本号（紧凑版，给内容留空间）。"""
    bg = _parent_bg(parent)
    frame = tk.Frame(parent, bg=bg)
    frame.columnconfigure(1, weight=1)
    logo = tk.Canvas(frame, width=40, height=40, bg=bg,
                     highlightthickness=0, bd=0)
    logo.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 12))
    _draw_logo(logo, 40)
    tk.Label(frame, text=str(title), bg=bg, fg=COLORS["text"],
             font=font(16, "bold"), anchor="w").grid(
        row=0, column=1, sticky="sw")
    if subtitle:
        tk.Label(frame, text=str(subtitle), bg=bg, fg=COLORS["muted"],
                 font=font(8), anchor="w").grid(
            row=1, column=1, sticky="nw", pady=(1, 0))
    right = tk.Frame(frame, bg=bg)
    right.grid(row=0, column=2, rowspan=2, sticky="e")
    if badge:
        Badge(right, badge, tone="accent").pack(side="right")
    if version:
        tk.Label(right, text=("V%s" % version) if not str(version).upper().startswith("V")
                 else str(version),
                 bg=bg, fg=COLORS["muted"], font=font(8)).pack(
            side="right", padx=(0 if not badge else 8, 0))
    return frame


# --------------------------------------------------------------------------- 卡片
class Card(tk.Frame):
    """圆角卡片容器：标题 + 说明 + body 内容区（内容放在 self.body）。"""

    def __init__(self, parent, title=None, hint=None, pad=16):
        bg = _parent_bg(parent)
        super().__init__(parent, bg=bg)
        self._pad = pad
        self._bg = bg
        self._canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self._canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self._canvas, bg=COLORS["card"])
        self._window = self._canvas.create_window(
            (pad, pad), window=self.body, anchor="nw")
        self._title = str(title or "")
        self._hint = str(hint or "")
        self._header_h = 0
        self.bind("<Configure>", self._on_configure)
        self._canvas.bind("<Configure>", self._on_configure)
        self.body.bind("<Configure>", self._on_body_configure)
        self._redraw()

    # 兼容旧代码：把内容区当普通 Frame 用
    def _on_configure(self, _event=None):
        self._redraw()

    def _on_body_configure(self, _event=None):
        self._redraw()

    def _redraw(self):
        canvas = self._canvas
        try:
            width = canvas.winfo_width()
            if width <= 1:
                width = max(int(self.cget("width") or 0), 320)
            body_req = self.body.winfo_reqheight()
        except tk.TclError:
            return
        header = 0
        if self._title:
            header = 28
        height = header + body_req + self._pad * 2
        canvas.delete("bg")
        round_rect(canvas, 1, 1, width - 1, height - 1, CARD_RADIUS,
                   fill=COLORS["card"], outline=COLORS["line"], width=1,
                   tags="bg")
        if self._title:
            canvas.create_text(self._pad, 12, text=self._title, anchor="w",
                               fill=COLORS["text"], font=font(11, "bold"),
                               tags="bg")
            if self._hint:
                canvas.create_text(width - self._pad, 13, text=self._hint,
                                   anchor="e", fill=COLORS["muted"],
                                   font=font(8), tags="bg")
        try:
            canvas.coords(self._window, self._pad, self._pad + header)
            canvas.itemconfigure(self._window,
                                 width=max(80, width - self._pad * 2))
            # Canvas 默认请求高度是 7c；必须显式设置，否则卡片高度不受控
            canvas.configure(height=height)
        except tk.TclError:
            pass
        # Card 自身高度跟随内容，不撑满父级
        try:
            if int(self.cget("height") or 0) != height:
                self.configure(height=height)
        except tk.TclError:
            pass


# --------------------------------------------------------------------------- 按钮
class Button(tk.Canvas):
    """Canvas 自绘圆角按钮；支持悬停/按下/焦点/禁用。"""

    _KIND_STYLES = {
        "primary": {"fill": "primary", "hover": "primary_hover",
                    "fg": "#ffffff", "outline": None},
        "secondary": {"fill": "card_alt", "hover": "line",
                      "fg": "text", "outline": "line"},
        "ghost": {"fill": None, "hover": "card_alt",
                  "fg": "sub", "outline": "line"},
        "danger": {"fill": "danger", "hover": "#ff8a9b",
                   "fg": "#08130f", "outline": "danger"},
        "link": {"fill": None, "hover": None, "fg": "primary", "outline": None},
    }

    def __init__(self, parent, text, command, *, kind="primary", width=None,
                 height=None, icon="", small=False, enabled=True):
        bg = _parent_bg(parent)
        self._kind = kind if kind in self._KIND_STYLES else "primary"
        self._text = str(text or "")
        self._icon = str(icon or "")
        self._command = command
        self._enabled = bool(enabled)
        self._hover = False
        self._pressed = False
        self._focused = False
        self._small = bool(small)
        self._font = font(9 if small else 10,
                          "bold" if self._kind in ("primary", "danger") else "normal")
        label = self._label()
        need = text_width(label, self._font) + (34 if small else 46)
        if self._kind == "link":
            need = text_width(label, self._font) + 12
        self._width = int(width or need)
        self._height = int(height or (28 if small else 38))
        super().__init__(parent, width=self._width, height=self._height, bg=bg,
                         highlightthickness=0, bd=0, takefocus=1,
                         cursor="hand2" if self._enabled else "arrow")
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Return>", self._on_key)
        self.bind("<space>", self._on_key)
        self._draw()

    def _label(self) -> str:
        if self._icon and self._text:
            return "%s  %s" % (self._icon, self._text)
        return self._icon or self._text

    def _resolve_color(self, name, fallback=""):
        if not name:
            return fallback
        if str(name).startswith("#"):
            return str(name)
        return COLORS.get(name, fallback)

    def _palette(self):
        style = self._KIND_STYLES[self._kind]
        fill = self._resolve_color(style["fill"], "")
        hover = self._resolve_color(style["hover"], fill)
        fg = self._resolve_color(style["fg"], COLORS["text"])
        outline = self._resolve_color(style["outline"], "")
        return fill, hover, fg, outline

    def _draw(self):
        self.delete("all")
        try:
            width = self.winfo_width()
            height = self.winfo_height()
        except tk.TclError:
            return
        if width <= 1:
            width = self._width
        if height <= 1:
            height = self._height
        fill, hover, fg, outline = self._palette()
        if self._kind == "link":
            if not self._enabled:
                color = COLORS["muted"]
            else:
                color = COLORS["primary_hover"] if self._hover else COLORS["primary"]
            self.create_text(width / 2, height / 2, text=self._label(),
                             fill=color, font=self._font, anchor="center")
            if self._hover:
                half = text_width(self._label(), self._font) / 2 + 2
                self.create_line(width / 2 - half, height / 2 + 11,
                                 width / 2 + half, height / 2 + 11,
                                 fill=COLORS["primary"], width=1)
            if self._focused:
                round_rect(self, 2, 2, width - 2, height - 2, BUTTON_RADIUS,
                           fill="", outline=COLORS["primary"], width=1)
            return
        if not self._enabled:
            bg_fill = COLORS["card_alt"] if fill else self["bg"]
            text_color = COLORS["muted"]
            border = COLORS["line_soft"]
        else:
            bg_fill = fill or self["bg"]
            if self._hover:
                bg_fill = hover or bg_fill
            if self._pressed and self._hover:
                bg_fill = hover or bg_fill
            text_color = fg
            border = outline or COLORS["line_soft"]
        round_rect(self, 1, 1, width - 1, height - 1, BUTTON_RADIUS,
                   fill=bg_fill, outline=border, width=1)
        if self._focused and self._enabled:
            round_rect(self, 1.5, 1.5, width - 1.5, height - 1.5, BUTTON_RADIUS,
                       fill="", outline=COLORS["primary"], width=1)
        self.create_text(width / 2, height / 2, text=self._label(),
                         fill=text_color, font=self._font, anchor="center")

    # -- 状态/接口
    def set_enabled(self, enabled: bool):
        self._enabled = bool(enabled)
        try:
            self.configure(cursor="hand2" if self._enabled else "arrow")
        except tk.TclError:
            pass
        self._draw()

    def set_text(self, text: str):
        self._text = str(text or "")
        self._draw()

    def invoke(self):
        """模拟一次点击（QA/单测用）：禁用态不触发，行为与鼠标点击一致。"""
        if not self._enabled or not callable(self._command):
            return None
        return self._command()

    # -- 事件
    def _on_enter(self, _event=None):
        self._hover = True
        self._draw()

    def _on_leave(self, _event=None):
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _event=None):
        if not self._enabled:
            return
        self._pressed = True
        self._draw()

    def _on_release(self, event=None):
        was_pressed = self._pressed
        self._pressed = False
        self._draw()
        if not (self._enabled and was_pressed):
            return
        try:
            inside = (0 <= event.x <= self.winfo_width()
                      and 0 <= event.y <= self.winfo_height())
        except (AttributeError, tk.TclError):
            inside = True
        if inside:
            self.focus_set()
            self.invoke()

    def _on_key(self, _event=None):
        if self._enabled and callable(self._command):
            self.invoke()
        return "break"

    def _on_focus_in(self, _event=None):
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event=None):
        self._focused = False
        self._draw()


# --------------------------------------------------------------------------- 输入框
class Field(tk.Frame):
    """圆角输入框行：左侧标签（必填星号）+ 提示 + 圆角输入区。"""

    def __init__(self, parent, label, value="", *, required=False, hint="",
                 placeholder="", readonly=False, show=None, label_width=None):
        bg = _parent_bg(parent)
        super().__init__(parent, bg=bg)
        self._bg = bg
        self._required = bool(required)
        self._hint = str(hint or "")
        self._placeholder = str(placeholder or "")
        self._placeholder_active = False
        self._error = False
        self.columnconfigure(1, weight=1)

        label_box = tk.Frame(self, bg=bg)
        label_box.grid(row=0, column=0, sticky="w", padx=(0, 14))
        if label_width:
            label_box.configure(width=int(label_width), height=34)
            label_box.pack_propagate(False)   # 固定标签列宽，保证各行输入框对齐
        tk.Label(label_box, text=str(label), bg=bg, fg=COLORS["sub"],
                 font=font(9), anchor="w").pack(side="left")
        if required:
            tk.Label(label_box, text=" *", bg=bg, fg=COLORS["warn"],
                     font=font(9, "bold")).pack(side="left")

        self._box = tk.Canvas(self, bg=bg, height=34, highlightthickness=0, bd=0)
        self._box.grid(row=0, column=1, sticky="ew")
        self.entry = tk.Entry(
            self._box, bd=0, relief="flat", bg=COLORS["bg_soft"],
            fg=COLORS["text"], insertbackground=COLORS["accent"],
            disabledbackground=COLORS["bg_soft"],
            readonlybackground=COLORS["bg_soft"],
            font=font(10), highlightthickness=0, show=show or "")
        self._window = self._box.create_window(14, 17, window=self.entry,
                                               anchor="w")
        self._box.bind("<Configure>", self._on_box_configure)
        if self._hint:
            tk.Label(self, text=self._hint, bg=bg, fg=COLORS["muted"],
                     font=font(8), anchor="w").grid(
                row=1, column=1, sticky="w", pady=(2, 0))

        if readonly:
            self.entry.configure(state="readonly",
                                 fg=COLORS["sub"], cursor="arrow")
            self.entry.insert(0, str(value or ""))
        else:
            if value:
                self.entry.insert(0, str(value))
            elif self._placeholder:
                self._show_placeholder()
            self.entry.bind("<FocusIn>", self._on_focus_in)
            self.entry.bind("<FocusOut>", self._on_focus_out)
        self._draw_box()

    # -- 绘制
    def _on_box_configure(self, _event=None):
        self._draw_box()

    def _draw_box(self):
        try:
            width = self._box.winfo_width()
            height = self._box.winfo_height()
        except tk.TclError:
            return
        if width <= 1:
            width = 320
        if height <= 1:
            height = 34
        self._box.delete("field")
        outline = COLORS["danger"] if self._error else COLORS["line"]
        round_rect(self._box, 1, 1, width - 1, height - 1, FIELD_RADIUS,
                   fill=COLORS["bg_soft"], outline=outline, width=1, tags="field")
        if not self._error:
            round_rect(self._box, 2, 2, width - 2, height - 2, FIELD_RADIUS - 1,
                       fill="", outline=COLORS["line_soft"], width=1,
                       tags="field")
        try:
            self._box.coords(self._window, 14, height / 2)
            self._box.itemconfigure(self._window, width=max(60, width - 28))
            self._box.tag_raise(self._window)   # 输入框要盖在圆角背景之上
        except tk.TclError:
            pass

    # -- 占位符
    def _show_placeholder(self):
        if not self._placeholder or self.entry.get():
            return
        self._placeholder_active = True
        self.entry.configure(fg=COLORS["muted"])
        self.entry.insert(0, self._placeholder)

    def _clear_placeholder(self):
        if not self._placeholder_active:
            return
        self._placeholder_active = False
        self.entry.delete(0, "end")
        self.entry.configure(fg=COLORS["text"])

    def _on_focus_in(self, _event=None):
        self._clear_placeholder()

    def _on_focus_out(self, _event=None):
        if not self.entry.get():
            self._show_placeholder()

    # -- 接口
    def get(self) -> str:
        if self._placeholder_active:
            return ""
        if self.entry.cget("show"):
            return self.entry.get()
        return self.entry.get().strip()

    def set(self, value):
        was_placeholder = self._placeholder_active
        if self.entry.cget("state") == "readonly":
            self.entry.configure(state="normal")
            self.entry.delete(0, "end")
            self.entry.insert(0, str(value or ""))
            self.entry.configure(state="readonly")
            return
        self._placeholder_active = False
        self.entry.delete(0, "end")
        self.entry.insert(0, str(value or ""))
        self.entry.configure(fg=COLORS["text"])
        if not value and self._placeholder and not was_placeholder:
            self._show_placeholder()
        self._draw_box()

    def focus(self):
        try:
            self.entry.focus_set()
        except tk.TclError:
            pass

    def set_error(self, on=True):
        self._error = bool(on)
        self._draw_box()


# --------------------------------------------------------------------------- 下拉选择
_SELECT_ROW_HEIGHT = 28
_SELECT_MAX_ROWS = 8
_ACTIVE_POPUPS: list = []


def _close_active_popups(keep=None) -> None:
    """关闭其它已展开的下拉列表，保证同一时间只有一个弹层（多实例安全）。"""
    for popup in list(_ACTIVE_POPUPS):
        if popup is keep:
            continue
        try:
            popup.close()
        except Exception:  # noqa: BLE001 - 已销毁的弹层忽略
            pass


class _SelectPopup:
    """Select 展开的深色圆角选项弹层（Canvas 自绘 + 键盘操作）。"""

    def __init__(self, select):
        self.select = select
        self.root = tk.Toplevel(select)
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.configure(bg=COLORS["bg"])
        try:
            self.root.attributes("-topmost", True)
        except Exception:  # noqa: BLE001
            pass
        self.options = list(select.options)
        try:
            box_w = int(select._box.winfo_width())
        except tk.TclError:
            box_w = 220
        self.width = max(box_w, 220)
        self.visible = max(1, min(len(self.options), _SELECT_MAX_ROWS))
        self.height = self.visible * _SELECT_ROW_HEIGHT + 12
        try:
            screen_w = select.winfo_screenwidth()
            screen_h = select.winfo_screenheight()
            x = select._box.winfo_rootx()
            y = select._box.winfo_rooty() + select._box.winfo_height() + 2
            if y + self.height > screen_h - 8:
                y = max(8, select._box.winfo_rooty() - self.height - 2)
            x = min(max(8, x), max(8, screen_w - self.width - 8))
        except tk.TclError:
            x = y = 100
        self.root.geometry("%dx%d+%d+%d" % (self.width, self.height, x, y))
        self.canvas = tk.Canvas(self.root, bg=COLORS["bg"], highlightthickness=0,
                                bd=0, width=self.width, height=self.height)
        self.canvas.pack(fill="both", expand=True)
        self.hover = -1
        current = select.get()
        self.cursor = self.options.index(current) if current in self.options else 0
        self.first = 0
        self._closed = False
        self._ensure_visible()
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.root.bind("<MouseWheel>", self._on_wheel)
        self.root.bind("<Up>", lambda _e: self._move(-1))
        self.root.bind("<Down>", lambda _e: self._move(1))
        self.root.bind("<Return>", lambda _e: self._choose(self.cursor))
        self.root.bind("<KP_Enter>", lambda _e: self._choose(self.cursor))
        self.root.bind("<Escape>", lambda _e: self.close())
        self.root.bind("<FocusOut>", self._on_focus_out)
        select._popup = self
        _ACTIVE_POPUPS.append(self)
        self.root.deiconify()
        self.root.lift()
        try:
            self.root.grab_set()
            self.root.focus_force()
        except Exception:  # noqa: BLE001 - 极端环境拿不到焦点也能用鼠标
            pass
        self._draw()

    # -- 绘制
    def _ensure_visible(self):
        if self.cursor < self.first:
            self.first = self.cursor
        elif self.cursor >= self.first + self.visible:
            self.first = self.cursor - self.visible + 1
        self.first = max(0, min(self.first, max(0, len(self.options) - self.visible)))

    def _draw(self):
        canvas = self.canvas
        try:
            canvas.delete("all")
            round_rect(canvas, 0, 0, self.width, self.height, CARD_RADIUS - 4,
                       fill=COLORS["card"], outline=COLORS["line"], width=1)
            for row in range(self.visible):
                index = self.first + row
                if index >= len(self.options):
                    break
                y1 = 6 + row * _SELECT_ROW_HEIGHT
                if index == self.cursor:
                    round_rect(canvas, 4, y1 + 1, self.width - 8,
                               y1 + _SELECT_ROW_HEIGHT - 1, 6,
                               fill=COLORS["primary_dim"], outline="")
                elif index == self.hover:
                    round_rect(canvas, 4, y1 + 1, self.width - 8,
                               y1 + _SELECT_ROW_HEIGHT - 1, 6,
                               fill=COLORS["card_alt"], outline="")
                canvas.create_text(
                    14, y1 + _SELECT_ROW_HEIGHT / 2,
                    text=self.options[index], anchor="w",
                    fill=COLORS["accent"] if index == self.cursor else COLORS["text"],
                    font=font(9))
                if index == self.cursor:
                    canvas.create_text(self.width - 16,
                                       y1 + _SELECT_ROW_HEIGHT / 2,
                                       text="✓", anchor="e", fill=COLORS["accent"],
                                       font=font(9, "bold"))
            total = len(self.options)
            if total > self.visible:
                track_top = 8
                track_h = self.height - 16
                thumb_h = max(18, track_h * self.visible / total)
                max_first = max(1, total - self.visible)
                thumb_top = track_top + (track_h - thumb_h) * (self.first / max_first)
                round_rect(canvas, self.width - 6, thumb_top, self.width - 3,
                           thumb_top + thumb_h, 2, fill=COLORS["line"],
                           outline=COLORS["line"])
        except tk.TclError:
            pass

    # -- 事件
    def _row_at(self, y):
        rel = y - 6
        if rel < 0:
            return None
        row = int(rel // _SELECT_ROW_HEIGHT)
        if 0 <= row < self.visible:
            index = self.first + row
            if 0 <= index < len(self.options):
                return index
        return None

    def _on_motion(self, event):
        index = self._row_at(event.y)
        if index != self.hover:
            self.hover = index if index is not None else -1
            self._draw()

    def _on_click(self, event):
        index = self._row_at(event.y)
        if index is None:
            self.close()
            return
        self._choose(index)

    def _on_wheel(self, event):
        if len(self.options) <= self.visible:
            return
        try:
            delta = int(getattr(event, "delta", 0) or 0)
        except (TypeError, ValueError):
            return
        if not delta:
            return
        step = -1 if delta > 0 else 1
        self.first = max(0, min(self.first + step,
                                len(self.options) - self.visible))
        self._draw()

    def _move(self, step):
        if not self.options:
            return
        self.cursor = max(0, min(self.cursor + step, len(self.options) - 1))
        self._ensure_visible()
        self._draw()
        return "break"

    def _on_focus_out(self, _event=None):
        # 点窗口外/切到其它程序时关闭；鼠标点选项时按钮事件先于 FocusOut
        try:
            self.root.after(120, self._close_if_unfocused)
        except tk.TclError:
            pass

    def _close_if_unfocused(self):
        try:
            focused = self.root.focus_get()
        except (tk.TclError, KeyError):
            focused = None
        if focused is None:
            self.close()

    def _choose(self, index):
        if 0 <= index < len(self.options):
            self.select.set(self.options[index])
        self.close()

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self in _ACTIVE_POPUPS:
            _ACTIVE_POPUPS.remove(self)
        try:
            self.root.grab_release()
        except tk.TclError:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        if getattr(self.select, "_popup", None) is self:
            self.select._popup = None
        try:
            self.select._box.focus_set()
        except tk.TclError:
            pass


class Select(tk.Frame):
    """圆角下拉选择（与 Field 同风格）：点击展开深色列表，支持键盘/滚轮。"""

    def __init__(self, parent, label, options, value="", *, required=False,
                 hint="", placeholder="请选择", label_width=None):
        bg = _parent_bg(parent)
        super().__init__(parent, bg=bg)
        self._bg = bg
        self._required = bool(required)
        self._hint = str(hint or "")
        self._placeholder = str(placeholder or "请选择")
        self._error = False
        self._focused = False
        self._hover = False
        self._popup = None
        self.options = [str(x) for x in (options or []) if str(x).strip()]
        current = str(value or "").strip()
        self._value = current
        self.columnconfigure(1, weight=1)

        label_box = tk.Frame(self, bg=bg)
        label_box.grid(row=0, column=0, sticky="w", padx=(0, 14))
        if label_width:
            label_box.configure(width=int(label_width), height=34)
            label_box.pack_propagate(False)
        tk.Label(label_box, text=str(label), bg=bg, fg=COLORS["sub"],
                 font=font(9), anchor="w").pack(side="left")
        if required:
            tk.Label(label_box, text=" *", bg=bg, fg=COLORS["warn"],
                     font=font(9, "bold")).pack(side="left")

        self._box = tk.Canvas(self, bg=bg, height=34, highlightthickness=0, bd=0,
                              takefocus=1, cursor="hand2")
        self._box.grid(row=0, column=1, sticky="ew")
        self._box.bind("<Configure>", lambda _e: self._draw_box())
        self._box.bind("<Button-1>", lambda _e: self.toggle())
        self._box.bind("<Enter>", self._on_enter)
        self._box.bind("<Leave>", self._on_leave)
        self._box.bind("<Return>", lambda _e: self.toggle())
        self._box.bind("<KP_Enter>", lambda _e: self.toggle())
        self._box.bind("<space>", lambda _e: self.toggle())
        self._box.bind("<Down>", lambda _e: self.toggle())
        self._box.bind("<FocusIn>", self._on_focus_in)
        self._box.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Destroy>", self._on_destroy)
        if self._hint:
            tk.Label(self, text=self._hint, bg=bg, fg=COLORS["muted"],
                     font=font(8), anchor="w").grid(
                row=1, column=1, sticky="w", pady=(2, 0))
        self._draw_box()

    # -- 绘制
    def _draw_box(self):
        try:
            width = self._box.winfo_width()
            height = self._box.winfo_height()
        except tk.TclError:
            return
        if width <= 1:
            width = 280
        if height <= 1:
            height = 34
        self._box.delete("all")
        outline = COLORS["danger"] if self._error else (
            COLORS["primary"] if (self._focused or self._hover) else COLORS["line"])
        round_rect(self._box, 1, 1, width - 1, height - 1, FIELD_RADIUS,
                   fill=COLORS["bg_soft"], outline=outline, width=1)
        if not self._error:
            round_rect(self._box, 2, 2, width - 2, height - 2, FIELD_RADIUS - 1,
                       fill="", outline=COLORS["line_soft"], width=1)
        value = self._value if self._value in self.options else ""
        if value:
            self._box.create_text(14, height / 2, text=value, anchor="w",
                                  fill=COLORS["text"], font=font(10))
        else:
            self._box.create_text(14, height / 2, text=self._placeholder,
                                  anchor="w", fill=COLORS["muted"], font=font(10))
        # 右侧下箭头
        cx = width - 16
        cy = height / 2
        self._box.create_line(cx - 4, cy - 2, cx, cy + 2, cx + 4, cy - 2,
                              fill=COLORS["sub"], width=2,
                              capstyle="round", joinstyle="round")

    # -- 事件
    def _on_enter(self, _event=None):
        self._hover = True
        self._draw_box()

    def _on_leave(self, _event=None):
        self._hover = False
        self._draw_box()

    def _on_focus_in(self, _event=None):
        self._focused = True
        self._draw_box()

    def _on_focus_out(self, _event=None):
        self._focused = False
        self._draw_box()

    def _on_destroy(self, _event=None):
        # 父窗口关闭时同步收起弹层，避免残留 Toplevel
        self._close_popup()

    # -- 展开/收起
    def toggle(self):
        if self._popup is not None:
            self._popup.close()
            return
        if not self.options:
            return
        try:
            _close_active_popups()
            _SelectPopup(self)
        except tk.TclError:
            self._popup = None

    def _close_popup(self):
        if self._popup is not None:
            self._popup.close()

    # -- 接口
    def get(self) -> str:
        return self._value

    def set(self, value):
        self._value = str(value or "").strip()
        self._close_popup()
        self._draw_box()

    def set_options(self, options, value=None):
        self.options = [str(x) for x in (options or []) if str(x).strip()]
        if value is not None:
            target = str(value or "")
        else:
            target = self._value
        self._value = target if target in self.options else ""
        self._close_popup()
        self._draw_box()

    def focus(self):
        try:
            self._box.focus_set()
        except tk.TclError:
            pass

    def set_error(self, on=True):
        self._error = bool(on)
        self._draw_box()


# --------------------------------------------------------------------------- 复选框
class Checkbox(tk.Frame):
    """自绘圆角复选框（选中绿色勾）。"""

    def __init__(self, parent, text, variable):
        bg = _parent_bg(parent)
        super().__init__(parent, bg=bg, cursor="hand2")
        self._variable = variable
        self._bg = bg
        self._box = tk.Canvas(self, width=20, height=20, bg=bg,
                              highlightthickness=0, bd=0, cursor="hand2")
        self._box.pack(side="left")
        self._label = tk.Label(self, text=str(text), bg=bg, fg=COLORS["sub"],
                               font=font(9), cursor="hand2")
        self._label.pack(side="left", padx=(8, 0))
        self._box.bind("<Button-1>", self._toggle)
        self._label.bind("<Button-1>", self._toggle)
        try:
            self._trace = variable.trace_add("write", self._on_var_change)
        except Exception:  # noqa: BLE001 - 老 Tk 没有 trace_add
            self._trace = None
            try:
                variable.trace("w", self._on_var_change)
            except Exception:
                pass
        self._draw()

    def _on_var_change(self, *_args):
        self._draw()

    def _toggle(self, _event=None):
        try:
            self._variable.set(not bool(self._variable.get()))
        except Exception:  # noqa: BLE001
            pass
        self._draw()

    def _draw(self):
        self._box.delete("all")
        checked = bool(self._variable.get())
        fill = COLORS["accent"] if checked else COLORS["bg_soft"]
        outline = COLORS["accent"] if checked else COLORS["line"]
        round_rect(self._box, 1, 1, 19, 19, 5, fill=fill, outline=outline, width=1)
        if checked:
            self._box.create_line(5, 10, 9, 14, 15, 6, fill="#08130f",
                                  width=2, capstyle="round", joinstyle="round")


# --------------------------------------------------------------------------- 徽标
class Badge(tk.Canvas):
    """圆角胶囊徽标。"""

    _TONES = {
        "accent": ("accent_dim", "accent"),
        "warn": ("warn_dim", "warn"),
        "danger": ("danger_dim", "danger"),
        "muted": ("card_alt", "muted"),
        "primary": ("primary_dim", "primary"),
    }

    def __init__(self, parent, text, tone="accent"):
        bg = _parent_bg(parent)
        self._tone = tone if tone in self._TONES else "accent"
        self._text = str(text or "")
        self._font = font(8, "bold")
        self._req_width = text_width(self._text, self._font) + 20
        super().__init__(parent, width=self._req_width, height=22, bg=bg,
                         highlightthickness=0, bd=0)
        self.bind("<Configure>", lambda _e: self._draw())
        self._draw()

    def _draw(self):
        self.delete("all")
        fill_key, fg_key = self._TONES[self._tone]
        try:
            width = self.winfo_width()
        except tk.TclError:
            width = self._req_width
        if width <= 1:
            width = self._req_width
        round_rect(self, 1, 1, width - 1, 21, 10,
                   fill=COLORS[fill_key], outline=COLORS[fill_key], width=1)
        self.create_text(width / 2, 11, text=self._text,
                         fill=COLORS[fg_key], font=self._font, anchor="center")


# --------------------------------------------------------------------------- 错误条
class ErrorBanner(tk.Frame):
    """琥珀/红色错误条（默认隐藏）。"""

    def __init__(self, parent, tone="danger"):
        bg = _parent_bg(parent)
        super().__init__(parent, bg=bg)
        self._tone = tone if tone in ("danger", "warn") else "danger"
        self._bg = bg
        dim = "danger_dim" if self._tone == "danger" else "warn_dim"
        self.configure(bg=COLORS[dim])
        self._bar = tk.Frame(self, bg=COLORS[self._tone], width=3)
        self._bar.pack(side="left", fill="y")
        self._label = tk.Label(self, text="", bg=COLORS[dim],
                               fg=COLORS[self._tone], font=font(9),
                               anchor="w", justify="left", wraplength=520)
        self._label.pack(side="left", fill="x", expand=True, padx=(10, 12),
                         pady=8)
        self.bind("<Configure>", self._on_configure)

    def _on_configure(self, _event=None):
        try:
            wrap = max(120, self.winfo_width() - 40)
            self._label.configure(wraplength=wrap)
        except tk.TclError:
            pass

    def show(self, message):
        self._label.configure(text=str(message or ""))
        if not self.winfo_ismapped():
            self.pack(fill="x")

    def hide(self):
        try:
            self.pack_forget()
        except tk.TclError:
            pass


# --------------------------------------------------------------------------- 进度条
class ProgressBar(tk.Canvas):
    """圆角进度条；set(ratio,text) 更新，set_indeterminate(on) 走不确定动画。"""

    def __init__(self, parent, height=None):
        bg = _parent_bg(parent)
        self._bg = bg
        self._ratio = 0.0
        self._text = ""
        self._indeterminate = False
        self._anim_job = None
        self._offset = 0.0
        base = int(height or 8)
        super().__init__(parent, height=base, bg=bg, highlightthickness=0, bd=0)
        self._base_height = base
        self.bind("<Destroy>", self._on_destroy)
        self._draw()

    def _on_destroy(self, _event=None):
        self._cancel_anim()

    def _cancel_anim(self):
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:  # noqa: BLE001
                pass
            self._anim_job = None

    def _bar_height(self) -> int:
        return 8 if self._text else self._base_height

    def _draw(self):
        self.delete("all")
        try:
            width = self.winfo_width()
        except tk.TclError:
            return
        if width <= 1:
            width = 320
        bar_h = self._bar_height()
        offset_y = 0
        if self._text:
            self.create_text(0, 0, text=self._text, anchor="nw",
                             fill=COLORS["sub"], font=font(8))
            offset_y = 14
            self.configure(height=offset_y + bar_h)
        else:
            self.configure(height=bar_h)
        y1 = offset_y + 1
        y2 = offset_y + bar_h - 1
        round_rect(self, 0, y1, width, y2, 4, fill=COLORS["line_soft"],
                   outline=COLORS["line_soft"])
        if self._indeterminate:
            seg = max(40, width * 0.25)
            start = (self._offset % 1.0) * (width + seg) - seg
            x1 = max(0, start)
            x2 = min(width, start + seg)
            if x2 > x1:
                round_rect(self, x1, y1, x2, y2, 4,
                           fill=COLORS["accent"], outline=COLORS["accent"])
            return
        ratio = max(0.0, min(1.0, float(self._ratio)))
        if ratio > 0:
            fill_w = max(8, width * ratio)
            round_rect(self, 0, y1, fill_w, y2, 4,
                       fill=COLORS["accent"], outline=COLORS["accent"])

    def set(self, ratio: float, text: str = ""):
        self._indeterminate = False
        self._cancel_anim()
        self._ratio = max(0.0, min(1.0, float(ratio or 0)))
        self._text = str(text or "")
        self._draw()

    def set_indeterminate(self, on=True):
        self._indeterminate = bool(on)
        self._cancel_anim()
        if self._indeterminate:
            self._offset = 0.0

            def tick():
                if not self._indeterminate:
                    return
                self._offset = (self._offset + 0.04) % 1.0
                self._draw()
                try:
                    self._anim_job = self.after(40, tick)
                except tk.TclError:
                    self._anim_job = None

            tick()
        else:
            self._draw()


# --------------------------------------------------------------------------- 滚动区
class ScrollArea(tk.Frame):
    """Canvas + 自绘细滚动条 + 滚轮；内容放在 self.body。"""

    def __init__(self, parent, bg=None):
        bg = bg or _parent_bg(parent)
        super().__init__(parent, bg=bg)
        self._bg = bg
        self._first = 0.0
        self._last = 1.0
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar = tk.Canvas(self, width=10, bg=bg,
                                   highlightthickness=0, bd=0)
        self.scrollbar.pack(side="right", fill="y", padx=(4, 0))
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.body = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window((0, 0), window=self.body,
                                                 anchor="nw")
        self.body.bind("<Configure>", self._on_body_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.bind("<Enter>", self._bind_wheel)
        self.bind("<Leave>", self._unbind_wheel)
        self.scrollbar.bind("<ButtonPress-1>", self._on_bar_press)
        self.scrollbar.bind("<B1-Motion>", self._on_bar_drag)
        self.scrollbar.bind("<ButtonRelease-1>", self._on_bar_release)
        self._drag = {"active": False, "offset": 0.0}
        self._draw_bar()

    # -- 内容/尺寸同步
    def _on_body_configure(self, _event=None):
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        except tk.TclError:
            pass

    def _on_canvas_configure(self, event=None):
        try:
            width = event.width if event is not None else self.canvas.winfo_width()
            self.canvas.itemconfigure(self._window, width=max(80, width))
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            self._draw_bar()
        except tk.TclError:
            pass

    def _on_scroll(self, first, last):
        try:
            first = float(first)
            last = float(last)
        except (TypeError, ValueError):
            return
        self._first, self._last = first, last
        # 内容不足一屏时隐藏滚动条，画面更干净
        try:
            if first <= 0.0 and last >= 1.0:
                if self.scrollbar.winfo_ismapped():
                    self.scrollbar.pack_forget()
            elif not self.scrollbar.winfo_ismapped():
                self.scrollbar.pack(side="right", fill="y", padx=(4, 0))
        except tk.TclError:
            pass
        self._draw_bar()

    def _draw_bar(self):
        bar = self.scrollbar
        try:
            bar.delete("all")
            height = bar.winfo_height()
            if height <= 1:
                return
            bar.create_line(5, 4, 5, height - 4, fill=COLORS["line_soft"], width=2)
            frac = max(0.0, min(1.0, self._last - self._first))
            if frac >= 0.999:
                return
            top = self._first * height
            bottom = top + max(28.0, frac * height)
            if bottom > height:
                bottom = height
                top = max(0.0, bottom - max(28.0, frac * height))
            round_rect(bar, 2, top + 2, 8, bottom - 2, 3,
                       fill=COLORS["line"], outline=COLORS["line"])
        except tk.TclError:
            pass

    # -- 拖动
    def _on_bar_press(self, event):
        try:
            height = max(1, self.scrollbar.winfo_height())
            thumb_top = self._first * height
            thumb_h = max(28.0, (self._last - self._first) * height)
            if thumb_top <= event.y <= thumb_top + thumb_h:
                self._drag = {"active": True, "offset": event.y - thumb_top}
            else:
                # 点击空白处：直接跳到该位置
                frac = max(0.0, min(1.0, (event.y - thumb_h / 2) / height))
                self.canvas.yview_moveto(frac)
        except tk.TclError:
            pass

    def _on_bar_drag(self, event):
        if not self._drag.get("active"):
            return
        try:
            height = max(1, self.scrollbar.winfo_height())
            frac = (event.y - self._drag.get("offset", 0.0)) / height
            self.canvas.yview_moveto(max(0.0, min(1.0, frac)))
        except tk.TclError:
            pass

    def _on_bar_release(self, _event=None):
        self._drag["active"] = False

    # -- 滚轮
    def _bind_wheel(self, _event=None):
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)

    def _unbind_wheel(self, _event=None):
        try:
            self.canvas.unbind_all("<MouseWheel>")
        except tk.TclError:
            pass

    def _on_wheel(self, event):
        try:
            delta = int(getattr(event, "delta", 0) or 0)
            if delta == 0:
                return
            self.canvas.yview_scroll(int(-delta / 120), "units")
        except tk.TclError:
            pass


# --------------------------------------------------------------------------- 状态点
def status_dot(parent, tone="accent", size=8) -> tk.Canvas:
    """彩色状态圆点（带浅色光晕）。"""
    bg = _parent_bg(parent)
    color = COLORS.get(tone, COLORS["accent"]) if tone in COLORS else COLORS["accent"]
    canvas_size = int(size) * 2 + 6
    canvas = tk.Canvas(parent, width=canvas_size, height=canvas_size, bg=bg,
                       highlightthickness=0, bd=0)
    center = canvas_size / 2
    _dot(canvas, center, center, int(size) / 2 + 2, fill="", outline=color, width=1)
    _dot(canvas, center, center, int(size) / 2, fill=color, outline=color)
    return canvas


# --------------------------------------------------------------------------- 托盘图标
def make_tray_icon(color: str, size=64):
    """品牌波形圆角方块 + 右下状态圆点；PIL 缺失时返回 None。"""
    if Image is None or ImageDraw is None:  # pragma: no cover - 依赖缺失兜底
        return None
    size = max(16, int(size or 64))
    scale = size / 64.0
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        [round(2 * scale), round(2 * scale), round(62 * scale), round(62 * scale)],
        radius=round(16 * scale), fill="#122139", outline="#22395a", width=1)
    draw.rounded_rectangle(
        [round(8 * scale), round(10 * scale), round(56 * scale), round(50 * scale)],
        radius=round(8 * scale), outline="#1a2c46", width=1)
    points = [(13, 33), (21, 33), (27, 22), (34, 42), (41, 27), (47, 33), (53, 33)]
    flat = [(round(x * scale), round(y * scale)) for x, y in points]
    width = max(2, round(4 * scale))
    if hasattr(draw, "line"):
        try:
            draw.line(flat, fill=color, width=width, joint="curve")
        except TypeError:  # 老版本 Pillow 不支持 joint
            draw.line(flat, fill=color, width=width)
    # 右下角状态圆点（带底色描边，16px 下也清晰）
    r = max(3, round(8 * scale))
    cx = cy = round(size - r - 4 * scale)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color, outline="#122139",
                 width=max(1, round(2 * scale)))
    return image
