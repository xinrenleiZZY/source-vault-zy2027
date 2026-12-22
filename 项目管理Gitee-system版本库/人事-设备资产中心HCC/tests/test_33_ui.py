# -*- coding: utf-8 -*-
"""HCC 3.3 UI 美化验收测试（可自动化部分）。

覆盖契约 docs/HCC-3.3-UI美化契约.md：
- `collector/ui_kit.py` 设计令牌与纯函数：COLORS 关键色值/数量、FONT_FAMILY、font()、
  round_rect 圆角几何（点数量/顺序/半径钳制）、window_icon_path（源码/frozen）、
  make_tray_icon（PIL 可用尺寸正确、PIL 缺失返回 None 不抛）；
- 设计系统 API 与旧 UI 辅助方法名保持（hasattr，防止 UI 重写破坏调用方）；
- 版本一致性 3.7.1（服务端/两端托盘/profile 默认/static ?v=/main.py --version）；
- 隐藏 Tk 窗口（withdraw）下 Button.invoke 行为与各组件创建/销毁无异常；Tk 不可用自动 skip；
- build/screenshots/before|after 截图存在且尺寸合理；Web 静态资源与 3.3 一致。

不联网、不显示真实窗口、不修改截图与实现文件。
"""
import base64
import io
import pathlib
import sys

import pytest

import admin_tray as admin_module
from collector import agent as agent_module
from collector import profile_store, ui_kit, updater

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"
SCREENSHOT_DIR = ROOT / "build" / "screenshots"


# ---------------------------------------------------------------- 设计令牌 / 纯函数
def test_design_tokens_match_contract():
    expected = {
        "bg": "#080f19",
        "bg_soft": "#0b1524",
        "card": "#101c2e",
        "card_alt": "#14243a",
        "line": "#22395a",
        "line_soft": "#1a2c46",
        "text": "#eef5ff",
        "sub": "#a3b8d1",
        "muted": "#6e86a3",
        "accent": "#3ddc97",
        "accent_dim": "#123a30",
        "primary": "#3277e8",
        "primary_hover": "#4a8bf5",
        "primary_dim": "#14294a",
        "warn": "#f6bb54",
        "warn_dim": "#3a2d14",
        "danger": "#ff7187",
        "danger_dim": "#3a1a22",
    }
    assert ui_kit.COLORS == expected
    assert ui_kit.FONT_FAMILY == "Microsoft YaHei UI"


def test_font_helper():
    assert ui_kit.font() == ("Microsoft YaHei UI", 10, "normal")
    assert ui_kit.font(11, "bold") == ("Microsoft YaHei UI", 11, "bold")
    assert ui_kit.font(8) == ("Microsoft YaHei UI", 8, "normal")


def test_enable_dpi_awareness_is_idempotent_and_safe():
    ui_kit.enable_dpi_awareness()
    ui_kit.enable_dpi_awareness()  # 重复调用无副作用
    assert ui_kit._DPI_DONE is True


class _FakeCanvas:
    """只记录 create_polygon 的假 Canvas，验证 round_rect 几何而不创建 Tk 窗口。"""

    def __init__(self):
        self.polygons = []

    def create_polygon(self, points, **kwargs):
        self.polygons.append((list(points), kwargs))
        return 7


def test_round_rect_geometry_points_order_and_radius_clamp():
    canvas = _FakeCanvas()
    item = ui_kit.round_rect(canvas, 10, 20, 110, 70, 14, fill="#101c2e", outline="#22395a")
    assert item == 7
    points, kwargs = canvas.polygons[0]
    assert kwargs == {"fill": "#101c2e", "outline": "#22395a", "smooth": True}
    # 12 个顶点（24 个数）：左上角起点 → 上边 → 右上 → 右边 → 右下 → 下边 → 左下 → 左边 → 回到起点
    assert len(points) == 24
    assert points[0:2] == [24, 20]        # x1 + r, y1
    assert points[2:4] == [96, 20]        # x2 - r, y1
    assert points[4:6] == [110, 20]       # x2, y1
    assert points[6:8] == [110, 34]       # x2, y1 + r
    assert points[8:10] == [110, 56]      # x2, y2 - r
    assert points[10:12] == [110, 70]     # x2, y2
    assert points[12:14] == [96, 70]
    assert points[14:16] == [24, 70]
    assert points[16:18] == [10, 70]
    assert points[18:20] == [10, 56]
    assert points[20:22] == [10, 34]
    assert points[22:24] == [10, 20]      # 闭合回起点

    # 半径超过短边一半时自动钳制：10x10 矩形 + 999 → r=5
    clamped = ui_kit._rounded_points(0, 0, 10, 10, 999)
    assert clamped[0:2] == [5, 0]
    assert clamped[4:6] == [10, 0]
    assert clamped[22:24] == [0, 0]


def test_window_icon_path_source_mode(monkeypatch):
    monkeypatch.delattr(ui_kit.sys, "frozen", raising=False)
    monkeypatch.delattr(ui_kit.sys, "_MEIPASS", raising=False)
    path = ui_kit.window_icon_path()
    assert path == str(ROOT / "assets" / "hcc.ico")
    assert pathlib.Path(path).is_file(), "源码模式应指向仓库 assets/hcc.ico"


def test_window_icon_path_frozen_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(ui_kit.sys, "frozen", True, raising=False)
    monkeypatch.setattr(ui_kit.sys, "_MEIPASS", str(tmp_path), raising=False)
    assert ui_kit.window_icon_path() == str(tmp_path / "assets" / "hcc.ico")


def test_make_tray_icon_with_pil():
    from PIL import Image

    image = ui_kit.make_tray_icon(ui_kit.COLORS["accent"])
    assert isinstance(image, Image.Image)
    assert image.size == (64, 64)
    assert image.mode == "RGBA"
    assert image.getbbox() is not None  # 确实画了东西，不是全透明

    small = ui_kit.make_tray_icon(ui_kit.COLORS["warn"], 16)
    assert small.size == (16, 16)
    # 尺寸下限 16，避免托盘图标糊成点
    assert ui_kit.make_tray_icon(ui_kit.COLORS["danger"], 8).size == (16, 16)


def test_make_tray_icon_without_pil_returns_none(monkeypatch):
    monkeypatch.setattr(ui_kit, "Image", None)
    monkeypatch.setattr(ui_kit, "ImageDraw", None)
    assert ui_kit.make_tray_icon(ui_kit.COLORS["accent"]) is None


def test_ui_kit_public_api_exists():
    for name in (
        "COLORS", "FONT_FAMILY", "font", "enable_dpi_awareness", "apply_window",
        "brand_header", "Card", "Button", "Field", "Checkbox", "Badge",
        "ErrorBanner", "ProgressBar", "ScrollArea", "status_dot",
        "make_tray_icon", "window_icon_path", "round_rect",
    ):
        assert hasattr(ui_kit, name), "ui_kit 缺少设计系统 API：%s" % name
    assert callable(ui_kit.font) and callable(ui_kit.round_rect)
    assert hasattr(ui_kit.Button, "invoke") and callable(ui_kit.Button.invoke)


# ---------------------------------------------------------------- 旧 UI 辅助方法名保持
def test_agent_ui_helper_names_preserved():
    for name in (
        "_hover_button", "_entry", "_form_section", "_form_entry", "_card",
        "_status_rows", "_style", "_notice_dialog", "_return_confirm_dialog",
        "edit_profile", "show_status", "check_update", "apply_update_now",
        # 3.3 新增更新进度窗
        "_open_update_window", "_apply_update_with_window", "_apply_update_core",
    ):
        assert hasattr(agent_module.Agent, name), "Agent 缺少方法：%s" % name
    # 托盘图标对外函数名保持（内部改走 ui_kit）
    assert hasattr(agent_module, "make_icon")
    assert callable(agent_module.make_icon)


def test_admin_ui_helper_names_preserved():
    for name in (
        "edit_config", "status_line", "toggle_auto_update", "check_update",
        "apply_update_now", "_update_log_path", "_auto_update_allowed",
    ):
        assert hasattr(admin_module.AdminTray, name), "AdminTray 缺少方法：%s" % name
    assert hasattr(admin_module, "make_icon")
    assert callable(admin_module.make_icon)


# ---------------------------------------------------------------- 版本一致性
def test_versions_are_363(capsys, monkeypatch):
    from server.api import APP_VERSION

    assert APP_VERSION == "3.7.1"
    assert agent_module.VERSION == "3.7.1"
    assert admin_module.VERSION == "3.7.1"
    assert profile_store.DEFAULTS["托盘版本"] == "3.7.1"
    # updater 客户端代码未改（USER_AGENT 仍 3.3）
    assert updater.USER_AGENT.startswith("HCC-Updater/")

    import main as main_module

    monkeypatch.setattr(sys, "argv", ["main.py", "--version"])
    assert main_module.main() == 0
    assert "HCC Agent 3.7.1" in capsys.readouterr().out


def test_static_assets_and_web_contract_35():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    styles = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")

    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    # 3.1/3.2 契约的 DOM/接口保持不变（Web 只做视觉打磨）
    assert 'data-view="parts"' in index
    assert "待验收归还" in index
    assert 'id="releaseVersion"' in index
    assert "自动更新" in index
    assert "/api/source/version?target=agent" in app_js
    assert "/api/parts-changes" in app_js
    # 3.3 视觉令牌仍在 CSS 中（深色设计系统）
    assert ":root" in styles
    assert "--bg:" in styles
    assert "--green:" in styles and "--blue:" in styles
    assert "--radius:" in styles and "--shadow-card:" in styles
    assert "Web 管理端样式" in styles.splitlines()[1]


# ---------------------------------------------------------------- 截图验收（存在 + 尺寸合理）
def _image_size(path: pathlib.Path):
    from PIL import Image

    with Image.open(path) as image:
        return image.size


def test_screenshots_exist_and_sizes_reasonable():
    after = SCREENSHOT_DIR / "after"
    before = SCREENSHOT_DIR / "before"
    assert after.is_dir(), "缺少 build/screenshots/after"
    assert before.is_dir(), "缺少 build/screenshots/before"

    after_windows = (
        "01-first-config.png", "02-profile.png", "03-status.png",
        "04-return-confirm.png", "05-notice.png", "06-admin-config.png",
        "07-update.png",
    )
    before_windows = (
        "01-first-config.png", "02-profile.png", "03-status.png",
        "04-return-confirm.png", "05-notice.png", "06-admin-config.png",
    )
    for name in after_windows:
        path = after / name
        assert path.is_file(), "缺少 after 截图：%s" % name
        width, height = _image_size(path)
        assert 400 <= width <= 900 and 250 <= height <= 900, (name, width, height)
    for name in before_windows:
        path = before / name
        assert path.is_file(), "缺少 before 截图：%s" % name
        width, height = _image_size(path)
        assert 300 <= width <= 900 and 200 <= height <= 900, (name, width, height)

    # 响应式 Web 截图：1366×768 与 1920×1080 两种分辨率
    for view in ("deploy", "employees", "machines", "machines-modal", "overview", "parts"):
        for width, height in ((1366, 768), (1920, 1080)):
            path = after / ("web-%s-%dx%d.png" % (view, width, height))
            assert path.is_file(), "缺少 Web 截图：%s" % path.name
            assert _image_size(path) == (width, height)
    # 3.3 新增配件更换空状态截图（契约 §3.8 空状态）
    assert (after / "web-parts-empty-1366x768.png").is_file()


# ---------------------------------------------------------------- 隐藏 Tk 窗口组件冒烟
@pytest.fixture(scope="module")
def tk_root():
    """隐藏 Tk 根窗口（模块内复用，避免反复创建/销毁 Tk 解释器导致环境性失败）。

    无桌面 / 无 Tk 的环境自动 skip 两个 Tk 用例。
    """
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        root.update_idletasks()
    except Exception as exc:  # noqa: BLE001 - 无桌面/无 Tk 时自动跳过
        pytest.skip("当前环境 Tk 不可用：%r" % exc)
    yield root
    try:
        root.destroy()
    except Exception:  # noqa: BLE001 - 解释器已退出时忽略
        pass


def test_button_invoke_with_hidden_tk(tk_root):
    calls = []
    button = ui_kit.Button(tk_root, "保存", lambda: calls.append("click"))
    button.pack()
    tk_root.update_idletasks()

    button.invoke()
    assert calls == ["click"]
    button.set_enabled(False)
    button.invoke()          # 禁用态不触发
    assert calls == ["click"]
    button.set_enabled(True)
    button.set_text("再次保存")
    button.invoke()
    assert calls == ["click", "click"]
    assert button._text == "再次保存"
    # 其它 kind 均可创建
    for kind in ("primary", "secondary", "ghost", "danger", "link"):
        ui_kit.Button(tk_root, kind, lambda: None, kind=kind, small=True)
    for child in list(tk_root.winfo_children()):
        child.destroy()


def test_components_create_and_destroy_with_hidden_tk(tk_root):
    import tkinter as tk

    root = tk_root
    ui_kit.apply_window(root, 660, 720, title="HCC 3.3 QA")
    header = ui_kit.brand_header(
        root, "HCC 主机资产中心", "测试副标题",
        badge="首次配置", version="3.7.1",
    )
    header.pack()

    card = ui_kit.Card(root, "测试卡片", hint="hint")
    card.pack()

    field = ui_kit.Field(card.body, "姓名", "张三", required=True)
    field.pack()
    assert field.get() == "张三"
    field.set("李四")
    assert field.get() == "李四"
    field.set_error(True)
    field.set_error(False)

    variable = tk.BooleanVar(root, value=True)
    checkbox = ui_kit.Checkbox(card.body, "自动采集", variable)
    checkbox.pack()

    badge = ui_kit.Badge(root, "已绑定", "accent")
    badge.pack()
    ui_kit.status_dot(root, "accent", 8).pack()

    bar = ui_kit.ProgressBar(root)
    bar.pack()
    bar.set(0.5, "50%")
    bar.set(1.0)
    bar.set_indeterminate(True)
    bar.set_indeterminate(False)

    area = ui_kit.ScrollArea(root)
    area.pack()
    tk.Frame(area.body).pack()

    banner = ui_kit.ErrorBanner(root)
    banner.pack()
    banner.show("测试错误提示")
    banner.hide()

    root.update_idletasks()
    # 销毁时不抛异常（ProgressBar 动画/滚动条绑定应在 <Destroy> 中清理）
    for child in list(root.winfo_children()):
        child.destroy()


def test_tray_icon_image_bytes_are_png():
    """托盘图标可被 PIL 正常编码/解码（打包前自检用）。"""
    image = ui_kit.make_tray_icon(ui_kit.COLORS["accent"], 32)
    assert image is not None
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    payload = buffer.getvalue()
    assert len(payload) > 100
    assert base64.b64encode(payload)  # 可编码为 base64（pystray 接受 PIL Image）

