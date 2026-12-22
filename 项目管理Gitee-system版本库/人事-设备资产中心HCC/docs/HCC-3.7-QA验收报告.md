# HCC 3.7.0 离职确认 / 入职基线 / 离职快照 / 硬件差异报告 / BUG 修复 QA 验收报告

- 验收人：qa-dev（QA）
- 验收时间：2026-11-17
- 唯一契约：`docs/HCC-3.7-离职确认与硬件差异契约.md`（回归 3.1~3.6.3 行为）
- 写作用域：`tests/`、`README.md`、`docs/`；`server/`、`collector/`、`admin_tray.py`、`server/static/` 实现文件零改动

## 1. 验收命令与结果

| 项目 | 命令 | 结果 |
|---|---|---|
| 全量测试 | `python -m pytest -q` | **278 passed, 43 warnings in 69.51s**（wall≈71.3s；0 failed / 0 skipped / 0 xfail） |
| 语法编译 | `python -m compileall -q -x "build\|__pycache__" .` | 通过（70 个 .py，exit 0；排除 `build/`、`__pycache__`） |
| 版本号 | server APP_VERSION / agent / admin_tray / profile 默认 / main.py --version / static `?v=` | 全部 **3.7.0** |

构成：3.1~3.6.3 既有 248 条用例全部保持通过 + 3.7 新增 `tests/test_37_bugfix.py` 15 条 +
`tests/test_37_reports.py` 15 条。

## 2. 测试用例清单

### 2.1 版本/既有用例同步
- `test_api.py`、`test_31_features.py`（静态 `?v=3.7.0`）、`test_31_collector.py`、
  `test_32_manifest.py`（REMOTE_VERSION）、`test_32_updater.py`、`test_33_ui.py`、
  `test_34_report.py`、`test_35_departments.py`、`test_36_boot_api.py`、`test_36_boot_web.py`、
  `test_36_state_history.py`、`test_36_tray_splash.py`、`test_361_relogin.py`、
  `test_362_admin_update.py`（MANIFEST 改为 **3.7.1**）、`test_363_startup_route.py` 全部 3.7.0。
- 既有 248 条（启动动画/设置页/状态机/历史/人员删除/强制重登/更新修复/启动路由）保持全绿。

### 2.2 `tests/test_37_bugfix.py`（15 条）
| 分组 | 用例要点 |
|---|---|
| BUG1 静态审计 | 等待窗倒计时块含 `state["relogin_due"] = True` + `root.after(0, close_window)`；refresh Tk 回调内**无** `_perform_relogin`；finally（gui_lock 释放后）才 `_schedule_relogin_background()` 且 `relogin_dispatched` 只一次 |
| BUG1 防重入/线程 | 从等待窗口线程同步调用 `_perform_relogin` → 转后台调度、不直接执行；`_relogin_scheduled` 已置位直接返回 |
| BUG1 重登路径 | 正常路径顺序：二次确认→关等待窗→清等待态→清旧信息(force)→开重登框；clear→取消重登恢复；pending→回等待窗；后台调度防重复（执行中再次调度不叠加） |
| BUG1 二次确认 | `_recheck_before_relogin` 六组参数：仍回收→relogin；已绑定→clear；待验收→pending；网络失败两次→local（sleep 2s×1）；404→local 不重试；失败后重试成功→relogin；无机器令牌→local 不发请求；timeout 均为 5 |
| BUG1 真实 Tk | 可选用例：Tk 可用时验证 `root.after(0, …)` + mainloop 回调执行；Tk 不可用 skip（完整等待窗渲染由 Lead 真机复测） |
| BUG2/Web | app.js：`canUnbind = bindingStatus === "已绑定"`、`无法解除绑定`、disabled；`canAccept = Boolean(pending) && returnState === "待验收"`、`无法确认验收`；index `?v=3.7.0` 且无 -boot |
| 离职快照上传 | 采集成功→返回当前 rec；采集失败→当天上次记录；日期过期→{}；仅「离职设备归还」采集并带 payload["硬件快照"]；普通归还不采集、不带（mock 断言） |
| 版本 | APP_VERSION/agent/admin/profile 3.7.0 + main --version 输出 |

### 2.3 `tests/test_37_reports.py`（15 条）
| 分组 | 用例要点 |
|---|---|
| 离职确认 | 3 台在绑设备批量解绑：返回 `status=resigned/employee_id/name/unbound_count=3/machines`；机器 `binding_status=设备回收`、employee_name 清空；员工 `status=离职`、machine_count=0；遗留待验收申请置「已取消」；`pushes` 写 leaver/resigned「3 台设备」 |
| 离职确认权限 | 未登录 401、非授权角色 403（detail 含无权）、不存在 404、已软删除 404 |
| 入职基线 | register 生成 baseline（每个租约 1 条、含原始硬件/采集时间/lease_id）；同一租约重复 register 不覆盖（仍 1 条同 lease_id）；解绑后重绑新增第 2 条（不同 lease_id、新员工/新硬件） |
| 离职快照/报告 | 离职归还（上传硬件快照）→ `departure_snapshots` 1 条 + `hardware_reports` 1 条，响应 `report_id>0/report_status=有差异`；列表（员工/机器）字段齐全；详情 employee/machine/baseline/current/diff/export_xlsx；差异含 CPU 更换、内存缺失、硬盘更换、显卡缺失 |
| 报告导出 | `export.xlsx` 200、xlsx content-type、UTF-8 filename；openpyxl 4 个 sheet 名称/表头/员工姓名/序列号/差异行；无服务端 PDF（export.pdf 404） |
| 边界 | 普通设备归还不生成 snapshot/report；无基线的老租约 → 仍写快照但 `report_id=null`、不生成报告；无硬件快照时回退该机器最新 push（当前硬件来自 push） |
| 报告列表 | 同员工两台设备两份报告：列表按 id 倒序、字段完整 |
| 差异算法 | 参数化：一致（items 空/摘要「硬件一致」）；缺失（CPU/内存/硬盘/显卡全缺失）；更换（CPU/内存/硬盘容量/显卡）；新增（内存/硬盘/显卡）；CPU 追加第二颗处理器判「新增」；diff 含 items/baseline/current 四类键 |
| 权限/404 | 员工/机器列表、详情、导出：未登录 401、非授权角色 403；管理员不存在报告 404、不存在员工/机器列表 [] |
| Web 静态 | 离职确认按钮/`/resign`/离职徽标；`hardwareReportModal/reportListModal/hardwareReportContent`；`data-hardware-employee-reports/machine-reports`、列表/详情函数、`export.xlsx`、`window.print()`、`printing-report`；打印 CSS `@media print` + `body.printing-report` 隐藏 `.main/.sidebar/.ambient` 与 `.hw-report-actions`；`?v=3.7.0` |

## 3. 发现的问题 / 观察项（只报告，未改实现）

1. **硬盘「同容量换型号」未识别为配件更换**（与契约 D 文字有偏差）：`server/store.py`
   `_compare_parts` 在内存/硬盘数量相同且容量相同时直接返回 None，不再比较硬盘型号文本；
   实测 baseline 硬盘 `Disk-A 512GB` vs 当前 `Disk-B 512GB` → 差异清单为空（status=一致）。
   契约要求「同类数量相同但型号/容量变化 → 配件更换」。QA 用例改用**容量变化**（512→1024GB）覆盖
   硬盘更换；建议后续补比较 `models`（或更新契约口径）。
2. **离职确认非单事务**：`resign_employee` 先在连接 A 更新员工 status，再逐台 `unbind_machine`
   （各自连接）；若中途异常可能部分设备已解绑、部分未解绑（未复现，正常路径通过）。
3. **入职基线可能为空**：若旧托盘 register 未带硬件字段且该机器此前无 push 快照，
   `_capture_onboard_baseline` 会写入空 payload，后续离职差异会把当前硬件全判「新增硬件」；
   建议对空基线在报告中提示或跳过。
4. **删除机器会级联删除基线/快照/报告**：`delete_machine` 清理该机器 `onboard_baselines/
   departure_snapshots/hardware_reports`，历史报告随机器删除而丢失；契约未规定历史保留，属产品口径观察。
5. **BUG1 真机未覆盖**：自动化仅做代码路径审计 + mock 调度 + Tk after 机制；完整等待窗倒计时渲染/
   tcl86t 崩溃复测由 Lead 真机执行（契约要求真机验证）。
6. **BUG2 为静态契约断言**：未做浏览器 DOM 运行时点击（后端接口与禁用条件已静态核对）。
7. `_recheck_before_relogin` 二次查询单次 timeout=5、最多 2 次（间隔 2 秒），网络失败按本地继续（符合契约）。
8. 离职确认对 0 台在绑设备的员工也会置 `status=离职` 并返回 unbound_count=0（契约未禁止）。
9. 报告列表/详情未限定员工是否离职；离职后再入职的新报告与原报告按员工 id 聚合（观察）。
10. PDF 由浏览器打印生成（`window.print` + 打印 CSS），服务端无 PDF 接口（按契约）。

## 4. 需 Lead 真机/Docker 验证的点

1. **BUG1 真机复测（最高优先级）**：员工提交离职归还 → 管理页确认验收 → 托盘等待窗 10 秒倒计时结束 →
   重登资料框出现，进程**不退出/无 APPCRASH**；填写保存 → 采集 register 成功 → 保持已绑定，
   重启托盘不再重复弹“已确认验收”；关闭等待窗后再点托盘仍回到对应窗口。
2. **BUG2**：机器档案各绑定状态（已绑定/设备回收/离职设备回收/设备正常归还/未绑定）下
   「解除绑定」灰/可用与 title；「确认验收」仅待验收可点。
3. **离职确认真机**：人员配对点「离职确认」→ confirm 显示在绑设备数 → 批量解绑、员工离职徽标、
   遗留待验收申请消失；对应员工端 10 秒内进入等待/重新登录。
4. **基线/快照/报告**：新入职员工 register 后生成基线（可查报告/留档）；离职设备归还（员工端上传
   硬件快照）→ 生成报告；管理页员工/机器「差异报告」列表/详情（基线 vs 当前、差异分组、硬件一致态）；
   无基线老设备提交离职归还 → 仅快照、无报告；普通设备归还 → 无报告。
5. **导出/打印**：报告「导出 Excel」4 个 sheet 内容正确；「打印 / 导出 PDF」浏览器打印预览仅含报告、
   可另存 PDF；1366×768/1920×1080 下弹窗布局正常。
6. **员工端硬件快照上传**：离职归还时采集当前硬件并上传；采集失败回退当天上次记录；再失败不带快照；
   服务端报告确实使用上传快照（非旧 push）。
7. **升级/兼容**：重建 3.7.0 两端安装包、自动更新演练、Docker 升版；旧 3.6.x 托盘 register 无硬件字段时
   基线回退 push 的行为；升级后 BUG1/BUG2 均生效。

## 5. 未覆盖/说明
- 未启动真实 pystray/Tk 等待窗口做人工走查（BUG1 用代码审计 + mock + Tk after 机制验证）；
  未跑 docker compose、未重建安装包（Lead 负责）；未做浏览器人工打印预览。
- 3.1~3.6.3 既有 248 条全部保持通过，无回归。

## 6. 最终结论
- 3.7.0 通过全量自动化验收：**278 条用例全部通过（既有 248 + 新增 30），0 failed / 0 skipped / 0 xfail，69.51s**；
  `compileall` 70 个 .py 通过；服务端/员工端/管理端/profile/main/static 版本统一 3.7.0。
- BUG1 倒计时 Tk 回调不再同步重登、finally 后台调度一次、防重入/二次确认四分支；
  BUG2 解绑/验收禁用条件；离职确认批量解绑与终态；入职基线/离职快照/差异报告/4 sheet 导出；
  员工端离职归还硬件快照上传（成功/回退/不带）均已断言。
- 未发现阻塞级实现缺陷；§3 中「硬盘同容量换型号未识别」建议优先评估；剩余为需 Lead 真机/Docker/
  安装包完成的验证项（§4），不影响 3.7.0 自动化验收结论。

## 7. 增量验收：硬件差异报告独立页面（3.7.x，版本保持 3.7.0）

### 7.1 结果
- 新增 `tests/test_37_reports_page.py` 9 条；全量 `python -m pytest -q` → **287 passed, 55 warnings in 78.27s**
  （0 failed / 0 skipped / 0 xfail；首跑曾偶发 1 条 Tk 初始化 skip，重跑全绿）；
  `compileall` 71 个 .py 通过；版本保持 3.7.0（未升客户端/安装包）。

### 7.2 覆盖
- **列表接口** `GET /api/hardware-reports`：无过滤返回全部且按 id/时间倒序、字段齐全；
  `employee_id` / `status`（有差异/一致）/ `q`（员工姓名、主机名、设备序列号）单项与组合过滤；
  无匹配空数组；401/403；空库 `items:[]`。
- **人员聚合导出** `GET /api/employees/{id}/hardware-reports/export.xlsx`：200、xlsx content-type、
  UTF-8 filename（含「张三」「全部设备」）；sheet 数 = 1（汇总）+ 每报告；汇总表头
  「序号/员工姓名/工号/主机名/设备序列号/状态/摘要/报告时间」与行内容（员工/工号/主机名/状态/摘要）；
  每报告 sheet 含「报告信息/入职基线/离职当前/差异清单」四块；非法字符 `[]:*?/\` 替换为 `_`、
  超长主机名 sheet ≤31 字符、同名主机名去重；人员不存在 404「人员不存在」、人员无报告 404
  「暂无硬件差异报告」；未登录 401 / 非授权角色 403。
- **单份接口回归**：详情字段/单份导出 4 sheet/员工/机器列表均正常。
- **Web 独立页面**：导航 `data-view="hardware-reports"` + `#view-hardware-reports`；人员下拉
  （`/api/employees`、全部人员+姓名（部门））、状态（全部/有差异/一致）、关键字、刷新/重试；
  按人员分组（`Map`、组头工号/部门/份报告）、组头「下载全部机器」URL
  `/api/employees/{id}/hardware-reports/export.xlsx`、行「查看」（复用详情弹窗）/「下载 Excel」
  `/api/hardware-reports/{id}/export.xlsx`；loading/empty/error 态、动态文本 `escapeHtml`；
  筛选事件绑定与视图切换；`?v=3.7.0`（无 -boot）。

### 7.3 观察项（只报告，未改实现）
1. 列表 `q` 使用 SQL `LIKE` 且未转义 `%`/`_`：关键字包含通配符时会被当作通配符（低危，建议转义）。
2. 列表 `status` 未做枚举校验：非法值返回空数组而非 422（可接受，建议前端/接口约定）。
3. 聚合导出 404 顺序：人员不存在优先于「暂无报告」；已软删除人员仍可导出历史报告
   （`employees(include_deleted=True)`），与详情/列表口径建议产品确认。
4. sheet 名截断到 31 字符可能截掉 `_报告id` 后缀，仅靠去重序号保唯一（低危）。
5. 独立页面不升版本（按契约保持 3.7.0），静态 `?v=3.7.0` 不变。

### 7.4 需 Lead 真机走查
- 独立页面多员工/多机器分组、人员+状态+关键字组合筛选、loading/空/错态；
- 组头「下载全部机器」与行「下载 Excel」文件名/内容、sheet 数与 sheet 名（含非法/长主机名）；
- 行「查看」复用详情弹窗、打印/导出 PDF；`?v=3.7.0` 刷新缓存；移动端/1366×768 布局。

## 8. 增量验收：差异报告备注 / 打印签收单 / 基线归档（3.7.x，版本保持 3.7.0）

### 8.1 结果
- 更新 2 条过期断言（服务端已改格式）：
  `test_37_reports.py::test_departure_snapshot_report_detail_and_xlsx` 单份差异清单表头 →
  6 列（分类/变更类型/入职基线/离职当前/说明/备注）；
  `test_37_reports_page.py::test_employee_aggregate_export` 聚合汇总表头 → 9 列
  （序号/员工姓名/工号/主机名/设备序列号/状态/摘要/管理员备注/报告时间）。
- 新增 `tests/test_37_report_notes.py` 7 条；全量 `python -m pytest -q` → **294 passed, 67 warnings in 82.96s**
  （0 failed / 0 skipped / 0 xfail）；`compileall` 72 个 .py 通过；版本保持 3.7.0。

### 8.2 覆盖
- **备注 API** `PUT /api/hardware-reports/{id}/notes`：首次写入（remark + items 下标备注）→ 详情/列表
  合并返回；全量覆盖（未传项清空、remark 覆盖）；清空（items=[]/remark=""）；一致报告仅 remark；
  index 越界 99/负数 -1/非整数 → 422；note 501 字 422、500 字 200；remark 501 字 422、500 字 200；
  items 非数组/请求体非对象 422；报告不存在 404；未登录 401 / 非授权角色 403。
- **导出**：单份「报告信息」含「管理员备注」、差异清单 6 列含逐项备注；聚合「汇总」9 列含
  「管理员备注」与行值、报告 sheet 含管理员备注与差异备注。
- **归档**：删除机器前后 `onboard_baselines/departure_snapshots/hardware_reports/hardware_report_notes`
  数量不变；删除后详情/单份导出/员工列表/机器指纹报告列表/人员聚合导出均 200 可用；
  无 DELETE 报告/备注/导出/基线路由（既有路径 405、未知基线路由 404）。
- **Web**：差异项 `hw-note-input`（data-note-index、maxlength=500）+ 整份 `hw-remark-input` +
  「保存备注」→ `PUT /api/hardware-reports/{id}/notes` body `{remark, items}`、保存状态/失败提示；
  无差异报告仍可填整体备注；「打印签收单」按钮 + `#hardwareSignoffSheet` + 签收单内容
  （标题/报告编号/打印时间、员工/工号/部门/职务/序列号/主机名/基线·快照采集时间、硬件对比表、
  差异表含备注、员工·管理员签字·日期、归档说明）；打印 CSS `@page A4`、`body.printing-signoff`
  隐藏导航/弹窗/登录层/启动层、表格 `page-break-inside: avoid`/`break-inside: avoid`/
  `table-header-group`；归档提示；`?v=3.7.0`（无 -boot）；动态文本 escapeHtml。

### 8.3 观察项（只报告，未改实现）
1. 备注与差异项按 `diff.items` **下标**绑定（契约明确报告生成后 diff 不重算，下标稳定）；
   若未来引入 diff 重算/重新生成报告，需迁移备注。
2. note/remark 校验在 `strip()` 后计算长度（首尾空格不计），500/501 边界符合契约。
3. PUT 全量覆盖实现为「先删该报告全部备注再插入」，未做并发版本控制；并发保存以最后一次为准（低危）。
4. 归档仅保留基线/快照/报告/备注；`delete_machine` 仍删除 `device_leases/return_requests/changes/
   snapshots/pushes`，故机器"历史轨迹/租约"随删除丢失，报告详情/导出不受影响（契约只要求报告类归档）。
5. 无删除报告/基线 API 已验证（既有路径 405、未知路由 404）；操作系统级直接改库不在接口防护范围。
6. 打印签收单为静态 DOM/CSS 断言，实际 A4 分页/签字栏打印效果需真机走查。
7. 报告列表仅展示整体 remark 标签（差异项 note 在详情/签收单中展示），符合列表数据结构。

### 8.4 需 Lead 真机走查
- 详情逐项备注/整体备注填写→保存→重开详情与列表标签；清空备注；无差异报告仅整体备注；
  500 字边界与超长提示；401/403 场景。
- 单份/聚合导出 Excel 的「管理员备注」与「备注」列。
- 「打印签收单」A4 打印预览：标题/基本信息/硬件对比/差异清单含备注/签字区/分页与隐藏导航按钮；
  普通「打印 / 导出 PDF」仍可用；`?v=3.7.0` 刷新缓存。
- 删除机器后报告仍可查看/导出、员工列表/机器指纹/聚合导出可用；页面归档提示可见。

## 9. 增量验收：人员「设备资产查询」（3.7.x，版本保持 3.7.0）

### 9.1 结果
- 新增 `tests/test_37_asset_history.py` 6 条；全量 `python -m pytest -q` → **300 passed, 67 warnings in 85.95s**
  （0 failed / 0 skipped / 0 xfail）；`compileall` 73 个 .py 通过；版本保持 3.7.0。

### 9.2 覆盖
- **API 字段/active/leases**：employee（id/name/department/position/onboard_date/first_login_at/status）；
  active 仅「已绑定 + 租约使用中」（多台、换绑后新租约在 active、已归还不进 active）；
  active 字段 lease_id/fingerprint/hostname/device_serial/assigned_at/last_seen/hardware/changes_count；
  leases 全量 5 条（在用/已归还/换绑旧租约），status 文案「使用中/已归还」、使用中优先排序、
  release_kind（设备正常归还/设备回收）、hardware 四类键。
- **配件变更时间窗/映射/倒序**：租约 assigned_at 前的变更、now 之后（未来时间）的变更、非配件字段
  （IP地址）均不返回；租约内 内存/磁盘1/处理器/独显 分别映射 内存/硬盘/CPU/显卡；按 detected_at 倒序；
  active.changes_count 与 changes 数一致；已归还租约仅返回 [assigned_at, released_at] 内变更。
- **边界**：无变更租约 changes=[]/changes_count=0；直接建无租约人员 → active/leases 均 []。
- **机器删除后**：租约仍返回，hostname/device_serial 保留，hardware 从离职快照归档兜底（CPU 正确），
  active 不含已删除机器（契约 active 仅已绑定在用）。
- **权限**：未登录 401、非授权角色 403、人员不存在 404、已软删除 404。
- **Web**：人员配对「设备资产查询」按钮 `data-asset-history`、`#assetHistoryModal`/
  `#assetHistoryContent`、关闭按钮；GET `/api/employees/{id}/asset-history`；头部 meta（姓名/工号/
  部门/职务/状态/首次登录（激活））；正在使用卡片（设备/序列号/领用时间/最近在线/硬件/配件变更次数）；
  领用/归还历史表（设备/序列号/领用/归还/归还类型/状态/配件变更）与展开按钮/隐藏 detail 行；
  配件变更记录按租约分组表（时间/设备/配件/字段/变更前/变更后）；空态（无资产/无在用/无历史/
  无变更）、加载（正在读取…）、错误重试；escapeHtml；×/Esc/遮罩关闭；`?v=3.7.0` 无 -boot。

### 9.3 观察项（只报告，未改实现）
1. leases[].hardware 取该机器**最新 push/归档**硬件，并非该租约期间的历史硬件；契约按最新 push 口径，
   历史行展示时建议 UI 注明口径（当前实现按契约）。
2. 机器删除后租约 `released_at` 为空时 `status` 仍为「使用中」，但 active 已排除；前端历史行按
   released_at 显示「使用中」，可能让已删除设备看起来仍在用（契约未定义此场景文案，建议考虑「已归档」）。
3. `delete_machine` 会删除 changes，因此已删除机器的租约 changes 为空（契约允许 changes 可为空）。
4. changes 时间窗使用字符串比较（YYYY-MM-DD HH:MM:SS 固定格式）；格式异常数据会被排除（可接受）。
5. `PART_FIELD_CATEGORY` 含「设备序列号→整机」，资产查询 changes 会包含整机序列号变更；契约按该映射，
   若只希望「配件」可再评估。
6. 无分页：租约/变更很多的人员会一次性返回（低危）。
7. Web 为静态 DOM/CSS/文案断言；关闭/Esc/遮罩/展开/加载错误态的真机交互由 Lead 走查。

### 9.4 需 Lead 真机走查
- 人员配对点「设备资产查询」：多设备、在用/已归还/换绑历史、展开各租约配件变更、按租约分组变更、
  无变更/无租约空态、加载/错误重试、×/Esc/遮罩关闭。
- 已删除机器人员的租约展示（hostname/serial/硬件兜底、状态文案）。
- 头部字段与 escapeHtml（含特殊字符姓名/设备名）；`?v=3.7.0` 刷新缓存；1366×768/1920×1080 布局。

## 10. 增量验收：配件更换备注审计 / 时间导出 / 机器档案列宽（3.7.x，版本保持 3.7.0）

### 10.1 结果
- 新增 `tests/test_37_parts_notes.py` 11 条；全量 `python -m pytest -q` → **311 passed, 79 warnings in 91.31s**
  （0 failed / 0 skipped / 0 xfail）；`compileall` 74 个 .py 通过；版本保持 3.7.0。

### 10.2 覆盖
- **列表/时间过滤**：不传时间兼容旧行为；`from/to` 按 detected_at 日期含首尾（00:00:00/23:59:59 边界），
  区间外排除；仅 from/仅 to；非法日期（2026-13-01/abc）与 from>to → 422；part 过滤与未知类别空；
  limit=1；默认 note/note_operator/note_updated_at 空；part 映射 内存/硬盘/CPU/显卡；非配件字段不返回。
- **备注 API**：写入/覆盖/清除（空/纯空格）；操作人=display_name；display_name 空时 fallback username；
  500 字成功/501 字 422；不存在 404；请求体非对象 422；未登录 401 / 非授权角色 403；列表同步返回备注字段。
- **导出 xlsx**：200、xlsx content-type、UTF-8 文件名；无范围时「配件更换记录_全部_全部.xlsx」；
  日期范围文件名含 `from_to`；12 列表头精确；行数与筛选一致、时间倒序、part 列/备注/操作人/备注时间；
  无记录仅表头；非法日期/from>to 422；401/403。
- **change_notes 建表幂等**：table 存在；连续 `init_db()` 后备注不丢。
- **Web**：配件页开始/结束日期（type=date）、导出按钮/`/api/parts-changes/export.xlsx`、`part/from/to/limit`
  参数、表格备注列/操作人小字、备注按钮/`#partNoteModal`/textarea maxlength=500/保存+清空、
  PUT `/api/parts-changes/{id}/note` body `{note}`、操作人展示、空/加载/错误重试、escapeHtml；
  机器档案 colgroup（col-m-name/serial/last/actions）、`table-layout: fixed`、姓名宽度≥5em、
  序列号列明显收窄、最近采集/操作列加宽、姓名/最近采集 nowrap、序列号省略号、窄屏媒体查询；
  `?v=3.7.0` 无 -boot。

### 10.3 观察项（只报告，未改实现）
1. **日期格式校验不严格**：`parse_date_range` 用 `strptime("%Y-%m-%d")`，会接受非补零的 `2026-1-1`
   并返回 200；契约文案为 YYYY-MM-DD。后续 SQL 以字符串比较，混入非补零日期可能造成范围误判。
   建议增加正则/长度严格校验（本次测试记录实际行为，未改实现）。
2. 列表默认 `limit=100`（页面查询 200、导出不限）；记录很多时列表会被截断，页面无分页（低危）。
3. `change_notes` 仅保留最新备注+操作人+时间（契约设计），无修改历史/审计流水。
4. 导出 JOIN machines 且 `delete_machine` 会删 changes，故已删除机器不出现配件变更记录（低危）。
5. 机器档案列宽用固定 px（name 92 / serial 110 / last 142 / actions 214）+ fixed/colgroup 达成意图；
   真机 1366/1920 下需确认无裁切与按钮换行。
6. Web 为静态 DOM/CSS 断言；备注弹窗保存/清空、日期筛选、导出下载真机交互由 Lead 走查。

### 10.4 需 Lead 真机走查
- 配件页：类别+日期组合筛选（含 from>to 前端提示）、刷新/重试、备注列显示（截断/操作人小字/—）、
  备注弹窗写入/覆盖/清空/500 字、保存后刷新与操作人显示、错误态。
- 导出 Excel：按当前筛选下载、12 列/备注/操作人/文件名（范围/全部）、无记录表头、权限。
- 机器档案 1366×768/1920×1080：姓名列不挤压换行、序列号列收窄省略+title、最近采集/操作不折行、
  窄屏横向滚动；`?v=3.7.0` 刷新缓存。

## 11. 增量验收：亮色主题（暗色默认，3.7.x，版本保持 3.7.0）

### 11.1 结果
- 新增 `tests/test_37_light_theme.py` 8 条；全量 `python -m pytest -q` → **319 passed, 79 warnings in 80.18s**
  （0 failed / 0 skipped / 0 xfail）；`compileall` 75 个 .py 通过；版本保持 3.7.0。
- **回归修复**：`tests/test_36_boot_web.py::test_boot_css_section` 原从 boot 段标记切到文件末尾，
  亮色主题/打印 CSS 追加后体积超 22KB 预算（42289B）；改为切到下一个 `/* ====` 段落标记，
  仅校验 boot 自身（`test_settings_css_reuses_existing_tokens` 同步）。既有 311 条恢复全绿。

### 11.2 覆盖
- **静态/结构**：`#hccThemeInit` 在 `<head>` 内且早于 `styles.css`；默认 `var theme="dark"`；
  localStorage 仅接受 light/dark，非法值回退 dark；设置 `data-theme`/`color-scheme`/meta theme-color
  （dark `#0b1220`、light `#f2f5fa`）。
- **控件**：侧栏 `#themeSwitch`（aria-label 主题切换）+ 设置页「外观/主题」`theme-switch-settings`
  （aria-label 外观主题），两组各 dark/light 按钮（`data-theme-value`，默认暗色 aria-pressed=true、
  亮色 false，☾/☀ 图标），共 2+2。
- **亮色变量**：`html[data-theme="light"]` 块含 color-scheme:light、`--bg #f2f5fa`、`--panel #ffffff`、
  `--line #dbe3ee`、`--text #172033`、`--muted #5b6b82`、`--muted-dim #8494a8`、`--blue #2f7df6`、
  `--green #158a5e`、`--amber #b37510`、`--rose #d6455f`、三级 shadow；暗色 `:root` 默认值不变。
- **选择器覆盖**：亮色 CSS ≥200 处 `html[data-theme="light"]`（实际 300+），覆盖侧栏/品牌/导航/顶栏/
  图标按钮/面板/指标/表格 th/td/斑马纹/hover/状态徽标/标签/弹窗/遮罩/详情/设置/报表/配件/差异报告/
  资产查询/时间线/部署/主题控件/空态/滚动条/选中态；启动层保持品牌深色（不被亮色覆盖）。
- **JS 行为（源码级）**：THEME_STORAGE_KEY/THEME_META_COLORS、readStoredTheme 默认 dark、
  applyTheme 设置 html attr/colorScheme/meta、遍历 `[data-theme-value]` 切换 active/aria-pressed、
  persist 写 localStorage；initTheme 读取存储、点击按钮切换、`storage` 事件（key 匹配且值合法才 apply）；
  initTheme 在 `init()` 之前调用。
- **内联脚本真实执行（Node）**：无存储→dark/#0b1220；存 light→light/#f2f5fa；存非法 blue→dark（node 不可用时 skip）。
- **打印**：通用 @media print 白底黑字；亮色 print 覆盖 `html[data-theme="light"] body/.panel` 等白底；
  `.theme-switch`/`.icon-button` 打印隐藏。
- **版本**：`?v=3.7.0` 无 -boot。

### 11.3 观察项（只报告，未改实现）
1. 主题读取/默认值逻辑在 head 内联脚本与 app.js `readStoredTheme` 两处重复，需保持同步
   （当前一致：仅 dark/light、默认 dark）。
2. 主题保存在本浏览器 localStorage（契约限定），不随门户账号跨设备同步；清缓存/换浏览器回默认暗色。
3. 启动层保持深色品牌（契约允许）；若后续做亮色启动层需补对比度测试。
4. 亮色视觉对比度/无深色残留属人工视觉验收，静态选择器/变量断言不能替代真机截图走查。
5. Node 内联脚本行为用例在无 node 环境自动 skip（本机执行通过）。

### 11.4 需 Lead 真机走查
- 默认暗色与改造前一致、无闪白/闪黑；点击侧栏/设置页切换立即生效，两组控件 active/aria 同步；
  刷新后保持所选主题；两个标签页切换 storage 同步。
- 亮色下概览/机器档案/人员配对/配件/月度报表/硬件差异报告/资产查询/设置页/各弹窗/表格/分页/
  状态徽标无深色残留、无低对比度；1366×768/1920×1080 布局不破。
- 打印/导出 PDF：暗色/亮色下均白底黑字、隐藏主题切换控件；`?v=3.7.0` 刷新缓存。
