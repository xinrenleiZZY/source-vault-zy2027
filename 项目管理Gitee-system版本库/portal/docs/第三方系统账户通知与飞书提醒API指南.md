# 第三方系统账户通知与飞书提醒 API 指南

版本：V1.0  
日期：2026-12-07

## 1. 功能说明

第三方系统完成门户 JWT 登录后，可以调用本接口向当前登录账户投递：

1. 门户账号通知，进入门户右上角通知中心。
2. 飞书私聊提醒，通过小汇机器人发送到该账号已绑定的飞书 `open_id`。

接口只向 JWT 对应的当前账号发送，不接受在请求中指定其他账号，避免第三方
系统越权向任意员工推送。

当前账号如果尚未绑定飞书：

- 门户通知仍然正常创建。
- 飞书部分返回 `skipped_no_binding`，不会报错中断。

## 2. 鉴权

请求头：

```http
Authorization: Bearer <门户 JWT>
Content-Type: application/json
```

JWT 必须来自门户统一登录，例如：

```http
POST /api/v1/iam/auth/login
```

第三方系统应转发用户当前的门户 JWT，不应保存用户密码，也不应使用飞书
`tenant_access_token` 替代门户 JWT。

推荐由第三方后端转发请求。如果第三方浏览器页面直接调用门户 API，门户
`CORS_ALLOW_ORIGINS` 必须包含该页面域名；否则应通过第三方后端代理，避免
浏览器跨域拦截。

接口需要当前用户具有：

```text
portal:notification:read
```

平台管理员默认拥有全部权限。

## 3. 同时发送门户通知和飞书提醒

```http
POST /api/notifications/deliver
Authorization: Bearer <门户 JWT>
Content-Type: application/json
```

请求：

```json
{
  "id": "order-created-ORDER20261207001",
  "type": "success",
  "title": "采购订单已创建",
  "description": "采购订单 ORDER20261207001 已提交，请及时查看并确认。",
  "href": "https://third.example.com/orders/ORDER20261207001",
  "channels": [
    "portal",
    "feishu"
  ]
}
```

返回：

```json
{
  "ok": true,
  "item": {
    "id": "order-created-ORDER20261207001",
    "type": "success",
    "title": "采购订单已创建",
    "description": "采购订单 ORDER20261207001 已提交，请及时查看并确认。",
    "href": "https://third.example.com/orders/ORDER20261207001",
    "createdAt": 1796544000000,
    "read": false,
    "acknowledged": false
  },
  "delivery": {
    "portal": true,
    "feishu": {
      "requested": true,
      "status": "sent",
      "message": "ok"
    }
  }
}
```

## 4. 只发送门户通知

```json
{
  "id": "sync-complete-20261207",
  "type": "info",
  "title": "数据同步完成",
  "description": "本次同步共处理 120 条记录。",
  "channels": [
    "portal"
  ]
}
```

## 5. 只发送飞书提醒

```json
{
  "id": "approval-urgent-A001",
  "type": "warning",
  "title": "待审批提醒",
  "description": "有一笔采购申请等待审批。",
  "href": "/approval/pending",
  "channels": [
    "feishu"
  ],
  "feishu_text": "【待审批提醒】有一笔采购申请等待审批，请登录门户处理。"
}
```

`feishu_text` 可省略。省略时自动生成：

```text
【标题】
描述
详情：完整链接
```

如果 `href` 是 `/approval/pending` 这样的相对路径，系统会自动拼接
`PORTAL_PUBLIC_BASE_URL`。

## 6. 未绑定飞书的返回

门户通知创建成功，但飞书未绑定时返回 `HTTP 200`：

```json
{
  "ok": false,
  "item": {
    "id": "order-created-ORDER20261207001",
    "title": "采购订单已创建",
    "read": false,
    "acknowledged": false
  },
  "delivery": {
    "portal": true,
    "feishu": {
      "requested": true,
      "status": "skipped_no_binding",
      "message": "当前账号尚未绑定飞书"
    }
  }
}
```

调用方应检查 `delivery.feishu.status`，不要只看 HTTP 状态码。

飞书状态：

| status | 说明 |
|---|---|
| `sent` | 飞书私聊提醒发送成功 |
| `failed` | 飞书发送失败，查看 `message` |
| `skipped_no_binding` | 当前账号未绑定飞书 |
| `not_requested` | 请求未选择飞书渠道 |

## 7. 请求字段

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `id` | string | 是 | 通知幂等 ID，最长 200 |
| `title` | string | 是 | 标题，最长 300 |
| `description` | string/null | 否 | 内容，最长 4000 |
| `type` | string | 否 | `info`、`success`、`warning`、`error` |
| `href` | string/null | 否 | 详情链接，绝对或相对地址 |
| `createdAt` | integer | 否 | 毫秒时间戳；不传使用服务端时间 |
| `channels` | array | 否 | 默认 `["portal","feishu"]` |
| `feishu_text` | string/null | 否 | 自定义飞书私聊正文 |

同一 JWT 账号重复提交相同 `id` 时更新原通知，不会创建重复记录。

## 8. 查询自己的通知

```http
GET /api/notifications?limit=100
Authorization: Bearer <门户 JWT>
```

返回：

```json
{
  "items": [],
  "total": 0,
  "unread_count": 0
}
```

## 9. 标记已读

单条：

```http
POST /api/notifications/{notification_id}/read
```

```json
{
  "read": true
}
```

全部已读：

```http
POST /api/notifications/read-all
```

## 10. 确认通知

```http
POST /api/notifications/{notification_id}/acknowledge
```

确认后同时写入已读时间和确认时间。

## 11. 飞书绑定状态

```http
GET /api/feishu/binding/me
Authorization: Bearer <门户 JWT>
```

该接口需要：

```text
portal:feishu:manage
```

如果未绑定，可获取 OAuth 地址：

```http
POST /api/feishu/binding/me/oauth-url
```

让用户在浏览器打开返回的 `url`，完成飞书授权后系统保存 `open_id`。
绑定必须使用当前“小汇助手（新）”应用完成，其他飞书应用保存的 `open_id`
不能用于本机器人私聊发送。

## 12. 管理员群发接口

现有管理员公告接口：

```http
POST /api/v1/iam/notifications/send
Authorization: Bearer <管理员 JWT>
```

```json
{
  "title": "系统维护通知",
  "content": "系统将于今晚 22:00 维护。",
  "type": "warning",
  "audience_type": "tenant_members",
  "user_ids": []
}
```

该接口需要：

```text
portal:notification:send
```

它负责向多个账号发送门户公告和门户收件箱通知。第三方系统通知当前登录用户时，
应使用 `/api/notifications/deliver`，不要伪造成管理员群发。

## 13. 常见错误

| HTTP | 原因 |
|---|---|
| `401` | JWT 缺失、过期或无效 |
| `403` | 缺少 `portal:notification:read` |
| `422` | 字段校验失败，例如 `channels` 为空或重复 |
| `428` | 用户必须先修改初始密码 |

## 14. 最小接入流程

```text
1. 第三方系统通过门户统一登录取得用户 JWT
2. 保存或直接转发该 JWT，不保存用户密码
3. 调用 POST /api/notifications/deliver
4. 检查 item 确认门户通知创建
5. 检查 delivery.feishu.status 确认飞书提醒结果
```
