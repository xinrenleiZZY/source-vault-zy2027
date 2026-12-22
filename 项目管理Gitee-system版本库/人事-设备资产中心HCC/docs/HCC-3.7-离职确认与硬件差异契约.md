# HCC 3.7 离职确认 + 入职基线/离职快照/硬件差异报告 + BUG 修复契约

> 版本 3.7.0（server/agent/admin/web 统一）。本轮包含：
> 1) BUG1：验收后倒计时结束 Tcl 崩溃、进程异常退出、重启重复“已确认验收”；
> 2) BUG2：非「已绑定」状态机器档案的「解除绑定」应灰色不可点；
> 3) 人员配对「离职确认」一键回收该人员全部在用设备（等效批量解除绑定）；
> 4) 入职基线 / 离职快照 / 离职硬件差异报告（可导出 Excel、浏览器打印 PDF）。
> 5) 员工端提交「离职设备归还」时上传当前硬件快照。

## A. BUG1 修复（员工端，最高优先级）
### 根因
「待管理员验收归还」窗口倒计时结束的 `refresh()` 在 **Tk 线程**里直接调用 `_perform_relogin()`：
- 其中 `_close_waiting_window()` 从 Tk 回调里 `root.destroy()`；
- 随后 `_open_relogin_dialog()` 又去获取**当前线程已持有的 `gui_lock`**（不可重入）；
导致 Tcl 崩溃（tcl86t.dll APPCRASH），进程异常退出；重启后启动路由再次看到回收态 → 又清信息/重登，形成“频繁退出、第一次填完又出现已确认验收、第二次才成功”的循环。

### 修复要求
1) 倒计时 `remaining<=0` 时：仅设置 `state["relogin_due"]=True`、写一次日志、`root.after(0, close_window)` 后 return；**绝不**在 Tk 回调内调用 `_perform_relogin`。
2) `_waiting_dialog_thread` 的 finally（mainloop 退出、`gui_lock` 释放后）：若 `relogin_due`，启动后台线程执行 `_perform_relogin()`；`_perform_relogin` 增加防重入（`_relogin_scheduled`）并禁止从等待窗口线程同步调用。
3) 全文件审计：禁止后台线程直接 `root.destroy()`/`root.after` 操作别的 Tk root；关闭/置前只通过窗口自身线程。
4) 进入最终清空前**再查一次服务端状态**（`/api/agent/state`，最多 2 次、间隔 2 秒）：
   - 仍为回收/已验收 → 清理旧信息 + 弹重新登录资料框；
   - 服务端已变回「已绑定」（例如已重新登记成功）→ 取消本次重登、清等待状态、恢复正常；
   - 网络失败 → 按本地状态继续（但不得崩溃）。
5) 修复后验证（真机）：验收→倒计时→重登框出现，进程不退出、无新的 APPCRASH；填写保存→采集 register 成功→保持已绑定，不再重复弹“已确认验收”。
6) 版本 3.7.0。

## B. BUG2（Web）
- 机器档案操作列「解除绑定」：仅 `绑定状态=已绑定` 可点；其他状态（设备回收/离职设备回收/设备正常归还等）显示为**灰色禁用**（title 提示当前状态不可解除绑定）。
- 「确认验收」仅 `归还状态=待验收` 可点，其他状态禁用（顺带）。

## C. 离职确认（服务端 + Web）
### API（SSO）
`POST /api/employees/{employee_id}/resign`
- 404：人员不存在/已删除；401/403：鉴权。
- 将 `employees.status` 标记为 `离职`（列表仍显示，状态徽标；默认列表不过滤离职）。
- 对该人员所有在绑设备（`machines.binding_status='已绑定'` 且 employee 匹配）执行与「解除绑定」等效操作：`binding_status='设备回收'`、清空绑定、取消/终结遗留待验收申请、写 leaver 记录（operator=当前用户），kind 使用 **离职设备回收**。
- 返回：`{"status":"resigned","employee_id":1,"name":"张三","unbound_count":2,"machines":[{"fingerprint":"...","hostname":"..."}]}`。
- 托盘通过 10 秒状态轮询感知，进入等待/重登。
### Web 人员配对
- 操作列新增「离职确认」：confirm 显示该人员当前在绑设备数；成功后刷新人员表/设备绑定表并 toast/alert 结果；
- 人员状态列显示「离职」徽标（若列表无状态列则增加）。

## D. 入职基线 / 离职快照 / 差异报告（服务端 + Web + 员工端）
### D1. 服务端数据
新增表：
- `onboard_baselines(id, employee_id, employee_name, fingerprint, hostname, device_serial, payload_json, collected_at, lease_id, created_at)`
- `departure_snapshots(id, employee_id, employee_name, fingerprint, hostname, device_serial, kind, payload_json, collected_at, return_request_id, lease_id, created_at)`
- `hardware_reports(id, employee_id, employee_name, fingerprint, hostname, device_serial, baseline_id, snapshot_id, status('一致'|'有差异'), summary, diff_json, created_at)`
- 入职基线：`register_machine` 创建/更新租约时，从 register payload（`make_payload` 已含硬件字段/原始摘要）抓取当前硬件写入 baseline（每租约一条，重新绑定时新增）。
- 离职快照：`submit_return_request` 且 kind=离职设备归还 时：
  * 优先使用 payload 里的 `硬件快照`（员工端上传的当前 rec）；否则用该机器最新 push 的 payload；
  * 写入 departure_snapshots；与当前租约 baseline 比对，生成 hardware_reports；API 响应附加 `report_id`/`report_status`。
- 差异比对（CPU / 内存条数与单条容量 / 硬盘数量与容量 / 显卡）：
  * 结构化数据优先取 payload 的 `原始摘要` JSON（Processors/Memory/Disks/GPUs），否则解析 `处理器/内存/磁盘N/核显/独显` 文本；
  * 分类：`配件缺失`（基线有、当前无）、`配件更换`（同类数量相同但型号/容量变化）、`新增硬件`（当前多出）；
  * 无差异 status=一致，展示「硬件一致」；
  * diff_json 结构：
    `{"status":"有差异","items":[{"category":"内存","change":"配件缺失","baseline":"8GB×2","current":"8GB×1","detail":"..."}],"baseline":{...},"current":{...}}`
### D2. API
- `GET /api/employees/{id}/hardware-reports` → `{items:[{id,employee_name,hostname,device_serial,status,summary,created_at}]}`
- `GET /api/machines/{fingerprint}/hardware-reports` → 同上（该机器）
- `GET /api/hardware-reports/{id}` → 详情：
  `{id, employee:{id,name,position}, machine:{hostname,fingerprint,device_serial}, baseline:{collected_at,hardware}, current:{collected_at,hardware}, diff:{status,items,baseline,current}, created_at, export_xlsx:"/api/hardware-reports/{id}/export.xlsx"}`
- `GET /api/hardware-reports/{id}/export.xlsx` → openpyxl 工作簿（报告信息/入职基线/离职当前/差异清单），文件名含员工姓名+序列号。
- PDF：由 Web 浏览器打印（`window.print()` + 打印 CSS），不要求服务端生成 PDF。
### D3. 员工端
- 提交「离职设备归还」前：执行一次原生采集（或使用当天较新的上次记录），把当前硬件 rec 作为 `payload["硬件快照"]` 一并提交（`api_client.submit_return` 增加参数/字段）；失败时回退不带快照提交。
- 版本 3.7.0。
### D4. Web
- 机器档案/人员配对：设备/人员详情增加「硬件差异报告」入口；报告列表；详情弹窗：
  * 顶部：员工姓名、工号（员工 id）、设备序列号、主机名、报告时间；
  * 左右/上下对比「入职基线」vs「离职当前」（CPU/内存/硬盘/显卡）；
  * 差异清单：按 配件缺失/配件更换/新增硬件 分组高亮；无差异显示「硬件一致」；
  * 按钮「导出 Excel」（下载 xlsx）与「打印 / 导出 PDF」（window.print，打印样式隐藏导航/按钮，仅保留报告）。
- 机器档案操作列「历史轨迹」等保留；资源版本 `?v=3.7.0`。

## E. 版本
server APP_VERSION / agent / admin_tray / profile 默认 / main.py / static `?v=` → **3.7.0**。

## F. 测试（QA）
- BUG1：倒计时结束从 Tk 线程不再直接 `_perform_relogin`；无 crash；服务端状态二次确认；重登只一次；真实 Tk 渲染可 skip。
- 离职确认：API 200/401/403/404；批量解绑 N 台、employee status=离职、待验收申请终态、托盘状态映射；
- 基线/快照/差异：register 生成 baseline；离职归还提交生成 snapshot+report；CPU/内存/硬盘/显卡各差异分类（缺失/更换/新增/一致）；无 baseline 边界；xlsx 可打开且含员工/序列号/差异；多设备多报告；权限。
- Web：解除绑定灰色（非已绑定）；离职确认按钮/接口；报告列表/详情/导出/打印 DOM；?v=3.7.0。
- 全量 pytest 全绿 + compileall。
