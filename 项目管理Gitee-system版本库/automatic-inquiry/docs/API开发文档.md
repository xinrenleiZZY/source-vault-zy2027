# 自动询价系统 API 开发文档

> 系统：Automatic Inquiry System（1688 比价议价统一工作台）  
> 文档版本：v2.3.0  
> 对应服务版本：FastAPI `2.3.0`  
> 核对日期：2026-12-07  
> 代码基线：当前 `Automatic_Inquiry_System/backend` 实际路由

本文面向 Web 前端、企业内部系统和运维开发人员，说明系统的全部 HTTP API、鉴权方式、
参数、异步作业模型和调用示例。

DeepSeek 只负责本系统中的供应商回复解析、追问话术生成和商品标题审核。DeepSeek 模型
接口通过 Node 桥接层调用，不等同于本系统的业务 API。上游模型能力参考
[DeepSeek API 文档](https://api-docs.deepseek.com/zh-cn/)。

推荐阅读顺序：首次调用 API → 获取访问令牌 → 异步作业 → 完整接口目录 → 错误码。

---

## 一、快速开始

### 1.1 首次调用 API

| 服务 | 默认地址 | 用途 |
|---|---|---|
| 业务 API + Web UI | `http://127.0.0.1:6900` | 日常开发、业务调用 |
| 可浏览 API 文档 | `http://127.0.0.1:6900/api-docs.html` | 分类导航、搜索、页内目录（部署当前版本后可用） |
| Swagger UI | `http://127.0.0.1:6900/docs` | 在线调试接口 |
| ReDoc | `http://127.0.0.1:6900/redoc` | 按分类阅读接口 |
| OpenAPI JSON | `http://127.0.0.1:6900/openapi.json` | 生成客户端或自动化校验 |
| Windows 宿主代理 | `http://127.0.0.1:7400` | 仅容器部署使用，属于内部接口 |

生产环境把主机地址替换为实际内网地址即可。前端与 API 默认同源部署，因此一般不需要 CORS。

### 1.2 获取访问令牌

生产环境使用企业门户 SSO。浏览器访问：

```text
GET /api/auth/sso-redirect?path=/campaigns
```

系统跳转门户登录，登录成功后回到 SSO 回调，并把 JWT 写入 HttpOnly Cookie
`jwt_token`。前端使用 `credentials: "include"` 即可自动携带。

开发环境如果启用了 `ALLOW_DEV_LOGIN=true`，可以调用：

```bash
curl -X POST "http://127.0.0.1:6900/api/auth/dev-login" \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}'
```

返回：

```json
{
  "access_token": "<JWT>",
  "token_type": "bearer",
  "expires_in": 28800,
  "user": {
    "id": 1,
    "username": "admin",
    "display_name": "系统管理员",
    "roles": ["admin", "gm", "user"]
  }
}
```

后续请求可任选一种鉴权方式：

```http
Authorization: Bearer <JWT>
```

```http
Cookie: jwt_token=<JWT>
```

生产环境应关闭本地调试登录：

```env
ALLOW_DEV_LOGIN=false
```

### 1.3 第一个业务请求

```bash
curl "http://127.0.0.1:6900/api/campaigns?limit=10&include_archived=false" \
  -H "Authorization: Bearer <JWT>"
```

创建任务：

```bash
curl -X POST "http://127.0.0.1:6900/api/campaigns" \
  -H "Authorization: Bearer <JWT>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "鼠标垫定制-API测试",
    "image": "鼠标垫参考图.png",
    "phrase_id": "phrase_001",
    "params": {
      "send_mode": "draft",
      "inquiry_count": 5
    }
  }'
```

启动任务：

```bash
curl -X POST "http://127.0.0.1:6900/api/campaigns/12/launch" \
  -H "Authorization: Bearer <JWT>" \
  -H "Content-Type: application/json" \
  -d '{"limit":5,"yes":true}'
```

启动类接口通常立即返回一个作业，不会等浏览器流程执行完。应保存 `job.id`，再轮询
`GET /api/jobs/{job_id}` 获取进度和结果。

任务创建后返回以下编号与门户操作人字段：

| 字段 | 说明 |
|---|---|
| `task_no` | 完整任务编号，例如 `A112_NO2_20261107_inquiry001` |
| `task_short_no` | 列表与任务中心使用的短编号，例如 `#inquiry001` |
| `created_by` / `created_by_name` | 创建人的门户用户名 / 显示名 |
| `launched_by` / `launched_by_name` | 首次启动发起人的门户用户名 / 显示名 |

完整编号由固定 `A`、版本段 `112`、任务账户、中国标准时间日期和三位序号组成。
序号按任务账户永久递增，不随日期重置：各账户从 `001` 连续递增到 `999`。

---

## 模型与配置

本系统是业务 API，不是 DeepSeek 官方模型的替代实现。业务调用方不需要直接持有
DeepSeek Key，统一通过本系统的 `/api/ai/*` 或任务接口使用 AI 能力。

| 项目 | 本系统约定 |
|---|---|
| AI Provider | DeepSeek |
| 默认模型 | `deepseek-flash` |
| OpenAI 兼容 Base URL | `https://api.deepseek.com` |
| 对话接口 | `POST /chat/completions` |
| 思考模式 | 由上游模型能力决定；当前系统未把思考过程返回给前端 |
| 图片理解 | `deepseek-flash` 当前启用，最多带 2 张供应商图片 |
| API Key 存放 | Windows 宿主环境变量或 `tools/qianniu/ai-config.json` |
| Key 对外暴露 | 否；`/api/ai/config` 只返回 `hasApiKey` 和掩码 |

当前 DeepSeek 官方提供的可选模型：

| 模型名 | 本系统建议 | 图片理解 | 说明 |
|---|---|---|---|
| `deepseek-flash` | 默认 | 支持 | 当前报价回复和图片单据解析使用它 |
| `deepseek-v4-pro` | 可选 | 不支持 | 需要更强推理且不依赖图片时可切换 |

切换为 `deepseek-v4-pro` 后，带图回复只能根据文本、历史上下文和规则兜底解析，
不能继续依赖图片理解。

模型可以通过以下方式切换：

```env
DEEPSEEK_MODEL=deepseek-flash
```

或者修改 `tools/qianniu/ai-config.json` 的 `model` 字段。修改后建议重启 Node Bridge
或 API 服务，并调用：

```http
GET /api/ai/config
```

确认响应中的 `resolved.model` 已更新。

DeepSeek 的模型版本、上下文长度、能力、价格和并发额度会由上游调整。本文只记录当前
系统配置，不复制上游价格承诺，请以官方页面为准：

- [模型与价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing)
- [Token 用量计算](https://api-docs.deepseek.com/zh-cn/quick_start/token_usage)
- [限速与隔离](https://api-docs.deepseek.com/zh-cn/quick_start/rate_limit)
- [Chat Completions API](https://api-docs.deepseek.com/zh-cn/api/create-chat-completion)

> 不要把 DeepSeek API Key 配到浏览器前端。浏览器只调用本系统 API，Bearer Token 是
> 企业门户 JWT，不是 DeepSeek Key。

---

## Token 用量与调用留痕

每次 DeepSeek HTTP 调用都会写入 `im.db` 的 `ai_calls` 表，图片 data URL 会被替换为
占位符，避免把数 MB 的 base64 重复写入数据库。

查询接口：

```http
GET /api/system/ai-calls?limit=100
```

可按以下参数过滤：

| 参数 | 说明 |
|---|---|
| `source` | 调用来源，例如解析、追问、标题审核 |
| `status` | `success` 或 `error` |
| `campaign_id` | 关联比价任务 |
| `conv_key` | 关联供应商会话 |
| `job_id` | 关联串行队列作业 |

主要返回字段：

| 字段 | 说明 |
|---|---|
| `request_id` | 本次 AI 调用唯一 ID |
| `endpoint` | 实际模型请求地址 |
| `model` | 实际使用的模型 |
| `status` / `http_status` | 调用结果和上游 HTTP 状态 |
| `elapsed_ms` | 总耗时 |
| `attempts` | 实际尝试次数 |
| `request_chars` / `request_hash` | 请求字符数与内容哈希 |
| `prompt_tokens` | 输入 token |
| `completion_tokens` | 输出 token |
| `total_tokens` | 总 token |
| `usage_json` | 上游完整 usage |
| `request_json` / `response_content` | 脱敏后的请求和模型输出，便于排障 |

Token 是模型处理自然语言的基本单位，也是上游计费单位。实际用量以响应中的 `usage`
和本系统 `ai_calls.total_tokens` 为准，不应使用字符数自行估算费用。

---

## 限速与隔离

本系统的并发模型与普通 HTTP API 不同：**浏览器动作固定串行**。

| 资源 | 策略 |
|---|---|
| Chrome / 1688 聊天窗口 | 全局独占，单 Worker |
| 搜图、联系商家、发送、采集 | 全部进入同一队列 |
| 只读数据查询 | 不进入队列，可并发 |
| 队列优先级 | 0 新消息事件、10 人工操作、20 流程步骤、30 后台维护 |
| 新消息隔离 | 由 `campaign_id + conv_key` 区分会话 |
| DeepSeek 调用上下文 | 按“客户 × 任务”保存会话和摘要 |

业务发送护栏：

- 同一客户两条消息的最小间隔：`min_interval_ms`。
- 全局每小时最多发送数：`max_per_hour`。
- 免打扰时段：`quiet_hours_start`、`quiet_hours_end`。
- 全局累计联系商家上限：`max_inquiry_count`。
- 真实发送确认：`REQUIRE_SEND_CONFIRM=true` 时必须传 `confirm=true`。

系统当前没有额外的业务 API 级 429 限流中间件。DeepSeek 上游可能返回 `429`，系统会
记录到 AI 调用留痕并按桥接逻辑重试一次；失败后走规则兜底或让作业失败。

DeepSeek 上游并发额度按账号而不是按 API Key 计算，并支持 `user_id` 做内容安全、
KVCache 和调度隔离。当前系统未显式发送 `user_id`，但业务数据仍通过任务和会话字段
留痕。上游额度与策略以
[DeepSeek 限速与隔离](https://api-docs.deepseek.com/zh-cn/quick_start/rate_limit)
为准。

截至 2026-10-27，DeepSeek 官方页面列出的账号级并发参考值为：

| 上游模型 | 官方并发参考 |
|---|---:|
| `deepseek-flash` | 2500 |
| `deepseek-v4-pro` | 500 |

这是 DeepSeek 上游账户额度的参考值，不是本系统对调用方承诺的业务 API QPS。

---

## 二、系统与 API 架构

```text
浏览器 / 第三方调用方
        │ JWT Cookie 或 Authorization: Bearer
        ▼
FastAPI 业务 API（默认 :6900）
        ├─ 只读查询 ────────────────► im.db 稳定快照
        ├─ 配置 / 任务 / 审计 ───────► api.db
        └─ 浏览器动作 ─► 单 Worker 串行队列
                               │
                               ▼
                     Node Bridge（宿主 Windows）
                         ├─ Chrome CDP :6901
                         ├─ 1688 常驻监听
                         └─ DeepSeek API
```

关键约束：

- Chrome 与 1688 登录态是全局独占资源，所有打开页面、搜图、联系商家、发送和采集操作
  都进入同一条串行队列。
- 只读数据查询不经过队列，可随时刷新。
- `im.db` 是 Node 侧事实库，Python 侧只读。
- `api.db` 保存参数、名单、作业、流程、审计和日志。
- 容器部署时，业务容器通过 Windows 宿主代理访问 Chrome、Node Bridge 和数据库快照。
- 不要启动多个 API 实例争抢同一个浏览器和队列。

---

## 三、通用约定

### 3.1 协议与格式

| 项目 | 约定 |
|---|---|
| 协议 | HTTP/1.1，生产建议 HTTPS |
| 数据格式 | `application/json; charset=utf-8` |
| 文件上传 | `multipart/form-data` |
| 文件下载 | `text/csv`、`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`、图片 MIME |
| 字段命名 | 请求字段使用 `snake_case`；`from`、`to` 是筛选参数别名 |
| 业务主键 | 任务 ID 为整数；作业 ID 形如 `j_xxxxxxxxxxxx`；流程 ID 形如 `fl_xxxxxxxxxxxx` |
| 时间 | 多数数据库返回毫秒时间戳；筛选参数支持 `YYYY-MM-DD`、`YYYY-MM-DD HH:mm` 或毫秒时间戳 |

### 3.2 角色

门户 JWT 的 `roles` 数组可包含：

| 角色 | 说明 |
|---|---|
| `admin` | 系统管理员 |
| `gm` | 管理经理 |
| `user` | 普通业务用户 |

权限守卫：

- `authenticated`：任意已登录用户。
- `admin_or_gm`：只允许含 `admin` 或 `gm` 的用户。
- `public`：无需 JWT。

以下实现细节需要特别注意：

- 任务、发送、图片库、短语、比价方案读取和 AI 包装接口，当前代码允许普通
  `user` 调用。
- 参数修改、客户名单、浏览器启停、监听/队列管理、流程终止和配置方案写操作，
  当前要求 `admin` 或 `gm`。
- `/api/system/health`、`/api/system/status` 和 `/api/health` 当前无需 JWT，
  生产环境应在网关层限制为内网或监控系统访问。

### 3.3 错误响应

普通错误：

```json
{
  "detail": "任务已归档（只读）。如需继续操作，请先点「取消归档」。"
}
```

请求参数校验错误：

```json
{
  "detail": [
    {
      "type": "missing",
      "loc": ["body", "name"],
      "msg": "Field required",
      "input": {}
    }
  ]
}
```

| HTTP 状态 | 含义 |
|---|---|
| `200` | 成功 |
| `302` | SSO 跳转或回调成功后的页面跳转 |
| `304` | 宿主代理数据库快照未变化 |
| `400` | 业务参数不合法、外部桥接调用失败、发送未确认 |
| `401` | 未登录、JWT 无效或过期、开发登录密码错误 |
| `403` | 角色权限不足、本地调试登录已关闭 |
| `404` | 任务、作业、流程、会话、图片或知识库文件不存在 |
| `409` | 归档任务被修改、对冲突状态的作业续跑、运行中强制停止冲突 |
| `422` | FastAPI/Pydantic 请求模型校验失败 |
| `500` | 未捕获的服务内部错误 |
| `502` | 宿主代理调用 Node Bridge 或门户失败（仅宿主代理） |
| `503` | 宿主代理未配置令牌或数据库快照不可用 |

### 3.4 异步作业

浏览器动作统一返回作业对象：

```json
{
  "job": {
    "id": "j_0f3a7e4c6b21",
    "type": "campaign.launch",
    "payload": {
      "id": 12,
      "limit": 5,
      "yes": true
    },
    "status": "queued",
    "progress": {
      "step": 0,
      "text": "已入队"
    },
    "result": null,
    "error": null,
    "created_by": "admin",
    "priority": 10,
    "created_at": 1793094000000,
    "started_at": null,
    "finished_at": null
  }
}
```

作业状态：

| 状态 | 含义 |
|---|---|
| `queued` | 已入队 |
| `running` | 正在执行 |
| `done` | 已完成，结果在 `result` |
| `failed` | 执行失败，原因在 `error` |
| `canceled` | 已取消 |

轮询：

```http
GET /api/jobs/{job_id}
```

取消：

```http
POST /api/jobs/{job_id}/cancel
```

取消正在执行的浏览器动作时，系统先标记为取消；当前底层动作执行完后不会保留结果。

---

## 错误码与解决方法

### 业务 API 常见错误

| 状态/场景 | 常见原因 | 解决方法 |
|---|---|---|
| `400 真实发送需要显式确认` | `confirm` 未传或为 `false` | 真实发送时传 `confirm: true`；调试时使用 `draft` / `dry` |
| `400 send_mode 只能是...` | 发送模式拼写错误 | 只使用 `send`、`draft`、`dry` |
| `400 超出全局上限` | 累计联系商家达到 `max_inquiry_count` | 调整全局上限或减少本次 `limit` |
| `400 图片路径必须在库内` | 图片路径越界或文件不存在 | 使用图片库相对路径，或先同步/上传图片 |
| `400 必须指定图片路径` | 搜图未传 `file` | 传入有效图片路径 |
| `400 勾了发送会话表就必须填目标会话` | `send_table=true` 但 `table_target` 为空 | 补传店铺名或旺旺号 |
| `401 未登录` | Cookie 未携带或 JWT 过期 | 前端加 `credentials: include`；重新走 SSO |
| `401 令牌无效` | `JWT_SECRET` 与门户不一致 | 对齐两边的 `JWT_SECRET` |
| `403 需要管理员或GM权限` | 当前用户只有 `user` 角色 | 通过门户分配 `admin` / `gm` |
| `404 任务不存在` | ID 错误或数据尚未同步 | 检查任务 ID、数据库快照和任务列表 |
| `409 已归档` | 对归档任务执行启动/采集/发送/推进 | 先调用取消归档 |
| `409 有作业正在执行` | 运行中关闭浏览器 | 等作业完成，或确认后传 `force=true` |
| `422 参数校验失败` | 类型、必填字段或枚举值不符合模型 | 查看 `detail[].loc` 和 `msg` |
| `500` | 未捕获的数据库、桥接或内部异常 | 查 `data/logs/api.err.log` 和 `/api/system/logs` |

### 桥接与运行环境错误

| 场景 | 原因 | 解决方法 |
|---|---|---|
| `浏览器正被另一个流程占用` | 多个桥接/监听进程争抢 Chrome | 停掉重复进程，确保只有一个单 Worker |
| `1688 未登录` | Chrome 调试实例掉线 | 到状态监控页完成登录和滑块 |
| `上传控件一直没出现` | 页面未登录或搜图页异常 | 先体检，打开工作台并重新操作 |
| `作业一直执行中` | 浏览器页面卡住 | 刷新聊天页、收敛标签页，必要时重启监听 |
| `database is locked` | 容器挂载了 WAL SQLite | 原生运行或使用宿主代理数据库快照 |
| `宿主代理令牌无效` | `HOST_AGENT_TOKEN` 不一致 | 重新生成令牌并同步 `.env` |
| `宿主代理不可用` | `:7400` 未启动或被防火墙拦截 | 在 Windows 桌面会话启动宿主代理 |

### DeepSeek 上游错误

以下状态来自 DeepSeek 官方文档，可能通过 AI 调用留痕或作业错误体现：

| 上游状态 | 原因 | 本系统处理建议 |
|---|---|---|
| `400` | 请求体格式或参数错误 | 检查 `request_json`；通常由包装层模型升级引起 |
| `401` | DeepSeek Key 错误或失效 | 更新 `DEEPSEEK_API_KEY` / `ai-config.json` |
| `402` | DeepSeek 账户余额不足 | 到 DeepSeek 开放平台检查余额 |
| `422` | 请求参数错误 | 检查模型名、thinking、max_tokens 等参数 |
| `429` | 上游速率或并发达到上限 | 降低调用频率，稍后重试；桥接当前会自动重试一次 |
| `500` | 上游服务器故障 | 保留 `request_id`，稍后重试 |
| `503` | 上游负载过高 | 稍后重试，必要时切换可用模型 |

官方说明：
[DeepSeek 错误码](https://api-docs.deepseek.com/zh-cn/quick_start/error_codes)。

---

## 四、完整接口目录

当前运行实例共 **112 个业务路径、123 个 HTTP 操作**。另有 **7 个 Windows 宿主代理接口**。

### 4.1 认证 `/api/auth`（6）

| 方法 | 路径 | 鉴权 | 说明 |
|---|---|---|---|
| GET | `/api/auth/config` | public | 门户地址、回调地址、开发登录开关 |
| GET | `/api/auth/sso-redirect` | public | 跳转企业门户登录 |
| GET | `/api/auth/sso/callback` | public | 一次性 code 换 token，写 Cookie 后跳回 |
| GET | `/api/auth/me` | authenticated | 当前用户 |
| POST | `/api/auth/logout` | public | 删除本应用会话 Cookie |
| POST | `/api/auth/dev-login` | public* | 本地调试登录，受 `ALLOW_DEV_LOGIN` 控制 |

### 4.2 系统 `/api/system` 与健康检查（10）

| 方法 | 路径 | 鉴权 | 说明 |
|---|---|---|---|
| GET | `/api/system/health` | public | 七项组件健康检查与总开关 |
| GET | `/api/system/status` | public | 统计、队列、桥接、监听、CDP 和作业数 |
| GET | `/api/system/commands` | authenticated | 桥接命令和作业类型清单 |
| GET | `/api/system/config` | authenticated | 脱敏后的运行配置和业务参数 |
| GET | `/api/system/logs` | authenticated | 系统日志，支持 `limit`、`source` |
| GET | `/api/system/audit` | authenticated | 审计记录 |
| GET | `/api/system/ai-calls` | authenticated | DeepSeek 调用留痕 |
| GET | `/api/system/events` | authenticated | 入站事件 |
| GET | `/api/system/news` | authenticated | 新增比价字段的最近业务事件 |
| GET | `/api/health` | public | 轻量健康检查，返回 `busy` 和当前作业 |

`/api/system/health` 的 `components` 包含：

```text
im_db, api_db, cdp, bridge, queue, monitor, browser_login
```

只有数据库、CDP 和 1688 登录态同时可用，顶层 `ok` 才为 `true`。

### 4.3 浏览器与登录 `/api/browser`（13）

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/browser/status` | authenticated | 浏览器、登录、页面、进程和队列快照 |
| POST | `/api/browser/probe` | authenticated | 深度体检，额外读取聊天页 |
| POST | `/api/browser/start` | admin_or_gm | 依次启动浏览器、监听和队列 |
| POST | `/api/browser/stop` | admin_or_gm | 依次停止监听和浏览器 |
| POST | `/api/browser/chrome/start` | admin_or_gm | 只启动或强制重启 Chrome |
| POST | `/api/browser/chrome/stop` | admin_or_gm | 只关闭调试 Chrome |
| POST | `/api/browser/open` | admin_or_gm | 打开聊天页、工作台或指定 URL |
| GET | `/api/browser/logs` | authenticated | 浏览器体检和启停日志 |
| GET | `/api/browser/chrome-path` | authenticated | 当前 Chrome 路径和候选路径 |
| PUT | `/api/browser/chrome-path` | admin_or_gm | 设置 Chrome 路径；空字符串恢复自动检测 |
| GET | `/api/browser/login-info` | authenticated | 1688 账号和“是否已保存密码” |
| PUT | `/api/browser/login-credentials` | admin_or_gm | 保存或清除 1688 凭证 |
| POST | `/api/browser/login` | admin_or_gm | 提交一次自动登录作业 |

密码不会通过查询接口返回。发送类作业也不会把密码放进作业 payload。

### 4.4 参数、名单和客户终止追踪（7）

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/settings` | authenticated | 获取全局业务参数 |
| PUT | `/api/settings` | admin_or_gm | 更新全局业务参数 |
| GET | `/api/settings/lists` | authenticated | 获取全局或任务维度名单 |
| POST | `/api/settings/lists` | admin_or_gm | 加入白名单、黑名单或放弃名单 |
| DELETE | `/api/settings/lists/{conv_key}` | admin_or_gm | 从指定范围的名单移除 |
| POST | `/api/customers/{conv_key}/drop` | admin_or_gm | 终止追踪某客户 |
| POST | `/api/customers/{conv_key}/restore` | admin_or_gm | 恢复追踪某客户 |

### 4.5 比价任务 `/api/campaigns`（21）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/campaigns` | 任务列表，可过滤状态和归档；`active_flow_id` 标识当前可终止的全自动流程 |
| POST | `/api/campaigns` | 新建任务 |
| GET | `/api/campaigns/{id}` | 任务详情、联系人、报价、页面价和发送记录 |
| PUT | `/api/campaigns/{id}` | 修改名称、备注、状态、短语或阶段 |
| DELETE | `/api/campaigns/{id}` | 归档任务，可选导出/推送最终比价表 |
| PUT | `/api/campaigns/{id}/params` | 覆盖任务级业务参数 |
| POST | `/api/campaigns/{id}/unarchive` | 取消归档，恢复为 `paused` |
| POST | `/api/campaigns/{id}/launch` | 以图搜图、联系商家并发送询价 |
| POST | `/api/campaigns/{id}/collect` | 采集一批会话 |
| POST | `/api/campaigns/{id}/advance` | 将任务向前推进一轮 |
| POST | `/api/campaigns/{id}/pause` | 暂停任务 |
| POST | `/api/campaigns/{id}/resume` | 恢复任务为 `running` |
| POST | `/api/campaigns/{id}/resend` | 补发未成功发出的询价短语 |
| POST | `/api/campaigns/{id}/autocollect` | 按客户独立计时自动采集 |
| POST | `/api/campaigns/{id}/audit-replies` | 用 DeepSeek 补分析库内回复 |
| POST | `/api/campaigns/{id}/fullauto` | 全自动比价流程 |
| GET | `/api/campaigns/{id}/price-report` | 比价总结预览和飞书状态 |
| GET | `/api/campaigns/{id}/price-report.csv` | 下载该任务比价表 CSV |
| POST | `/api/campaigns/{id}/feishu` | 手动推送比价表到飞书 |
| GET | `/api/campaigns/{id}/report` | 按任务查询比价表和汇总 |
| GET | `/api/campaigns/{id}/contacts` | 查询该任务联系过的商家 |

除 GET 外，均要求已登录。归档任务的写操作返回 `409`。

### 4.6 流程与作业 `/api/flows`、`/api/jobs`（22）

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/flows` | authenticated | 监听、队列、桥接状态 |
| GET | `/api/flows/runs` | authenticated | 全自动流程运行记录 |
| GET | `/api/flows/runs/{flow_id}` | authenticated | 流程详情和步骤子作业 |
| POST | `/api/flows/runs/{flow_id}/terminate` | admin_or_gm | 终止流程并暂停任务 |
| POST | `/api/flows/monitor/start` | admin_or_gm | 启动旺旺常驻监听 |
| POST | `/api/flows/monitor/stop` | admin_or_gm | 停止旺旺常驻监听 |
| GET | `/api/flows/monitor/status` | authenticated | 常驻监听状态 |
| POST | `/api/flows/monitor/once` | admin_or_gm | 执行一次监听巡检 |
| POST | `/api/flows/queue/start` | admin_or_gm | 启动串行队列 |
| POST | `/api/flows/queue/stop` | admin_or_gm | 停止串行队列 |
| POST | `/api/flows/queue/pause` | authenticated | 暂停消费队列 |
| POST | `/api/flows/queue/resume` | authenticated | 恢复消费队列 |
| POST | `/api/flows/queue/tick` | admin_or_gm | 手动推进所有运行中任务 |
| POST | `/api/flows/refresh` | admin_or_gm | 在队列安全点刷新聊天页 |
| POST | `/api/flows/sweep` | admin_or_gm | 抓取一个或前 N 个会话历史 |
| POST | `/api/flows/tabs/enforce` | admin_or_gm | 收敛浏览器标签页 |
| GET | `/api/jobs` | authenticated | 作业列表 |
| GET | `/api/jobs/summary` | authenticated | 作业计数、当前作业和队列状态 |
| GET | `/api/jobs/{job_id}` | authenticated | 作业详情 |
| GET | `/api/jobs/{job_id}/detail` | authenticated | 作业、日志和审计详情 |
| POST | `/api/jobs/{job_id}/cancel` | authenticated | 取消作业 |
| POST | `/api/jobs/{job_id}/resume` | authenticated | 续跑服务重启导致中断的全自动作业 |

`POST /api/jobs/{job_id}/resume` 只接受类型为 `campaign.fullauto`、状态为 `failed`，
且错误原因包含“服务重启”的旧作业。

### 4.7 发送 `/api/send`（5）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/send/mode` | 当前发送模式与确认开关 |
| POST | `/api/send/text` | 发送文本 |
| POST | `/api/send/phrase` | 发送文字/图片快捷短语 |
| POST | `/api/send/image` | 发送图片 |
| POST | `/api/send/reply/run` | 触发一轮自动回复 |

当 `REQUIRE_SEND_CONFIRM=true` 时，真实发送接口必须显式传 `confirm: true`。

### 4.8 搜图与联系商家 `/api/search`、`/api/outreach`（5）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/outreach/sellers` | 只读读取当前结果页 TOP N 商家 |
| POST | `/api/outreach/contact` | 联系商家并发送询价 |
| POST | `/api/search/image` | 以图搜图 |
| GET | `/api/search/recent` | 最近搜图记录 |
| GET | `/api/outreach/contacts` | 最近联系商家记录 |

### 4.9 数据查询与导出 `/api/data`（15）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/data/stats` | 仪表盘统计 |
| GET | `/api/data/compare` | 比价表 |
| GET | `/api/data/quotes` | 供应商报价 |
| GET | `/api/data/customers` | 客户台账 |
| GET | `/api/data/chat` | 按查询参数读取一个会话 |
| GET | `/api/data/chat/{conv_key}` | 按路径读取一个会话 |
| GET | `/api/data/messages` | 消息列表 |
| GET | `/api/data/offers` | 页面价记录 |
| GET | `/api/data/image-searches` | 搜图记录 |
| GET | `/api/data/image-contacts` | 联系商家记录 |
| GET | `/api/data/phrase-sends` | 短语发送记录 |
| GET | `/api/data/auto-replies` | 自动回复记录 |
| GET | `/api/data/heartbeats` | 监听心跳 |
| GET | `/api/data/export/{kind}.csv` | 导出 CSV |
| GET | `/api/data/export/compare.xlsx` | 导出双工作表 Excel |

`conv_key` 可能包含 `#`。作为 URL 路径时，`#` 会被浏览器当作 fragment，因此推荐：

```http
GET /api/data/chat?conv_key=3159769358.1-...#11156@cntaobao
```

### 4.10 短语与图片库 `/api/phrases`、`/api/library`（11）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/phrases` | 快捷短语列表 |
| POST | `/api/phrases` | 新建短语 |
| PUT | `/api/phrases/{phrase_id}` | 修改短语 |
| DELETE | `/api/phrases/{phrase_id}` | 删除短语 |
| GET | `/api/library/images` | 图片库列表 |
| POST | `/api/library/images/sync` | 同步图片目录 |
| POST | `/api/library/images/bind` | 绑定图片与短语 |
| POST | `/api/library/images/repair` | 图片库体检和修复 |
| POST | `/api/library/images/upload` | 上传图片 |
| DELETE | `/api/library/images?path=<path>` | 删除图片 |
| GET | `/api/library/file?path=<path>` | 读取图片文件 |

图片路径必须位于图片库根目录内，接口会阻止目录穿越。

### 4.11 比价配置方案 `/api/pricing-templates`（4）

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/pricing-templates` | authenticated | 方案列表，最多 100 套 |
| POST | `/api/pricing-templates` | admin_or_gm | 新建方案 |
| PUT | `/api/pricing-templates/{id}` | admin_or_gm | 修改方案 |
| DELETE | `/api/pricing-templates/{id}` | admin_or_gm | 删除方案 |

### 4.12 AI 包装接口 `/api/ai`（4）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/ai/config` | DeepSeek 配置状态，API Key 只显示是否已配置 |
| POST | `/api/ai/parse` | 把供应商回复解析为结构化报价 |
| POST | `/api/ai/compose` | 根据已知/缺失字段生成追问 |
| GET | `/api/ai/knowledge` | 业务知识库、红线、规则和命中统计 |

---

## 五、核心请求体

以下列出有 JSON 或 multipart 请求体的接口。未列出的无请求体接口直接调用即可。

### 5.1 任务

#### 创建任务 `POST /api/campaigns`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `name` | string | 是 | 任务名，不能为空白 |
| `image` | string/null | 否 | 产品图片路径或文件名 |
| `phrase_id` | string/null | 否 | 询价快捷短语 ID |
| `search_mode` | string/null | 否 | `image_keyword`（以图搜图+关键词）或 `keyword`（关键词搜索）；省略时继承配置方案 |
| `search_keyword` | string | 否 | 搜索关键词；任务显式值优先，其次取询价短语关键词 |
| `note` | string | 否 | 备注 |
| `params` | object/null | 否 | 任务级参数覆盖 |
| `template_id` | integer/null | 否 | 先套用配置方案，再由 `params` 覆盖 |

`image` 和带配图的 `phrase_id` 至少要有一个。
最终搜索方式为 `keyword` 时，最终搜索关键词不能为空。

任务级 `params` 支持：

| 字段 | 类型 | 范围 |
|---|---|---|
| `send_mode` | string | `send`、`draft`、`dry` |
| `inquiry_count` | integer | 0–500 |
| `slice_per_round` | integer | 1–50 |
| `expected_price` | number | ≥ 0 |
| `expected_price_note` | string | 无固定上限 |
| `max_followups` | integer | 0–5，默认 5 |
| `duration_sec` | integer | 0–86400；0 表示人工停止 |
| `reply_timeout_sec` | integer | 1–86400 |

#### 修改任务 `PUT /api/campaigns/{id}`

```json
{
  "name": "定制鼠标垫-第二轮",
  "note": "优先确认运费",
  "status": "paused",
  "phrase_id": "phrase_001",
  "stage": "collecting"
}
```

`status` 可取值：`running`、`paused`、`done`、`archived`、`draft`、`stopped`。

#### 覆盖任务参数 `PUT /api/campaigns/{id}/params`

```json
{
  "params": {
    "send_mode": "draft",
    "inquiry_count": 8,
    "slice_per_round": 2
  }
}
```

传 `{"params":{}}` 表示清除全部任务级覆盖，恢复全局默认值。

#### 启动任务 `POST /api/campaigns/{id}/launch`

```json
{
  "limit": 10,
  "yes": true,
  "product": "定制鼠标垫",
  "phrase_id": "phrase_001"
}
```

| 字段 | 默认值 | 说明 |
|---|---|---|
| `limit` | 任务生效参数 | 联系商家数量 |
| `yes` | `true` | `true` 为真实发送；`false` 为演练 |
| `product` | `null` | 产品提示 |
| `phrase_id` | `null` | 本次发送使用的短语 |

#### 单批采集 `POST /api/campaigns/{id}/collect`

```json
{
  "slice": 2,
  "mode": "send"
}
```

`slice` 是本次纳入的会话数；`mode` 为 `send`、`draft` 或 `dry`。

#### 推进一轮 `POST /api/campaigns/{id}/advance`

```json
{
  "slice": 2,
  "per_task": 10,
  "mode": "draft",
  "dry": false
}
```

#### 自动采集 `POST /api/campaigns/{id}/autocollect`

```json
{
  "mode": "send",
  "duration_sec": 3600,
  "reply_timeout_sec": 60,
  "max_followups": 5,
  "followup_text": "",
  "ensure_sent": true,
  "send_table": false,
  "table_target": "",
  "send_feishu": false,
  "feishu_chat_id": "",
  "feishu_file": true,
  "template_id": null
}
```

| 字段 | 默认 | 说明 |
|---|---:|---|
| `mode` | 任务生效值 | `send`、`draft`、`dry` |
| `rounds` | 5 | 旧版兼容字段，当前不限制客户问答轮数 |
| `duration_sec` | 任务生效值 | 运行时长上限 |
| `wait_sec` | 0 | 旧版兼容字段 |
| `reply_timeout_sec` | 任务生效值 | 每个客户每轮的超时 |
| `max_followups` | 任务生效值 | 超时主动追问次数，最大 5 |
| `slice` | 任务生效值 | 旧版兼容字段 |
| `followup_text` | 空 | 催问话术 |
| `ensure_sent` | true | 开跑前补发未成功的询价 |
| `send_table` | false | 结束时发送会话表 |
| `table_target` | 空 | 会话表目标店铺名/旺旺号 |
| `send_feishu` | false | 是否推送飞书 |
| `feishu_chat_id` | 空 | 空表示默认群 |
| `feishu_file` | true | 是否同时发送文件 |
| `template_id` | null | 启动前套用的方案 |

当 `send_table=true` 时必须提供 `table_target`。

#### 全自动比价 `POST /api/campaigns/{id}/fullauto`

请求体在自动采集参数基础上增加：

```json
{
  "limit": 10,
  "yes": true,
  "send_feishu": true,
  "mode": "send",
  "duration_sec": 3600,
  "reply_timeout_sec": 60,
  "max_followups": 5,
  "feishu_file": true
}
```

流程为：

```text
启动/联系商家 → 自动采集 → 补分析 → 可选发送会话表 → 飞书总结和文件
```

该接口返回父作业；父作业创建短步骤流程，可用 `/api/flows/runs` 追踪。

#### 补分析 `POST /api/campaigns/{id}/audit-replies`

```json
{
  "limit": 200
}
```

`limit` 范围为 1–500。

#### 归档 `DELETE /api/campaigns/{id}`

请求体可省略：

```json
{
  "send_feishu": false,
  "feishu_chat_id": ""
}
```

归档前会先尝试导出最终比价表 CSV。导出失败不会阻止归档，错误会写入响应。

#### 推送飞书 `POST /api/campaigns/{id}/feishu`

```json
{
  "chat_id": "",
  "send_file": true
}
```

`chat_id` 为空时使用 `.env` 中配置的默认群。

### 5.2 全局参数

#### `PUT /api/settings`

所有字段均可选，只更新传入字段：

| 字段 | 范围/取值 |
|---|---|
| `send_mode` | `send`、`draft`、`dry` |
| `inquiry_count` | 0–500 |
| `max_inquiry_count` | 0–100000 |
| `expected_price` | number/null |
| `expected_price_note` | string/null |
| `slice_per_round` | 1–50 |
| `min_interval_ms` | 0–3600000 |
| `max_per_hour` | 0–1000 |
| `quiet_hours_start` | 0–23 |
| `quiet_hours_end` | 0–23 |
| `auto_refresh_min` | 0–1440 |
| `scheduler_round_sec` | 10–86400 |

未知字段会被拒绝。

#### 加入名单 `POST /api/settings/lists`

```json
{
  "list_type": "blacklist",
  "conv_keys": ["3159769358.1-...#11156@cntaobao"],
  "note": "价格异常",
  "campaign_id": 0
}
```

`list_type`：`whitelist`、`blacklist`、`dropped`。  
`campaign_id=0` 对全部任务生效；大于 0 只对指定任务生效。

#### 终止或恢复客户

```http
POST /api/customers/{conv_key}/drop?campaign_id=0
POST /api/customers/{conv_key}/restore?campaign_id=0
```

### 5.3 发送

#### 文本 `POST /api/send/text`

```json
{
  "text": "您好，请确认定制鼠标垫的单价和起订量。",
  "conv_key": "3159769358.1-...#11156@cntaobao",
  "conv_name": "示例店铺",
  "confirm": true
}
```

#### 短语 `POST /api/send/phrase`

```json
{
  "phrase_id": "phrase_001",
  "image": "鼠标垫参考图.png",
  "order": "text-first",
  "conv_key": "3159769358.1-...#11156@cntaobao",
  "conv_name": "示例店铺",
  "campaign_id": 12,
  "confirm": true
}
```

`order` 常用值：`text-first`、`image-first`。

#### 图片 `POST /api/send/image`

```json
{
  "file": "鼠标垫参考图.png",
  "conv_key": "3159769358.1-...#11156@cntaobao",
  "conv_name": "示例店铺",
  "confirm": true
}
```

#### 自动回复 `POST /api/send/reply/run`

```json
{
  "mode": "draft",
  "limit": 20,
  "campaign_id": 12,
  "product": "定制鼠标垫",
  "inquiry": "请报价",
  "order_moq": "100件",
  "confirm": false
}
```

`mode=send` 时仍受 `confirm` 开关约束。

### 5.4 搜图与联系

#### 以图搜图 `POST /api/search/image`

```json
{
  "file": "鼠标垫参考图.png",
  "keyword": "鼠标垫",
  "capture": true,
  "save": true
}
```

#### 联系商家 `POST /api/outreach/contact`

```json
{
  "limit": 10,
  "campaign_id": 12,
  "phrase_id": "phrase_001",
  "image": "鼠标垫参考图.png",
  "image_id": "",
  "order": "text-first",
  "skip_sent": true,
  "product": "定制鼠标垫",
  "screen_titles": true,
  "match": "",
  "confirm": true
}
```

联系数受 `max_inquiry_count` 的全局上限约束，按唯一商家计数。

### 5.5 浏览器

#### 设置 Chrome 路径 `PUT /api/browser/chrome-path`

```json
{
  "path": "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"
}
```

传空字符串表示清空页面设置并恢复自动检测。路径必须是存在的 `.exe`、`.bat`、
`.cmd` 或 `.lnk` 文件。

#### 一键启动 `POST /api/browser/start`

```json
{
  "chrome": true,
  "monitor": true,
  "queue": true,
  "force": false
}
```

#### 一键停止 `POST /api/browser/stop`

```json
{
  "chrome": true,
  "monitor": true,
  "force": false
}
```

有作业正在执行时，关闭浏览器默认返回 `409`；确实要关闭需 `force=true`。

#### 打开页面 `POST /api/browser/open`

```json
{
  "target": "chat",
  "url": "",
  "waitMs": 6000
}
```

`target`：`chat`、`workbench`、`url`。当 `target=url` 时 `url` 必填。

#### 保存 1688 凭证 `PUT /api/browser/login-credentials`

```json
{
  "account": "example:sub",
  "password": "********"
}
```

| 字段 | 说明 |
|---|---|
| `account` | 1688 账号；空字符串表示清空 |
| `password` | 省略或设为 `null` 表示不修改；空字符串表示清空 |

响应只返回是否已保存密码，不会回显密码。

#### 自动登录 `POST /api/browser/login`

```json
{
  "user": "",
  "keepLogin": true,
  "waitMs": 4000,
  "autoSolveCaptcha": true,
  "captchaAttempts": 1,
  "mode": "password"
}
```

限制：

- `waitMs` 会限制到 1000–20000 毫秒。
- `captchaAttempts` 会限制到 1–3，默认建议只尝试一次。
- `mode` 只能是 `password` 或 `qr`。
- 短信验证码仍需要人工完成。

### 5.6 图片与短语

#### 新建短语 `POST /api/phrases`

```json
{
  "name": "定制询价",
  "text": "您好，请确认单价、起订量、运费和工期。",
  "image": "鼠标垫参考图.png",
  "keyword": "鼠标垫",
  "tags": ["询价", "定制"]
}
```

文字和图片至少要有一个。

#### 修改短语 `PUT /api/phrases/{phrase_id}`

```json
{
  "name": "定制询价-高级版",
  "text": "请确认单价、起订量、运费、工期、次品率和保密协议。",
  "image": "鼠标垫参考图.png",
  "keyword": "鼠标垫",
  "tags": ["询价", "定制"],
  "enabled": true
}
```

所有字段均可选，但至少要传一个。

#### 绑定图片 `POST /api/library/images/bind`

```json
{
  "image_path": "鼠标垫参考图.png",
  "phrase_id": "phrase_001"
}
```

#### 上传图片 `POST /api/library/images/upload`

```bash
curl -X POST "http://127.0.0.1:6900/api/library/images/upload" \
  -H "Authorization: Bearer <JWT>" \
  -F "file=@C:\images\鼠标垫参考图.png"
```

支持 `.jpg`、`.jpeg`、`.png`、`.webp`、`.bmp`、`.gif`。

### 5.7 比价配置方案

#### `POST /api/pricing-templates`

```json
{
  "name": "小批量快速询价",
  "description": "适合 5 家商家、60 秒响应的场景",
  "search_mode": "image_keyword",
  "send_mode": "draft",
  "inquiry_count": 5,
  "slice_per_round": 2,
  "expected_price": 12.5,
  "expected_price_note": "含税单价",
  "max_followups": 5,
  "duration_sec": 1800,
  "reply_timeout_sec": 60
}
```

| 字段 | 必填 | 范围/默认 |
|---|---|---|
| `name` | 是 | 1–80 字符，不区分大小写唯一 |
| `description` | 否 | 最多 500 字符 |
| `search_mode` | 否 | `image_keyword` 或 `keyword`，默认 `image_keyword` |
| `send_mode` | 是 | `send`、`draft`、`dry` |
| `inquiry_count` | 是 | 0–500 |
| `slice_per_round` | 是 | 1–50 |
| `expected_price` | 否 | ≥ 0 |
| `expected_price_note` | 否 | 最多 500 字符 |
| `max_followups` | 否 | 0–5，默认 5 |
| `duration_sec` | 否 | 0–86400，默认 0 |
| `reply_timeout_sec` | 否 | 1–86400，默认 60 |

### 5.8 AI 解析与话术生成

#### 解析回复 `POST /api/ai/parse`

```json
{
  "reply_text": "1000件单价12.5元，不含运费，7天发货。",
  "inquiry": "请确认单价、起订量、运费和工期",
  "product": "定制鼠标垫",
  "context": "补充说明",
  "known": {
    "unit_price": "12.5"
  },
  "page_price": 15.0,
  "product_image": "鼠标垫参考图.png",
  "images": [],
  "utterances": [
    {
      "time": "2026-10-27 10:00:00",
      "text": "1000件单价12.5元，不含运费，7天发货。",
      "kind": "text"
    }
  ]
}
```

`reply_text` 必填。`utterances` 可选；不传时服务端会把 `reply_text` 包装成一条原话。

#### 生成追问 `POST /api/ai/compose`

```json
{
  "known": {
    "unit_price": 12.5,
    "moq": "1000件"
  },
  "missing": ["shipping", "lead_time"],
  "product": "定制鼠标垫",
  "order_moq": "1000件"
}
```

---

## 六、查询参数速查

### 6.1 任务与流程

| 接口 | 查询参数 |
|---|---|
| `GET /api/campaigns` | `limit`、`status`、`include_archived` |
| `GET /api/flows/runs` | `campaign_id`、`limit` |
| `POST /api/flows/monitor/start` | `interval_sec`、`refresh_min` |
| `POST /api/flows/refresh` | `wait_ms` |
| `POST /api/flows/sweep` | `conv_key`、`scroll`、`limit` |
| `POST /api/flows/tabs/enforce` | `keep_chat` |
| `GET /api/jobs` | `limit`、`status` |
| `POST /api/browser/chrome/start` | `force` |
| `POST /api/browser/chrome/stop` | `force` |
| `GET /api/browser/status` | `refresh` |
| `GET /api/browser/chrome-path` | `refresh` |
| `GET /api/data/chat` | `conv_key`、`limit`、`campaign_id` |
| `GET /api/data/chat/{conv_key}` | `limit`、`campaign_id` |
| `DELETE /api/library/images` | `path` |
| `GET /api/library/file` | `path` |

### 6.2 数据

| 接口 | 查询参数 |
|---|---|
| `GET /api/data/compare` | `campaign_id`、`product`、`from`、`to`、`only_priced`、`include_dropped`、`limit` |
| `GET /api/data/quotes` | `limit`、`campaign_id` |
| `GET /api/data/customers` | `keyword`、`limit`、`campaign_id`、`from`、`to` |
| `GET /api/data/messages` | `limit`、`offset`、`conv_key`、`direction`、`keyword` |
| `GET /api/data/offers` | `image_id`、`campaign_id`、`limit` |
| `GET /api/campaigns/{id}/report` | `product`、`date_from`、`date_to`、`only_priced` |
| `GET /api/data/export/{kind}.csv` | `campaign_id`、`product`、`from`、`to`、`mode`、`only_priced`、`include_dropped` |
| `GET /api/data/export/compare.xlsx` | `campaign_id`、`product`、`from`、`to`、`only_priced`、`include_dropped` |

CSV 导出的 `kind` 只支持 `compare`、`quotes`、`customers`。

### 6.3 比价表汇总字段

`GET /api/data/compare` 返回：

```json
{
  "items": [],
  "summary": {
    "total": 0,
    "quoted": 0,
    "not_matching": 0,
    "need_human": 0,
    "priced": 0,
    "min_price": null,
    "max_price": null,
    "avg_price": null,
    "meets_target": 0,
    "expected_price": null
  }
}
```

单行重要字段：

| 字段 | 说明 |
|---|---|
| `supplier_wangwang` / `offer_shop_name` | 供应商/店铺 |
| `page_price_num` | 页面价数字 |
| `unit_price_final` | 归一化后的真实单价 |
| `diff` | 真实单价减页面价 |
| `diff_pct` | 差额百分比 |
| `verdict` | 高于页面价、低于页面价、与页面价持平、不做此款等 |
| `meets_target` | 是否达到预期价格 |
| `is_dropped` | 是否“不做此款” |
| `is_need_human` | 是否需要人工联系 |
| `summary_fields` | 起订量、运费、工期、退款、次品率、保密协议等简洁表字段 |

---

## 七、DeepSeek 接入说明

### 7.1 本系统与 DeepSeek 的关系

本系统没有把 DeepSeek API Key 暴露给浏览器。调用链为：

```text
业务 API /api/ai/* 或自动采集作业
        → Node Bridge
        → https://api.deepseek.com/chat/completions
```

DeepSeek 负责：

- 将供应商回复解析为报价字段；
- 判断商家是否做目标产品；
- 生成下一次追问；
- 审核搜图结果的商品标题。

业务权限、预算上限、名单过滤、发送确认、审计和飞书推送仍由本系统负责。

### 7.2 当前模型配置

代码默认值：

| 配置 | 默认值 |
|---|---|
| Base URL | `https://api.deepseek.com` |
| Chat Completions | `https://api.deepseek.com/chat/completions` |
| 模型 | `deepseek-flash` |
| 请求头 | `Authorization: Bearer <DEEPSEEK_API_KEY>` |
| 默认 temperature | `0.2` |
| 默认 max_tokens | `2048` |
| 超时 | 60000 ms |
| 失败重试 | 自动重试一次 |
| 图片输入 | 默认开启，最多 2 张对方图片 |
| 单图上限 | 4 MiB |

模型和兼容地址可能随 DeepSeek 平台更新，以
[DeepSeek 官方文档](https://api-docs.deepseek.com/zh-cn/)为准。

### 7.3 Key 与模型配置优先级

配置来源：

1. 环境变量 `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`；
2. `tools/qianniu/ai-config.json`；
3. 兼容读取 `~/.codex/config.toml` 中的 bearer token。

推荐使用前两种方式。示例：

```env
DEEPSEEK_API_KEY=<your-key>
DEEPSEEK_MODEL=deepseek-flash
```

或：

```json
{
  "apiKey": "<your-key>",
  "model": "deepseek-flash",
  "baseUrl": "https://api.deepseek.com",
  "timeoutMs": 60000,
  "vision": true,
  "visionMaxImages": 2,
  "imageMaxBytes": 4194304
}
```

不要把 API Key 提交到 Git、前端代码或作业 payload。

### 7.4 底层兼容请求示例

```bash
curl -X POST "https://api.deepseek.com/chat/completions" \
  -H "Content-Type:application/json" \
  -H "Authorization: Bearer $DEEPSEEK_API_KEY" \
  -d '{
    "model": "deepseek-flash",
    "messages": [
      {"role": "system", "content": "你是采购报价解析器。"},
      {"role": "user", "content": "1000件单价12.5元，不含运费，7天发货。"}
    ],
    "temperature": 0.2,
    "max_tokens": 2048,
    "response_format": {"type": "json_object"}
  }'
```

业务开发应优先使用 `/api/ai/parse` 和 `/api/ai/compose`。这样可以直接复用本系统的
证据校验、知识库、多轮上下文、调用留痕和规则兜底。

---

## 八、Windows 宿主代理 API

宿主代理默认监听 `:7400`，不是浏览器业务 API。鉴权头：

```http
X-AIS-Agent-Token: <HOST_AGENT_TOKEN>
```

没有配置令牌时返回 `503`；令牌不一致返回 `401`。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 代理健康状态、平台、PID |
| GET | `/status` | Bridge、监听和 `im.db` 路径 |
| POST | `/rpc` | 转发一条 Node Bridge 命令 |
| POST | `/browser` | Chrome `status`、`start`、`stop`、`checkpath` |
| POST | `/monitor` | 常驻监听 `status`、`start`、`stop` |
| POST | `/portal/exchange` | 由宿主机访问内网门户换 SSO token |
| GET | `/db/snapshot` | 生成/下载稳定 `im.db` 快照，支持 ETag/304 |

### `/rpc`

```json
{
  "cmd": "bridge.commands",
  "args": {}
}
```

成功：

```json
{
  "ok": true,
  "data": {}
}
```

### `/browser`

```json
{
  "action": "start",
  "chrome_path": null,
  "force": false
}
```

### `/monitor`

```json
{
  "action": "start",
  "interval_ms": 15000,
  "refresh_min": 0
}
```

### `/portal/exchange`

```json
{
  "code": "<一次性SSO code>"
}
```

宿主代理接口只应对 Docker Desktop 或可信内网开放，不应直接暴露到公网。

---

## 九、前端接入示例

### 9.1 TypeScript 请求封装

```ts
type ApiError = { detail: string | Array<Record<string, unknown>> };

async function api<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(path, {
    ...init,
    credentials: "include",
    headers: {
      ...(init.body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
      ...init.headers,
    },
  });

  if (response.status === 401 && !path.startsWith("/api/auth/")) {
    location.href =
      "/api/auth/sso-redirect?path=" +
      encodeURIComponent(location.pathname + location.search);
    throw new Error("登录已过期");
  }

  if (!response.ok) {
    const error = (await response.json().catch(() => ({}))) as ApiError;
    throw new Error(
      typeof error.detail === "string"
        ? error.detail
        : `请求失败：HTTP ${response.status}`,
    );
  }

  return response.json() as Promise<T>;
}
```

Bearer Token 模式：

```ts
async function apiWithToken<T>(path: string, token: string): Promise<T> {
  const response = await fetch(path, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<T>;
}
```

### 9.2 提交并等待作业

```ts
async function waitForJob(jobId: string, timeoutMs = 30 * 60_000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    const job = await api<any>(`/api/jobs/${jobId}`);
    if (job.status === "done") return job.result;
    if (job.status === "failed") throw new Error(job.error || "作业失败");
    if (job.status === "canceled") throw new Error("作业已取消");
    await new Promise((resolve) => setTimeout(resolve, 3000));
  }
  throw new Error("等待作业超时");
}

const submitted = await api<{ job: { id: string } }>(
  "/api/campaigns/12/launch",
  {
    method: "POST",
    body: JSON.stringify({ limit: 5, yes: true }),
  },
);
const result = await waitForJob(submitted.job.id);
```

---

## 十、Python 调用示例

```python
import time
import httpx

BASE_URL = "http://127.0.0.1:6900"

with httpx.Client(base_url=BASE_URL, timeout=30) as client:
    login = client.post(
        "/api/auth/dev-login",
        json={"username": "admin", "password": "admin123"},
    )
    login.raise_for_status()
    token = login.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"

    submitted = client.post(
        "/api/campaigns/12/launch",
        json={"limit": 5, "yes": True},
    )
    submitted.raise_for_status()
    job_id = submitted.json()["job"]["id"]

    while True:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in {"done", "failed", "canceled"}:
            print(job)
            break
        time.sleep(3)
```

生产环境不应使用开发登录，应由门户签发 JWT，并在服务间调用时通过
`Authorization: Bearer` 传递。

---

## 十一、文档维护与验证

### 11.1 以 OpenAPI 为机器可读事实源

可浏览文档由 Markdown 自动生成：

```powershell
python tools\build_api_docs.py
```

生成结果：

- `docs/API开发文档.html`：可离线分享的单文件文档。
- `frontend/public/api-docs.html`：前端构建后随系统发布到 `/api-docs.html`。

```powershell
Invoke-RestMethod http://127.0.0.1:6900/openapi.json |
  ConvertTo-Json -Depth 100 |
  Set-Content -Encoding utf8 openapi.json
```

当新增或修改路由后，应至少验证：

1. 服务可启动，`/api/health` 返回 `200`；
2. `/openapi.json` 可生成，`/docs` 可打开；
3. 接口路径、方法、请求模型与本文表一致；
4. 鉴权、角色、错误码没有回归；
5. 写操作会进入审计；
6. 浏览器动作均通过串行队列。

### 11.2 当前文档边界

- 本文记录业务 API 和宿主代理 API，不逐个复制 `im.db` 的所有历史表字段。
- 可比价业务中 `summary_fields` 等字段会随业务规则演进；以实际响应和
  `backend/app/repo.py` 为准。
- DeepSeek 的模型名单、价格、限速和开放能力属于上游平台，不在本系统版本承诺范围内。
- 运行中的数据会变化，接口结构不会因为当前有多少任务或报价而改变。

---

## 附录 A：作业类型

通过 `/api/system/commands` 可实时读取当前注册的作业类型。当前主要类型包括：

```text
autoreply.run
browser.login
browser.open
campaign.advance
campaign.audit_replies
campaign.autocollect
campaign.collect
campaign.fullauto
campaign.fullauto.flow
campaign.launch
campaign.resend
flow.step
monitor.once
outreach.contact
page.refresh
scheduler.once
search.image
send.image
send.phrase
send.text
sweep.run
tabs.enforce
```

## 附录 B：主要配置项

| 环境变量 | 说明 |
|---|---|
| `APP_PORT` | 业务 API 与前端端口，默认 6900 |
| `JWT_SECRET` | 必须与企业门户一致 |
| `SSO_LOGIN_URL` | 门户登录页 |
| `SSO_CALLBACK_URL` | 本应用 SSO 回调，必须与门户注册应用同源 |
| `ALLOW_DEV_LOGIN` | 是否允许本地调试登录 |
| `REQUIRE_SEND_CONFIRM` | 真实发送是否必须 `confirm=true` |
| `SEND_MODE` | 默认发送模式 |
| `CDP_BASE` | Chrome 调试地址，默认 `http://127.0.0.1:6901` |
| `HOST_AGENT_URL` | 容器模式下的宿主代理地址 |
| `HOST_AGENT_TOKEN` | 宿主代理令牌 |
| `DEEPSEEK_API_KEY` | DeepSeek Key，优先于配置文件 |
| `DEEPSEEK_MODEL` | DeepSeek 模型，默认 `deepseek-flash` |
| `FEISHU_APP_ID` / `FEISHU_APP_SECRET` | 飞书应用机器人 |
| `FEISHU_CHAT_ID` | 默认飞书接收群 |
| `FEISHU_WEBHOOK_URL` | 飞书自定义机器人兜底 |

---

## 更新日志

### 2026-10-27 · v1.1

- 按 DeepSeek API Docs 的阅读结构增加快速阅读导航。
- 新增模型与配置、Token 用量与调用留痕、限速与隔离章节。
- 新增业务错误、运行环境错误和 DeepSeek 上游错误排查表。
- 对照运行中 OpenAPI 重新确认 112 个路径、123 个业务操作，无漏项。
- 新增可浏览的静态文档页，提供左侧分类、页内目录、搜索和明暗主题切换。

### 2026-10-27 · v1.0

- 首次整理完整业务 API、异步作业、宿主代理和 DeepSeek 接入说明。
- 收录 SSO、浏览器、任务、流程、作业、发送、搜图、数据、图片库和 AI 接口。
