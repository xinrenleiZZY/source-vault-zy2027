# HCC 3.7.x 设备资产查询契约（人员设备领用/归还 + 配件变更）

> 版本保持 3.7.0（仅服务端 + Web 增量）。
> 需求：人员配对操作增加【设备资产查询】；可查看：该人员**设备领用/归还历史**、**哪些设备正在使用**、**在岗期间设备更改过哪些配件**。

## A. 服务端 API
`GET /api/employees/{employee_id}/asset-history`（SSO；401/403；人员不存在/已删除 404）
返回：
```json
{
  "employee": {"id":1,"name":"张三","department":"开发部","position":"后端开发工程师",
               "onboard_date":"2025-03-06","first_login_at":"2025-03-06 09:12:00",
               "status":"在职"},
  "active": [
    {"lease_id":10,"fingerprint":"FP","hostname":"HCC-PC-0001","device_serial":"SN-0001",
     "assigned_at":"2026-01-01 09:00:00","last_seen":"2026-11-17 09:30:00",
     "hardware":{"CPU":"...","内存":"...","硬盘":"...","显卡":"..."},
     "changes_count":3}
  ],
  "leases": [
    {"lease_id":10,"fingerprint":"FP","hostname":"...","device_serial":"...",
     "assigned_at":"...","released_at":"","release_kind":"","status":"使用中",
     "hardware":{...},
     "changes":[
        {"id":1,"part":"内存","field":"内存","old_value":"8GB×2","new_value":"8GB×1",
         "detected_at":"2026-11-10 10:00:00"}
     ]}
  ]
}
```
- `active`：当前 `binding_status='已绑定'` 且 device_leases 未释放的机器（一人员多台皆列出）；hardware 取该机最新 push payload 的 CPU/内存/硬盘/显卡展示文本；无 push 时用上次记录/空。
- `leases`：该员工全部领用租约（倒序：使用中优先/assigned_at 倒序），每台附 `changes`：`changes` 表中 `fingerprint` 匹配且 `detected_at` ∈ [assigned_at, released_at 或 now] 的配件类变更（`PART_FIELD_CATEGORY` 字段，part 映射 内存/硬盘/显卡/CPU 等），按 detected_at 倒序。
- 历史归还：`released_at` 有值即已归还，`release_kind`（设备正常归还/离职设备回收/换绑/设备回收）。状态文案：使用中 / 已归还。
- 若租约对应机器已删除：仍返回租约信息（hostname/serial 从租约/历史报告兜底，可为空），changes 可为空。
- 权限：管理端 SSO 角色同其它管理接口。

## B. Web 人员配对
- 操作列新增「设备资产查询」按钮（与 差异报告/离职确认/删除 并列）。
- 点击打开大号弹窗 `#assetHistoryModal`：
  1) 头部：员工姓名/工号/部门/职务/状态/首次登录（激活）；
  2) **正在使用**区块：卡片或表格（设备、序列号、领用时间、最近在线、当前硬件 CPU/内存/硬盘/显卡、配件变更次数）；
  3) **领用/归还历史**区块：表格（设备/序列号/领用时间/归还时间/归还类型/状态）；历史行可展开查看该次领用期间的配件变更；
  4) **配件变更记录**：按机器/租约分组的时间线/表格（时间、设备、配件、字段、变更前、变更后），或"按租约分组展示"；无变更显示空态（"在岗期间未检测到配件变更"）；
  5) 加载/空/错误态；动态文本 escapeHtml；关闭/Esc/遮罩。
- 不改现有其它功能；版本 `?v=3.7.0`。

## C. 测试
- API：200 字段/active/leases/status/changes 时间窗过滤正确（租约外变更不返回）、多设备、已归还、无变更、无租约、员工不存在/已删除 404、401/403；
- Web：按钮/DOM/API URL、正在使用/历史/变更分组渲染、空态、加载/错误、escapeHtml、?v=3.7.0；
- 全量 pytest 全绿 + compileall。
