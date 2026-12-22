# HZX 定时任务系统 API 接入指南

> 产品版本：V5.4.0  
> 协议：REST / JSON  
> 鉴权：企业门户 SSO + HttpOnly Cookie  
> 调度时区：Asia/Shanghai  
> 在线文档：`/docs`  
> Swagger：`/swagger`  
> OpenAPI：`/openapi.json`

## 1. 文档概览

HZX 定时任务系统提供定时任务、飞书推送、任务监控、审计日志、备份恢复和系统设置 API。

| 项目 | 值 |
| --- | --- |
| 服务地址 | `http://192.168.40.194:6100` |
| 认证 | 企业门户 RS256 JWT |
| 浏览器会话 | `hzx_app_session` HttpOnly Cookie |
| 数据格式 | `application/json` |
| 机器契约 | `/openapi.json` |

除以下公开入口外，业务 API 和文档页面均要求完成企业门户登录：

- `GET /api/health`
- `GET /api/auth/sso-redirect`
- `GET /api/auth/sso/callback`
- `POST /api/auth/logout`
- `GET /api/auth/logout/portal`
- `GET /openapi.json`

## 2. 首次调用

### 2.1 浏览器登录

1. 浏览器打开 `http://192.168.40.194:6100/`。
2. 系统跳转企业门户 `http://192.168.40.194:6690/login`。
3. 门户登录后回跳本系统 callback。
4. 本系统后端交换一次性 code，并验证 RS256 JWT。
5. 系统写入 HttpOnly Cookie，进入控制台。

JWT 不会写入 URL、localStorage、sessionStorage 或页面正文。

### 2.2 健康检查

```bash
curl "http://192.168.40.194:6100/api/health"
```

成功响应：

```json
{
  "status": "ok",
  "name": "HZX-定时唤醒",
  "version": "V5.4.0"
}
```

### 2.3 浏览器业务请求

浏览器通过同源 Axios 请求时自动携带 `hzx_app_session` Cookie。前端必须设置 `withCredentials: true`。

## 3. 认证与请求头

| 请求头 / Cookie | 必需 | 说明 |
| --- | --- | --- |
| `hzx_app_session` | 是 | SSO 成功后由本系统写入的 HttpOnly Cookie |
| `Content-Type` | POST/PUT | 使用 `application/json` |

认证失败：

```http
HTTP/1.1 401 Unauthorized
Content-Type: application/json

{"detail":"未登录"}
```

## 4. 通用约定

### 4.1 成功响应

当前业务接口直接返回资源对象或数组。操作接口一般返回：

```json
{
  "success": true,
  "message": "操作完成"
}
```

### 4.2 错误响应

错误使用 FastAPI 标准结构：

```json
{
  "detail": "错误说明"
}
```

调用方应根据 HTTP 状态码进行程序分支，不要解析中文自然语言消息。

### 4.3 时间与标识

- 时间字段采用 ISO 8601 格式。
- 任务 ID 使用 12 位十六进制短 ID。
- 任务运行时间和调度使用服务端 `TIMEZONE`，当前为 `Asia/Shanghai`。

### 4.4 分页

任务管理界面当前使用前端分页。部分日志接口使用 `limit` 查询参数：

- 系统日志默认 300 条，最大 2000 条。
- 任务审计默认 1000 条，最大 5000 条。

## 5. 认证与系统 API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/auth/sso-redirect` | 跳转企业门户登录 |
| GET | `/api/auth/sso/callback` | 处理 SSO 回调 |
| GET | `/api/auth/me` | 获取当前用户 |
| POST | `/api/auth/logout` | 退出本系统 |
| GET | `/api/auth/logout/portal` | 退出企业门户 |
| GET | `/api/health` | 健康检查 |
| GET | `/api/app-info` | 应用版本、时区、机器 IP |
| GET | `/api/boot-config` | 读取启动动画配置 |
| POST | `/api/boot-config` | 更新启动动画配置 |

## 6. 任务与仪表盘 API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/dashboard` | 仪表盘统计和关注任务 |
| GET | `/api/tasks` | 任务列表 |
| POST | `/api/tasks` | 创建任务 |
| GET | `/api/tasks/{task_id}` | 任务详情 |
| PUT | `/api/tasks/{task_id}` | 更新任务 |
| DELETE | `/api/tasks/{task_id}` | 删除任务 |
| POST | `/api/tasks/{task_id}/toggle` | 启用/停用 |
| POST | `/api/tasks/{task_id}/pin` | 关注/取消关注 |
| POST | `/api/tasks/{task_id}/run` | 立即执行 |
| GET | `/api/tasks/{task_id}/logs` | 运行日志 |
| DELETE | `/api/tasks/{task_id}/logs` | 清空运行日志 |

任务列表查询参数：

- `enabled`：是否启用
- `pinned`：是否关注
- `category`：任务分类
- `keyword`：任务名称关键字

## 7. 飞书配置 API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET/POST | `/api/bots` | 查询/创建应用机器人 |
| PUT/DELETE | `/api/bots/{bot_id}` | 更新/删除应用机器人 |
| GET/POST | `/api/chats` | 查询/创建群聊 |
| PUT/DELETE | `/api/chats/{chat_id}` | 更新/删除群聊 |
| GET/POST | `/api/users` | 查询/创建用户或机器人 |
| PUT/DELETE | `/api/users/{user_id}` | 更新/删除用户或机器人 |

## 8. 日志审计 API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/logs/system` | 系统日志 |
| DELETE | `/api/logs/system` | 清空系统日志 |
| GET | `/api/logs/tasks` | 任务日志概览 |
| GET | `/api/logs/audit` | 任务操作与执行审计 |

任务审计查询参数：

- `limit`
- `task_id`
- `action`
- `status`

## 9. 备份恢复 API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/backups` | 备份列表 |
| POST | `/api/backups` | 创建备份 |
| GET | `/api/backups/export` | 导出数据 |
| POST | `/api/backups/import` | 导入数据 |
| GET | `/api/backups/{backup_id}/download` | 下载备份 |
| POST | `/api/backups/{backup_id}/restore` | 恢复备份 |
| DELETE | `/api/backups/{backup_id}` | 删除备份 |

备份包含任务、机器人、群聊、用户和设置，不包含日志和审计表。

## 10. 设置与邮件 API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET/PUT | `/api/settings` | 读取/更新应用设置 |
| POST | `/api/email/send` | 发送邮件 |

## 11. 错误码

| HTTP | 场景 | 调用方建议 |
| --- | --- | --- |
| 400 | 参数或 JSON 格式错误 | 修正请求 |
| 401 | 未登录、JWT 无效或会话过期 | 重新进入系统完成 SSO |
| 403 | 角色、来源或权限不足 | 联系管理员核对权限 |
| 404 | 资源不存在 | 刷新列表并确认 ID |
| 422 | 请求模型校验失败 | 根据字段错误修正 |
| 500 | 服务端异常 | 联系维护方，避免高频重试 |

## 12. 退出语义

| 动作 | 行为 |
| --- | --- |
| 退出本系统 | 只删除本系统 Cookie，门户会话仍有效 |
| 退出企业门户 | 删除本系统 Cookie，并跳转门户 `/logout` |

退出本系统后再次登录时，如果门户会话仍在有效期内，门户可能自动签发新 code 并直接进入本系统，这是正常 SSO 行为。

## 13. 安全要求

- 不记录完整 JWT、SSO code、密码或会话 Cookie。
- 不使用 `X-Operator` 等客户端自报字段作为授权依据。
- 生产 HTTPS 环境必须设置 `APP_COOKIE_SECURE=true`。
- CORS 只允许明确的系统 origin。
- 应用不得共享门户私钥或旧 `JWT_SECRET`。
- 如需实时感知门户会话撤销，应在敏感操作前调用门户 `/api/v1/iam/auth/me`。

## 14. 版本记录

### V5.4.0

- 接入企业门户 RS256 JWT + JWKS 和一次性 SSO code。
- 增加本系统 HttpOnly Cookie 会话和 Origin 校验。
- 增加登录后 HZX 启动动画及服务端配置。
- 新增独立中文 API 文档页 `/docs`。
- Swagger 调整至 `/swagger`，OpenAPI 增加 Cookie 鉴权、中文标签和安全响应。

### V5.3.0

- 任务分类、筛选和分页。
- 任务操作审计、来源 IP 和执行机器 IP。
- 自适应弹窗和日志审计表格。
