# HCC 应用启动动画完整指南

> 版本：3.6.0 ｜ 适用代码：HCC 3.6.0（管理端托盘应用 HCCAdminTray）｜ 更新日期：2026-12-04 ｜ 维护：IT 技术支持
>
> 本指南说明 HCC「应用启动动画」——管理端托盘应用启动时的 splash 动画：设计、触发策略、托盘菜单与配置、打包下发、排障与二次开发。Web 系统页面的首屏动画请见配套文档《HCC 系统启动动画完整指南》。

[[PAGEBREAK]]

## 目录

- 1. 概述与定位
- 2. 形态与设计原则
- 3. 效果与时间线
- 4. 触发与播放策略
- 5. 托盘菜单与配置
- 6. 实现要点
- 7. 打包与下发
- 8. 排障手册
- 9. 验收清单
- 10. 二次开发与风格迁移
- 11. 附录

[[PAGEBREAK]]

## 1. 概述与定位

### 1.1 什么是应用启动动画

应用启动动画是**管理端托盘应用（HCCAdminTray.exe）启动、托盘图标就绪后出现的短暂窗口动画**。它不承载业务信息，只在应用冷启动的几秒里给出"正在连接资产中心 → 核验门户身份 → 就绪"的反馈，随后淡出，托盘图标继续常驻。

它不是主窗口，不阻塞轮询与自动更新，不改变托盘菜单的任何业务行为。

### 1.2 与系统启动动画的分工

| 对比项 | 应用启动动画（本文） | 系统启动动画（配套文档） |
|---|---|---|
| 载体 | 管理端托盘应用（Windows 桌面） | Web 管理端页面（浏览器） |
| 触发 | 托盘图标就绪后 | SSO 登录成功、`me` 返回 200 后 |
| 时长 | 约 3.2s | 完整约 8.4s；轻量约 2.5–3s |
| 配置 | `%LOCALAPPDATA%\HCCAdminTray\config.json` 或托盘菜单 | 「设置 → 启动动画」，服务端 `data/boot.json` |
| 跳过 | Esc / 点击 | 按钮 / Esc / 点击 |
| 形态 | 520×320 无边框桌面窗口 | 全屏网页遮罩层 |

## 2. 形态与设计原则

### 2.1 形态

- 窗口尺寸 **520×320**，无标题栏、无边框、不显示任务栏按钮；
- 深底圆角卡片 + 网格 + 品牌波形 + 三行状态 + 进度条；
- 居中显示于主屏，置顶但不抢焦点；
- 淡入淡出，约 3.2 秒后自动关闭。

### 2.2 设计原则

1. **图标优先**：先让托盘图标就绪，splash 在后台线程并行播放，绝不因动画推迟托盘可用性。
2. **零新依赖**：只使用 Python 标准库 tkinter；不引入 PyQt/PySide、不引入音频库。
3. **绝不阻塞功能**：`--check` 自检、单实例重复启动、缺配置弹窗、自动更新重启时都不播放。
4. **异常静默降级**：任何 Tk/线程异常都不弹错误框，直接跳过动画进入托盘。
5. **可跳过**：Esc（应用级绑定）或点击窗口立即关闭。

## 3. 效果与时间线

![管理端托盘启动动画（520×320 无边框窗口，实机截图）](assets/06-tray-splash.png)

| 时间 | 画面 | 文案 |
|---|---|---|
| 0–0.38s | 窗口淡入，深底圆角卡片 | — |
| 0.40s | 品牌波形逐段描出 | HCC / ASSET TRAY |
| 1.20s | 第一行状态点亮 | 正在连接资产中心… / CONNECTING |
| 1.60s | 第二行状态点亮 | 正在核验门户身份… / VERIFYING IDENTITY |
| 2.20s | 第三行状态点亮、进度满格 | 资产中心已就绪 / READY |
| 2.80–3.20s | 淡出并关窗 | — |
| 5.00s | 硬 failsafe（任何异常都强制关窗） | — |

视觉令牌（自包含，不依赖 `ui_kit`，避免循环依赖）：

| 用途 | 值 |
|---|---|
| 卡片底 | `#0b1524` |
| 描边 | `#22395a` |
| 网格 | `#12233a` |
| 主文字 | `#eef5ff` |
| 次级文字 | `#a3b8d1` |
| 品牌绿 | `#3ddc97` |
| 透明键控色 | `#010203`（Windows `-transparentcolor`） |

## 4. 触发与播放策略

### 4.1 触发时机

- 管理端托盘启动、`icon.run(setup=on_ready)` 回调中，`icon.visible = True` 之后调用 `_start_splash()`；
- 先播放 splash，再执行 `poll_once()` 与后台更新检查，两者互不阻塞；
- 需要弹「连接设置」窗（`needs_config()` 为真）时不播，避免两个 Tk 窗口抢焦点。

### 4.2 不播放的情况

| 场景 | 原因 |
|---|---|
| `--check` 自检 | 计划任务/自检模式，绝不能弹窗 |
| 单实例重复启动 | 已有托盘实例在运行，直接退出 |
| 缺少配置 | 会弹连接设置窗，此时不播 |
| 自动更新后重启 | 落盘 `splash_suppress_once`，跨进程抑制一次 |
| 模式为「关闭」或「仅首次」已播 | 按配置跳过 |
| Tk 创建失败 / 线程异常 | 静默降级，托盘照常启动 |

### 4.3 播放模式

| 模式 | 含义 |
|---|---|
| `daily`（每天） | 每天第一次启动播放（默认） |
| `always`（总是） | 每次启动都播放 |
| `first`（仅首次） | 仅首次安装后播放一次（仅配置文件可设） |
| `off`（关闭） | 不播放 |

判定逻辑：`off` 不播；`always` 播；`first` 看 `splash_first_done`；`daily` 看 `splash_last_day` 是否等于今天（本地日期）；未知值按 `daily`。

## 5. 托盘菜单与配置

### 5.1 托盘菜单

托盘菜单新增一项：

```text
启动动画：每天   ← 点击循环切换：每天 → 总是 → 关闭 → 每天
```

切换后立即保存到配置文件，并在下次启动生效；已播放中的动画不受影响。

### 5.2 配置文件

位置：`%LOCALAPPDATA%\HCCAdminTray\config.json`

| 键 | 默认 | 说明 |
|---|---|---|
| `splash_mode` | `daily` | `daily` / `always` / `first` / `off` |
| `splash_last_day` | 空 | 上次播放日期（本地日期 `YYYY-MM-DD`） |
| `splash_first_done` | `false` | 仅首次模式是否已播 |
| `splash_suppress_once` | `false` | 自动更新重启后抑制一次 |

示例：

```json
{
  "splash_mode": "daily",
  "splash_last_day": "2026-12-04",
  "splash_first_done": true,
  "splash_suppress_once": false
}
```

## 6. 实现要点

代码位置：`collector/tray_splash.py`（新增）+ `admin_tray.py`（接入）。

- **模块导入不建窗**：`tkinter` 在模块顶层 try/except 导入；未安装/损坏时静默不播，便于无显示环境与单测。
- **线程模型**：`SplashController.start()` 起 daemon 线程，窗口与所有 Tk 调用只在该线程；其它线程只置 `threading.Event` 或读受锁状态。
- **窗口属性**：`overrideredirect(True)` 去边框；`-topmost` 置顶但不 `focus_force`；`-alpha` 淡入淡出；`-transparentcolor` 圆角，失败自动降级为深色直角卡。
- **Tk 串行化**：与托盘「连接设置」窗共用 `gui_lock`，splash 播放期间设置窗等待其结束，避免两个 Tk 根并发。
- **退出路径**：自然结束、Esc、点击、5s failsafe、外部 `stop()` 都会销毁窗口并保证 `on_done` 只回调一次；托盘退出时调用 `tray_splash.stop()`。
- **更新抑制**：`apply_update_now()` 成功启动更新子进程前设置 `splash_suppress_once=True` 并落盘；新进程 `_start_splash()` 检测到后清除标记并跳过播放。
- **配置写锁**：`admin_tray.save_config()` 增加模块级写锁并在 dump 前拷贝字典，避免 splash 回调与轮询/更新线程并发写同一配置文件。

## 7. 打包与下发

### 7.1 打包

```powershell
cd "E:\ZY2026\人事-设备资产中心HCC\renshi_host_configuration_center"

# 只打包、不重启 Docker
.\build_release.ps1 -SkipInstall
```

产物：`server/artifacts/HCCAdminTray.zip`（以及员工端 `HostCollector.zip`）。

### 7.2 自动更新下发

- 服务端 `/api/source/version?target=admin` 返回 `version`、`size`、`sha256`；
- 已安装 3.5.0 的托盘在启动就绪/每 6 小时检查更新时发现 3.6.0 → 自动下载、校验、重启升级；
- **必须升版本号**：若服务端与客户端版本相同，`is_newer` 为假，永远收不到新包；
- 打包后可用清单校验：

```powershell
Invoke-RestMethod 'http://127.0.0.1:7700/api/source/version?target=admin'
# version 应为 3.6.0；sha256/size 应与 server/artifacts/HCCAdminTray.zip 一致
```

### 7.3 安装/升级注意

- 首次安装使用安装部署页的 ZIP 下载；
- 之后升级由托盘自动更新完成，无需手动替换；
- 安装目录内 `config.json` 会保留（升级不清配置），`splash_mode` 等设置不会丢。

## 8. 排障手册

| 症状 | 可能原因 | 处理 |
|---|---|---|
| 托盘启动不弹动画 | 模式为「关闭」/「仅首次」已播、缺配置、`--check`、更新重启 | 托盘菜单切到「每天」或「总是」；检查 `config.json` 的 `splash_mode`；确认不是 `--check` 启动 |
| 托盘弹两次 | 「总是」模式下自动更新重启又播一次（旧版本） | 升到 3.6.0（更新重启已抑制）；或改为「每天」 |
| 动画一闪而过 | 误触点击/窗口被关闭 | 属预期：点击即跳过；不点击会完整播放约 3.2s |
| 动画窗口出现但空白 | Tk/显示异常、`-transparentcolor` 不兼容 | 更新到 3.6.0（圆角失败会自动降级）；检查显示缩放/远程桌面会话 |
| 设置窗打不开或延迟 | splash 正占用 Tk 锁（约 3s） | 等动画结束再点；属设计上的串行化保护，避免并发 Tk |
| 托盘版本不更新 | 服务端 `APP_VERSION` 未升、artifacts 未重打包 | 检查 `/api/source/version?target=admin` 的 version/sha；重跑 `build_release.ps1` |
| 退出托盘时动画仍在 | 旧版本未调用 `stop()` | 升到 3.6.0；新版本退出时会停止 splash |
| 没有声音 | 本期未实现音频（设计取舍） | 属预期行为；如需音效可后续扩展 |

## 9. 验收清单

- [ ] 启动管理端托盘，图标就绪后出现 splash，约 3.2s 后消失；
- [ ] 动画期间托盘菜单可正常使用，轮询与更新检查不受影响；
- [ ] 点击窗口或按 Esc 可立即关闭动画；
- [ ] 托盘菜单切换「每天 / 总是 / 关闭」后，下次启动行为符合预期；
- [ ] `HCCAdminTray.exe --check` 不弹动画；
- [ ] 重复启动第二个实例不弹动画；
- [ ] 缺少配置（首次使用）时弹连接设置窗、不弹动画；
- [ ] 自动更新升级到 3.6.0 后重启，不重复播放 splash；
- [ ] 退出托盘时动画立即停止；
- [ ] `pytest tests/test_36_tray_splash.py` 与全量 `pytest -q` 通过。

## 10. 二次开发与风格迁移

### 10.1 迁移到其他桌面应用

- **窗口**：`Toplevel` + `overrideredirect(True)` + `-topmost` + `-alpha`；圆角用 `-transparentcolor` + Canvas 圆角卡片，失败时自动降级为深色直角卡；
- **内容**：Canvas 自绘网格、品牌波形、三行状态、进度条；不依赖图片/字体文件；
- **节奏**：淡入 380ms → 波形 400ms 起 → 状态 1.2/1.6/2.2s → 淡出 2.8s → 3.2s 关窗；5s failsafe；
- **线程**：daemon 线程独立 mainloop；跨线程只通过 Event/Lock 通信；
- **集成**：在宿主应用启动、主窗口/托盘图标就绪后调用 `start_splash()`；退出时 `stop()`。

### 10.2 可调参数

| 参数 | 值 | 位置 |
|---|---|---|
| 窗口尺寸 | 520×320 | `tray_splash.W/H` |
| 淡入 | 380ms | `FADE_IN_MS` |
| 波形起点 | 400ms | `WAVE_START_MS` |
| 三行状态 | 1200 / 1600 / 2200ms | `LINE1_MS/LINE2_MS/LINE3_MS` |
| 淡出 | 2800ms | `FADE_OUT_MS` |
| 关窗 | 3200ms | `CLOSE_MS` |
| 硬 failsafe | 5000ms | `FAILSAFE_MS` |

### 10.3 注意事项

- 不要复用第三方插件的真人录音、音效与影视风格素材；
- 动画必须"可失败"：任何异常都不能影响主应用/托盘启动；
- 不要在动画期间抢占焦点或阻塞消息循环；
- 自动更新类应用应实现"更新重启不播"标记，避免打扰。

## 11. 附录

### 附录 A：文件清单

| 文件 | 说明 |
|---|---|
| `collector/tray_splash.py` | splash 控制器、时间线、纯函数（模式判定/日期） |
| `admin_tray.py` | 托盘接入、菜单切换、配置键、更新重启抑制 |
| `tests/test_36_tray_splash.py` | 纯函数与接入点静态测试 |
| `docs/demo/tray-splash-demo.py` | 可独立运行的托盘 splash 预览 |
| `docs/demo/打开托盘预览.cmd` | 双击启动预览的快捷脚本 |

### 附录 B：配置键速查

| 键 | 取值 | 默认 |
|---|---|---|
| `splash_mode` | `daily` / `always` / `first` / `off` | `daily` |
| `splash_last_day` | `YYYY-MM-DD` | 空 |
| `splash_first_done` | true / false | false |
| `splash_suppress_once` | true / false | false |

### 附录 C：变更记录

| 版本 | 日期 | 内容 |
|---|---|---|
| 3.6.0 | 2026-11-16 | 首次实现托盘 splash：520×320 无边框窗口、3.2s 时间线、Esc/点击跳过、5s failsafe、菜单模式切换、更新重启抑制。 |
| 本指南 | 2026-12-04 | 汇总触发策略、配置、打包下发、排障与迁移说明，附实机截图。 |
