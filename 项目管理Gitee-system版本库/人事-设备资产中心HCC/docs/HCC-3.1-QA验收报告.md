# HCC 3.1 QA 验收报告

- 验收人：qa-dev（QA）
- 验收时间：2026-11-16
- 唯一契约：`docs/HCC-3.1-契约.md`
- 写作用域：`tests/`、`README.md`、`docs/`（契约文档除外）；未改动 `server/`、`collector/`、`server/static/` 实现。

## 1. 验收命令与结果

| 项目 | 命令 | 结果 |
|---|---|---|
| 全量测试 | `python -m pytest -q` | **38 passed, 13 warnings in 18.18s**（wall≈20.2s；0 failed / 0 skipped / 0 xfail，全部通过） |
| 语法编译 | `python -m compileall -q -x "build|__pycache__" .` | 通过（47 个 .py，exit 0；排除 `build/`、`__pycache__`） |
| 版本号 | `/api/health`、`/api/version`、静态资源 `?v=` | 3.1.0（`APP_VERSION` / `VERSION` / `profile_store.DEFAULTS["托盘版本"]` / `index.html`） |

测试在临时 SQLite + `TestClient` + fake `PortalAuth` 下运行，不访问网络、不调用真实 `wmic`/PowerShell（`subprocess` 全部 monkeypatch）。

## 2. 测试用例清单

### 2.1 修改的既有测试
- `tests/test_api.py`：版本断言 3.0.1 → **3.1.0**（注册/推送/看板/导出/SSO/令牌回收等旧用例保持通过）。

### 2.2 新增 `tests/test_31_features.py`（14 条）
| 用例 | 覆盖契约 |
|---|---|
| `test_first_login_creates_employee_profile_and_active_lease` | 首次登录建员工档案 + 使用中租约；`first_login_at` 有值、`onboard_date` 正确、心跳返回绑定状态 |
| `test_employee_can_bind_two_devices_and_unbind_one_keeps_other` | 1:N 多设备；解绑一台不影响另一台（另一台继续 push 成功、仍为已绑定） |
| `test_parts_changes_classifies_memory_disk_and_whole_machine` | 两天快照改 内存/磁盘1/设备序列号 → part=内存/硬盘/整机；`part` 过滤生效 |
| `test_unbind_marks_recycled_and_agent_gets_409` | 解绑 → `binding_status=设备回收`、人员字段清空、`pending_return=null`；push/heartbeat 409 与 detail 文案；非法 kind 422、不存在 404 |
| `test_return_request_accept_flow[离职设备归还]` | 离职归还 → 待验收面板字段（含 device_serial/position）→ 验收人=display_name → `离职设备回收`、租约 `离职回收`、`return_state` 清空；重复验收 409 |
| `test_return_request_accept_flow[设备归还]` | 同上 → `设备正常归还`、租约 `已归还` |
| `test_register_with_original_token_rebinds_after_unbind` | 409 后原 token register 换人重绑成功；旧租约关闭、新租约使用中、员工档案切换 |
| `test_unbind_cancels_stale_return_request_and_protects_new_binding` | **修复回归（P1）**：提交归还→直接 unbind→`pending_return=null`、概览归零、申请=已取消（accepted_by=门户 display_name）→换人 register→旧申请 accept 409、新人不受影响、新申请可正常验收 |
| `test_startup_repairs_stale_pending_return_requests` | **修复回归（P1）**：启动自愈把「设备已回收但申请仍待验收」的历史脏数据置已取消，数据一致的正常待验收申请不受影响 |
| `test_p2_rebind_after_unbind_assigns_now_and_keeps_device_first_login` | **修复回归（P2 路径1）**：unbind→新员工原 token register → 新租约 `assigned_at`=本次登录时间（≠旧 t1）、设备 `first_login_at` 仍=t1、员工档案 李四 `first_login_at`=本次而张三保持原值、张三旧租约保持 已回收/设备回收；李四同人重复 register 领用时间不变、不新建租约 |
| `test_p2_direct_employee_switch_closes_old_lease_as_transfer` | **修复回归（P2 路径2）**：不先 unbind、直接换人 register → 旧租约 已归还/`release_kind=换绑`、新租约 使用中且 `assigned_at`=本次登录时间、`first_login_at` 不重置；同人重复 register 不新建租约 |
| `test_e2e_31_full_chain` | 端到端：注册(入职/序列号)→push day1/day2→parts-changes→归还申请→待验收→验收→409→原 token 重新注册→继续 push |
| `test_legacy_database_migrates_and_backfills_employee_lease` | 3.0 老库幂等加列，补建员工档案/使用中租约，重复迁移不重复建 |
| `test_static_pages_wire_31_features` | Web 契约要素：`data-view="parts"`、`/api/parts-changes`、`/unbind`、`/accept`、待验收面板、资源 `v=3.1.0` |

补充断言口径：`machines` 的 `pending_return` 只取「待验收」；`GET /api/agent/return-request` 在设备回收后**不返回 409**（仅 POST push/heartbeat/return-request 返回 409），并返回中文字段。
P2 时间口径：首次绑定场景「领用时间 == 首次登录时间」；换人重绑后按路径 1（先 unbind，旧租约=已回收/设备回收）与路径 2（直接换人，旧租约=已归还/换绑）分别断言，且设备级 `first_login_at` 始终不重置。

### 2.3 新增 `tests/test_31_collector.py`（10 条）
| 用例 | 覆盖契约 |
|---|---|
| `test_read_serial_falls_back_to_cim_when_wmic_fails` | wmic 异常 → PowerShell CIM 兜底；命令含 `Get-CimInstance Win32_BIOS`、`-NoProfile`、timeout=15 |
| `test_read_serial_filters_bios_placeholder_values` | `To be filled by O.E.M.`/`Default string` 等占位值过滤为空 |
| `test_read_serial_prefers_wmic_when_it_succeeds` | wmic 成功时不调用 CIM、去 BOM/空白 |
| `test_read_serial_never_raises` | 两条命令都失败返回空，不抛异常 |
| `test_profile_defaults_include_31_keys` | `入职时间/设备序列号/归还申请时间/归还类型/归还状态` 默认键；托盘版本 3.1.0 |
| `test_normalize_onboard_date_formats` | `2026-11-16`/`2026/11/16`/`2026.11.16`/`2026年11月16日`/`2026-1-6` 归一化，非法日期返回空 |
| `test_agent_409_clears_person_pauses_collection_and_outbox` | 正常「已绑定」态心跳 409：清空姓名/部门/职务/入职时间、暂停采集、清空 outbox 快照、保留服务器地址与机器令牌、清空归还状态 |
| `test_agent_409_triggers_profile_dialog_once_per_process` | 同进程重复 409 只弹一次资料框（后台线程改为同步执行以便断言） |
| `test_recycled_device_can_register_again_after_refill` | **修复回归（P0）**：回收重登态（绑定状态=设备回收）+姓名已填 → `collect_now` 跳过心跳探测、调用 register 重绑成功、资料保留、不弹框、归还状态清零 |
| `test_normal_binding_state_still_probes_and_handles_recycle` | **修复回归（P0）**：正常「本地已绑定、服务端已解绑」→ 采集前心跳探测保留，409 后清空人员+暂停+弹一次资料框 |

## 3. 文档更新

- `README.md`：标题/版本 `V3.0.1` → `V3.1.0`；新增「3.1 更新内容」；补充 入职时间/设备序列号、领用档案与激活时间、配件更换页、解除绑定/设备回收、离职归还/设备归还+确认验收、多设备绑定说明；部署步骤与采集范围同步补充入职时间（未夸大未实现内容）。
- `docs/HCC-2.0-实施说明.md`：当前发布版本改为 `V3.1.0`，并注明 3.1 新增范围以 `docs/HCC-3.1-契约.md` 为准。
- 契约文档 `docs/HCC-3.1-契约.md` 未改动（由 Lead 维护）。

## 4. 问题与修复复验

### P0（已修复并复验，collector 侧）设备回收后托盘无法重新登录绑定
- 原问题：`collector/agent.py` 采集前 `_probe_binding_before_collect()` 先 heartbeat，回收设备必然 409 → `_handle_recycled()` 清空资料；员工重新保存资料后仍先探测、永远走不到 register，形成死循环。
- 修复位置（agent-dev）：`collector/agent.py` `_probe_binding_before_collect` L403-426（本地 `_is_recycled` 时跳过探测、直接 register）、`_publish` L428-473（重绑成功清归还/回收标记并恢复采集）、`_handle_recycled` L674-711（重登态保留已填资料）、`heartbeat` L528-552（重登态 409 触发一次采集去重绑，不再清资料）。
- 复验证据：
  - `test_recycled_device_can_register_again_after_refill`：`heartbeat=0`（跳过探测）、`register=1`、`push=1`、`collect=1`，保存后姓名/部门/入职时间保留、不弹框、绑定状态=已绑定、归还状态清零；
  - `test_normal_binding_state_still_probes_and_handles_recycle`：`heartbeat=1`、`register/push/collect=0`，409 后清空人员+暂停+弹一次资料框（正常回收检测未削弱）；
  - 全量 38 passed（最终）。

### P1（已修复并复验，服务端数据一致性）直接「解除绑定」后残留待验收归还申请
- 原问题：提交归还申请后管理员直接「解除绑定」，`return_requests` 仍待验收 → `pending_return` 非空、`overview.pending_returns` 不清零；换人重绑后旧申请仍可能误验收新人。
- 修复位置（server-dev）：`server/store.py` `_cancel_pending_returns` L322-341、`unbind_machine` L762-768、`register_machine` L515-569（重新绑定判定后取消遗留申请）、`submit_return_request` L796-805（不一致老数据自清）、`accept_return_request` L846-903（已取消/非待验收/设备未绑定/换绑他人 → ValueError→409 防御）、`_repair_stale_return_requests` L343-388 + `init_db` L242（启动自愈历史脏数据）。
- 复验证据：
  - `test_unbind_cancels_stale_return_request_and_protects_new_binding`：解绑后 `pending_return=null`、`pending_returns=0`、申请=已取消且 `accepted_by=门户 display_name`；换人重绑后旧申请 accept=409、新人绑定与后续归还/验收不受影响；
  - `test_startup_repairs_stale_pending_return_requests`：脏数据重启自愈为已取消（accepted_by=系统升级清理），数据一致的正常待验收申请保持待验收；
  - 既有两种归还验收流程、重复验收 409 用例仍全过。

### P2（已修复并复验，契约口径已拍板）换人重绑后「领用时间」取本次登录时间
- 原问题：换人重绑后新租约 `assigned_at` 复用了设备旧 `first_login_at`，register 返回的「领用时间」也是旧值。
- 契约口径（`docs/HCC-3.1-契约.md` §3 已同步）：设备级 `first_login_at` 仅首次为空时填 now、不因换人重置；同人重复 register 保留原 `assigned_at`；在用租约属于其他员工时先关闭（`released_at=now`、`release_kind='换绑'`、`status='已归还'`）再新建租约，新租约 `assigned_at=now`（本次登录时间），返回「领用时间」=本次租约 `assigned_at`。
- 修复位置（server-dev）：`server/store.py` `_bind_lease` L291-347（same_employee 保留原 assigned_at；换人时旧租约 换绑/已归还、新租约 occurred_at）、`register_machine` L528-607（`first_login_at = old or now` 不重置；`_bind_lease(..., now)`；员工档案新员工 `first_login_at=now`）。
- 复验证据（两条路径分别回归）：
  - 路径1 `test_p2_rebind_after_unbind_assigns_now_and_keeps_device_first_login`：unbind→李四 register，李四领用时间=本次登录时间（≠张三 t1 且落在本次注册时间窗口内）、机器 `first_login_at` 仍=t1、员工档案 李四 `first_login_at`=本次/张三保持 t1、张三旧租约保持 已回收/设备回收（unbind 既有契约）；李四同人重复 register 领用时间不变且租约数仍 2。
  - 路径2 `test_p2_direct_employee_switch_closes_old_lease_as_transfer`：不先 unbind 直接换人 register，张三旧租约=已归还/`release_kind=换绑`，王五新租约=使用中且 `assigned_at`=本次登录时间，机器 `first_login_at` 仍=t1；同人重复 register 不新建租约。
  - 首次绑定场景（`test_first_login_...`）仍断言「领用时间 == 首次登录时间」；E2E 重绑补充断言「首次登录时间不重置、新租约 assigned_at == register 领用时间」。

### P3（已处理）Web 安装部署页/人员配对页未提及 3.1 入职时间
- Lead 已更新 `server/static/index.html` L205/L301/L331 文案（含入职时间、设备序列号自动读取），QA 静态契约用例仍通过。

### P4（已处理）手工脚本版本串
- Lead 已把 `tools/e2e_agent_check.py` 的 `"托盘版本"` 更新为 `3.1.0`。

## 5. 需 Lead 集成验证的点

1. **Docker 重建 + 老库迁移**：`server/data/hcc.db` 走 `init_db` 幂等 ALTER + 老数据回填 + 遗留待验收申请自愈（已由单测覆盖迁移/自愈逻辑，容器内需确认数据卷权限与 WAL 正常）。
2. **真实托盘 Tk 交互**（无法自动化）：资料框 640×700 布局、「重新读取」序列号、归还二次确认 5 秒倒计时、409 后弹框；P0 修复后建议按「解绑→托盘 409→重新填资料→自动恢复采集并可 push」手工走一遍。
3. **真实 wmic/CIM**：`serial_number.read_serial()` 在员工机实际取序列号（单测只覆盖 mock）。
4. **门户 SSO 真链路**：角色 admin/gm/IT 与验收人 display_name（单测用 fake PortalAuth）。
5. **`HCC_REGISTER_TOKEN`**：生产若配置注册令牌，需确认安装脚本注入/空值策略不受 3.1 影响。
6. **`admin_tray.py` 未随 3.1 改动**：管理端托盘若需展示待验收数量/新版本提示，属后续增强，不在本契约范围。

## 6. 未覆盖/说明
- 浏览器 UI 视觉（布局/主题/徽标颜色）未做像素级验收，仅按契约断言页面要素与接口接线。
- 未跑 `docker compose`（由 Lead 统一集成），未做真实多机并发。
- 测试依赖 Windows 环境导入 `collector.agent`（含 `winreg`/`tkinter`，与既有测试一致）；网络与 wmic 全部 mock。

## 7. 最终结论
- 3.1 三块实现（server/store.py+api.py、collector/*、server/static/*）在 TestClient + mock 环境下通过全量自动化验收：**38 条用例全部通过（14 条既有 + 24 条新增，含 P0×2、P1×2、P2×2 修复回归），0 failed / 0 skipped / 0 xfail，18.18s**；`compileall` 47 个 .py 通过。
- 阻塞级 P0（托盘回收后无法重登）、中危 P1（残留待验收申请/误验收）、口径级 P2（换人重绑领用时间）均已由 owner 修复并经 QA 按契约回归复验闭环；P3（Web 文案）、P4（手工脚本版本串）已由 Lead 处理。
- 剩余风险：**无阻塞项**。仅剩需 Lead 在真实环境完成集成验证的非自动化项（Docker 重建 + 老库迁移/自愈、真实 Windows 托盘 Tk 交互、真实 wmic/CIM、真实门户 SSO、生产 HCC_REGISTER_TOKEN 策略、admin_tray 后续增强），以及浏览器 UI 视觉未做像素级验收。
