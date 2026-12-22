# HCC 3.6.2 管理端托盘更新修复 QA 验收报告

- 验收人：qa-dev（QA）
- 验收时间：2026-11-17
- 背景：用户实测管理端托盘 3.6.0 弹「发现新版本 3.6.1，是否更新」→ 点“是”无反应，需手动退出托盘才继续；
  3.6.2 改为后台进程下载 + 退出看门狗（task-30）
- 写作用域：`tests/`、`README.md`、`docs/`；`server/`、`collector/`、`admin_tray.py`、`server/static/` 实现文件零改动

## 1. 验收命令与结果

| 项目 | 命令 | 结果 |
|---|---|---|
| 全量测试 | `python -m pytest -q` | **223 passed, 39 warnings in 34.75s**（wall≈36.2s；0 failed / 0 skipped / 0 xfail） |
| 语法编译 | `python -m compileall -q -x "build\|__pycache__" .` | 通过（67 个 .py，exit 0；排除 `build/`、`__pycache__`） |
| 版本号 | server APP_VERSION / agent / admin_tray / profile 默认 / main.py --version | 全部 **3.6.2**（Web 静态无功能改动，仍 `?v=3.6.0`，见 §3） |

构成：3.1~3.6.1 既有 209 条用例全部保持通过 + 3.6.2 新增 `tests/test_362_admin_update.py` 14 条。

## 2. 测试用例清单

### 2.1 版本断言统一 3.6.2
- `tests/test_api.py`、`test_31_features.py`、`test_31_collector.py`、`test_32_manifest.py`
  （REMOTE_VERSION）、`test_32_updater.py`（`test_all_versions_are_362`）、`test_33_ui.py`
  （`test_versions_are_362`）、`test_35_departments.py`、`test_36_boot_api.py`、
  `test_36_state_history.py`、`test_36_tray_splash.py`、`test_361_relogin.py` 的 py 版本断言均已更新为 3.6.2。
- Web 静态断言仍按实际实现 `?v=3.6.0`（3.6.2 无 Web 功能改动；未改实现文件），并断言无 `-boot`。

### 2.2 新增 `tests/test_362_admin_update.py`（14 条）
| 分组 | 用例要点 |
|---|---|
| 手动更新（有 manifest） | `open_update()` 回调立即返回（实测 <0.5s，mock `updater.apply_update` 下载耗时 2s）；下载在**非主线程**执行；完成后收尾退出（stop_event/icon.stop）、通知「正在下载」「正在重启」 |
| 手动检查（菜单） | `_update_menu_click()` 立即返回；后台 `fetch_manifest` + 确认（mock askyesno=True）+ 2s 慢下载均在后台线程；开始/成功通知存在 |
| 自动检查 | `check_update(silent=True)` 在 worker 线程执行时调用方不被阻塞（<0.5s），apply 在后台线程；通知「正在自动更新…」「正在下载」；成功后收尾 |
| 收尾幂等 | `_finish_after_update` 连续调用：第一次 True、第二次 False；`stop_event` 置位、icon.stop 一次、splash.stop 一次、`_tk_root.destroy` 一次、`_splash_lock_held` 复位、看门狗只记录一次；日志含「更新子进程已启动」；收尾后再 apply 被拒绝（"正在退出完成更新"） |
| 退出看门狗 | 源码模式默认不武装（日志「非打包环境不启用」）；打包版 `delay=0.05` 武装并 mock `os._exit` 验证退出（`update.log` 含看门狗/强制结束）；`HCC_NO_UPDATE_WATCHDOG=1` 关闭（不武装、不退出、日志记录）；源码模式显式 delay 仍可验证 |
| 失败路径 | `updater.UpdateError` → 返回 (False, 原因)、notify「自动更新失败」、不抛异常、`_update_finished` 保持 False、`update.log` 写 ERROR；普通异常 → notify「自动更新异常」；缺 manifest/缺服务器 → 对应通知；`_manual_update_task` 捕获 check 异常并 notify「检查更新失败」 |
| 通知 | 更新开始（正在下载）/成功（正在重启完成更新）通知；`splash_suppress_once` 置 True；更新进行中点击提示「更新进行中」 |
| 版本 | admin VERSION / agent / profile 默认 3.6.2；main --version 输出 `HCC Agent 3.6.2` |

## 3. 发现的问题 / 观察项（均低危，未改实现）

1. **后台线程弹 Tk messagebox 需真机确认**：3.6.2 把确认框放在后台线程（`_manual_update_task` /
   `_open_update_task` 中 `messagebox.askyesno`），测试用 mock 通过；Windows 上 tkinter 非线程安全，
   非主线程弹 messagebox 可能出现无响应/警告（也可能依赖 Tk 内部单例正常）。建议真机重点验证
   「点“是”」路径；若异常，可改为托盘通知 + 主线程队列确认或自定义 Toplevel。
2. **自动检查的 apply 仍在该 worker 线程同步执行**（非另起下载线程）：对 pystray UI 不阻塞（调用方本就是
   后台线程），但若未来从 pystray 回调直接同步调用 `check_update` 仍会卡；当前 on_ready/poll_loop 均为线程，可接受。
3. **看门狗源码/测试模式默认不武装**（契约/任务要求现状）：依赖 `sys.frozen` 判断打包版；真机需确认
   frozen=True 时 8 秒看门狗确实生效并写 `update.log` WARN。
4. **`_update_finished` 成功收尾后不复位**：更新成功后不再接受新更新（合理）；失败路径未置位，可重试。
5. **`_stop_tk_ui` 只关闭 `_tk_root`（设置窗）与启动动画**：若存在其它未登记的 Tk 窗口，由看门狗强退兜底；
   真机确认收尾时无残留窗口。
6. **Web 静态 `?v=` 仍 3.6.0**：3.6.2 无 Web 功能改动（契约/任务只要求 py 版本），未改 index.html。
7. **旧 tray 残留进程**：属历史更新退出不彻底问题，3.6.2 幂等收尾+看门狗可缓解；真机检查进程列表。

## 4. 需 Lead 真机/Docker 验证的点

1. **核心复现路径**：管理端托盘 3.6.1/3.6.2 弹「发现新版本」→ 点“是”后**立即**有下载通知、界面不卡；
   下载完成后托盘自动退出，更新脚本覆盖安装并重启新版本（无需手动退出）。
2. **自动更新**：启动/轮询 silent 检查发现新版后后台下载，托盘菜单/轮询不卡；成功后自动退出重启。
3. **看门狗**：更新成功后 8 秒内退出；模拟托盘未退出场景（如 Tk/线程阻塞）时写 WARN 并强退，
   `update.log` 可见；`HCC_NO_UPDATE_WATCHDOG=1` 验证可关闭。
4. **失败路径**：断网/下载失败/校验失败/磁盘不足时托盘提示「自动更新失败」并继续旧版本，可重试；
   更新进行中再次点击提示「更新进行中」。
5. **收尾清理**：更新时若启动动画/连接设置窗打开，收尾后不残留窗口；重启后启动动画/设置页正常。
6. **安装包/演练**：重建 3.6.2 员工端/管理端包、自动更新演练（`tools/e2e_update_drill.py`）、
   `/api/source/version` version/sha/size 与下载字节一致、升级后无残留 tray 进程。
7. **确认框线程**：重点验证后台线程 `messagebox.askyesno` 在 Windows 打包版的表现（见 §3.1）。

## 5. 未覆盖/说明
- 未启动真实 pystray/Tk 窗口（下载/确认框/看门狗用 mock 验证，避免弹窗与退出测试进程）；
  未跑 docker compose、未重建安装包（Lead 负责）。
- 3.6/3.6.1 既有 209 条（状态机/历史/人员删除/强制重登/启动动画/设置页等）全部保持通过，无回归。

## 6. 最终结论
- 3.6.2 通过全量自动化验收：**223 条用例全部通过（既有 209 + 新增 14），0 failed / 0 skipped / 0 xfail，34.75s**；
  `compileall` 67 个 .py 通过；服务端/员工端/管理端/profile/main 版本统一 3.6.2。
- 管理端手动/自动更新回调立即返回（后台下载）、收尾幂等（托盘图标/启动动画/Tk root/看门狗只一次）、
  看门狗打包版生效且可环境变量关闭、失败路径 notify 不抛异常、开始/成功/失败通知齐全，均已断言。
- 未发现阻塞级实现缺陷；剩余为需 Lead 真机/Docker/安装包完成的验证项（§4）与 §3 的低危观察项，
  不影响 3.6.2 验收与交付。
