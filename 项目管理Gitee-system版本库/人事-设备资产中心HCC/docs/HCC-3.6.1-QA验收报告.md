# HCC 3.6.1 回收后强制重登与旧信息清理 QA 验收报告

- 验收人：qa-dev（QA）
- 验收时间：2026-11-17
- 唯一契约：`docs/HCC-3.6.1-修复契约.md`（回归 3.1~3.6 行为）
- 写作用域：`tests/`、`README.md`、`docs/`；`server/`、`collector/`、`admin_tray.py`、`server/static/` 实现文件零改动

## 1. 验收命令与结果

| 项目 | 命令 | 结果 |
|---|---|---|
| 全量测试 | `python -m pytest -q` | **209 passed, 39 warnings in 49.72s**（wall≈52.8s；0 failed / 0 skipped / 0 xfail） |
| 语法编译 | `python -m compileall -q -x "build\|__pycache__" .` | 通过（65 个 .py，exit 0；排除 `build/`、`__pycache__`） |
| 版本号 | server / agent / admin_tray / profile 默认 / main.py --version | 全部 **3.6.1**（Web 静态无功能改动，仍为 `?v=3.6.0`，见 §3） |

构成：3.1~3.6 既有 193 条用例全部保持通过 + 3.6.1 新增 `tests/test_361_relogin.py` 16 条。

## 2. 测试用例清单

### 2.1 版本断言统一 3.6.1
- `tests/test_api.py`、`test_31_features.py`、`test_31_collector.py`、`test_32_manifest.py`
  （REMOTE_VERSION/默认发布说明）、`test_32_updater.py`（`test_all_versions_are_361`）、
  `test_33_ui.py`、`test_35_departments.py`、`test_36_boot_api.py`、`test_36_state_history.py`、
  `test_36_tray_splash.py` 等 py 版本断言均已更新为 3.6.1。
- Web 静态断言仍按实际实现 `?v=3.6.0`（3.6.1 契约 §A5/B 未要求改 Web；未改实现文件），并断言无 `-boot` 后缀。

### 2.2 新增 `tests/test_361_relogin.py`（16 条）
| 分组 | 用例要点 |
|---|---|
| A1 回收清理 | `_handle_recycled(force=True)` 参数化三种绑定状态（设备回收/离职设备回收/设备正常归还）：姓名/部门/职务/入职时间/设备序列号/上次采集时间/最后上传时间/最后成功日期/上次异常 全空、上次记录={}；机器指纹/计算机名/机器令牌/服务器地址保留；绑定状态保留服务端回收类值；暂停采集=True、等待验收状态=否、等待开始/原因清空、归还申请时间/类型/状态清空、上次状态=`RECYCLED_STATUS`；非回收类绑定状态回落为「设备回收」 |
| A2 重登判定 | `_relogin_required()`：三种回收绑定 + 姓名为空 → True；有姓名/已绑定/空绑定 → False |
| A2 入口路由 | `_status_entry()`：等待态→等待窗、重登态→资料框、正常→状态窗（mock 断言调用顺序）；`show_status()` 在等待/重登态 early return（monkeypatch `tk.Tk` 一旦创建即抛错）；重登态「修改本人资料」路由到强制重登资料框；重登态更新菜单被拦截并提示 |
| A2 启动分支 | `_on_ready()` 三分支：等待态→等待窗+状态同步、重登态→先清理残留旧信息再直接资料框（不再开等待窗/等 10 秒）、正常态→刷新图标/通知/后台检查更新/状态同步；需配置时→first_time 资料框 |
| A3 倒计时可靠性 | `_perform_relogin()`：关等待窗→清旧信息（姓名/上次记录等）→**必开**资料框；绑定状态保留、暂停采集、等待清空、上次状态正确；`_relogin_scheduled` 防重入（重复调用不再关窗/弹框） |
| A3 gui_lock 重试 | 自定义 FlakyLock 前 2 次超时失败、第 3 次成功 → `_open_relogin_dialog` 最终调用资料框（`first_time=True/_sync=True/_lock_held=True`）；3 次均失败时走阻塞 acquire 兜底后仍成功打开（调用次数>=4） |
| A2 防叠加/重开 | 资料框打开中再次调用 `_open_relogin_dialog` 返回 False 且不重复打开；关闭（`_relogin_dialog_open=False`）后可再次打开；共两次调用、无叠加 |
| A5 版本 | APP_VERSION/agent/admin/profile 默认 3.6.1；`main.py --version` 输出 `HCC Agent 3.6.1`；静态 `?v=3.6.x` 且无 `-boot` |

## 3. 发现的问题 / 观察项（均低危，未改实现）

1. **Web 静态版本串仍为 `?v=3.6.0`**：任务描述提到 static 统一 3.6.1，但 3.6.1 契约 §A5/B 只要求
   server/agent/admin/profile/main 升版（Web 无功能改动），实现 `server/static/index.html` 未改。
   QA 按实际实现断言 `?v=3.6.0`（无 `-boot`）；如需静态串也统一 3.6.1，需要改 index.html（实现文件），
   建议 Lead/ web owner 决定是否在下次发版顺手处理。
2. **清单/自动更新依赖 3.6.1 安装包**：`tests/test_32_manifest.py` 使用临时假 artifacts 计算
   sha256/size/version，不依赖真实构建产物，因此在安装包构建期间也可全绿；真机清单仍应校验
   真实 3.6.1 包（见 §4）。
3. **旧 tray 残留进程（A6）**：契约提到历史更新退出不彻底导致多实例；本次未真机验证「退出/更新后无残留」，
   仅依赖既有 `single_instance()` 与退出版本逻辑；建议真机检查进程列表。
4. **`_relogin_required` 以「绑定状态回收类 + 姓名空」判定**：若历史脏数据存在「回收态但姓名未清」，
   会走 `_handle_recycled`/`_scrub_old_info_for_relogin` 清理路径（启动重登分支会先 scrub），实测可恢复；
   属兼容边界。
5. `_status_line` 在重登态显示「设备已回收，待重新登录」，`show_status` early return 不渲染旧数据；
   与契约一致。

## 4. 需 Lead 真机/Docker 验证的点

1. **3.6.1 安装包 + 自动更新**：重建员工端/管理端包后，3.6.0 托盘自动检测升级到 3.6.1，
   `/api/source/version` 的 version/sha/size 与下载字节一致；升级后无残留 tray 进程。
2. **强制重登真机走查**：管理页确认验收 / 直接解除绑定 → 托盘（不重启）10 秒内进入等待，
   倒计时结束自动弹「重新填写人员信息」资料框；**关闭资料框后再点托盘仍回到资料框**；
   重启托盘处于回收态时启动即弹资料框（不显示旧状态窗）。
3. **旧信息不展示**：回收后状态窗/托盘菜单/通知中不再出现上一任姓名、部门、设备序列号、
   最近采集/上报、硬件信息。
4. **倒计时可靠性与并发窗口**：gui_lock 被其它窗口（如更新进度窗）占用时重登资料框仍最终弹出
   （最多 3 次重试 + 阻塞兜底）；连续点击托盘不出现多个资料框。
5. **等待验收/更新交互**：待验收期间托盘入口仍为等待窗口；等待/重登期间更新项禁用并提示；
   验收后按状态机进入重登。
6. **Docker/服务端**：`docker compose up -d --build` 后 `APP_VERSION=3.6.1`，旧 3.6.0 客户端
   `is_newer(3.6.1, 3.6.0)` 命中自动更新。

## 5. 未覆盖/说明
- 未真机启动 pystray/Tk 资料框（客户端状态机/锁重试/防叠加用 mock 验证；无 Tk 环境不创建窗口）。
- 未跑 `docker compose`、未重建安装包（Lead 负责）；未验证 Windows 多显示器/DPI 下的资料框；
  未真机杀残留进程（测试不得真杀用户进程）。
- 3.6 既有 193 条（含启动动画/设置页/状态机/历史/人员删除）全部保持通过，未回归。

## 6. 最终结论
- 3.6.1 通过全量自动化验收：**209 条用例全部通过（既有 193 + 新增 16），0 failed / 0 skipped / 0 xfail，49.72s**；
  `compileall` 65 个 .py 通过；服务端/员工端/管理端/profile/main 版本统一 3.6.1。
- 回收后强制重登（入口路由、启动分支、倒计时必弹、gui_lock 重试/兜底、防叠加可重开）与旧信息清理
  （人员+旧采集信息清空、机器身份/令牌/服务器/回收绑定状态保留）均已断言；等待/更新/采集拦截保持一致。
- 未发现阻塞级实现缺陷；剩余为需 Lead 真机/Docker/安装包完成的验证项（§4）与 §3 的低危观察项，不影响 3.6.1 验收与交付。
