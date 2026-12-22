# HCC 3.7.1 最终整改与功能优化方案（待审核）

> 决策已定：
> - 脏数据「已绑定 + 姓名空」按 **A**：修正为「设备回收」并要求重新登录。
> - 员工端 UI 直接做 **单 Tk Root 重构 + 守护进程**，一次到位。
> 版本：**3.7.1**（server / agent / admin / web 统一；客户端需升级一次）。
> 本文为最终方案与任务清单，审核通过后按此实施。

---

## 一、目标与验收标准

### 1. 彻底修复「重登倒计时后进程退出、不重启」
- 目标：倒计时结束→重登→登录→采集全过程**进程不退出**；即使异常崩溃，守护进程在 ≤60 秒内自动拉起。
- 验收：管理员验收 / 系统直接解绑 / 客户端主动归还三条路径各连续 3 轮，进程 PID 不意外变化、无 Windows tcl86t APPCRASH、无重复重登窗口。

### 2. 彻底修复「反复重登后变成 已绑定 + 姓名未匹配」
- 目标：服务端绝不接受空姓名 register；客户端在保存资料→采集→register 期间不会被旧倒计时清空；历史上已产生的脏数据被修正。
- 验收：3 轮循环后机器档案始终为「已绑定 + 姓名完整」；`/api/agent/state` 对「已绑定+空姓名」返回需重新登录；DB 中不存在该脏状态。

### 3. 离职确认自动生成全部机器差异报告
- 目标：管理员点「离职确认」后，该人员所有领用过的设备都有硬件差异报告（在用 + 历史归还/换绑），幂等、不重复。
- 验收：离职确认返回 `reports_created`；报告页出现该人员全部设备报告；缺失基线/快照时报告标记「资料不完整」而不是“硬件一致”。

### 4. 页面与交互优化
- 硬件差异报告页表格列宽合理，序列号/状态/摘要不重叠，1366/1920 正常；
- 配件更换页日期改为**单一区间滑块组件**，新增「使用人」筛选，导出与筛选一致。

### 5. 性能不退化
- 采集耗时维持 7~10 秒量级；UI 重构不引入轮询；守护进程空闲 CPU≈0；离职确认生成报告为毫秒级 JSON 比对。

---

## 二、技术方案

### A. 员工端：单 Tk Root + 专用 UI 线程
1. 进程结构：
   - **主线程**：创建隐藏 `tk.Tk()` root，运行唯一 `root.mainloop()`；
   - **pystray 图标**在独立 daemon 线程运行（`icon.run()`），菜单回调只投递任务，不直接操作 Tk；
   - 所有网络/采集/更新在后台线程。
2. UI 调度：
   - 新增 `UiDispatcher`：`queue.Queue` + `root.after(30, drain)`；
   - 后台线程通过 `ui_call(fn)` 投递；所有窗口创建/更新/关闭/置前都在 root 线程执行，统一使用 `Toplevel(root)`；
   - 删除“每个弹窗 new Tk() + 独立 mainloop + gui_lock”模式；保留串行语义（同时最多一个交互弹窗）。
3. 迁移窗口：资料框、状态窗、等待验收窗、更新进度窗、二次确认框、报告/信息框、通知弹窗全部改为 Toplevel；倒计时用 `root.after`，结束直接投递下一步 UI，不再跨线程 destroy。
4. 生命周期：
   - 退出/更新：`ui_call(root.quit)`；写 `clean_exit.flag`；图标 stop；进程退出；
   - 崩溃日志：`faulthandler.enable(crash.log)` + `sys.excepthook` + `threading.excepthook`，记录 PID/线程/堆栈；
   - 关键节点日志：窗口开/关、倒计时、register 前后、进程退出原因。

### B. 员工端：绑定事务与状态
1. `bind_epoch` 纪元：保存资料/发起 register/进入重登/验收事件递增；倒计时任务记录启动 epoch，epoch 变化即作废。
2. 绑定锁：`bind_in_progress` 置位期间禁止 `_handle_recycled(force=True)` 清资料；register/采集串行。
3. 资料快照：保存时冻结 `姓名/部门/职务/入职时间/序列号`，采集结束用快照构造 register payload；快照缺姓名 → 不发 register，提示补全。
4. 重登二次确认保留：清空前查 `/api/agent/state`；已绑定则取消重登；仍回收/已验收才清空并弹资料框。
5. 启动路由沿用 3.7.0（先查服务端状态再进界面），增加「绑定进行中/资料补全中」分支，避免与用户保存操作抢窗口。

### C. 员工端：守护进程
1. `HostCollector.exe --watchdog --parent-pid <pid>` 或独立 `HCCAgentGuardian.exe`：
   - 每 30 秒探测父进程/心跳文件；
   - 父进程干净退出（clean_exit.flag 或 update.marker）→ 守护退出；
   - 非干净退出 → 等待 3 秒后重启已安装托盘，带退避（1 分钟内最多 3 次，超限写日志并停止，防死循环）；
   - 更新期间：更新脚本负责重启，守护检测到 update.marker 后等待/退出，避免双实例。
2. 安装/卸载：安装脚本登记守护（随托盘启动或计划任务 `HCCAgentGuardian`）；卸载时清理。
3. 单实例：托盘 mutex 保留；守护重启前等待旧进程完全退出。

### D. 服务端：状态不变量与脏数据修复
1. `register_machine`：
   - 姓名/部门/入职时间必填（strip 后非空），否则 422「人员资料不完整」；
   - 重绑时清理该机遗留待验收申请；
   - 更新 SQL 保证 `binding_status='已绑定'` 时 employee 字段非空。
2. 状态计算（`/api/agent/state`、机器列表同时返回）：
   - `待验收` = return_state=待验收；
   - `需要重新登录` = binding ∈ {设备回收, 离职设备回收, 设备正常归还} **或**（binding=已绑定 且 姓名空）；
   - `资料完整` = binding=已绑定 且 姓名/部门/入职时间非空；
   - 保留旧字段兼容。
3. 脏数据修复（A 方案，一次性幂等）：
   - 启动时/维护命令扫描 `binding_status='已绑定' AND TRIM(employee_name)=''`；
   - 改为 `binding_status='设备回收'`、清 `return_state/return_kind/unbound_at`，写 pushes 记录（kind=repair）；
   - 先备份；日志输出修正数量；提供 dry-run 模式。
4. 机器列表对「已绑定+姓名空」显示「待补全资料」；历史轨迹补「回收→重登→重新绑定」事件。

### E. 离职确认自动生成全部设备报告
1. `POST /api/employees/{id}/resign` 扩展：
   - 先按现有逻辑批量解绑；
   - 对该人员所有 `device_leases`（去重机器/租约）：调用统一 `ensure_departure_report(lease)`；
   - 当前硬件来源：在用 → 最新 push；已归还 → 已有离职快照，否则归还前最后 push；缺数据 → 报告 status=`资料不完整`、diff 为空、summary 说明；
   - 基线来源：该租约 onboard_baselines；缺失 → `资料不完整`；
   - `hardware_reports` 增加 `lease_id` 列（幂等 ALTER）用于幂等判断；已有报告则跳过；
   - 为审计写 departure_snapshots(kind=离职设备回收/离职确认, source=resign)；
   - 返回 `{ ..., reports_created, report_ids }`。
2. 状态与文案：报告状态增加「资料不完整」徽标（灰色/琥珀）；空态文案更新为“员工提交离职设备归还或管理员执行离职确认后自动生成”。
3. 性能：每台设备一次 JSON 比对+插入，无采集、无网络额外请求。

### F. 硬件差异报告页面表格优化
- 分组头独立行；报告行固定列宽：设备 14% / 序列号 22%（省略+title）/ 状态 10% / 摘要 32%（换行）/ 时间 14% / 操作 8%（右对齐）；
- 1366 不重叠；1920 自适应；序列号不与状态徽标叠字；
- 仅 CSS/表格结构，接口不变。

### G. 配件更换页日期区间单组件 + 使用人筛选
1. 日期区间组件：
   - 单一控件：双滑块（起止）在“数据最早~最晚日期”范围内拖动，实时显示 `YYYY-MM-DD ~ YYYY-MM-DD`；
   - 键盘可微调、重置按钮；滑块释放时刷新；
   - 不引外部库。
2. 使用人筛选：下拉「全部使用人 + 员工列表（姓名/部门）」。
3. 服务端：
   - `GET /api/parts-changes` 增加 `employee_id`（解析员工姓名/部门过滤其设备变更），保留 part/from/to/limit；
   - `GET /api/parts-changes/export.xlsx` 增加 employee_id，导出与页面筛选一致。
4. 导出列/文件名保持现状，备注/操作人/备注时间继续包含。

---

## 三、任务列表（审核后执行）

| 编号 | 任务 | 负责人 | 依赖 | 写作用域 | 验收要点 |
|---|---|---|---|---|---|
| T1 | 服务端：register 校验 + state 归一 + 脏数据修复（A，含 dry-run） | server-dev | - | server/store.py, server/api.py | 空姓名 422；state flags 正确；脏数据修正数量日志；旧字段兼容 |
| T2 | 服务端：离职确认生成全部设备报告（lease_id、资料不完整、幂等） | server-dev | T1 | server/store.py, server/api.py | 全部租约各一份；重复调用不重复；缺数据标记；resign 返回 reports_created |
| T3 | 服务端：配件更换 employee_id 筛选 + 导出 | server-dev | T2（同文件串行） | server/store.py, server/api.py | 筛选/导出一致；非法员工空；权限 |
| T4 | 员工端：单 Tk Root + UI 队列 + 全部弹窗迁移 + 主线程/图标线程切换 | agent-dev | - | collector/agent.py, ui_kit.py（如需） | 无 per-dialog Tk；倒计时/重登无崩溃；正常退出/更新 |
| T5 | 员工端：bind_epoch/锁/资料快照/空姓名禁止 + faulthandler 崩溃日志 | agent-dev | T4 | collector/agent.py | 竞态测试；不发空 register；crash.log |
| T6 | 员工端：守护进程 + clean_exit/update 标记 + 安装脚本集成 + 3.7.1 版本 | agent-dev | T5 | collector/guardian.py（新）, admin_tray.py（版本）, 安装脚本 | 崩溃后 ≤60s 自动重启；用户退出/更新不误拉；退避防循环 |
| T7 | Web：报告页表格列宽/空态文案/资料不完整徽标/离职确认结果提示 | web-dev | T2 | server/static/* | 1366/1920 无重叠；文案正确 |
| T8 | Web：配件页日期区间滑块 + 使用人筛选 + 导出联动 | web-dev | T3 | server/static/* | 滑块/筛选/导出一致；键盘/重置 |
| T9 | QA：全量回归 + 新用例（state/register 修复、离职报告、表格、滑块筛选、守护） | qa-dev | T1-T8 | tests/、README、docs | 全量 pytest 全绿 + compileall |
| T10 | Lead：构建/部署/DB 备份与修复/演练/真机三轮验收/文档/自动更新 | lead | T9 | build、docs、部署 | 3 轮无退出/无脏状态；drill PASS；版本一致 |

### 实施顺序
1. T1-T3（服务端，先热修，不改客户端行为也能阻止脏数据继续产生）；
2. T4-T6（员工端重构 + 守护，3.7.1 安装包）；
3. T7-T8（Web）；
4. T9-QA；
5. T10 构建部署 + 真机三轮验收 + 自动更新演练。

## 四、风险与回滚
| 风险 | 处理 |
|---|---|
| 单 Tk Root + pystray 线程模型在 Windows 上需验证 | T4 先做最小原型（图标线程 + root 主线程 + 一个 Toplevel）验证，再全量迁移 |
| 守护误重启（用户退出/更新） | clean_exit.flag + update.marker + 退避；日志可查 |
| 脏数据修正不可逆 | 先备份 DB；修复前 dry-run 输出数量；保留回滚脚本 |
| 旧客户端（3.7.0）仍发空姓名 register | 服务端 422 拒绝（不再写脏数据），旧客户端提示失败；引导升级 3.7.1 |
| “资料不完整”新状态影响导出/UI/测试 | 统一状态枚举与徽标；导出/详情/列表覆盖 |
| 单 Root 重构回归所有弹窗 | 全部窗口迁移清单 + 逐窗冒烟测试 |
| 版本升级影响 | 3.7.1 统一版本；构建两端包 + drill；客户端自动更新 |

## 五、性能评估
| 改动 | 影响 |
|---|---|
| 单 Root/UI 队列 | 仅 UI 线程模型，采集/上报不变；窗口创建延迟 <1 帧 |
| epoch/锁/快照 | <1ms，无网络 |
| 崩溃日志/守护 | 日志少量写盘；守护 30s 探活，空闲 CPU≈0 |
| 离职确认生成报告 | N 台设备毫秒级 JSON 比对 + 写库；不采集、不额外请求 |
| 配件滑块/员工筛选 | 纯前端 + 一个查询条件；列表/导出性能不变 |
