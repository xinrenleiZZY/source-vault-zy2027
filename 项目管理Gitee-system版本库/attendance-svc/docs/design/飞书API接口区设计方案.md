# 飞书 API 接口区设计方案

| 项目 | 内容 |
| --- | --- |
| 版本 | V1.0 |
| 日期 | 2026-11-30 |
| 模块 | `feishu_api` |
| 用途 | 统一存放可复用的飞书 API 客户端、应用机器人和能力测试 |
| 当前应用 | 身份、考勤 |
| 后续应用 | 审批、年假、合同提醒、其他考勤扩展 |

## 1. 设计目标

`feishu_api` 是 attendance-svc 的飞书 API 接口区。

它不直接实现排班业务，而是提供：

- 飞书应用机器人注册表。
- tenant access token 获取与缓存。
- 统一 HTTP 请求和错误处理。
- 通讯录接口。
- 考勤接口。
- 后续审批、消息和人事接口。

上层模块通过调用 `feishu_api` 组合业务能力，避免每个功能重复实现 token、分页和请求逻辑。

## 2. 目录

```text
feishu_api/
  __init__.py
  app_registry.py
  client.py
  attendance.py
  cli.py
  __main__.py
```

配置文件：

```text
config/feishu_apps.json
```

## 3. 应用机器人列表

| key | 名称 | App ID | 能力 | 状态 |
| --- | --- | --- | --- | --- |
| `scheduler` | 定时任务触发（新，开发） | `cli_aa63224f03381d0f` | 考勤 | ACTIVE |
| `identity` | 小汇助手（新） | `cli_aa7fc5a848791d0d` | 通讯录、身份采集 | ACTIVE |
| `hr_leave_contract_reminder` | 人事年假合同提醒（桓荣） | `cli_aa7831f43a381cf5` | 考勤、审批流 | ACTIVE |
| `jiusheng_attendance` | 久昇考勤机器人 | `cli_aa7107f0e5385d3f` | 考勤 | ACTIVE |
| `xuyu_attendance` | 旭聿考勤机器人 | `cli_aa7104336f381c0d` | 考勤 | ACTIVE |
| `jiuhui_attendance` | 久辉考勤机器人 | `cli_aa710b1a97785c04` | 考勤 | ACTIVE |
| `senxuda_attendance` | 森旭达考勤机器人 | `cli_aa7107792ef89cf5` | 考勤 | ACTIVE |

Secret 不写入注册表，只通过环境变量读取：

```text
FEISHU_SCHEDULER_APP_SECRET
FEISHU_IDENTITY_APP_SECRET
FEISHU_HR_REMINDER_APP_SECRET
FEISHU_JIUSHENG_ATTENDANCE_APP_SECRET
FEISHU_XUYU_ATTENDANCE_APP_SECRET
FEISHU_JIUHUI_ATTENDANCE_APP_SECRET
FEISHU_SENXUDA_ATTENDANCE_APP_SECRET
```

五家公司已登记独立考勤连接器，但尚未调用飞书接口。开发机器人
`scheduler` 不再绑定正式公司。

## 4. 统一客户端

`client.py` 提供：

```python
client = FeishuClient(app)
payload = client.request(
    "GET",
    "/open-apis/attendance/v1/groups",
    query={"page_size": 50},
)
```

负责：

- 使用 App ID 和环境变量中的 Secret。
- 获取 tenant access token。
- 缓存 token。
- 统一处理 HTTP 错误。

## 5. 参数 ID 与 user_id

飞书不同 API 支持不同用户 ID 类型：

- `open_id`：同一用户在不同应用中的值不同。
- `union_id`：同一开发商下多个应用中一致。
- `user_id`：同一租户内稳定，跨应用一致。

当前身份采集使用：

```text
open_id
```

`basic_batch` 请求：

```text
user_id_type=open_id
```

响应中的 `user_id` 字段会回显为该 open_id。该值记录为：

```text
basic_batch_user_id
```

它不是租户内稳定 `user_id`。

如果需要真正的租户 user_id，需要：

1. 为应用开通通讯录用户详情权限。
2. 使用 `/contact/v3/users/{open_id}?user_id_type=open_id` 查询用户。
3. 开通 `contact:user.employee_id:readonly`。
4. 将返回的 `user_id` 保存为 `feishu_user_id`。

当前小汇助手只有 `contact:user.basic_profile:readonly`，因此暂不强制获取租户 user_id。

## 6. 考勤 API

接口区当前实现：

- 查询考勤组。
- 查询班次。

代码：

```text
feishu_api/attendance.py
```

命令：

```powershell
python -m feishu_api attendance groups --app scheduler
python -m feishu_api attendance shifts --app scheduler
```

联调结果：

### 考勤组

```text
group_id = 7702335570109926385
group_name = 办公室考勤
```

### 班次

```text
A班
B班
IT部A班
默认班次
```

说明当前“定时任务触发（新）”应用已经具备考勤组和班次读取权限。

## 7. 已有身份模块接入

身份模块：

```text
feishu_identity/
```

完成：

- 从 40.194 身份 API 拉取 open_id。
- 使用小汇助手调用 `basic_batch`。
- 获取真实 `i18n_name.zh_cn`。
- 写入 `template_name_text`。
- 保存 `basic_batch_user_id`。
- 保持模板 UID 不变。

## 8. CLI

### 查看应用机器人

```powershell
python -m feishu_api apps
```

只显示 App ID 和环境变量名称，不显示 Secret。

### 测试考勤组

```powershell
$env:FEISHU_SCHEDULER_APP_SECRET = "<secret>"
python -m feishu_api attendance groups --app scheduler
```

### 测试班次

```powershell
python -m feishu_api attendance shifts --app scheduler
```

### 新机器人

```powershell
python -m feishu_api attendance groups --app hr_leave_contract_reminder
```

当前会被拒绝，因为状态是 `PENDING_PERMISSIONS`。

## 9. 后续扩展

```text
feishu_api/
  contact.py
  attendance.py
  approval.py
  message.py
  hire.py
```

后续功能：

- 审批实例查询。
- 年假余额和合同到期提醒。
- 考勤组、班次、排班和打卡数据。
- 统一员工主数据补全。

## 10. 安全

- Secret 不进入配置、源码或日志。
- App ID 可以用于识别应用。
- 所有 Secret 通过环境变量或密钥管理系统注入。
- 新应用权限未确认前不执行写操作。
- 查询接口使用只读权限。
- 所有请求输出错误码和错误信息，但不输出 token。
