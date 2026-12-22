# HCC 3.3 UI 美化 QA 验收报告

- 验收人：qa-dev（QA）
- 验收时间：2026-11-16
- 唯一契约：`docs/HCC-3.3-UI美化契约.md`（同时回归 3.1/3.2 契约行为）
- 写作用域：`tests/`、`README.md`、`docs/`；`collector/`、`admin_tray.py`、`server/`、`server/static/` 实现文件零改动，截图未修改

## 1. 验收命令与结果

| 项目 | 命令 | 结果 |
|---|---|---|
| 全量测试 | `python -m pytest -q` | **93 passed, 13 warnings in 19.76s**（wall≈21.7s；0 failed / 0 skipped / 0 xfail） |
| 语法编译 | `python -m compileall -q -x "build\|__pycache__" .` | 通过（55 个 .py，exit 0；排除 `build/`、`__pycache__`） |
| 版本号 | server / agent / admin_tray / profile 默认 / main.py --version / static ?v= | 全部 **3.3.0**（自动化断言，见 §2.1） |

构成：3.1/3.2 既有 76 条用例全部保持通过 + 3.3 新增 17 条 `tests/test_33_ui.py`。
UI 测试不显示真实窗口：纯函数/常量不依赖 Tk；Tk 用例使用 `withdraw()` 隐藏窗口，无桌面/无 Tk 环境自动 skip（本机 17 条全部执行通过）。

## 2. 测试用例清单

### 2.1 版本断言统一 3.3.0
- `tests/test_api.py`：`/api/version` 与注册 `托盘版本`。
- `tests/test_31_features.py`：注册 `托盘版本`、静态资源 `styles.css?v=` / `app.js?v=`。
- `tests/test_31_collector.py`：`profile_store.DEFAULTS["托盘版本"]` 与 `load()` 默认值。
- `tests/test_32_updater.py`：`test_all_versions_are_32` → `test_all_versions_are_33`（APP_VERSION/agent/admin/profile/USER_AGENT/main.py --version 全 3.3.0）、fetch 夹具版本。
- `tests/test_32_manifest.py`：`REMOTE_VERSION` → 3.3.0，并同步服务端默认发布说明（3.3 迭代更新为「3.3 界面美化 + 自动更新」）。
- 3.1/3.2 全部行为用例保持绿（含清单 sha256/size 一致、自动更新策略、409 重登、归还验收等）。

### 2.2 新增 `tests/test_33_ui.py`（17 条）
| 分组 | 用例要点 |
|---|---|
| 设计令牌 | `ui_kit.COLORS` 与契约 §1 **逐键逐值完全一致**（18 个令牌）、`FONT_FAMILY`、`font()`（默认 10/normal、11/bold）、`enable_dpi_awareness()` 可重复调用且幂等 |
| 圆角几何 | `round_rect` 经 fake Canvas 验证：`smooth=True`、24 个坐标（12 顶点）顺序正确（左上→上边→右上→右边→右下→下边→左下→左边→闭合），半径超过短边一半自动钳制（10×10+999→r=5） |
| 窗口图标 | 源码模式 `window_icon_path()` == `<repo>/assets/hcc.ico` 且文件存在；frozen 模式指向 `sys._MEIPASS/assets/hcc.ico`（monkeypatch） |
| 托盘图标 | PIL 可用：`make_tray_icon` 返回 `PIL.Image.Image`、64×64 / 16×16、RGBA、非全透明、最小尺寸钳制 16；PIL 缺失：返回 None 不抛；图标可编码 PNG |
| 设计系统 API | `COLORS/FONT_FAMILY/font/enable_dpi_awareness/apply_window/brand_header/Card/Button/Field/Checkbox/Badge/ErrorBanner/ProgressBar/ScrollArea/status_dot/make_tray_icon/window_icon_path/round_rect` 全部存在且 `Button.invoke` 可调用 |
| 旧方法兼容 | Agent 保留 `_hover_button/_entry/_form_section/_form_entry/_card/_status_rows/_style/_notice_dialog/_return_confirm_dialog/edit_profile/show_status/check_update/apply_update_now` 及 3.3 更新窗方法 `_open_update_window/_apply_update_with_window/_apply_update_core`；AdminTray 保留 `edit_config/status_line/toggle_auto_update/check_update/apply_update_now/_update_log_path/_auto_update_allowed`；两端 `make_icon` 对外函数名保留 |
| 版本一致性 | APP_VERSION/agent.VERSION/admin.VERSION/profile 默认 3.3.0、USER_AGENT 含 3.3、`main.py --version` 输出 `HCC Agent 3.3.0` |
| Web 静态 | `?v=3.3.0`；3.1/3.2 契约 DOM/接口保持不变（配件更换 `data-view="parts"`、待验收归还、`id="releaseVersion"`、自动更新说明、`/api/source/version`、`/api/parts-changes`）；CSS 深色令牌（`--bg/--green/--blue/--radius/--shadow-card`）仍在，样式首行标注 3.3 |
| 截图验收 | `build/screenshots/after/` 7 张窗口截图（01 首次配置、02 资料、03 状态、04 归还确认、05 提示、06 管理端连接设置、07 更新进度）+ `before/` 6 张历史截图都存在；用 PIL 读取尺寸合理（窗口 400~900 宽 / 250~900 高）；6 个 Web 页面在 1366×768 与 1920×1080 下均存在且尺寸精确匹配，另含 3.3 新增的配件更换空状态截图 |
| Tk 隐藏窗口 | `Button.invoke`：启用触发、禁用不触发、`set_text` 生效、五种 kind 均可创建；`apply_window/brand_header/Card/Field(get/set/set_error)/Checkbox/Badge/ProgressBar(set/indeterminate)/ScrollArea/ErrorBanner/status_dot` 在 withdraw 窗口中创建、更新、销毁无异常（Tk 不可用时自动 skip） |

## 3. 截图与视觉验收结论

- 已核对 `build/screenshots/before|after`（未修改图片）：`after` 截图明确呈现品牌头（logo+标题+副标题+版本徽标）、深色标题栏、圆角卡片分区、自绘蓝色主按钮/ghost 按钮、胶囊徽标、状态圆点、进度条；`07-update.png` 展示「发现新版本 → 当前版本 V3.3.0 → V9.9.9、更新说明、下载 42% · 11.9MB/28.3MB、立即更新/稍后」；`06-admin-config.png` 展示管理端品牌头 + 服务状态/服务地址/企业门户/刷新间隔卡片。
- Web `before/after` 同分辨率对比（overview 1366×768 等）：`after` 侧栏标题与图标更清晰、指标卡层次/留白/圆角阴影统一、表格行距与状态徽标更精致、整体排版明显升级；DOM 结构与功能未变。
- 结论：**视觉明显提升、符合 3.3 契约的设计语言与截图验收要求**；窗口在 1366×768 下完整可见（首次配置窗口按屏幕高度钳制到 648 客户区，符合契约「按屏幕高度自适应」），内容超高时使用 ScrollArea。

## 4. 发现的观察项（均为低危，未改实现）

1. **更新进度窗高度与契约略有偏差**：契约 §3.5 写 560×380，实现 `ui_kit.apply_window(root, 560, 340, ...)`（`collector/agent.py` L833），实际客户区高 340（截图 576×379 含标题栏），内容完整可见、功能正常。建议后续把实现高度对齐 380，或把契约更新为 560×340（二选一）。
2. **`make_tray_icon` PIL 缺失时的返回**：契约 §2 API 注释为返回 `PIL.Image.Image`，要求列表又写「PIL 缺失时返回占位图」，实现返回 `None`。实际无运行时影响（PIL 是 pystray 依赖，缺失时托盘本身不可用；agent/admin 均有依赖缺失降级路径），建议统一契约措辞。
3. **Tk 环境依赖**：2 条 Tk 用例在无桌面环境会 skip（设计如此，本机全部执行通过）；UI 的悬停、Tab 顺序、125%/150% DPI、真实渲染字体等无法自动化，需真机人工核对（见 §5）。
4. **服务端默认发布说明变更**：3.3 迭代把 `server/api.py` 默认 notes 更新为「3.3 界面美化 + 自动更新」，`tests/test_32_manifest.py` 已同步；属预期变更，非缺陷。

## 5. 需 Lead 真机演练/人工验收的点

1. **3.3.0 产物启动**：用重建后的 `HostCollector.exe` / `HCCAdminTray.exe` 启动（临时 `%APPDATA%`/`%LOCALAPPDATA%`），确认窗口图标（`assets/hcc.ico` 已加入两个 spec 打包数据）、深色标题栏、DPI 感知生效。
2. **逐窗人工核对**：首次配置/人员资料（ScrollArea 滚动、序列号「自动读取/重新读取」、必填错误条）、状态窗（三卡与底部操作条）、归还确认（5 秒进度条倒计时后按钮才可点）、提示窗、更新进度窗（mock manifest 触发下载进度/失败重试/成功 1 秒关窗重启）、管理端连接设置。
3. **交互**：ESC 关闭、Enter 保存/确认、Tab 顺序、悬停/按下/禁用态、窗口不可拉伸与居中、1366×768 完整可见。
4. **Web 视觉**：浏览器 1366×768 与 1920×1080 两档核对布局/表格/弹窗/滚动条/空状态；刷新确认 `?v=3.3.0` 资源生效（避免旧缓存）。
5. **功能回归**：UI 重做未改业务逻辑，建议真机抽查采集上报、归还申请/验收、409 回收重登、自动更新（`tools/e2e_update_drill.py` 升级演练仍通过）。
6. **打包**：确认 3.3.0 安装包内 `assets/hcc.ico` 存在、托盘启动正常。

## 6. 未覆盖/说明
- 未做像素级视觉 diff（仅人工查看 before/after 截图与尺寸断言）；未在 125%/150% DPI 实机验证；未真实启动常驻托盘截图（截图由开发/Lead 提供的渲染图）。
- 未跑 `docker compose`（Lead 负责）；Web 自动化仅断言 DOM/接口/资源版本不破坏 + CSS 令牌存在，不校验具体像素样式。
- Tk 组件冒烟验证「创建/更新/销毁无异常」与 Button.invoke 语义，不覆盖真实鼠标事件与窗口管理器行为。

## 7. 最终结论
- 3.3 UI 美化通过全量自动化验收：**93 条用例全部通过（3.1/3.2 既有 76 + 3.3 新增 17），0 failed / 0 skipped / 0 xfail，19.76s**；`compileall` 55 个 .py 通过；三端版本号统一 3.3.0；截图（before/after）齐全且尺寸合理；Web 静态契约未被破坏。
- 未发现阻塞级实现缺陷；剩余为需 Lead 真机人工核对的视觉/交互项（§5）与 2 项低危观察项（更新窗高度、make_tray_icon 缺 PIL 返回值契约措辞），不影响验收与交付。
