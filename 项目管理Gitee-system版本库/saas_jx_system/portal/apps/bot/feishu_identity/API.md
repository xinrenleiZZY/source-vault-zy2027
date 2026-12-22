# 飞书身份采集管理 API

直接访问地址：

```text
http://192.168.40.194:16692
```

宿主 Nginx 已预留 `http://192.168.40.194:6690/api/feishu/identity/`
反向代理；管理员重载 Nginx 后两个地址均可使用。

## 鉴权

所有业务接口使用独立请求头：

```http
X-API-Token: <FEISHU_IDENTITY_API_TOKEN>
```

也支持：

```http
Authorization: Bearer <FEISHU_IDENTITY_API_TOKEN>
```

不要在本接口中使用飞书 `tenant_access_token`、`app_secret` 或门户 JWT。

业务接口同时接受有效永久令牌和临时令牌。令牌管理接口只接受永久令牌。
令牌文件只保存 SHA-256 哈希；管理密码使用 PBKDF2-HMAC-SHA256 加盐哈希，
不保存密码明文。

机器人凭据由门户接口统一提供，管理 API 启动时从小汇自身环境和
`/api/knowledge/feishu/credentials` 合并机器人注册表。当前查询机器人：

```http
GET /api/feishu/identity/bots
```

返回不包含 App Secret，只显示 Secret 是否已配置。业务接口中的
`bot_name` 为空时默认使用“小汇助手（新）”。

额外机器人需要接收卡片点击时，可在飞书私聊执行：

```text
机器人启用 <令牌> <机器人名称>
```

该命令会使用凭据接口中的 App ID/Secret 建立只接收卡片事件的独立
WebSocket，不启动该机器人的聊天问答，避免与现有消息机器人重复响应。

## 申请临时令牌

```http
POST /api/feishu/identity/tokens/temporary
X-API-Token: <永久令牌>
```

```json
{
  "ttl": "1h"
}
```

`ttl` 只支持 `1h`、`4h`、`1d`、`7d`。

```json
{
  "ok": true,
  "token": "fid_tmp_xxx",
  "token_type": "temporary",
  "ttl": "1h",
  "expires_at": "2026-11-27T19:30:00+08:00"
}
```

临时令牌可用于采集卡、名单、白名单和员工信息查询，不能申请新令牌，
也不能更换永久令牌。

## 更换永久令牌：第一步

```http
POST /api/feishu/identity/tokens/permanent/change
X-API-Token: <原永久令牌>
```

```json
{
  "password": "<管理密码>"
}
```

验证成功后进入 30 分钟待确认状态，旧永久令牌暂时仍然有效。

```json
{
  "ok": true,
  "confirmation_required": true,
  "expires_at": "2026-11-27T20:00:00+08:00",
  "timeout_seconds": 1800
}
```

## 更换永久令牌：第二次确认

```http
POST /api/feishu/identity/tokens/permanent/confirm
X-API-Token: <原永久令牌>
```

```json
{
  "password": "<管理密码>"
}
```

```json
{
  "ok": true,
  "token": "fid_perm_xxx",
  "token_type": "permanent",
  "invalidated_temporary_tokens": 2,
  "changed_at": "2026-11-27T19:40:00+08:00"
}
```

新永久令牌只返回一次。确认成功后旧永久令牌和所有临时令牌立即失效。
超过 30 分钟未确认时申请自动失效。API 调用方应与第一次申请使用相同的
原永久令牌。

## 飞书卡片密码输入设计

飞书交互卡片支持表单输入框和表单提交回调，因此可以把密码输入和二次确认
放到卡片中，避免密码出现在聊天文本里。

第一张卡使用 `form`，密码字段使用 `input_type: password`，按钮使用
`action_type: form_submit`。按钮 `value` 只放随机 `request_id`，绝不放密码
或永久令牌：

```json
{
  "tag": "form",
  "name": "permanent_token_change",
  "elements": [
    {
      "tag": "input",
      "name": "password",
      "required": true,
      "input_type": "password",
      "placeholder": {
        "tag": "plain_text",
        "content": "请输入管理密码"
      }
    },
    {
      "tag": "button",
      "name": "verify_password",
      "type": "primary",
      "action_type": "form_submit",
      "text": {
        "tag": "plain_text",
        "content": "验证并申请更换"
      },
      "value": {
        "action": "prepare_permanent_token_change",
        "request_id": "随机请求ID"
      }
    }
  ]
}
```

回调从 `event.action.form_value.password` 读取密码，且只在服务端内存中用于
PBKDF2 比对。第二张卡再次提供密码输入框和“确认更换永久令牌”提交按钮；
确认成功后在私聊单独发送新永久令牌。当前已上线的通用方案仍是文本命令。

## 独立管理卡片

以下四张卡片可在群里 @ 小汇唤醒，也可以私聊发送。机器人名称、群聊、
有效期和导出格式使用下拉选择；表单采用两列自适应布局。

身份令牌可留空。留空时按当前飞书点击者的 open_id 查询有效身份认证绑定；
没有有效绑定时返回：

```text
无权使用，请使用[身份认证卡片]申请
```

身份、群聊、机器人管理操作仍只允许唯一超管执行。

例外：机器人管理卡片的“查看机器人列表”和“启用机器人监听”允许已通过身份
认证且绑定未过期的用户使用。

身份管理卡片：

```text
身份管理卡片
```

字段：

- 机器人名称
- 群 ID
- 身份令牌，使用密码输入框
- 批次 ID
- 导出格式 `txt/json`

按钮：

- `启动身份采集`
- `查看身份名单`

群聊管理卡片：

```text
群聊管理卡片
```

字段：

- 群 ID
- 身份令牌
- 群名称

按钮：

- `添加/修改群`
- `移除群白名单`
- `查看群白名单`

机器人管理卡片：

```text
机器人管理卡片
```

字段：

- 身份令牌
- 机器人名称

按钮：

- `查看机器人列表`
- `启用机器人监听`

回调通过 `event.action.form_value` 读取参数，按钮 `value` 中不包含令牌。
添加已存在的群时会更新群名称；环境变量白名单可补名称，但不能在卡片中移除。

身份认证卡片：

```text
身份认证卡片
```

字段：身份令牌、有效期、用户身份。用户身份留空时自动使用
当前飞书操作者 open_id。有效期支持 `1d / 1w / 1m / 1y`。
身份认证不再绑定单个机器人，审批后授权范围为“全部机器人”。跨机器人识别
优先使用回调中的 `union_id`；历史记录没有 union_id 时仍按原 app_id/open_id 匹配。

按钮：`提交身份认证申请`。

申请提交后，系统自动私聊唯一超管发送申请 ID、员工、机器人、open_id、
有效期和申请时间。超管直接回复：

```text
<申请ID> 审核通过
```

唯一超管记录保存在认证文件的 `superadmin` 字段中，标记为永久。
身份管理、群聊管理、机器人管理卡片只允许唯一超管操作；普通用户只能使用
身份认证卡片和“使用身份认证”命令提交申请。

认证申请保存到：

```text
/data/feishu_identity_auth.json
```

其中包含申请记录、已批准的有效期绑定和唯一超管。审批通过时从批准时间开始
计算有效期。

管理员全部机器人认证卡片：

```text
管理员认证卡片
```

该卡片不选择机器人，只填写永久令牌、管理密码和有效时间。认证一次后，
唯一超管的管理授权覆盖全部机器人。管理员身份本身永久保留；管理授权到期后，
重新提交此卡即可延长。

群成员收集卡片：

```text
群成员收集卡片
```

字段：机器人、群聊、身份令牌、导出格式。

选择机器人和群后直接采集该机器人在目标群中可见的全部成员，并发送
TXT/JSON/CSV 文件。群成员快照独立保存在：

```text
/data/feishu_group_members.json
```

群成员数据不会写入 `feishu_identities.json`，与员工身份采集数据完全分离。

## 发送身份确认卡片

```http
POST /api/feishu/identity/cards
```

完整地址：

```text
POST http://192.168.40.194:16692/api/feishu/identity/cards
```

```json
{
  "bot_name": "虾掌柜(新)",
  "chat_id": "oc_ae5bc8845d3a0340d99e6af89b9b76be",
  "campaign_id": "attendance_identity_20261127"
}
```

## 运行时管理群白名单

在线新增后立即生效，写入共享 Docker 卷，不需要重启容器。

### 查看白名单

```http
GET /api/feishu/identity/whitelist
```

```json
{
  "ok": true,
  "count": 2,
  "entries": [
    {
      "chat_id": "oc_xxx",
      "label": "测试群",
      "source": "runtime",
      "removable": true,
      "added_at": "2026-11-27T18:30:00+08:00"
    }
  ]
}
```

### 新增一个或多个群

```http
POST /api/feishu/identity/whitelist/add
```

```json
{
  "chat_ids": [
    "oc_xxxxxxxxxxxxxxxx",
    "oc_yyyyyyyyyyyyyyyy"
  ],
  "label": "测试群"
}
```

如果 `chat_id` 已存在且提供了新的 `label`，接口会更新名称，不会重复添加。
也可以使用专用别名：

```http
POST /api/feishu/identity/whitelist/update
```

也支持单值：

```json
{
  "chat_id": "oc_xxxxxxxxxxxxxxxx",
  "label": "测试群"
}
```

返回：

```json
{
  "ok": true,
  "received": 2,
  "added": 2,
  "updated": 0,
  "existing": 0,
  "invalid": []
}
```

### 删除在线添加的群

```http
POST /api/feishu/identity/whitelist/remove
```

```json
{
  "chat_ids": [
    "oc_xxxxxxxxxxxxxxxx"
  ]
}
```

通过 `FEISHU_IDENTITY_ALLOWED_CHAT_IDS` 配置的群属于环境变量白名单，
不能在线删除，需要修改 `.env` 后重建容器。

返回：

```json
{
  "ok": true,
  "chat_id": "oc_ae5bc8845d3a0340d99e6af89b9b76be",
  "campaign_id": "attendance_identity_20261127",
  "message_id": "om_x100b7fa..."
}
```

## 查询员工

```http
GET /api/feishu/identity/employees
```

可传参数：

| 参数 | 说明 |
|---|---|
| `chat_id` | 按群筛选 |
| `bot_name` | 按飞书机器人筛选 |
| `campaign_id` | 按采集批次筛选 |
| `status` | `VERIFIED` / `PENDING_REVIEW` |
| `offset` | 起始位置，默认 0 |
| `limit` | 每页数量，默认 100，最大 500 |
| `mask_open_id` | `1` 时脱敏，仅展示用 |

默认返回完整 `open_id`，供已获授权的其他系统使用。

```json
{
  "ok": true,
  "total": 1,
  "offset": 0,
  "limit": 100,
  "identities": [
    {
      "open_id": "ou_xxx",
      "employee_id": "",
      "employee_name": "张三",
      "template_name_text": "张三",
      "chat_id": "oc_xxx",
      "campaign_id": "attendance_identity_20261127",
      "app_id": "cli_xxx",
      "source_event_id": "evt_xxx",
      "name_lookup_source": "chat_member",
      "verified_at": "2026-11-27T17:51:17+08:00",
      "status": "VERIFIED"
    }
  ]
}
```

## 查询单个员工

```http
GET /api/feishu/identity/employees/ou_xxx
```

## 导入全体 open_id

先登记所有已知的 `open_id`，此时姓名允许为空，状态为 `PENDING_NAME`：

```http
POST /api/feishu/identity/employees/import
```

```json
{
  "bot_name": "虾掌柜(新)",
  "open_ids": [
    "ou_xxxxxxxxxxxxxxxx",
    "ou_yyyyyyyyyyyyyyyy"
  ],
  "chat_id": "oc_xxx",
  "campaign_id": "attendance_identity_20261127"
}
```

只接受 `ou_` 开头的应用 `open_id`。`on_` 开头的 `union_id` 或其他
`user_id` 会进入 `invalid`，不会被拿去调用姓名接口。

返回：

```json
{
  "ok": true,
  "received": 2,
  "added": 2,
  "existing": 0,
  "invalid": []
}
```

## 再次调用飞书接口批量获取姓名

前置权限：

```text
contact:user.basic_profile:readonly
```

该权限需要在小汇助手（新）开发者后台申请并开通，然后发布应用版本。
未开通时接口返回：

```json
{
  "ok": false,
  "error": {
    "code": "FEISHU_PERMISSION_DENIED",
    "message": "...contact:user.basic_profile:readonly..."
  }
}
```

```http
POST /api/feishu/identity/employees/resolve-names
```

指定 `open_id` 批量回填：

```json
{
  "bot_name": "虾掌柜(新)",
  "open_ids": [
    "ou_xxxxxxxxxxxxxxxx",
    "ou_yyyyyyyyyyyyyyyy"
  ]
}
```

不传 `open_ids` 时，自动处理系统中所有 `PENDING_NAME` 记录：

```json
{}
```

服务内部调用：

```http
POST /open-apis/contact/v3/users/basic_batch?user_id_type=open_id
```

```json
{
  "user_ids": [
    "ou_xxxxxxxxxxxxxxxx",
    "ou_yyyyyyyyyyyyyyyy"
  ]
}
```

姓名取值：

```text
template_name_text = data.users[].i18n_name.zh_cn
```

`zh_cn` 为空时回退到 `name`。接口自动按最多 10 个 `open_id` 一批请求，
批次间隔约 220ms，避免超过飞书每秒 5 次的限制。

不用 `bot_name` 的旧请求继续默认使用小汇助手；查询已保存记录时每条记录
同时返回 `bot_name` 和原始 `app_id`。

返回：

```json
{
  "ok": true,
  "requested": 2,
  "resolved": 2,
  "missing": [],
  "users": [
    {
      "open_id": "ou_xxxxxxxxxxxxxxxx",
      "employee_name": "卢治锨-开发部B班-桓荣",
      "template_name_text": "卢治锨-开发部B班-桓荣",
      "status": "VERIFIED"
    }
  ]
}
```

两个接口都要求请求头 `X-API-Token`。

## 健康检查

```http
GET /api/feishu/identity/health
```

健康检查需要令牌。公开连通性检查可调用：

```http
GET /api/feishu/identity/ping
```

## 飞书卡片原始回调

长连接收到的主要字段如下，真实值会变化：

```json
{
  "schema": "2.0",
  "header": {
    "event_id": "evt_xxx",
    "event_type": "card.action.trigger",
    "tenant_key": "tenant_xxx",
    "app_id": "cli_xxx"
  },
  "event": {
    "operator": {
      "tenant_key": "tenant_xxx",
      "user_id": "on_xxx",
      "open_id": "ou_xxx",
      "union_id": "on_xxx"
    },
    "token": "callback_token",
    "action": {
      "value": {
        "action": "bind_employee_identity",
        "campaign_id": "attendance_identity_20261127"
      },
      "tag": "button"
    },
    "host": "im_message",
    "context": {
      "open_chat_id": "oc_xxx",
      "open_message_id": "om_xxx"
    }
  }
}
```

身份只取自 `event.operator.open_id`，不使用按钮 `value` 中的身份数据。

## 飞书回调响应

```json
{
  "toast": {
    "type": "success",
    "content": "身份确认成功：张三"
  }
}
```

重复点击返回：

```json
{
  "toast": {
    "type": "success",
    "content": "身份已确认：张三"
  }
}
```

## 处理后的内部事件结果

```json
{
  "status": "VERIFIED",
  "employee_name": "张三",
  "open_id": "ou_xxx"
}
```

`status` 可能为：

- `VERIFIED`：首次确认成功。
- `ALREADY_VERIFIED`：该 `open_id` 已确认过。
- `PENDING_REVIEW`：同名员工出现不同 `open_id`，进入人工审核。
