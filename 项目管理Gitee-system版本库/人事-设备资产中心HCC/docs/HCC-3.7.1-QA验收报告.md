# HCC 3.7.1 T9 全量回归与新增功能 QA 验收报告

- 验收人：qa-dev（QA）
- 验收时间：2026-11-18
- 依据：`docs/HCC-3.7.1-最终整改方案.md`（T9 全量验收）
- 写作用域：`tests/`、`README.md`、`docs/`；`server/`、`collector/`、`admin_tray.py`、`server/static/` 实现文件零改动
- 版本：当前仍为 3.7.0（T10 统一升 3.7.1）；本报告按 3.7.1 逻辑验收

## 1. 结果

| 项目 | 命令 | 结果 |
|---|---|---|
| 全量测试 | `python -m pytest -q` | **343 passed, 87 warnings in 107.88s**（0 failed / 0 skipped / 0 xfail；首跑曾因 Tk 瞬时不可用 skip 2 条，重跑全绿） |
| 语法编译 | `python -m compileall -q -x "build\|__pycache__" .` | 通过（80 个 .py，exit 0） |
| 版本 | server/agent/admin/profile/main/static | 3.7.0（T10 升 3.7.1；guardian.VERSION 同留 3.7.0） |

## 2. 过期断言修复（20 条失败全部清零）

1. **register 必填校验导致 13 条夹具失败**：按方案只补夹具字段、不削弱服务端校验：
   - `test_34_report.py`（7 条）：payload 补「入职时间」；
   - `test_api.py`（3 条：dashboard/register_token/recover）：register payload 补「入职时间」（及职务/计算机名）；
   - `test_machine_management.py`（2 条）：payload 补「入职时间」；
   - `test_report_ledger.py`（1 条）：payload 补「入职时间」。
2. **state 字段集合**：`test_36_state_history` 期望字段加入「资料完整」，并断言已绑定完整机器为 True。
3. **旧 UI 架构用例改写**（不再依赖 `gui_lock`）：
   - `test_361_relogin` 原 3 条（gui_lock 重试/阻塞/防叠加）→ 2 条：
     `_open_relogin_dialog` 单窗口防叠加/关闭后可重开（edit_profile + `_on_close` 复位）、
     源码断言单 Root 架构（UiDispatcher/_present_window/_on_waiting_closed/_build_waiting_window，
     无 gui_lock.acquire/RELOGIN_DIALOG_ATTEMPTS）；
   - `test_37_bugfix` 等待窗 finally 源码断言 → 3.7.1 语义：倒计时只置 `relogin_due` +
     `root.after(0, close_window)`、refresh 内无 `_perform_relogin`、绑定事务中暂缓、
     `_on_waiting_closed` 后台调度一次、无 gui_lock。
4. **T7/T8 DOM 变化同步**：
   - `test_37_parts_notes`：日期输入改为 `partRange` 双滑块（partRangeFrom/To/Value/Min/Max/Fill/Reset）、
     使用人 `partEmployee`、`employee_id` 查询参数、滑块函数/事件断言；
   - `test_37_reports_page`：报告固定列头 `hw-report-colhead`、序列号 `escapeHtml(serial)`、
     `hardwareIncompleteBadge`/资料不完整、空态新文案（离职确认也会生成）。

## 3. 新增测试（25 条）

### A. `tests/test_371_server.py`（5 条）
- **register 422**：缺姓名/部门/入职时间、空字符串/纯空格均 422「人员资料不完整」，失败时不建机器；
- **state/机器列表口径**：已绑定完整→资料完整 True；已绑定+姓名空→需要重新登录 True/资料完整 False；
  三种回收→需要重新登录；待验收→待验收 True；机器列表同口径；
- **repair_dirty_bindings**：`find_dirty_bindings` 命中 1 台；dry-run 不写库、无 repair push；
  `--apply` 改「设备回收」+清归还字段+pushes(kind=repair) 1 条；clean 机器不变；再次 apply 幂等；
- **resign 全设备报告**：5 台（在用变化 / 已归还 / 缺基线 / 缺当前 / 已有报告）→
  `unbound_count=4`、`reports_created=4`、报告总 5 份（已有不重复）、2 份「资料不完整」；
  详情 diff.status/items 与单份导出报告信息含「资料不完整」；重复 resign `reports_created=0`、
  员工 status=离职；
- **parts-changes employee_id**：列表按使用人过滤（另一人空）、非法员工空、导出仅该员工行。

### B. `tests/test_371_agent.py`（15 条）
- UiDispatcher：post/drain/root.after 重排、stop 后 post False；后台线程 `call` 同步等待结果；
- `_present_window`：唯一窗口（已存在置前/不新建）、replace 销毁旧窗、关闭 on_close 一次并清 active、
  无 root 安全降级；
- 等待窗/重登：`_on_waiting_closed` relogin_due 只调度一次（dispatched/未 due 不调度）；
  `bind_in_progress` 时 `_perform_relogin` 只 deferred、不 handle/open，事务结束补调度；
  `bind_epoch` 在倒计时期间变化（保存资料）→ 关闭等待窗、清等待态恢复采集、不 handle/open；
  `_handle_recycled` 绑定中不清资料、置 deferred；
- 空姓名：`_register_and_push({"姓名":"  "})` 拒绝并提示，`_publish` 不被调用；合法姓名正常；
- guardian：clean_exit.flag / update.marker 不拉起；崩溃拉起 1 次；窗口内超 max_restarts 返回 1 停止
  （退避）；`_ensure_guardian` 源码模式默认不启动、`HCC_ENABLE_SOURCE_GUARDIAN=1` 启动含
  `--watchdog --parent-pid`、`HCC_NO_GUARDIAN=1` 跳过；clean_exit 标记写/清；单 Tk 源码结构
  （`tk.Tk()` 仅 1 处、UiDispatcher、Toplevel(root)、无 gui_lock）；真实 Tk UiDispatcher 用例（不可用 skip）。

### C. `tests/test_371_web.py`（5 条）
- 报告表格：固定列头 14%/22%/10%/32%/14%/8%、序列号省略+title、资料不完整徽标/说明/
  「缺少入职基线或离职快照」/签收单「资料不完整，无差异清单」、空态新文案；
- 离职确认提示 `reports_created` →「已回收 N 台设备，并生成 M 份硬件差异报告」及降级文案；
- 配件页：双滑块 DOM/range/aria、全部使用人、`partFiltersQuery` 共用列表+导出、滑块函数/
  输入/重置/边界/禁用/填充/focus CSS、使用人下拉来自 `/api/employees`、`employee_id` 参数；
- 版本 `?v=3.7.0` 无 -boot。

## 4. 观察项（只报告，未改实现）

1. **「资料不完整」报告 Excel 差异清单占位**：`_report_diff_rows` 对 items=[] 统一输出
   「硬件一致」占位行，即使报告状态是「资料不完整」；报告信息 sheet 差异状态正确，但差异清单
   可能让读者误解。建议按状态改为「资料不完整，无差异清单」（Web 签收单已正确）。
2. **resign 报告生成异常被吞**：逐租约 try/except 跳过失败，`reports_created` 可能少于租约数且
   接口仍 200；建议日志/返回失败明细（当前有服务端日志，但无 API 反馈）。
3. **guardian.VERSION / 各端版本仍 3.7.0**：T10 必须统一升 3.7.1 并同步全部版本断言；守护安装脚本/
   计划任务尚未在本仓库验证（由 T10 构建/真机负责）。
4. **repair 脚本不随 init_db 自动执行**（默认 dry-run、需 `--apply`），符合方案；生产修复由 Lead 执行。
5. 守护真实崩溃拉起 ≤60 秒、退避窗口以真机为准；本测试用 mock/子进程替身，不真杀进程。
6. 客户端单 Root 真实 Tk 交互（多窗口切换/DPI/关闭）由 Lead 真机三轮验收；Node/Tk 用例在无环境时
   自动 skip（本次重跑全绿无 skip）。
7. `资料完整` 仅校验姓名/部门/入职时间（方案口径），不包含职务/序列号；旧字段全部保留兼容。

## 5. 需 Lead 真机/Docker 验证

- **三轮循环**：管理员验收 / 系统直接解绑 / 客户端主动归还各 3 轮：进程 PID 不意外变化、无 tcl86t
  APPCRASH、无重复重登窗口；空姓名 register 被 422；机器档案始终「已绑定+姓名完整」；
- **脏数据**：备份后 `--dry-run` 数量 → `--apply` → 机器变设备回收、托盘重登补资料、无新增脏状态；
- **离职确认**：人员全部在用+历史设备均生成报告、`reports_created`/页面提示正确、缺资料报告标注
  资料不完整、重复确认不重复生成；
- **页面**：报告表格 1366/1920 无重叠、序列号省略+title、资料不完整徽标/空态；配件双滑块
  （键盘/重置/释放刷新/无数据禁用）、使用人筛选与导出 Excel 行一致；
- **守护**：正常退出不拉起、更新期间不双启、异常 kill 后 ≤60 秒拉起、退避超限停止并写日志；
- **版本/升级**：T10 统一 3.7.1、安装包重建、自动更新演练、旧 3.7.0 客户端行为与引导升级。

## 6. 结论

- 3.7.1 逻辑通过全量自动化验收：**343 passed / 0 failed / 0 skipped（重跑）/ 0 xfail，107.88s**；
  `compileall` 80 个 .py 通过；既有 20 条过期断言全部按新语义修复，未削弱服务端校验。
- 新增 A/B/C 25 条覆盖状态不变量、脏数据修复、离职全设备报告/资料不完整、单 Tk Root/UiDispatcher、
  bind_epoch/绑定锁/空姓名、守护启停/退避、报告表格与配件双滑块/使用人筛选。
- 观察项中「资料不完整报告 Excel 占位」建议后续优化；其余为 T10 真机/版本/守护安装验证点。

## 7. 增量同步（task-57）：配件日期区间选择器 + 使用人可搜索选择器

### 7.1 结果
- 旧断言同步：`test_37_parts_notes` 的日期/使用人 Web 段、`test_371_web` 原「双滑块/普通 select」
  用例改为新 DOM；新增 `tests/test_57_parts_pickers.py` 5 条。
- 全量 `python -m pytest -q` → **348 passed, 87 warnings in 102.51s**
  （0 failed / 0 skipped / 0 xfail）；`compileall` 81 个 .py 通过；版本 **3.7.1**（无 -boot）。

### 7.2 覆盖
- **日期区间选择器 DOM**：`#partDateRangeTrigger/#partDateRangePop/#partDateRangeShortcuts/
  #partDateRangeCalendars/#partDateRangeTitle/#partDateRangeStatus/#partDateRangeClear/
  #partDateRangeCancel/#partDateRangeApply/#partDateRangeText`；快捷项 今日/昨日/最近3天/最近7天/
  最近45天、翻年/翻月按钮、`aria-haspopup=dialog/role=dialog`；旧 `partRange/partDateFrom/To/type=range`
  已移除。
- **日期行为源码**：双月（view + view+1）、快捷项日期计算（-1/-2/-6/-44 天）、起止点选、
  `key < draftFrom` 自动交换、选满后重新开始、翻月/翻年（±1/±12 月）、打开恢复 applied、
  取消恢复、搜索写 applied+关闭+`loadParts`、清空 draft、触发文案 `from ~ to`/「选择日期」、
  aria-expanded/状态栏「全部日期/选择结束日期」、快捷项/日历/翻月/清空/取消/搜索事件、
  外部点击 `!root.contains` 关闭、Esc 优先关闭日期弹层。
- **使用人可搜索选择器**：`#partEmployeePicker/Input/List/Pop/Clear/Hint`，combobox/aria 属性；
  输入按姓名+部门小写 `includes` 过滤；↑/↓ 移动 active、Enter 选择/打开、Esc 关闭、Tab 关闭；
  选择/清空/最多 8 条提示/无匹配提示/`is-selected`/aria-selected/外部点击关闭/escapeHtml/CSS 类。
- **列表与导出 URL**：同一 `partFiltersQuery` 组合 `part + employee_id + from + to`（列表额外
  `limit=200`）；列表 `/api/parts-changes?…` 与导出 `/api/parts-changes/export.xlsx?…` 参数一致；
  选择/应用后均刷新列表。
- **版本**：`?v=3.7.1` 无 `-boot`。

### 7.3 观察项（只报告，未改实现）
1. 选择器交互为**静态 DOM/JS 源码断言**（无真实浏览器运行）；双月布局、弹层定位/裁切、
   键盘焦点顺序需真机走查。
2. 「清空」按钮只清空草稿并刷新弹层，必须再点「搜索」才把空区间应用到列表（符合设计，
   但用户可能误以为立即清空筛选）。
3. 快捷项「最近 45 天」= 今日 + 前 44 天（含今日共 45 天）；「今日」为单日区间。
4. 使用人列表最多显示 8 条，超出提示继续输入缩小范围；Enter 在「全部使用人」项（index 0）执行清空。
5. 全局 Esc 处理日期弹层/备注/资产查询/报告等；使用人弹层的 Esc 由输入框 keydown 处理，
   焦点不在输入框时依赖外部点击关闭（正常交互路径已覆盖）。
6. 日期弹层为 `.part-daterange` 内绝对定位；窄屏/1366 下是否被工具栏裁切需真机确认。

### 7.4 需 Lead 真机走查
- 日期：打开/关闭、5 个快捷项、双月日历、点选起止、倒序交换、选满重开、翻年/翻月、清空/取消/搜索、
  外部点击/Esc、触发文案与状态栏、1366×768/1920×1080 弹层不裁切。
- 使用人：输入姓名/部门过滤、↑↓/Enter/Esc/Tab、选中/清空/外部关闭、>8 条与无匹配提示。
- 组合筛选：类别 + 使用人 + 日期区间 → 列表与「导出 Excel」行一致（含备注/操作人/备注时间）。
- `?v=3.7.1` 刷新缓存。

