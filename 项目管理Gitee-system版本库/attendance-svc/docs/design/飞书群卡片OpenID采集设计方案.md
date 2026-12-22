# 飞书群卡片 OpenID 采集设计方案

> 2026-11-27 架构调整：群卡片发送、员工点击和 open_id 采集由 40.194 公司系统负责。本项目只消费公司系统同意的员工 open_id 清单，并在独立模块中获取最新飞书姓名。当前文件保留作为公司系统侧卡片采集参考，见 `员工姓名同步功能区块设计方案.md`。

| 项目         | 内容                                                               |
| ------------ | ------------------------------------------------------------------ |
| 版本         | V1.0                                                               |
| 日期         | 2026-11-27                                                         |
| 目标         | 通过飞书群交互卡片收集员工点击人的 open_id，并实时获取飞书中文姓名 |
| 推荐应用     | 小汇助手（新）                                                     |
| 推荐接入方式 | P0 使用飞书长连接接收卡片事件，HTTP 回调作为备用                   |
| 数据用途     | `template_name_text = i18n_name.zh_cn`                             |

## 1. 方案结论

可以通过自建应用机器人向群发送交互卡片。员工点击“确认我的身份”按钮后，飞书把卡片点击事件发送到应用，服务端从事件中读取点击人的 `open_id`，再调用飞书通讯录接口获取 `i18n_name.zh_cn`。

推荐使用“小汇助手（新）”同时承担：

1. 发送群交互卡片。
2. 接收卡片按钮点击事件。
3. 使用自己的 `tenant_access_token` 调用用户姓名接口。
4. 保存 `open_id` 与人员映射。

不建议由“小汇助手”收集 `open_id`，再使用另一个应用的凭证查询姓名。飞书 `open_id` 与应用绑定，同一个用户在不同应用中的 `open_id` 不同。

## 2. 回调地址设计

### 2.1 OAuth 重定向地址

```text
http://192.168.40.194:6690/api/feishu/identity/oauth/callback
```

用途：

- 网页免登。
- OAuth 授权成功后的浏览器跳转。
- 接收飞书返回的预授权码 `code`。

该地址必须先加入飞书应用的“重定向 URL”列表。

现有地址：

```text
http://192.168.40.194:6690/api/feishu/oauth/callback
```

已由其他功能使用，本功能不复用，也不修改该路由。

### 2.2 事件和卡片回调地址

HTTP 回调模式：

```text
http://192.168.40.194:6690/api/feishu/identity/events
```

生产或公网回调模式：

```text
https://<公网域名>/api/feishu/identity/events
```

该接口统一接收：

- URL 验证请求。
- 普通通讯录事件。
- 卡片按钮点击事件。
- 其他已订阅事件。

飞书事件订阅通常只有一个请求地址，事件到达后再按 `event_type` 分发，不需要为每种事件创建一个飞书后台 URL。

### 2.3 内网地址限制

`192.168.40.194` 是内网地址：

- 局域网浏览器可以访问。
- 飞书云端无法直接访问。

因此该地址不能直接作为飞书事件订阅地址。

测试阶段推荐两种方式：

1. **长连接模式**：Python 服务主动连接飞书，不需要提供公网事件回调地址。
2. **公网反向代理**：使用公网域名或内网穿透，将请求转发到 `192.168.40.194:6690/api/feishu/identity/events`。

P0 推荐长连接，减少公网暴露和证书配置。

### 2.4 API Explorer 地址

```text
https://open.feishu.cn/api-explorer/loading
```

这是飞书 API Explorer 的调试回跳地址，不是本系统的业务接口。

它和以下地址不冲突：

```text
/api/feishu/identity/oauth/callback
/api/feishu/identity/events
```

OAuth 请求使用哪个 `redirect_uri`，就跳转到哪个已配置地址。

### 2.5 健康检查地址

```text
http://192.168.40.194:6690/api/feishu/identity/health
```

用于检查服务、数据库和飞书 token 状态。

## 3. 应用和网络模式

| 项目         | 推荐               |
| ------------ | ------------------ |
| 卡片发送应用 | 小汇助手（新）     |
| 事件接收应用 | 小汇助手（新）     |
| 姓名查询应用 | 小汇助手（新）     |
| 定时任务应用 | 定时任务触发（新） |
| P0 事件接收  | WebSocket 长连接   |
| P1 事件接收  | 公网 HTTPS 回调    |

这样 `open_id`、卡片点击事件和姓名查询都处于同一个应用身份空间。

## 4. 完整业务流程

```mermaid
sequenceDiagram
    participant HR
    participant SVC as Python 身份服务
    participant FS as 飞书
    participant USER as 群员工

    HR->>SVC: 提供测试群 chat_id
    SVC->>FS: 发送“确认我的身份”交互卡片
    FS->>USER: 群内显示卡片
    USER->>FS: 点击按钮
    FS->>SVC: 卡片回调事件，包含 operator.open_id
    SVC->>FS: basic_batch(user_id_type=open_id)
    FS-->>SVC: i18n_name.zh_cn
    SVC->>SVC: 保存 open_id、姓名和映射
    SVC-->>FS: 返回 toast 或成功卡片状态
```

## 5. 群卡片设计

卡片标题：

```text
员工飞书身份确认
```

卡片正文：

```text
请点击下方按钮完成飞书身份确认。
系统只会获取你的飞书 open_id 和中文姓名，用于人员排班匹配。
```

按钮：

```text
确认我的身份
```

按钮 action：

```json
{
  "action": "bind_employee_identity",
  "campaign_id": "attendance_identity_20261127"
}
```

按钮必须使用服务端回调行为，不使用普通 URL 跳转。

卡片可以额外展示：

- 发起人。
- 活动批次。
- 有效截止日期。
- 当前是否已确认。

## 6. 回调解析

### 6.1 URL 验证

如果使用 HTTP 回调，首次配置时飞书可能发送 URL 验证请求：

```json
{
  "type": "url_verification",
  "challenge": "xxxx",
  "token": "xxxx"
}
```

服务必须原样返回 challenge，并校验 token。

### 6.2 卡片点击

卡片点击事件中需要读取：

```text
event_id
event_type
operator.open_id
action.value
context.open_chat_id
context.open_message_id
```

不同版本 SDK 可能把 open_id 放在：

```text
event.operator.open_id
event.operator.user_id.open_id
```

实施时必须打印脱敏后的事件结构，在测试租户确认真实字段位置。

### 6.3 不信任客户端参数

按钮 value 只用于业务动作和批次识别。

不能使用按钮 value 中传入的姓名、UID 或 open_id 作为身份依据。身份必须来自飞书回调事件。

## 7. 姓名获取

接口：

```text
POST https://open.feishu.cn/open-apis/contact/v3/users/basic_batch?user_id_type=open_id
```

请求：

```json
{
  "user_ids": ["ou_xxx"]
}
```

说明：

- 请求字段虽然叫 `user_ids`，但当前查询类型是 `open_id`。
- 单次最多 10 个用户。
- 接口频率限制为 5 次/秒。
- 需要 `contact:user.basic_profile:readonly`。
- 使用与小汇助手相同的 tenant access token。

姓名映射：

```text
template_name_text = data.users[].i18n_name.zh_cn
```

如果 `zh_cn` 为空，回退到 `name`。

## 8. 身份数据模型

测试版 JSON：

```json
{
  "schema_version": "1.0",
  "identities": [
    {
      "open_id": "ou_xxx",
      "employee_id": "EMP_xxx",
      "employee_name": "张三",
      "template_name_text": "张三-开发部A班-桓荣",
      "chat_id": "oc_xxx",
      "source_event_id": "evt_xxx",
      "verified_at": "2026-11-27T16:00:00+08:00",
      "status": "VERIFIED"
    }
  ]
}
```

身份键：

```text
open_id + employee_name
```

`template_name_text` 只保存展示名称，不作为唯一键。

后续数据库中建议表：

```text
feishu_identity
  id
  tenant_id
  app_id
  open_id
  employee_id
  employee_name
  template_name_text
  source_event_id
  verified_at
  status
```

唯一约束：

```text
app_id + open_id + employee_id
```

## 9. 独立 Python 功能区块

```text
feishu_identity/
  __init__.py
  config.py
  token_provider.py
  card_builder.py
  message_sender.py
  event_parser.py
  callback_router.py
  user_directory.py
  identity_service.py
  json_identity_store.py
  db_identity_store.py
  cli.py
```

### 9.1 `token_provider.py`

负责：

- 使用 App ID 和 App Secret 获取 tenant access token。
- 缓存 token。
- 在到期前自动刷新。
- 失败重试和日志。

App Secret 只从环境变量或密钥服务读取。

### 9.2 `card_builder.py`

生成飞书交互卡片 JSON。

### 9.3 `message_sender.py`

调用飞书消息接口，将卡片发送到指定 `chat_id`。

### 9.4 `event_parser.py`

负责：

- 处理 URL challenge。
- 判断事件类型。
- 提取点击人的 open_id。
- 脱敏记录事件。

### 9.5 `user_directory.py`

负责：

- 每 10 个 open_id 分片。
- 调用 basic_batch。
- 获取 `i18n_name.zh_cn`。
- 处理限流和重试。

### 9.6 `identity_service.py`

负责：

- 幂等检查。
- 生成身份映射。
- 更新员工 `template_name_text`。
- 写入审计记录。

### 9.7 `callback_router.py`

HTTP 回调模式提供：

```text
POST /api/feishu/identity/events
```

长连接模式使用相同的事件解析和业务处理函数，不经过 HTTP 路由。

## 10. 幂等和并发

同一个员工可能重复点击。

处理规则：

1. 以飞书 `event_id` 防止同一条事件重复处理。
2. 以 `open_id + employee_id` 唯一约束防止重复绑定。
3. 重复点击返回“身份已确认”，不重复创建数据。
4. 同一 open_id 关联到不同员工时阻止更新并告警。
5. 同一员工出现多个 open_id 时进入人工审核。

## 11. 安全要求

- App Secret 不进入代码、JSON、日志和 Git。
- 已公开的 App Secret 必须轮换。
- 验证飞书回调 token、签名或加密信息。
- 不信任按钮 value 中的身份字段。
- 只允许配置过的测试群 `chat_id` 使用。
- 卡片按钮点击后 3 秒内返回确认，慢任务异步执行。
- 日志中的 open_id、姓名和消息内容做脱敏。
- 保存映射变更前后值、事件 ID 和操作时间。
- 长连接断线后自动重连。

## 12. 测试群需要提供的信息

群测试开始前需要：

1. 测试群的 `chat_id`。
2. 确认“小汇助手（新）”机器人已加入测试群。
3. 确认应用已开启机器人能力。
4. 确认消息发送权限。
5. 确认通讯录基础信息权限。
6. 确认使用长连接还是公网 HTTP 回调。
7. 提供回调 Verification Token 或 Encrypt Key（如使用 HTTP 回调）。
8. 确认当前人员数据中的 open_id 来自小汇助手应用。

App Secret 不在群里发送，只写入服务端环境变量或密钥存储。

## 13. 测试步骤

### 13.1 连通性

```text
1. 服务成功获取 tenant_access_token
2. 机器人成功向测试群发送文本消息
3. 机器人成功向测试群发送交互卡片
```

### 13.2 点击采集

```text
1. 测试员工点击“确认我的身份”
2. 服务收到卡片回调
3. 服务取得点击人的 open_id
4. 服务调用姓名接口
5. 服务得到 i18n_name.zh_cn
6. 身份映射成功保存
```

### 13.3 异常测试

- 同一员工连续点击两次。
- 两个员工分别点击。
- 非测试群发送卡片。
- 非目标员工点击。
- open_id 无效。
- 姓名接口返回空 `zh_cn`。
- 姓名接口限流。
- 长连接断开并重连。
- 事件重复推送。

## 14. P0 交付范围

- 独立飞书身份模块。
- 长连接事件接收。
- 群卡片发送。
- 按钮点击 open_id 采集。
- basic_batch 姓名查询。
- JSON 身份映射文件。
- 日志、错误码和幂等处理。
- 测试群联调脚本。

P1 再增加：

- 公网 HTTP 回调接口。
- 数据库身份表。
- 群聊白名单配置页面。
- 人员绑定审核。
- 定时批量刷新姓名。

## 15. 推荐上线顺序

```text
1. 小汇助手配置机器人能力和权限
2. 长连接服务启动
3. 发送测试卡到指定群
4. 单人点击验证 open_id 和姓名
5. 多人点击验证幂等
6. 接入人员主数据
7. 定时批量刷新姓名
8. 切换数据库和正式群
```
