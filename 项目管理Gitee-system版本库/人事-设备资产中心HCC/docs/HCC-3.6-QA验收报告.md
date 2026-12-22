# HCC 3.6 人员删除 / 归还状态机 / 机器历史轨迹 / 更新修复 QA 验收报告

- 验收人：qa-dev（QA）
- 验收时间：2026-11-16
- 唯一契约：`docs/HCC-3.6-回收状态机与历史契约.md`（回归 3.1~3.5 行为；保留并行的启动动画/设置页改造）
- 写作用域：`tests/`、`README.md`、`docs/`；`server/`、`collector/`、`admin_tray.py`、`server/static/` 实现文件零改动

## 1. 验收命令与结果

| 项目 | 命令 | 结果 |
|---|---|---|
| 全量测试 | `python -m pytest -q` | **193 passed, 39 warnings in 28.42s**（wall≈30.1s；0 failed / 0 skipped / 0 xfail） |
| 语法编译 | `python -m compileall -q -x "build\|__pycache__" .` | 通过（64 个 .py，exit 0；排除 `build/`、`__pycache__`） |
| 版本号 | server / agent / admin_tray / profile 默认 / main.py --version / static ?v= | 全部 **3.6.0**（静态两处为 `?v=3.6.0`，无 `-boot` 后缀） |

构成：3.1~3.5 既有 173 条用例（含并行的启动动画/设置页新增用例）全部保持通过 + 3.6 新增
`tests/test_36_state_history.py` 20 条。

## 2. 测试用例清单

### 2.1 版本串收敛（QA 修复）
- `tests/test_36_boot_web.py::test_boot_static_versions`：原断言 `?v=3.6.0-boot` 与实际静态
  （已统一为 `?v=3.6.0`）不符而失败；按契约统一为 3.6.0 更新该用例（断言 `?v=3.6.0` 且不含 `-boot`），
  并同步模块文档说明。修复后既有 173 条全绿。
- `tests/test_31_features.py`、`test_33_ui.py`、`test_34_report.py`、`test_35_departments.py`
  等 `?v=` 断言均已为 3.6.0；`test_api.py`、`test_32_updater.py`、`test_32_manifest.py` 等版本断言一致。

### 2.2 新增 `tests/test_36_state_history.py`（20 条）
| 分组 | 用例要点 |
|---|---|
| 人员删除（A） | 无在绑设备：软删除 200、默认列表消失、`status=已删除`、`include_deleted=1` 可见、租约历史保留（机器 `leases` 仍有员工/部门）、store 层默认过滤/含删除查询；有在绑设备：409 且 detail 含「1 台设备/解除绑定」、人员/设备数据不变；404；未登录 GET/DELETE 401、非授权角色 403 |
| `/api/agent/state`（B） | 已绑定/待验收/设备回收/离职设备回收/设备正常归还/已取消 六种状态：字段集合完整（10 字段）、`待验收/需要等待验收/需要重新登录` flags、归还状态/类型/申请时间映射正确；鉴权：bad token 403、无 token 403、不存在 404、缺指纹 422、已删除机器原 token 410 |
| 机器 timeline（D） | 完整流程（注册→提交离职归还→确认验收）产生 `first_seen/first_login/lease_in/lease_out/return_submit/return_accept` 六类事件，时间倒序、`title/detail/tone` 正确（含「验收人：管理员」、人员/部门/职务 detail）；取消分支产生 `return_cancel`（tone muted、detail 操作人）；详情保留 `timeline/leases/return_requests/first_login_at`；已删除机器详情 404 且无 timeline |
| 客户端（C，mock） | profile 新默认 `等待验收状态=否/等待开始时间=""/等待原因=""`；`api_client.agent_state` 路径/令牌 Header/超时/失败 ApiError；`merge_agent_state` 四序列：待验收→`wait_pending`（本地待验收/暂停/归还信息）、待验收→设备回收→`wait_relogin`（10 秒重登 due）、已验收→`wait_relogin`、恢复已绑定→`clear`（清理等待/恢复采集）；409→`_begin_recycled_wait` 进入等待→`_perform_relogin` 强制重登；等待期采集/资料/归还/提交/检查更新全部拦截、`_return_disabled` 为真、更新菜单提示「验收后再更新」；手动 submit 成功立即进入待验收等待；更新菜单回调只起后台线程（慢任务 1s 时回调 <0.3s 返回）；`_finish_after_update` 幂等（第二次 False、icon.stop 一次）；看门狗 env 关闭不武装、启用时 mock `os._exit` 强制退出；等待窗无 Tk 时构建失败安全降级（不抛异常、锁释放） |
| Web 静态 | 人员表列名「首次登录（激活）」、`employeeRows`；app.js 删除按钮 `data-employee-delete`/`deleteEmployee`/`DELETE /api/employees/{id}`；机器档案 `timelineModal/timelineContent`、`data-timeline`、`renderMachineTimeline`、timeline-item/detail 渲染、`/api/machines/`；`?v=3.6.0` 且不含 `-boot` |

## 3. 发现的观察项（均低危/边界，未改实现）

1. **软删除人员仍计入部门主数据计数并阻止部门删除**（跨 3.5/3.6 一致性）：`departments()` 的
   `employee_count` 与 `delete_department` 的引用统计未排除 `status='已删除'`。实测：部门下唯一人员
   软删除后，部门页仍显示人员数 1，并且 `DELETE /api/departments/{id}` 返回 409「还有 1 名人员」。
   建议在上述统计中排除软删除人员（或明确业务口径）。
2. **重复删除人员**：对已软删除人员再次 `DELETE /api/employees/{id}` 返回 200（幂等成功）；契约未
   规定该行为，若希望严格可改 404/409。
3. **timeline 取消事件文案**：契约 D 文字写「凭证已取消」，实现 title 为「申请已取消」（type=
   `return_cancel`、tone=muted 正确）；属文案差异，建议统一或更新契约。
4. `machine_agent_state` 的「待验收」以 `machines.return_state` 为准；若历史数据存在待验收申请但
   machine.return_state 被清空，会显示未待验收（正常 API 流程不会出现，兼容旧数据时的边界）。
5. 契约 B 的「绑定状态」列举含「未绑定」，当前正常注册流程均写「已绑定」，仅历史/手工数据可能为
   其它值；实现按数据库值原样返回，无映射缺陷。
6. 更新看门狗默认 8 秒强制 `os._exit(0)`（契约要求）；真机需确认更新子进程覆盖完成、托盘能正常重启。

## 4. 需 Lead 真机/Docker 验证的点

1. **人员删除**：人员配对页删除（有在绑设备应 409 并展示后端 detail；无绑定成功并从列表消失）；
   `?include_deleted=1` 可查历史；删除后机器历史轨迹/租约仍可查看。
2. **归还状态机真机走查**：员工端提交归还 → 托盘出现「待管理员验收归还」窗口（无资料入口） →
   管理页确认验收 / 直接解除绑定 → 托盘 10 秒内感知：设备回收/已验收状态 10 秒倒计时后自动进入重新登录；
   等待期间采集/改资料/归还/更新均被拦截；重启托盘能从服务端恢复等待窗口。
3. **机器历史轨迹**：机器档案「历史轨迹」弹窗展示首次接入/首次登录/绑定/解绑/归还申请/验收/取消，
   时间倒序、tone 颜色、detail 正确；空历史提示；弹窗在 1366×768/1920×1080 下可视。
4. **更新卡顿修复**：点击「检查版本更新/立即更新到 Vx」无卡顿、进度窗正常下载/校验、成功后托盘自动
   退出并由更新脚本重启；8 秒看门狗日志可见（异常场景）；等待验收时更新项禁用/提示。
5. **启动动画/设置页不回归**：首屏五幕、跳过、设置页保存/预览、admin tray splash（并行改造）保持正常；
   Docker 重建后 `/api/boot-config` 配置生效、静态资源 `?v=3.6.0` 刷新。
6. **升级链路**：重建 3.6.0 安装包、自动更新演练（`tools/e2e_update_drill.py`）、`/api/source/version` sha 稳定。

## 5. 未覆盖/说明
- 未跑 `docker compose`（Lead 负责）；未启动真实托盘/Tk 窗口做人工走查（客户端状态机用 mock 验证，
  等待窗在无 Tk 环境安全降级有专门用例）；未做 Windows 125%/150% DPI 下的时间线弹窗视觉验收。
- 启动动画/设置页既有测试（test_36_boot_web/api/tray_splash）全部保持通过；本报告不重复其覆盖内容。

## 6. 最终结论
- 3.6 通过全量自动化验收：**193 条用例全部通过（既有 173 + 新增 20），0 failed / 0 skipped / 0 xfail，28.42s**；
  `compileall` 64 个 .py 通过；三端版本号统一 3.6.0（静态 `?v=3.6.0`，无 `-boot`）。
- 人员软删除、`/api/agent/state` 全状态映射、机器 timeline 七类事件、客户端等待/重登状态机、
  更新菜单后台化/幂等退出/看门狗、Web 静态契约均已断言；并行的启动动画/设置页用例保持全绿。
- 未发现阻塞级实现缺陷；剩余为需 Lead 真机/Docker 完成的验证项（§4）与 §3 的低危观察项，不影响 3.6 验收与交付。
