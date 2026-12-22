# 飞书考勤 API 清单（attendance-v1）

> ⚠️ **已由全量清单取代**：路径与权限的权威版本见 [`src/feishu_api/飞书服务端API接口列表.md`](../../src/feishu_api/飞书服务端API接口列表.md)「考勤打卡」章节。
> 本文档中未标注 ✅ 的接口路径为早期按命名规则推断，后续核验发现个别与实际不符（如
> `approval_infos/process`、`user_stats_views/query`、`archive_rule`），**请以全量清单为准**。
> 代码对应：`feishu_api/attendance_full_endpoints.py`（全量 39 个，自动生成）。
>
> 整理自飞书官方文档库 `llms-attendance`（2026-11-30）。当前项目已在线验证考勤组、班次、成员和排班查询，并完成考勤组成员增删、临时班次增删改查及单日排班写入。
>
> - 所有接口前缀：`https://open.feishu.cn/open-apis/attendance/v1`
> - 鉴权：`tenant_access_token`，请求头 `Authorization: Bearer <token>`
> - 频率限制：除特殊说明外均为 **50 次/秒**
> - 员工 ID：查询参数 `employee_type` 取 `employee_id`（即 user_id，默认）或 `employee_no`（工号）
> - 核验状态：✅ = 已逐页核验方法与路径；「见文档」= 以官方文档为准
>
> 对应代码：`feishu_api/attendance_endpoints.py`（请求构造方法包，dry-run 不联网）

---

## 0. 接入前置

| 项 | 要求 |
| --- | --- |
| 应用类型 | 企业自建应用（Custom App），需启用机器人能力并发布通过 |
| 权限 scope | `attendance:rule` 写规则 · `attendance:rule:readonly` 读规则 · `attendance:task` 写打卡数据 · `attendance:task:readonly` 读打卡数据 |
| 必做步骤 | 后台开通「打卡」读写权限 → 配 IP 白名单 → 完成「API 接入」流程（否则写排班需传 `operator_id`） |

---

## 1. 考勤班次（shift）

| API | 方法 + 路径 | 权限 |
| --- | --- | --- |
| 创建班次 | `POST /shifts` ✅ | attendance:rule |
| 删除班次 | `DELETE /shifts/{shift_id}` | attendance:rule |
| 按 ID 查询班次 | `GET /shifts/{shift_id}` | attendance:rule:readonly |
| 按名称查询班次 | `POST /shifts/query` | attendance:rule:readonly |
| 查询所有班次 | `GET /shifts` | attendance:rule:readonly |

**创建班次 请求体示例**（`POST /shifts?employee_type=employee_id`）：

```json
{
  "shift_name": "A班",
  "punch_times": 1,
  "is_flexible": false,
  "flexible_minutes": 60,
  "flexible_rule": [
    { "flexible_early_minutes": 60, "flexible_late_minutes": 60 }
  ],
  "no_need_off": false,
  "punch_time_rule": [
    {
      "on_time": "8:45",
      "off_time": "18:00",
      "late_minutes_as_late": 30,
      "late_minutes_as_lack": 60,
      "on_advance_minutes": 60,
      "early_minutes_as_early": 30,
      "early_minutes_as_lack": 60,
      "off_delay_minutes": 60
    }
  ],
  "rest_time_rule": [
    { "rest_begin_time": "12:00", "rest_end_time": "13:30" }
  ],
  "day_type": 1
}
```

**按名称查询班次 请求体**：

```json
{ "shift_name": "A班" }
```

> 删除 / 按 ID 查询为 `DELETE` / `GET`，无请求体。

---

## 2. 考勤排班（user_daily_shift）

| API | 方法 + 路径 | 权限 |
| --- | --- | --- |
| 创建或修改排班表 | `POST /user_daily_shifts/batch_create` ✅ | attendance:rule |
| 查询排班表 | `POST /user_daily_shifts/query` | attendance:rule:readonly |
| 创建或修改临时排班 | `POST /user_daily_shifts/batch_create_temp` | attendance:rule（付费） |

**创建或修改排班表 请求体示例**（单次 ≤50 条；`shift_id=0` 表示休息）：

```json
{
  "user_daily_shifts": [
    {
      "group_id": "6737202939523236110",
      "shift_id": "6753520403404030215",
      "month": 202612,
      "user_id": "abd754f7",
      "day_no": 21
    }
  ],
  "operator_id": "dd31248a"
}
```

**查询排班表 请求体示例**：

```json
{
  "user_ids": ["abd754f7"],
  "check_date_from": 20261201,
  "check_date_to": 20261231,
  "group_id": "6737202939523236110"
}
```

> ⚠️ `batch_create` 若返回 `code=0` 但 `msg` 形如 `{人员:[日期,...]}`，代表该人在该日期**未生效**（多为 group_id 与人员不匹配），必须按失败处理。代码包已内置该校验。

---

## 3. 考勤组管理（group）

| API | 方法 + 路径 | 权限 |
| --- | --- | --- |
| 创建或修改考勤组 | `POST /groups` | attendance:rule |
| 删除考勤组 | `DELETE /groups/{group_id}` | attendance:rule |
| 按 ID 查询考勤组 | `GET /groups/{group_id}` | attendance:rule:readonly |
| 按名称查询考勤组 | `POST /groups/search` | attendance:rule:readonly |
| 查询所有考勤组 | `GET /groups` ✅ | attendance:rule / readonly |
| 查询考勤组下所有成员 | `GET /groups/{group_id}/list_user` | attendance:rule:readonly |

**创建或修改考勤组 请求体示例**（字段节选，完整以文档为准）：

```json
{
  "group": {
    "group_id": "6919358128597097404",
    "group_name": "办公室-大小周",
    "type": 1,
    "dept_ids": [],
    "user_ids": ["abd754f7"],
    "membership_type": 1,
    "attendance_type": 1,
    "shift_ids": ["6753520403404030215"]
  }
}
```

**按名称查询考勤组 请求体**：

```json
{ "group_name": "办公室" }
```

> `GET /groups` 支持 `page_size`(1~50)、`page_token`；`/list_user` 支持 `employee_type`、`dept_type`、分页。

---

## 4. 考勤用户管理（人脸识别 user_setting）

| API | 方法 + 路径 | 权限 |
| --- | --- | --- |
| 修改用户人脸识别信息 | `PUT /user_settings/modify` | attendance:rule |
| 批量查询用户人脸识别信息 | `POST /user_settings/query` | attendance:rule:readonly |
| 上传用户人脸识别照片 | 见文档 | attendance:rule |
| 下载用户人脸识别照片 | 见文档 | attendance:rule:readonly |

**批量查询人脸信息 请求体**：

```json
{ "user_ids": ["abd754f7"], "type": 1 }
```

**修改人脸信息 请求体**：

```json
{ "user_id": "abd754f7", "face_photo": { "file_id": "boxbcxxxx" } }
```

> 上传/下载人脸照片涉及 multipart 与二进制流，不在本方法包内，按官方文档单独处理。

---

## 5. 考勤统计（user_stats_data）

| API | 方法 + 路径 | 权限 |
| --- | --- | --- |
| 查询统计表头 | `POST /user_stats_fields/query` | attendance:task:readonly |
| 查询统计设置 | `GET /user_stats_views/{user_stats_view_id}` | attendance:task:readonly |
| 更新统计设置 | `PUT /user_stats_views/{user_stats_view_id}` | attendance:task |
| 查询统计数据 | `POST /user_stats_datas/query` ✅ | attendance:task / readonly |

**查询统计数据 请求体示例**（≤200 人；跨度 ≤31 天；结果超 1000 条会截断）：

```json
{
  "locale": "zh",
  "stats_type": "month",
  "start_date": 20261201,
  "end_date": 20261231,
  "user_ids": ["ec8ddg56"],
  "need_history": false,
  "current_group_only": true,
  "user_id": "ec8ddg56"
}
```

**查询统计表头 请求体**：

```json
{ "locale": "zh", "stats_type": "month", "user_id": "ec8ddg56" }
```

---

## 6. 假勤审批（user_approval）

| API | 方法 + 路径 | 权限 |
| --- | --- | --- |
| 获取审批数据 | `POST /user_approvals/query` | attendance:task:readonly |
| 写入审批结果 | `POST /user_approvals` | attendance:task |
| 通知审批状态更新 | `POST /user_approvals/process` | attendance:task |

**获取审批数据 请求体示例**（请假/加班/外出/出差，已通过）：

```json
{
  "user_ids": ["abd754f7"],
  "check_date_from": 20261201,
  "check_date_to": 20261231
}
```

**写入审批结果 请求体示例**（字段节选）：

```json
{
  "user_approvals": [
    {
      "user_id": "abd754f7",
      "approval_type": "LEAVE",
      "start_time": "2026-12-01 09:00:00",
      "end_time": "2026-12-01 18:00:00",
      "approval_status": "APPROVED",
      "leave_type": "annual"
    }
  ]
}
```

---

## 7. 考勤补卡（user_task_remedy）

| API | 方法 + 路径 | 权限 |
| --- | --- | --- |
| 通知补卡审批发起 | `POST /user_task_remedys` | attendance:task |
| 获取可补卡时间 | `POST /user_task_remedys/query_user_allowed_remedys` | attendance:task:readonly |
| 获取补卡记录 | `POST /user_task_remedys/query` | attendance:task:readonly |

**获取补卡记录 请求体示例**：

```json
{
  "user_ids": ["abd754f7"],
  "check_date_from": 20261201,
  "check_date_to": 20261231
}
```

**获取可补卡时间 请求体**：

```json
{ "user_id": "abd754f7", "check_date": 20261201 }
```

---

## 8. 归档报表（archive_rule）

| API | 方法 + 路径 | 权限 |
| --- | --- | --- |
| 查询归档报表表头 | `POST /archive_rule/user_stats_fields/query` | attendance:task:readonly |
| 写入归档报表结果 | `POST /archive_rule/upload_report` | attendance:task |
| 删除归档报表行数据 | `POST /archive_rule/del_report` | attendance:task |
| 查询所有归档规则 | `GET /archive_rules` | attendance:rule:readonly |

**写入归档报表结果 请求体示例**：

```json
{
  "archive_rule_id": "6946475007402106408",
  "month": 202612,
  "user_id": "abd754f7",
  "datas": [
    { "code": "50102", "value": "1" }
  ]
}
```

---

## 9. 打卡信息管理（user_task / user_flow）

| API | 方法 + 路径 | 权限 |
| --- | --- | --- |
| 查询打卡结果 | `POST /user_tasks/query` ✅ | attendance:task:readonly |
| 查询打卡流水 | 见文档（按记录 ID） | attendance:task:readonly |
| 批量查询打卡流水 | `POST /user_flows/query` | attendance:task:readonly |
| 导入打卡流水 | `POST /user_flows/batch_create` | attendance:task |
| 删除打卡流水 | `POST /user_flows/batch_del` | attendance:task |

**查询打卡结果 请求体示例**（按天汇总，上下班各一条）：

```json
{
  "user_ids": ["abd754f7"],
  "check_date_from": 20261201,
  "check_date_to": 20261231
}
```

**批量查询打卡流水 请求体**：

```json
{
  "user_ids": ["abd754f7"],
  "check_time_from": "2026-12-01 00:00:00",
  "check_time_to": "2026-12-31 23:59:59"
}
```

> 导入/删除流水单次 **≤50 条**，超出报 `operate too much flow`。

---

## 10. 休假发放记录（仅飞书人事企业版）

| API | 方法 + 路径 | 权限 |
| --- | --- | --- |
| 通过过期时间获取发放记录 | `GET /leave_employ_expire_records` | attendance:rule:readonly |
| 修改发放记录 | `PATCH /leave_accrual_records/{leave_id}` | attendance:rule |

**修改发放记录 请求体示例**：

```json
{ "leave_amount": 2.5, "expire_date": "2027-12-31" }
```

---

## 11. 事件（订阅推送）

| 事件 | event_type | 说明 |
| --- | --- | --- |
| 打卡流水 | `attendance.user_flow.created_v1` | 员工打卡成功后推送（时间/位置/Wi-Fi/方式/风险） |
| 用户任务状态变更 | 见文档 | 考勤任务状态变更前后值 |

> 事件订阅需在后台配置回调地址或长连接；本方法包不处理事件。

---

## 12. 代码方法包对应关系（`feishu_api/attendance_endpoints.py`）

```python
from feishu_api.attendance_endpoints import AttendanceEndpoints

ep = AttendanceEndpoints()                      # 不联网：只构造请求
req = ep.batch_create_schedule(
    group_id="6737202939523236110",
    user_daily_shifts=[{
        "group_id": "6737202939523236110",
        "shift_id": "6753520403404030215",
        "month": 202612, "user_id": "abd754f7", "day_no": 21,
    }],
)
# req.method == "POST"
# req.path   == "/open-apis/attendance/v1/user_daily_shifts/batch_create"

# 后续对接时，传入 FeishuClient 即可真正执行：
# ep = AttendanceEndpoints(client=FeishuClient(app))
# data = ep.batch_create_schedule(...)
```

| 分类 | 方法 |
| --- | --- |
| 班次 | `create_shift` `delete_shift` `get_shift` `query_shift_by_name` `list_shifts` |
| 排班 | `batch_create_schedule` `query_schedule` `batch_create_temp_schedule` |
| 考勤组 | `create_or_update_group` `delete_group` `get_group` `search_group` `list_groups` `list_group_users` |
| 人脸 | `query_user_settings` `modify_user_settings` |
| 统计 | `query_stats` `query_stats_fields` |
| 审批 | `query_approvals` `create_approval` `process_approval` |
| 补卡 | `create_remedy` `query_remedys` `query_allowed_remedys` |
| 归档 | `list_archive_rules` `upload_archive_report` `del_archive_report` `query_archive_fields` |
| 打卡 | `query_user_tasks` `batch_query_flows` `import_flows` `delete_flows` |

---

## 13. 常见错误码（对接排查用）

| msg | 含义 | 处理 |
| --- | --- | --- |
| `param invalid` | 参数异常 | 检查入参 |
| `no row affected` | 数据未更新 / 乐观锁冲突 | 可重试 |
| `the object already exists` | 唯一键冲突 | 检查幂等 id |
| `shift can not be del` | 班次被考勤组引用 | 先解绑 |
| `operate too much flow` | 流水超过 50 条 | 拆分批次 |
| `auth no permission` | 操作人无权限 | 检查数据权限范围 |
| `the rule cannot arrange!` | 该考勤组不是排班制 | 只有排班制能写排班表 |
| `the attendance result has been sealed` | 考勤结果已封账 | 解锁后再改 |
| `This API can only be accessed by Feishu People Enterprise Edition users.` | 非人事企业版 | 升级或改用基础接口 |

---

## 变更记录

| 版本 | 日期 | 变更 |
| --- | --- | --- |
| v1.0 | 2026-11-30 | 初版：按官方 `llms-attendance` 全量整理 43 个接口 + 2 个事件，附请求体示例；配套 `attendance_endpoints.py` 方法包（dry-run） |
