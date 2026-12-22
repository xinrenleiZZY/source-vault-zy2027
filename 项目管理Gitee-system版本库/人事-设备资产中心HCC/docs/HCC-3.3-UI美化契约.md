# HCC 3.3 UI 美化契约（设计系统 + 各窗口规范）

> 目标：把客户端应用从「功能可用的 Tk 界面」升级为**统一设计语言的产品级界面**。
> 用户明确：美化是重要任务。要求视觉明显提升、可截图验收，且**不改任何业务逻辑/接口/字段**。

## 0. 版本与范围

- 版本保持 `3.3.0`（新增 UI 设计系统，不改数据契约）；`APP_VERSION`、`collector/agent.py VERSION`、`admin_tray.py VERSION`、`profile_store` 默认版本、`main.py --version`、static `?v=` 统一 `3.3.0`。
- 范围：
  1. 新增设计系统模块 `collector/ui_kit.py`（两个托盘共用，仅 tkinter 标准库）。
  2. 员工端托盘：首次配置/人员资料、状态窗、归还二次确认、提示窗、**新增更新进度窗**、托盘图标。
  3. 管理端托盘：连接设置窗、托盘图标。
  4. Web 管理页：视觉细节打磨（不改功能）。
- 不做：业务逻辑、接口、字段、托盘菜单项语义、更新流程、动画视频等。

## 1. 设计令牌（必须统一）

```python
COLORS = {
    "bg":        "#080f19",   # 窗口底色（比现在更深一点，衬托卡片）
    "bg_soft":   "#0b1524",
    "card":      "#101c2e",   # 卡片
    "card_alt":  "#14243a",   # 卡片内嵌/悬停
    "line":      "#22395a",   # 卡片描边
    "line_soft": "#1a2c46",
    "text":      "#eef5ff",
    "sub":       "#a3b8d1",
    "muted":     "#6e86a3",
    "accent":    "#3ddc97",   # 品牌绿：状态/成功/选中
    "accent_dim": "#123a30",
    "primary":   "#3277e8",   # 主按钮
    "primary_hover": "#4a8bf5",
    "primary_dim":  "#14294a",
    "warn":      "#f6bb54",
    "warn_dim":  "#3a2d14",
    "danger":    "#ff7187",
    "danger_dim": "#3a1a22",
}
FONT_FAMILY = "Microsoft YaHei UI"   # 回退 Segoe UI / 微软雅黑
```

字号：大标题 20 bold / 窗口标题 17 bold / 卡片标题 11 bold / 正文 10 / 次要 9 / 微小 8。
间距：4 的倍数（4/8/12/16/20/24）；卡片内边距 16~18；窗口左右边距 24~28。
圆角：卡片 14；按钮 9；输入框 8；徽标 999（胶囊）；进度条 4。
窗口：居中打开、不可拉伸（除非列表）、底部固定操作区、按屏幕高度自适应（`min(设计高度, 屏幕高-120)`），内容超出时用滚动区。

## 2. 设计系统 API（`collector/ui_kit.py`，员工端/管理端共用）

> 用 Canvas 自绘圆角/悬停/焦点，避免 Tk 原生方块感。**禁止引入第三方依赖**；PIL 仅托盘图标可用（已有依赖）。

```python
COLORS, FONT_FAMILY
def font(size=10, weight="normal") -> tuple          # ("Microsoft YaHei UI", size, weight)
def enable_dpi_awareness() -> None                   # 进程级：SetProcessDpiAwareness(1)，失败静默
def apply_window(root, width, height, *, title=None, icon=True, min_height=None) -> None
                                                     # 底色、居中、按屏幕钳制高度、窗口图标(hcc.ico)、ESC 关闭绑定
def brand_header(parent, title, subtitle="", *, badge="", version="") -> tk.Frame
                                                     # 左侧 logo（Canvas 画：圆角方块+波形线），标题、副标题、可选徽标/版本
class Card(tk.Frame):                                # 圆角卡片容器
    def __init__(self, parent, title=None, hint=None, pad=16)
    body: tk.Frame                                   # 往这里放内容
class Button(tk.Canvas):                             # 圆角按钮（Canvas 自绘）
    def __init__(self, parent, text, command, *, kind="primary", width=None,
                 height=None, icon="", small=False, enabled=True)
    def set_enabled(self, enabled: bool)
    def set_text(self, text)
# kind: primary(蓝) / secondary(深蓝底) / ghost(透明描边) / danger(红) / link(文字链)
class Field(tk.Frame):                               # 圆角输入框 + 左侧标签 + 必填星号 + 提示
    def __init__(self, parent, label, value="", *, required=False, hint="",
                 placeholder="", readonly=False, show=None, label_width=None)
    entry: tk.Entry
    def get(self) -> str; def set(self, value: str); def focus(self); def set_error(self, on=True)
class Checkbox(tk.Frame):                            # 自绘圆角复选框（选中绿色勾）
    def __init__(self, parent, text, variable)
class Badge(tk.Canvas):                              # 圆角胶囊徽标
    def __init__(self, parent, text, tone="accent")  # accent/warn/danger/muted/primary
class ErrorBanner(tk.Frame):                         # 琥珀/红色错误条
    def show(self, message); def hide(self)
class ProgressBar(tk.Canvas):                        # 进度条
    def set(self, ratio: float, text: str = "")
    def set_indeterminate(self, on=True)
class ScrollArea(tk.Frame):                          # 滚动区（Canvas + 细滚动条 + 滚轮）
    body: tk.Frame
def status_dot(parent, tone="accent", size=8) -> tk.Canvas
def make_tray_icon(color: str, size=64) -> "PIL.Image.Image"
                                                     # 品牌波形圆角方块 + 状态圆点（员工端/管理端共用）
def window_icon_path() -> str                        # frozen: sys._MEIPASS/assets/hcc.ico；源码: <repo>/assets/hcc.ico
```

要求：
- 所有圆角用 `create_polygon(..., smooth=True)` 或弧线拼；`<Configure>` 时重绘，保证缩放不糊。
- 按钮/复选框支持 `<Enter>/<Leave>/<ButtonPress>/<ButtonRelease>`、`cursor="hand2"`、禁用态灰化、键盘焦点（`takefocus` + Enter 触发）。
- 组件对 `Agent.__new__`/`AdminTray.__new__`（无 icon、无真实窗口）不抛异常；`make_tray_icon` 在 PIL 缺失时返回占位图。

## 3. 各窗口规范

### 3.1 员工端「首次配置 / 人员资料」`collector/agent.py::edit_profile`
- 尺寸：660×720（按屏幕钳制）；`ScrollArea` 承载表单，底部操作栏固定。
- 结构：BrandHeader（logo + "HCC 主机资产中心" + 副标题 + 徽标「首次配置」/「人员资料」+ «V3.3.0»）
  → Card「上报服务器」（服务器地址*、兜底服务器地址）
  → Card「本人资料」（姓名*、部门*、职务*、入职时间*、设备序列号只读行：`Badge 自动读取` + 「重新读取」ghost 按钮）
  → Card「采集设置」（每日采集时间*、自绘 Checkbox「自动采集」「开机自启」）
  → 底部：分隔线 + ErrorBanner（默认隐藏）+ 主按钮「保存并开始采集」+ 次按钮「取消」（首次配置不显示）。
- 交互：ESC 关闭；Enter=保存；Tab 顺序自然；序列号读取中显示占位与按钮禁用；必填缺失时 ErrorBanner 顶部出现（不是只放脚注）。
- 截图验收：`build/screenshots/after/01-first-config.png`。

### 3.2 员工端状态窗 `show_status`
- 尺寸：680×640。
- 结构：BrandHeader → 状态 Hero（大号状态点 + 状态文案 + 绑定徽标 + 最近上报时间）
  → 三张 Card（人员 / 采集 / 设备，两列布局或卡片内三行）
  → 底部操作条：`立即采集`(primary) `修改资料`(secondary) `设备归还…`(ghost) `离职设备归还…`(ghost) `关闭`(ghost，右对齐)
  → 底部小字：`HCC Agent V3.3.0 · 数据仅用于资产登记`。
- 待验收/设备回收时归还按钮禁用并给出徽标提示（保持原语义）。
- 截图验收：`build/screenshots/after/03-status.png`。

### 3.3 归还二次确认 `_return_confirm_dialog`
- 尺寸：520×470。
- 结构：顶部警示图标（三角）+ 标题「确认提交离职设备归还？」→ 黄色警示 Card（提交后暂停采集/验收后需重新登录）
  → 信息 Card（类型/使用人/计算机名/机器指纹）→ **5 秒倒计时进度条** + 提示「为防误触，5 秒后才能确认」
  → 底部：取消(secondary) + 确认归还（5）(danger, 禁用→倒计时结束启用，文案变「确认归还」)。
- 截图验收：`build/screenshots/after/04-return-confirm.png`。

### 3.4 通用提示窗 `_notice_dialog`
- 尺寸：480×300；按 accent 换图标（成功/失败/提示）；标题 + 正文 + 「知道了」主按钮。
- 截图验收：`build/screenshots/after/05-notice.png`。

### 3.5 更新进度窗（新增，自动/手动更新时展示）
- 尺寸：560×380；标题「发现新版本 Vx.y.z」；当前版本 → 新版本徽标；更新说明（notes，可省略）；
  `ProgressBar` 显示下载百分比 + 已下载/总大小；阶段文案（下载中/校验中/正在退出并安装…）；
  按钮「稍后」(仅下载前可点) / 「立即更新」；`apply_update` 的 `progress` 回调驱动进度条；
  更新成功后 1 秒自动关窗（随后托盘退出）。下载失败时展示 ErrorBanner 与「重试/关闭」。
- 截图验收：`build/screenshots/after/07-update.png`（可用 mock manifest/进度静态渲染截图）。

### 3.6 管理端「连接设置」`admin_tray.py::edit_config`
- 尺寸：620×680；BrandHeader（logo + "HCC 管理端" + 副标题 + 状态徽标）。
- Card「服务状态」：当前状态点 + 在线/离线/未连接 + 当前服务器；Card「HCC 服务地址」（API/兜底/网页/网页兜底）；
  Card「企业门户」（门户 API/用户名/密码）；Card「刷新设置」（刷新间隔秒）。
- 底部：ErrorBanner + 「保存并连接」primary + 「取消」secondary；窗口图标 + DPI。
- 截图验收：`build/screenshots/after/06-admin-config.png`。

### 3.7 托盘图标
- 员工端/管理端统一 `ui_kit.make_tray_icon(color)`：品牌波形圆角方块 + 右下状态圆点（绿/琥珀/红）。
- 16px 下清晰；状态色沿用现有 `_color()` 语义（绿=今日已采、琥珀=待采集、红=异常/待配置）。

### 3.8 Web 管理页（`server/static/`，视觉打磨，不改功能）
- 保持所有 DOM id、接口、文案结构、测试断言不变；只改 CSS/少量结构。
- 重点：卡片圆角/描边/阴影层次统一；表格行悬停/斑马纹；按钮与输入 focus 态；侧栏选中态；指标卡数字排版；弹窗动效（≤150ms）；滚动条美化；空状态；响应式 1366×768 与 1920×1080 都好看。
- 版本串 `?v=3.3.0`；新增内容不得破坏 `tests/test_31_features.py` 的静态契约断言（如需调整，先报告 Lead）。

## 4. 硬约束

- 不改业务逻辑、接口路径、字段名、托盘菜单项语义、更新流程、数据读写；不改 `tests/`（QA 负责）。
- 所有方法名保持（`edit_profile/show_status/_return_confirm_dialog/_notice_dialog/_hover_button/_entry/_form_section/_form_entry/_card/_status_rows/_style` 可重写实现但名字保留，避免测试/调用断裂）。
- 不新增依赖；仅 tkinter/PIL（已有）。
- `HostCollector.spec` / `HCCAdminTray.spec` 增加 `assets/hcc.ico` 数据以便窗口图标（agent-dev 负责两个 spec）。
- 中文文案保持原意，可微调更友好。
- 全部代码通过 `python -m compileall`；现有全量 pytest 必须保持通过（QA 会跑）。
- 交付时提供：`build/screenshots/after/*.png`（上述 7 张，可由 Lead 统一截图，开发可先用临时脚本自检）。

## 5. 验收

1. 视觉：与 `build/screenshots/before/` 对比，明显更精致（圆角卡片、自绘控件、品牌头、层次分明、无原生控件违和感）。
2. 尺寸：1366×768 / 100% 下所有窗口完整可见、不裁切；内容超高时滚动可用。
3. 交互：ESC 关闭、Enter 保存/确认、Tab 顺序、悬停态、禁用态、错误提示、倒计时、进度条均正常。
4. 功能：采集/上报/归还/自动更新/托盘菜单行为与 3.2 完全一致；全量测试通过。
5. 打包：重建 3.3.0 安装包后可正常启动；升级演练仍通过（`tools/e2e_update_drill.py`）。
