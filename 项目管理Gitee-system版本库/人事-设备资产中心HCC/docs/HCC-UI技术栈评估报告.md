# HCC 客户端 UI 技术栈评估报告

**主题：Tkinter 现状 vs 改造成 PyQt5 / PySide6 + QFluentWidgets**
**版本基线：HCC 3.7.0（员工端 HostCollector / 管理端 HCCAdminTray）**
**报告日期：2026-11-18**
**评估方式：源码审计 + 同功能最小 POC 实测（体积 / 启动 / 内存 / 菜单）+ 生态与许可调研**

---

## 0. 结论摘要（先看这一页）

1. **现状 Tk 栈的核心优势是“小、快、稳、零新依赖”**：两端 ZIP 均约 **28.3MB**、解压后约 **65MB**、常驻托盘内存 **46.7–47.3MB（工作集）/ 29.6–30.7MB（提交）**；3.7.0 刚修完 Tcl 重入崩溃（tcl86t APPCRASH）与 pystray 回调卡顿，发布/自动更新链路成熟，284 条测试全绿。**不建议为“更好看”而整体换栈。**
2. **改 Qt 的收益主要在视觉上限、高 DPI、工程化与线程模型**；代价可以量化：同功能最小 POC 下，**PyQt5（纯 QtWidgets+QSS）比 Tk 多 +29MB 解压、+8.9MB ZIP；PySide6 约 +28MB / +8.5MB；带 QFluentWidgets 时 PyQt5 组合高达 +76MB / +29.9MB**。真实应用估算见 §3.2。
3. **QFluentWidgets 是“隐形放大器”**：本机 PyQt5 版（1.11.2）在导入时会经 `acrylic_label → image_utils` 可选加载 **numpy**；构建机装有 numpy 2.2.1 时，包体会被多带 **~26.5MB**，运行时会加载 OpenBLAS（19.4MB DLL），并产生 **~400MB 提交内存**（12 线程机器；工作集只 +31MB）。干净构建环境（PySide6 venv）未出现该问题，说明**可规避，但默认很容易踩中**。
4. **托盘“大小”两个口径都要看**：安装体积/内存如上；菜单与图标方面，原生 pystray 菜单更紧凑、但不可换肤/暗色；Qt QMenu 可换肤（QFluent 的 RoundMenu 会再高约 10–20%）。实测 24 行菜单在 100% DPI 下：**QMenu 408–428px、RoundMenu 508px、原生约 20px/项**。125%/150% 下需真机复测，避免 20 项菜单在 768p 屏上贴边/裁切。
5. **许可必须先过法务**：PyQt5 为 GPLv3/商业双轨；PySide6 为 LGPLv3；QFluentWidgets 两个版本均 **GPLv3**（本机 METADATA 已核实），另有 Pro/商业授权。若坚持闭源内部工具，**PySide6 + 自绘 QSS 是唯一低风险路线**；PyQt5/QFluent 需商业授权。
6. **推荐路线**：
   - **短期（本周可做，1–2 人日）**：保持 Tk，做 3 项加固——① DPI 改为 Per-Monitor V2；② 打包排除 numpy（ZIP 28.4→约 17.8MB）；③ 托盘图标/菜单细节优化。
   - **中期（仅当出现明确产品需求）**：按 **PySide6 + 自绘 QSS（不用 QFluentWidgets）** 分阶段迁移，先做 2 周试点（2 个窗口 + 托盘），在 125%/150% 与低配机上验收后再全面铺开。
   - **不推荐** PyQt5 + QFluentWidgets 作为默认方案（Qt5 停止演进 + GPL + 体积/内存/启动代价最大）。
   - 若确实要 Fluent 视觉：选 **PySide6 + PySide6-Fluent-Widgets（1.11.3）**，并显式清理 numpy/PIL 泄漏、确认 GPL/商业授权。

---

## 1. 评估范围与方法

### 1.1 范围

- 员工端 `HostCollector.exe`（`collector/agent.py` + `collector/ui_kit.py` + `collector/tray_splash.py` 等）
- 管理端 `HCCAdminTray.exe`（`admin_tray.py` + `ui_kit.py` + `tray_splash.py`）
- 托盘（pystray）、窗口（Tkinter 自绘）、启动动画、自动更新弹窗
- 不包含：FastAPI 服务端、Web 管理页（`server/static`）——本次不涉及

### 1.2 方法

| 项 | 说明 |
|---|---|
| 源码审计 | 全仓 `.py` 行数、Tk/pystray 调用面、`gui_lock`/线程、窗口清单、测试耦合面 |
| 同功能最小 POC | 约 180 行：托盘图标 + 20 项菜单 + 680×640 深色窗口（3 卡片/12 行字段/4 按钮）；PyInstaller `--onedir --windowed`，不加 UPX，ZIP 压缩级别 9（与现有发布方式一致） |
| 体积 | 解压后目录、ZIP、文件数、Top 大文件 |
| 启动 | 进程创建 → 首个可见窗口（`EnumWindows` 轮询，20ms 精度）；冷/热各 1 次 |
| 内存 | `GetProcessMemoryInfo`（工作集/峰值/提交），并与 PowerShell `Get-Process`、WMI `PageFileUsage` 交叉校验（误差 <5%） |
| 真实应用 | 用隔离的 `%APPDATA%`/`%LOCALAPPDATA%` 启动正式 `build/release` 托盘（关闭自启/自动更新、无窗口），稳定 8s 后采样 |
| 生态情况 | pip 索引、已安装包 METADATA、代码内导入链；网页正文受限（`web_fetch` 被内网策略拦截），外部结论已标注“需复核” |

### 1.3 实测环境

- Windows 11 23H2（10.0.22631），1920×1080，**96 DPI（100% 缩放）**
- Intel 6 核 12 线程，64GB 内存（非典型员工机，低配机结论需补测）
- Python 3.12.10 x64；PyInstaller 6.19.0（系统）/6.22.3（PySide6 venv）
- Tk 8.6 / Tcl 8.6；pystray 0.19.5；Pillow 10.3.0
- PyQt5 5.15.10（Qt5 5.15.2）；PySide6 6.12.0（PySide6-Essentials + shiboken6）
- PyQt-Fluent-Widgets 1.11.2；PySide6-Fluent-Widgets 1.11.3
- numpy 2.2.1（系统 Python，已被带入 POC/现有构建）

### 1.4 局限（请一并阅读）

- POC 是最小壳体，不是完整应用；真实应用仅多约 **+0.2MB 解压/+0.9MB ZIP**、多业务线程与网络/采集逻辑，内存估算误差按 ±10% 计。
- **未在 125%/150%/200% DPI、Win10、多显示器、低配机（4–8GB/HDD）上实测**；这些恰是 Qt 收益最大、也是风险最大的场景，迁移前必须补测。
- 本地开发库只有 13 台 Win11 机器，**不能代表生产机群 OS/DPI 分布**；生产库需另行统计（见 §6.C）。
- 启动时间受杀软/磁盘缓存影响，冷热差异大；每组仅 2 次采样，结论看量级不看小数点。
- 菜单尺寸为 offscreen 测量（字体回退），**高度可信、宽度仅供参考**；真实字体下宽度会变化。

---

## 2. TK 现状

### 2.1 技术栈与运行时结构

| 层 | 实现 |
|---|---|
| 托盘 | `pystray 0.19.5`（Win32 原生菜单/通知）+ Pillow 生成 64px 品牌图标 |
| 窗口 | `tkinter 8.6`：每个窗口一个 `tk.Tk()`，在 daemon 线程里 `mainloop()`；用 `gui_lock` 串行化，避免多 Tk 根并发 |
| 设计系统 | `collector/ui_kit.py`（1,395 行）：深色令牌 + **Canvas 自绘**圆角卡片/按钮/输入框/下拉/复选框/徽标/进度条/滚动区 |
| 启动动画 | `collector/tray_splash.py`（612 行）：无边框 `Toplevel` + `-transparentcolor` 键控透明 + `after(16)` 逐帧 |
| 线程模型 | 后台 worker/轮询线程 + 窗口线程；跨线程只通过 `gui_lock` 与 `after()` 回到 Tk 线程 |
| 更新 | 自研 updater：下载 ZIP → SHA256 → 退出 → `robocopy` 覆盖 → 重启；启动 + 每 6h 检查 |

### 2.2 代码规模（实测）

| 指标 | 数值 |
|---|---|
| 源码 | 46 个 `.py`，**16,661 行** |
| 测试 | 28 个文件，**10,051 行，284 条用例** |
| `ui_kit.py` | 1,395 行（10 个自绘控件类 + 弹层/工具函数，110 个方法） |
| `collector/agent.py` | 3,382 行（其中 UI 方法约 **1,269 行**：资料框/状态窗/更新窗/归还确认/提示窗/等待窗） |
| `admin_tray.py` | 1,166 行（其中 UI 方法约 **248 行**：连接设置窗/菜单/通知） |
| `tray_splash.py` | 612 行 |
| `collector/gui.py`（旧版单次采集界面） | 282 行（现入口默认托盘，旧界面仅 `--legacy-gui`） |
| Tk 使用面 | `tk.Tk()` 15 处、`Canvas` 13 处、`messagebox` 21 处、`after()` 32 处、`overrideredirect` 6 处 |
| 并发/兼容面 | `gui_lock` 50 处、`threading.Thread` 40 处、`ctypes` 67 处（DPI/深色标题栏/Win32 兼容） |

### 2.3 体积与性能实测（正式产物，非 POC）

| 指标 | 员工端 HostCollector | 管理端 HCCAdminTray |
|---|---|---|
| 安装包 ZIP | **28.38MB** | **28.26MB** |
| 解压后目录 | **65.25MB** | **65.12MB** |
| 主 exe | 27.64MB | 27.55MB |
| 文件数 | ~1,034（POC 同构） | 同量级 |
| 常驻内存（仅托盘、无窗口） | **47.27MB WS / 30.68MB 提交** | **46.71MB WS / 29.62MB 提交** |
| 启动到首窗（最小 POC，冷/热） | **2.50s / 1.45s** | 同栈，同量级 |
| 导入耗时（Tk+PIL+pystray） | 0.117s | 同 |

**体积构成里有一块“白送的肥肉”**：现有构建包含 **numpy**（`_internal/numpy.libs/libscipy_openblas64…dll` 19.36MB + numpy 本体 ~6.6MB），但全仓源码**从未 import numpy/scipy**——它只是 Pillow 的可选依赖被 PyInstaller 静态收集。实测排除 numpy 后（POC）：解压 **65.04→35.97MB**、ZIP **27.46→16.89MB**，功能与内存不变。按真实应用换算：**ZIP 28.4→约 17.8MB（−37%）、安装目录 65→约 36MB**。

### 2.4 稳定性与体验问题（来自源码与历史文档）

| 类别 | 现状 | 影响 |
|---|---|---|
| Tcl 重入崩溃 | 3.7 BUG1：Tk 回调里同步调用 `_perform_relogin`（destroy 自身 + 抢 `gui_lock`）触发 `tcl86t.dll APPCRASH`；已改为 `after(0)` 延迟 + 后台调度修复 | **已修但模型脆弱**：任何“在 Tk 回调里做重活/重入”都可能复发；这是 Tk 多线程模型的系统性风险 |
| pystray 回调阻塞 | 3.6/3.6.2：菜单回调里同步网络/模态框导致托盘卡死；已全部改成后台线程 | 类似约束需长期靠代码纪律维持 |
| 高 DPI | `SetProcessDpiAwareness(1)`（系统 DPI 感知），**不是 Per-Monitor V2**；3.3 QA 明确未验证 125%/150% | 多屏/缩放切换时窗口发虚、尺寸跳变；Canvas 像素坐标更明显 |
| 深色标题栏/圆角 | `DwmSetWindowAttribute` ctypes 双编号试探；splash 用 `-transparentcolor` 键控透明 | 依赖系统版本；键控透明会把抗锯齿边缘打硬（圆角略毛） |
| 托盘菜单 | pystray 原生 Win32 菜单：紧凑、键盘操作好，但**不可换肤/不跟随暗色** | 深色托盘 + 白色原生菜单，视觉割裂；项多时无分组/图标 |
| 托盘图标 | 单张 64px PIL 图，由 Shell 缩放 | 125%/150%/200% 下 16–32px 图标清晰度一般 |
| 动画/过渡 | `after()` 逐帧 Canvas 重绘（splash 约 3.2s） | 可用；无缓动/合成层能力，复杂动效成本高 |
| 可访问性 | Canvas 自绘按钮/复选框 | 屏幕阅读器/Tab 焦点可控但非原生语义 |
| 维护成本 | 1,395 行自绘控件 + 67 处 ctypes + 50 处锁 | 新人上手慢，UI 改动回归成本高 |

### 2.5 现有发布与测试链路

- `build_release.ps1`：PyInstaller onedir（不加 UPX）→ `Compress-Archive` → `server/artifacts/*.zip` → 自动更新清单（SHA256/大小）。
- 自动更新：启动 + 每 6h 检查；ZIP 覆盖安装（保留 `agent_seed.json`/`config.json`）；失败回退旧版并写 `update.log`。
- 测试：284 条；其中与 Tk 强耦合的主要是 `test_33_ui.py`(369)、`test_36_tray_splash.py`(326)、`test_361_relogin.py`(470)、`test_37_bugfix.py`(353)，以及 `test_35_departments.py`/`test_36_state_history.py` 中的少量 Tk 用例。

---

## 3. 目标技术栈评估（Qt）

### 3.1 三种选择的基本面

| 项 | PyQt5 | PySide6 | QFluentWidgets（PyQt5 版 / PySide6 版） |
|---|---|---|---|
| 本机实测版本 | 5.15.10（最新可见 5.15.11） | 6.12.0 | 1.11.2 / 1.11.3 |
| Qt 代际 | Qt 5.15 | Qt 6.12 | 跟随绑定 |
| 许可 | **GPLv3 或 Riverbank 商业授权** | **LGPLv3**（动态链接可闭源，附许可证/声明） | **GPLv3**（METADATA 已核实），另有 Pro/商业授权 |
| 维护状态 | Qt5 开源线停止功能演进，修复走商业/ESM；PyQt5 仅 5.15.x 维护 | Qt 当前主线，6.12 LTS | 社区项目，迭代较快；两版行为已出现差异（见 §3.3） |
| 平台 | Win7 SP1+ 起（Qt5.15 官方支持范围） | **Win10 1809+ / Win11**（Qt6 不支持 Win7） | 取决于绑定 |
| 包体（本机安装） | PyQt5 约 149MB（site-packages） | PySide6 约 219MB（site-packages，Essentials） | 10.6MB / 7.4MB |
| 依赖纯净度 | 低（PyQt5 自带 Qt5 全家桶） | 中（PySide6-Essentials wheel 78.35MB） | 差（会可选拉 numpy/PIL/scipy，见下） |

> 许可结论仅作技术提示：**对外/闭源分发若用 PyQt5 或 QFluentWidgets，必须购买商业授权或按 GPL 开源**；内部使用是否构成“分发”请法务确认。PySide6（LGPL）是三者中对闭源最友好的。

### 3.2 体积实测（同功能最小 POC，PyInstaller onedir）

| 方案 | 解压后 | ZIP | 文件数 | 相对 Tk ZIP |
|---|---|---|---|---|
| **Tk（现状栈）** | 65.04MB | 27.46MB | 1,034 | — |
| Tk 去 numpy（仅打包排除） | **35.97MB** | **16.89MB** | — | **−10.57MB（−38%）** |
| PyQt5 + 纯 QtWidgets/QSS | 94.07MB | 36.34MB | 231 | +8.88MB（+32%） |
| PyQt5 + QFluentWidgets | **141.01MB** | **57.41MB** | 231 | **+29.95MB（+109%）** |
| PySide6 + 纯 QtWidgets/QSS | 93.44MB | 35.99MB | — | +8.53MB（+31%） |
| PySide6 + QFluentWidgets（干净 venv） | 96.54MB | 38.27MB | — | +10.81MB（+39%） |

**按真实应用换算（POC + 业务代码差 +0.2MB 解压 / +0.9MB ZIP）**：

| 方案 | 预计解压 | 预计 ZIP | 相对现状 |
|---|---|---|---|
| Tk 现状 | 65.2MB | 28.4MB | — |
| Tk 去 numpy | 36.2MB | 17.8MB | −10.6MB |
| PySide6 纯 QSS | 93.7MB | 36.9MB | +8.5MB |
| PySide6 + QFluent | 96.8MB | 39.2MB | +10.8MB |
| PyQt5 纯 QSS | 94.3MB | 37.3MB | +8.9MB |
| PyQt5 + QFluent | 141.2MB | 58.3MB | +29.9MB |

**体积构成（PyQt5+QFluent，141MB）**：PyQt5/Qt5 约 76MB、numpy 约 26.5MB、Pythonwin/pywin32 约 7MB、PIL 约 2.9MB、Python 运行时约 14MB、其余为 exe/插件/翻译。可裁剪项：`opengl32sw.dll`（约 20MB，需确认目标机有可用 OpenGL 驱动）、Qt translations、未用到的 Qt 插件；**numpy/PIL/win32 属于 QFluent 的可选依赖泄漏，正常构建不该带**。

### 3.3 启动与内存实测（同功能最小 POC，冻结版）

| 方案 | 启动：冷 / 热 | 常驻 WS | 提交内存 |
|---|---|---|---|
| Tk（现状栈） | 2.50s / 1.45s | 46.4–46.7MB | 29.0–29.5MB |
| Tk 去 numpy | 2.99s / 1.37s | 46.5–46.6MB | 29.0–29.1MB |
| PyQt5 纯 QSS | 2.07s / **1.01s** | 45.0–45.3MB | 21.2MB |
| PyQt5 + QFluentWidgets | 4.31s / 1.81s | 78.0–78.3MB | **401MB** ⚠ |
| PySide6 纯 QSS | 2.38s / 1.37s | 59.5–60.3MB | 25.7MB |
| PySide6 + QFluentWidgets | 3.67s / 1.54s | 73.6–76.5MB | 39.6–40.1MB |

**导入耗时（同进程内首次 import，中位）**：Tk+PIL+pystray **117ms**；PyQt5.QtWidgets **44ms**；PyQt5+qfluentwidgets **531ms**；PySide6.QtWidgets **210ms**；PySide6+qfluentwidgets **793ms**。

**关键发现：QFluentWidgets 的 numpy 泄漏**

- `qfluentwidgets/components/widgets/acrylic_label.py` 里 `try: from ...common.image_utils import gaussianBlur`，而 `image_utils.py` 顶层 `import numpy / colorthief / PIL / scipy`。
- 本机装了 numpy 2.2.1（未装 scipy/colorthief）：`import numpy` 即产生 **30.6MB WS、374MB 提交**（12 线程下 OpenBLAS 预留缓冲）；于是 PyQt5+QFluent POC 出现 **WS 78MB / 提交 401MB**，且包体多带 numpy 26.5MB。PowerShell 与 WMI 交叉校验一致，数据真实。
- **PySide6 干净 venv（无 numpy）中，qfluentwidgets 正常导入并回退**，包体只多 3.1MB、提交仅 40MB —— 证明该成本**取决于构建环境**，不是 QFluent 必然代价；但本项目的构建机恰好装着 numpy，默认构建就会中招。
- 若采用 QFluentWidgets，构建必须使用干净 venv（或 spec 里 `excludes=['numpy','scipy','PIL','colorthief']`），否则体积与内存都会明显恶化。

**结论**：纯 QtWidgets 的启动/内存与 Tk 基本同档（PyQt5 甚至更快、提交更低；PySide6 WS 高约 13MB）；**真正让 Qt 变重的是 QFluentWidgets + 依赖泄漏**。

### 3.4 托盘专项（“托盘大小”逐项回答）

**① 安装/占用体积**：见 §3.2。员工机安装目录 65MB → 纯 Qt 约 94MB、带 QFluent 约 141MB（PyQt5 组合）；ZIP 28.4MB → 37–58MB。自动更新下载量按 ZIP 计，内网 6h 轮询下带宽可接受，但覆盖安装时间、杀软扫描体积、`update.log` 失败面都会放大。

**② 常驻内存**：仅托盘无窗口时，现状两端 46.7–47.3MB WS；纯 Qt 与 Tk 同档（PyQt5 45MB / PySide6 60MB），**QFluent 组合 74–78MB**（PyQt5 版另有 400MB 提交）。低配 8GB 机器上，400MB 提交会挤占页面文件，属于“任务管理器里看不出、但系统会感知”的成本。

**③ 托盘图标尺寸与清晰度**：
- 现状：单张 64×64 PNG 交给 pystray；pystray 的实现是把 PIL 图像重新序列化为**单尺寸 ICO**，再 `LoadImage(..., LR_DEFAULTSIZE)`（默认 32px），由 Shell 再缩放到 16/20/24px。因此**无法利用多尺寸 ICO**，125%/150% 下 16–24px 图标清晰度一般（pystray 0.19.5 源码已核实）。
- Qt：`QIcon` 可携带 **16/20/24/32/48/64 多帧**，`QSystemTrayIcon` 按 shell 请求尺寸取最近帧，高 DPI 下明显更锐利；`assets/hcc.ico` 已含 16–256 多尺寸，可直接复用。
- **不换栈也能改善**：用 ctypes `Shell_NotifyIcon` + `LoadImage` 直接加载多尺寸 `hcc.ico`（约 100–150 行托盘外壳），即可获得与 Qt 同级的多尺寸托盘图标，无需迁移整个 UI（见 §5.2）。
- 多显示器/不同缩放：Qt6 原生 Per-Monitor V2，图标可随屏切换；Tk 现状为系统级 DPI 感知，跨屏拖拽时图标/窗口可能被系统二次缩放。

**④ 托盘菜单尺寸**（96 DPI，offscreen 实测，24 行=20 项+4 分隔线）：

| 菜单实现 | 宽 | 高 | 单行等效 |
|---|---|---|---|
| 原生 Win32 菜单（pystray 现状） | 随文字 | 约 20px/项（`SM_CYMENU=20`） | 20px |
| Qt QMenu（PyQt5） | 140px* | 428px | 17.8px |
| Qt QMenu（PySide6） | 123px* | 408px | 17.0px |
| QFluent RoundMenu（PyQt5） | 164px* | **508px** | 21.2px |

\* 宽度为 offscreen 字体回退值，仅参考。换算到真实菜单（管理端 16 项+3 分隔、员工端 14 项+4 分隔），100% DPI 下高度约：原生 350–420px、QMenu 300–380px、RoundMenu 340–450px；**125%/150% 下按比例放大**，在 1366×768@125% 或 1920×1080@150% 需实测是否贴边。建议菜单保持 ≤16 项，超出用二级菜单分组。

**⑤ 其他托盘行为**：Qt 的 `QSystemTrayIcon` 支持 `showMessage` 气泡通知（与 pystray 类似）、激活/双击信号、菜单可换肤（暗色一致）；pystray 的优势是原生菜单的键盘操作/系统一致性。另检索到少量“Qt 托盘菜单偶发不弹出”的社区报告（未复核原文），需要真机回归。

### 3.5 工程影响

| 项 | Tk 现状 | Qt 改造后 |
|---|---|---|
| 打包 | PyInstaller onedir，无 Qt hook，34–100s/包 | 需 Qt hooks/插件收集，构建 65–140s/包；需锁定 PySide6/QFluent 版本 |
| 自动更新 | 27–28MB ZIP，覆盖快 | 37–58MB ZIP，下载/覆盖/校验时间增加；失败回滚面变大 |
| 线程模型 | Tk 跨线程不安全，靠 `gui_lock`+`after` 纪律 | 信号/槽（QueuedConnection）天然跨线程，**可移除 gui_lock 与 Tcl 崩溃类风险**，但需重写等待/重登/更新状态机的 UI 调度 |
| 高 DPI | 系统级 DPI；Canvas 坐标固定 | Qt6 Per-Monitor V2 + 逻辑像素；QSS 需用相对单位/动态尺寸，需重新做 125%/150% 验收 |
| 视觉 | Canvas 自绘，上限受 Tk 渲染能力限制 | QSS/矢量图标/阴影/圆角/动画原生支持；但“好看”取决于设计与调优工作量，不是换栈自动获得 |
| 杀软/EDR | 65MB Python 包 | 94–141MB Qt 包，扫描/首次运行更慢，可能增加误报面 |
| 可访问性 | Canvas 自绘语义弱 | 原生控件语义好（可做 Tab/读屏），但自绘 QSS 控件仍需注意 |

### 3.6 许可与合规（重点）

- **PyQt5 / PyQt6**：GPLv3 或 Riverbank 商业授权。闭源分发/对外发布需商业授权；内部自用是否构成分发需法务判定。
- **PySide6**：LGPLv3。动态链接 + 随包附 LGPL 文本、Qt 版权声明、允许替换库即可闭源；风险最低。
- **QFluentWidgets（PyQt5/PySide6 两版）**：**GPLv3**（本机 `METADATA` 核实），另有 Pro/商业授权；启动横幅也提示“QFluentWidgets Pro is now released”。若不愿开源，需购买商业授权。
- **Qt 平台范围**：Qt6 不支持 Win7（官方自 Qt6 起放弃），最低 Win10 1809+；Qt5.15 仍支持 Win7 SP1。**必须先统计生产机群 OS 分布**，否则可能出现“部分员工机无法启动”的硬伤。

---

## 4. 迁移工作量与风险

### 4.1 需要重写的部分（按现状代码量估算）

| 模块 | 现状 | 迁移内容 | 估时（人日） |
|---|---|---|---|
| UI 设计系统 `ui_kit.py` | 1,395 行 / 10 个自绘控件 | 换成 QtWidgets + QSS 主题/控件（按钮/输入/下拉/复选/卡片/徽标/进度/滚动区） | 3–5 |
| 员工端窗口（`agent.py` UI 方法） | 约 1,269 行 | 资料框/状态窗/更新窗/归还确认/提示窗/等待验收窗 | 5–8 |
| 管理端窗口（`admin_tray.py`） | 约 248 行 | 连接设置窗 + 菜单/通知 | 1–2 |
| 托盘层 | pystray（两端 16/14 个菜单项、通知、单实例） | `QSystemTrayIcon` + QMenu/`RoundMenu` + 多尺寸图标 | 2–3 |
| 启动动画 `tray_splash.py` | 612 行 | `QPainter`/`QPropertyAnimation` 重写（淡入/描线/圆角） | 1–2 |
| 线程/状态机 | `gui_lock` 50 处、40 个线程 | Qt 主线程 + 信号槽；等待/重登/更新调度重构（最高风险） | 3–5 |
| 测试/QA | 284 条，Tk 强耦合约 60–80 条 | 重写 UI 测试、截图基线、e2e 冒烟 | 3–5 |
| 打包/更新/回归 | specs、e2e drill、安装包 | Qt specs、体积、更新演练、灰度 | 2–3 |
| DPI/视觉调优 | 3.3 设计规范 | 125%/150%/200% 真机调优、暗色标题栏、菜单 | 3–5 |
| **合计** | | | **23–38 人日（约 5–8 周单人）**；2 人并行约 3–4 周，另加 20–30% 风险缓冲 |

> 说明：业务逻辑（采集/上报/状态机/更新协议）**可以不改**，但 UI 与线程调度耦合很紧（`gui_lock` 是跨窗口/跨线程的全局约定），实际改动会牵动状态机代码，不能按“只换皮”估算。

### 4.2 风险登记表

| 风险 | 概率/影响 | 缓解 |
|---|---|---|
| GPL/商业授权不合规（PyQt5/QFluent） | 高/高 | 法务前置；优先 PySide6；QFluent 需商业授权 |
| 生产机群仍有 Win7/Win8 → Qt6 无法运行 | 中/高 | 先统计 OS 分布；必要时 Qt5（但 Qt5 已停止演进） |
| 低配机（8GB/HDD）启动与内存回退 | 中/中 | 试点 20–50 台；纯 QSS 而非 QFluent；裁剪 opengl32sw/translations |
| 自动更新包变大导致失败率上升 | 中/中 | 灰度分批；保留旧版回退；更新窗口进度提示 |
| 状态机（等待验收/重登/更新）回归 | 高/高 | 保留 3.7 契约测试；分窗口迁移；双人 Code Review |
| QFluentWidgets 版本兼容/维护风险 | 中/中 | 若用需锁版本；两版行为已不同（本机 1.11.2 vs 1.11.3 的 numpy 行为差异即例证） |
| DPI 125%/150% 下菜单/窗口裁切 | 中/中 | 真机矩阵测试；菜单 ≤16 项；窗口滚动区 |
| 构建环境污染（numpy/PIL/win32 被带入） | 高/中 | 干净 venv/`excludes`；CI 固定依赖；体积门禁（ZIP ≤ 45MB） |
| 视觉“换栈≠变好看” | 中/低 | 先做设计稿 + 2 窗口试点再铺开 |

### 4.3 若迁移：分阶段计划（建议）

| 阶段 | 内容 | 周期 | 出口标准 |
|---|---|---|---|
| P0 试点 | PySide6 纯 QSS：连接设置窗 + 状态窗 + 托盘/菜单 + 多尺寸图标；125%/150% 真机与低配机 | 2 周 | 体积 ZIP ≤ 40MB、冷启动 ≤ 2.5s、WS ≤ 80MB、DPI 视觉通过、无 P0/P1 缺陷 |
| P1 员工端 | 资料框/归还/更新/等待验收/重登状态机迁移 + 测试改写 | 2–3 周 | 284 条测试通过（UI 用例重写后）、更新演练通过 |
| P2 管理端 | 连接设置/菜单/启动动画 | 1–1.5 周 | 双端冒烟 + 灰度 20 台 |
| P3 灰度发布 | 50→200→全量；观测启动/内存/崩溃/更新成功率 | 1–2 周 | 7 天无异常、更新成功率 ≥99% |
| 回滚 | 保留 3.7.x Tk 版安装包/更新清单，一键回退 | 全程 | 可 30 分钟内回退 |

---

## 5. 方案对比与建议

### 5.1 四方案对比

| 维度 | A 保持 Tk（加固） | B PySide6 + 自绘 QSS | C PyQt5 + QFluentWidgets | D PySide6 + QFluentWidgets |
|---|---|---|---|---|
| 视觉上限 | 中（自绘） | 高（可控） | 很高（Fluent） | 很高（Fluent） |
| 高 DPI | 低→中（改 V2 后） | 高（Per-Monitor V2） | 高 | 高 |
| ZIP 体积 | 17.8–28.4MB | ~36.9MB | ~58.3MB | ~39.2MB |
| 解压体积 | 36–65MB | ~94MB | ~141MB | ~97MB |
| 常驻 WS | 46–47MB | ~60MB | ~78MB | ~74–77MB |
| 提交内存 | ~30MB | ~26MB | **~401MB**（含 numpy） | ~40MB |
| 启动（热） | 1.4s | 1.0–1.4s | 1.8s+ | 1.5s+ |
| 许可 | 无新增 | LGPLv3（友好） | GPLv3/商业 | GPLv3/商业 |
| 工作量 | 1–2 人日（加固） | 5–8 周 | 5–8 周 | 5–8 周 |
| 风险 | 低 | 中 | 中高（许可+体积+Qt5） | 中（许可+依赖泄漏） |
| 适用 | 现阶段默认 | **需要产品级 UI 时首选** | 不建议 | 仅在必须 Fluent 且接受 GPL 时 |

### 5.2 推荐

**现阶段：保留 Tk，先做 3 个“低风险高收益”的加固（1–2 人日）：**

1. **DPI 升级**：`SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)`（Win10 1703+），失败回退现有 API；同时在 125%/150% 真机回归全部窗口。可显著改善发虚与跨屏表现，且不改变技术栈。
2. **打包去 numpy**：spec 增加 `excludes=['numpy','scipy']`（或构建 venv 不装 numpy）；实测 ZIP 28.4→约 17.8MB、安装目录 65→36MB，功能无影响（源码零 numpy 引用）。这是**本报告性价比最高的一条改进**。
3. **托盘/菜单细节**：托盘图标先保证 64px 母版在 16px 下的对比与笔画（现状已基本够用）；若高 DPI 清晰度是硬需求，可用 **ctypes `Shell_NotifyIcon` 托盘外壳**（约 100–150 行）直接加载 `assets/hcc.ico` 多尺寸图，替代 pystray 的单尺寸限制——**不必为此迁移整栈**。菜单项精简/分组；暗色主题下接受“原生白菜单”，或评估仅替换菜单为 Qt 菜单的小步方案（需额外评估混用风险）。

**中期（触发条件：明确要求产品级视觉、复杂表单/表格/图表、或全面高 DPI 验收）**：走 **B（PySide6 + 自绘 QSS）**，不用 QFluentWidgets。理由：
- 体积/内存/启动代价可控（ZIP +8.5MB、WS +13MB、启动持平或略慢）；
- LGPLv3 对闭源内部工具最友好；
- QSS 足以复刻现有深色设计，且比 1,395 行 Canvas 自绘更易维护；
- 线程模型能根除 Tcl 重入类崩溃。

**不建议 C（PyQt5+QFluent）**：Qt5 停止演进 + GPL + 本机实测最大体积/内存/启动代价；除非已有商业授权且确认机群无 Win7 需求、并愿意为 Fluent 视觉买单。
**若必须 Fluent 视觉**：选 D（PySide6+QFluent 1.11.3），但构建必须干净 venv、锁版本、法务确认 GPL/商业授权。

### 5.3 若迁移的验收指标（建议写进契约）

- 体积：ZIP ≤ 45MB，解压 ≤ 100MB（纯 QSS 方案应更好）
- 性能：冷启动 ≤ 2.5s、热启动 ≤ 1.5s（同机同条件基线）；仅托盘 WS ≤ 80MB、提交 ≤ 100MB
- 稳定性：7 天无崩溃/无 Tcl/Qt 相关异常；更新成功率 ≥99%
- DPI：100%/125%/150%/200% 截图基线通过；多显示器拖拽不模糊/不裁切
- 回归：3.7 契约（等待验收/重登/归还/更新/托盘状态机）测试全绿；更新演练通过
- 回滚：保留 Tk 3.7.x 安装包，30 分钟内可回退

---

## 6. 附录

### A. 关键实测数据（原始 JSON 保留在 `build/assess/`）

| 文件 | 内容 |
|---|---|
| `current_measure.json` | 现状体积、代码规模、Tk 使用面、依赖、本地库信息 |
| `poc_results.json` | 第一轮：Tk/Qt5 体积、启动、内存 |
| `more_results.json` | 真实托盘内存、导入耗时、口径校验 |
| `more2_results.json` | PySide6 体积/启动/内存、Tk 去 numpy、模块清单 |
| `menu_size_PyQt5.json` / `menu_size_PySide6.json` | 菜单尺寸 |
| `fluent_mem_check.json` | QFluent 内存口径复核 |

> 说明：POC 的 dist/work/venv/wheels 等约 1.17GB 临时产物已在测量后删除，仅保留脚本与结果 JSON（<0.2MB），原项目文件未改动。

### B. 测量复现方法

- 环境：Python 3.12 x64 + PyInstaller 6.19/6.22；命令见 `build/assess/*.py`（`measure_current.py`、`run_poc.py`、`run_more.py`、`run_more2.py`、`measure_menu.py`、`check_fluent_mem.py`）。
- 启动时间：`EnumWindows` 轮询首个可见窗口；内存：`GetProcessMemoryInfo`（与 PowerShell/WMI 校验）；真实应用通过临时 `APPDATA`/`LOCALAPPDATA` 隔离配置、关闭自启/自动更新。
- 若要复核，请在**干净 venv**中执行，避免本机 numpy 造成 QFluent 体积/内存假象。

### C. 需要进一步确认的事项

1. **生产机群 OS/DPI 分布**：从生产库统计操作系统、屏幕缩放比例（至少抽样 100 台）；决定 Qt5 vs Qt6 与 DPI 收益面。
2. **低配机实机测试**：8GB/HDD/集显机器上的冷启动、内存、更新耗时（Qt 与 Tk 各 3 台）。
3. **法务意见**：PyQt5（GPL/商业）、QFluentWidgets（GPL/商业）、PySide6（LGPL 声明与随包合规）三条路线的结论。
4. **自动更新灰度方案**：ZIP 变大后的分批/回滚策略。
5. **设计稿**：若选 Qt，先出 2–3 个关键窗口的 QSS 设计稿再评估“换栈≠好看”的落地工作量。

### D. 参考来源（外部链接需在可联网环境复核）

- Qt 平台支持：https://doc.qt.io/qt-6/supported-platforms.html
- PySide6 许可与发布：https://code.qt.io/cgit/pyside/pyside-setup.git/plain/README.pyside6_essentials.md
- PyQt 商业授权 FAQ：https://www.riverbankcomputing.com/commercial/license-faq
- PyQt-Fluent-Widgets 许可证页：https://pyqt-fluent-widgets.readthedocs.io/projects/pyqt-fluent-widgets-docs-zh-cn/zh-cn/latest/license.html
- QFluentWidgets 官网/Pro：https://qfluentwidgets.com/zh/pages/pro/
- QSystemTrayIcon 文档：https://doc.qt.io/qt-6/qsystemtrayicon.html
- PyPI（版本/依赖）：https://pypi.org/project/PySide6-Fluent-Widgets/ 、https://pypi.org/project/PyQt-Fluent-Widgets/
- PyInstaller Qt 打包：https://pyinstaller.org/en/stable/usage.html

> 注：本机 `web_fetch` 被内网策略拦截（域名解析到非公网 IP），上述外部表述来自检索结果/本地包元数据与代码实测；正式决策前请用可联网浏览器复核标注“需复核”的条目。

---

### 一句话总结

**现状 Tk 是“低占用、已稳定、够用但视觉/DPI/工程性有上限”的方案；Qt 能补上限，但纯 Qt 要多付约 30% 体积，QFluentWidgets 还要再多付约 2 倍包体与（错误构建环境下）400MB 提交内存，并叠加 GPL 与迁移风险。建议先做 Tk 的 DPI+去 numpy+托盘三项加固（1–2 人日，收益立竿见影），把 Qt 迁移留给明确的产品需求，并首选 PySide6 + 自绘 QSS。**
