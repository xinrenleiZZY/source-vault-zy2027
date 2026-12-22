# 汇挚鑫企业应用门户平台

`hzx-enterprise-portal-platform` 是面向企业内部的应用统一入口与平台治理系统，提供统一身份认证、RBAC、应用和虚拟机权限、审批、文件、审计、智能搜索及飞书机器人能力。

> **当前状态（2026-12-11）**：登录/IAM 和平台 V1 稳定底座已上线；正式数据库使用 `192.168.40.140:5432/portal`，PostgreSQL 16.16，Alembic `0037 (head)`；完成首轮门户性能治理，API 使用 2 个 Uvicorn worker。

当前主要能力：

- IAM 账号、租户成员、角色、权限、用户角色和审计。
- 角色级、用户级行数据范围，支持 allow/deny 和有效期。
- 第三方业务对象的薄对象授权与批量判断接口。
- RS256/JWKS、30 分钟 access、7 天 refresh 轮换、数据库会话权威。
- 应用和虚拟机资源管理、角色可见范围、VM 凭据 AES-256-GCM。
- 全局只读高管角色模板与稳定角色编码。
- Windows 宿主 Nginx → 容器 edge → API/Web 的入口链路，保留局域网真实 IP。
- 每日 PostgreSQL 全量备份与健康检查。
- 本地 `flow-svc`、`file-svc` 和独立开发数据库；后续迁移到 40.140。

> 本仓库为内部专有项目，详见 [LICENSE](LICENSE)。禁止未经授权复制、分发或用于外部产品。

## 关键文档

- [当前生产版本清单](VERSIONS.md)
- [当前实际架构](docs/architecture/current.md)
- [性能测试与复测方法](tests/performance/README.md)
- [2026-12-11 性能与目录治理实施摘要](docs/performance/20261211-implementation-summary.md)
- [ADR：统一鉴权与用户只读路径](docs/adr/0001-performance-auth-and-user-read-paths.md)
- [ADR：共享 Nginx 配置边界](docs/adr/0002-shared-nginx-ownership.md)
- [本地 flow/file 数据库备份与恢复](deploy/v1/portal-infra/backup/README.md)
- [IAM 一期运行手册](docs/iam-phase1-runbook.md)
- [平台数据库切换记录](docs/database-cutover-20261119.md)
- [平台 V1-A 上线记录](docs/platform-v1a-deployment-20261121.md)
- [V1-B 本地 flow/file 服务](docs/platform-v1b-local-services-20261122.md)
- [IAM 与门户资源授权统一方案](docs/iam-rbac-resource-authorization-migration.md)
- [DS 数据权限与对象授权接入指南](docs/59-DS数据权限与对象授权接入指南.md)
- [审批中心与组织加入实施方案](docs/60-审批中心与组织加入实施方案.md)
- [V1 部署说明](deploy/v1/README.md)

## 当前实际架构

```text
局域网浏览器
  → Windows 宿主 Nginx :80/:6680/:6690
  → portal-v1-edge :18080
  → portal-web / portal-api

portal-api
  → PostgreSQL 192.168.40.140:5432/portal
  → Redis portal-redis

本地 V1-B
  → portal-v1-local-db:6683
      ├── flow_db → portal-v1-flow
      └── file_db → portal-v1-file
```

平台 V1-A 设计目标是 8 个平台容器 + 既有 `xiaohui-bot`，正式 PostgreSQL 独立位于 40.140。MinIO 因当前 Docker registry mirror 不可用，尚未启动；`file-svc` 暂用本地持久化卷。

## 默认端口和服务

| 服务 | 默认地址 | 说明 |
| --- | --- | --- |
| 门户统一入口 | `http://<门户IP>:6690` / `http://<门户IP>` | Nginx 反向代理页面、API、静态资源和连接脚本下载 |
| 门户前端（内部） | `http://127.0.0.1:16680` | Next.js，由 Nginx 代理 |
| 门户 API | `http://<门户IP>:6681` | FastAPI，供外部集成直接调用；浏览器统一走同源 `/api` |
| PostgreSQL | `192.168.40.140:5432` | 正式门户数据库；旧本地 `6682` 仅保留回滚 |
| API 健康检查 | `http://<门户IP>:6690/api/health` | 返回 `{"status":"ok"}` |

## 已实现功能

- 用户名密码登录、JWT 认证、自助注册和当前用户信息查询。
- 用户管理、角色管理、最后一位管理员保护、密码修改和头像上传。
- 应用注册、分类、排序、启停、角色可见范围和三种打开方式：
  - `new_tab`：新标签页打开；
  - `self`：当前页打开；
  - `embedded`：门户内嵌 iframe 打开。
- 虚拟机信息管理、角色可见范围和 Windows RDP 一键连接。
- 仪表盘、应用列表、虚拟机列表、个人设置、用户管理、角色管理、应用管理和小汇搜索页面。
- 账号级通知：列表、未读统计、全部已读、单条已读和确认。
- JWT 单点登录：一次性 SSO code、code 换 token、站内回跳和外部应用回跳。
- 小汇聚合搜索：
  - 门户应用和虚拟机检索；
  - SQLite / PostgreSQL 外部数据源检索；
  - DeepSeek 意图识别、基于数据回答、通用回答和多轮追问；
  - 经营补货、库存、风险、利润、领星接口、图片上传和物流监控等工具；
  - DeepSeek Tool Calling 智能体链路；
  - NDJSON 流式输出。
- 飞书「小汇助手」长连接机器人：
  - 群聊 @ 机器人或私聊提问；
  - 多轮上下文；
  - 能力清单和答案卡片；
  - 卡片按钮跳转到门户搜索结果页。
- Docker Compose 编排、容器健康检查和持久化数据卷。

## 系统架构

```text
┌──────────────────────┐
│ 浏览器 / 外部系统     │
└──────┬───────────┬───┘
       │ 页面/API   │ 外部 API / JWT
       ▼           ▼
┌──────────────────────┐  ┌──────────────────┐
│ Nginx :6690 / :80    │  │ portal-api :6681 │
│ 同源 /api 反向代理    │  │ FastAPI 直接入口 │
└──────┬────────┬──────┘  └────────┬─────────┘
       │        └───────────────────┤
       ▼                            │
┌──────────────┐             ┌──────▼───────┐
│ portal-web   │             │ portal-api   │
│ :16680       │             │ :8000        │
└──────────────┘             └──────┬───────┘
                                     ├──▶ PostgreSQL 192.168.40.140:5432
                                     ├──▶ DeepSeek API
                                     ├──▶ yy021 经营分析 API
                                     ├──▶ 领星 API 服务站
                                     ├──▶ 图片上传 / 物流监控 API
                                     └──▶ SQLite / PostgreSQL 业务数据源

┌──────────────────────┐
│ 飞书「小汇助手」     │ ─── WebSocket 长连接
│ xiaohui-bot          │ ─── POST /api/search/agent ──▶ portal-api
└──────────────────────┘
```

当前构建显式把 `NEXT_PUBLIC_API_BASE_URL` 设为空，浏览器统一请求当前源站的 `/api/*`。Nginx 将 `/api/`、`/static/`、`/docs` 转发到 `portal-api`，其余请求转发到 `portal-web`，因此浏览器不再直连 `6681`。外部系统和机器人仍可按需直连 `portal-api`。

### 门户内部

- `portal-web` 负责页面渲染、主题切换、客户端守卫、侧边栏、应用卡片、RDP 连接和小汇交互。
- `portal-api` 负责用户、角色、应用、虚拟机、通知、JWT/SSO 和搜索工具。
- 正式数据库 `192.168.40.140:5432/portal` 保存门户用户、角色、资源、关联关系和通知。
- `portal-db` 仅保留旧本地数据和容器，作为切库回滚资产，不参与正常请求。
- `xiaohui-bot` 主动连接飞书开放平台，不需要公网回调地址。

### 外部数据源

小汇目前会把以下来源组合到搜索或智能体工具中：

- 门户自身 PostgreSQL 中的应用和虚拟机；
- 通过 `portal-api` 容器只读挂载的 SQLite 数据；
- 外部 PostgreSQL 只读查询；
- yy021 自动补货决策系统 HTTP API；
- 领星 API 服务站；
- 图片上传监控和物流追踪 HTTP API；
- DeepSeek OpenAI 兼容接口。

外部 SQLite/PostgreSQL 数据源清单目前定义在
[`portal/apps/api/app/routers/search.py`](portal/apps/api/app/routers/search.py) 的 `EXTERNAL_DBS` 和 `PG_DBS` 中。迁移服务器时必须同步检查代码中的路径、DSN 和
[`docker-compose.yml`](docker-compose.yml) 的只读数据卷。

## 技术栈

| 模块 | 技术 |
| --- | --- |
| 前端 | Next.js 15、React 19、TypeScript 5、Tailwind CSS 4、lucide-react |
| 后端 | Python 3.12、FastAPI 0.115、Pydantic、Uvicorn |
| 数据库 | PostgreSQL 16、SQLAlchemy 2 异步模式、asyncpg |
| 认证 | OAuth2 Bearer、RS256/JWKS、HttpOnly refresh、passlib/bcrypt |
| AI | DeepSeek OpenAI 兼容接口、Tool Calling |
| 飞书 | lark-oapi WebSocket 长连接 |
| 部署 | Docker Compose、多阶段前端镜像、容器健康检查 |

## 目录结构

```text
saas_jx_system/
├── portal/
│   └── apps/
│       ├── api/                FastAPI 后端
│       │   ├── app/
│       │   ├── main.py         应用入口、Alembic schema 检查
│       │   ├── migrations/     Alembic 0001-0037
│       │   ├── Dockerfile
│       │   └── requirements.txt
│       ├── web/                Next.js 前端
│       │   ├── src/
│       │   ├── next.config.ts  API / docs / static 反向代理
│       │   └── Dockerfile
│       └── bot/                飞书机器人网关
│           ├── main.py
│           ├── README.md
│           └── Dockerfile
├── examples/                   小汇外部调用示例
├── docker-compose.yml          四个服务的本地/服务器编排
├── .env.example                环境变量模板
├── JWT接入开发指南.md          外部应用 SSO 接入说明
├── 小汇智能体外部接入指南.md   智能体 HTTP 接入说明
├── 接入JWT方案任务列表_20260902_164904.md
└── 企业应用门户_项目方案.md    早期总体方案，部分内容可能与当前代码不同
```

## 当前权限模型

当前授权由三层组成：

1. **身份与租户**：用户通过 JWT 和数据库会话进入当前租户。
2. **功能权限**：权限点、角色、角色继承和接口权限校验。
3. **数据权限**：角色级/用户级行范围，以及第三方业务对象的显式
   allow/deny。

行范围支持：

```text
self / department / department_tree / custom / tenant / all
```

多角色范围取并集，用户 allow 扩大，用户 deny 收窄，deny 优先。精确
`resource_code` 规则优先于 `*` 默认规则；未配置的第三方资源默认仅本人。

门户负责计算和返回范围，不查询第三方数据库。第三方任务、单据等业务数据
仍由第三方在列表、详情、统计和导出接口中执行过滤。完整接入约定见
[DS 数据权限与对象授权接入指南](docs/59-DS数据权限与对象授权接入指南.md)。

## 快速部署

### 前置条件

- Docker Engine / Docker Desktop；
- Docker Compose v2；
- 至少开放 `6690`（或标准 `80`）；外部系统直连 API 时再开放 `6681`；
- 浏览器和外部应用能够访问 `.env` 中配置的 `PORTAL_HOST`。

### 1. 准备环境变量

PowerShell：

```powershell
Copy-Item .env.example .env
```

Linux / macOS：

```bash
cp .env.example .env
```

至少修改以下配置：

```dotenv
PORTAL_HOST=<服务器可访问IP或域名>
PORTAL_PUBLIC_BASE_URL=http://<服务器可访问IP或域名>:6690
DB_PASSWORD=<强随机密码>
JWT_SECRET=<至少32字节随机值>
IAM_INTERNAL_TOKEN=<服务间鉴权随机值>
SSO_ALLOWED_ORIGINS=<逗号分隔的受信外部应用 origin>
SSO_ALLOW_REGISTERED_APPS=true
```

内网应用已在门户应用注册表中时，无需逐个添加回调地址；系统按 origin 自动放行
`scheme + host + port`。`SSO_ALLOWED_ORIGINS` 只用于公网或注册表之外的例外。

生成 JWT 密钥：

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

不要把真实 `.env`、API Key、JWT 密钥或数据库密码提交到代码仓库。

### 2. 检查容器数据挂载

当前 Compose 将 Windows 路径 `E:/2026ZZY` 只读挂载到容器的 `/data/2026ZZY`：

```yaml
volumes:
  - E:/2026ZZY:/data/2026ZZY:ro
```

如果部署机器使用其他路径，必须先修改
[`docker-compose.yml`](docker-compose.yml)，否则部分 SQLite 数据源不可用。

### 3. 构建并启动

```bash
docker compose up -d --build
```

查看状态和日志：

```bash
docker compose ps
docker compose logs -f portal-api
docker compose logs -f portal-web
docker compose logs -f xiaohui-bot
```

Windows Nginx 配置模板位于 [`deploy/nginx/portal.conf`](deploy/nginx/portal.conf)。
确认 `nginx.conf` 的 `http {}` 中包含 `include portal.conf;` 后执行：

```powershell
& C:\nginx-1.31.3\nginx.exe -p C:\nginx-1.31.3\ -t
& C:\nginx-1.31.3\nginx.exe -p C:\nginx-1.31.3\ -s reload
```

访问：

- 门户：`http://<门户IP>:6690` 或 `http://<门户IP>`
- API 文档：`http://<门户IP>:6680/api-docs`
- 健康检查：`http://<门户IP>:6690/api/health`
- 直连 API（仅外部集成）：`http://<门户IP>:6681`

### 4. 数据库迁移与首次登录

```powershell
docker compose run --rm --no-deps portal-api alembic -c alembic.ini stamp 0001
docker compose run --rm --no-deps portal-api alembic -c alembic.ini upgrade head
docker compose run --rm --no-deps portal-api python -m app.iam.vm_migrate
```

存量库已 stamp 到 `0001`；空库应直接执行 `upgrade head`。系统不再创建默认管理员。确实没有有效管理员时，使用受控命令并在执行后立即清理环境变量：

```powershell
$env:BOOTSTRAP_ADMIN_PASSWORD = "<至少12位一次性强口令>"
docker compose run --rm --no-deps -e BOOTSTRAP_ADMIN_PASSWORD portal-api python -m app.iam.bootstrap
Remove-Item Env:BOOTSTRAP_ADMIN_PASSWORD
```

## 本地开发

### 后端

正式开发默认连接外部 PostgreSQL。只有需要回滚或本地容器演练时才启动旧数据库：

```bash
docker compose --profile legacy-db up -d portal-db
```

安装并启动 API：

```powershell
cd portal\apps\api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

$env:DATABASE_URL="postgresql+asyncpg://portal:<密码>@192.168.40.140:5432/portal"
$env:JWT_SECRET="<本地随机密钥>"
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Linux / macOS 激活虚拟环境：

```bash
source .venv/bin/activate
```

### 前端

```powershell
cd portal\apps\web
npm install --legacy-peer-deps

$env:NEXT_PUBLIC_API_BASE_URL="http://localhost:8000"
npm run dev
```

默认开发地址为 `http://localhost:3000`。

`NEXT_PUBLIC_*` 变量会在构建时写入浏览器 JavaScript。修改 API 地址后必须重新启动开发服务器或重新构建镜像，不能只重启已有静态构建。

### 飞书机器人

```powershell
cd portal\apps\bot
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

$env:FEISHU_APP_ID="cli_xxx"
$env:FEISHU_APP_SECRET="xxx"
$env:PORTAL_API_BASE="http://localhost:8000"
$env:PORTAL_USERNAME="xiaohui-bot"
$env:PORTAL_PASSWORD="<门户服务账号密码>"
python main.py
```

飞书后台还需开启机器人能力、消息事件长连接订阅和相应消息权限。详细步骤见
[`portal/apps/bot/README.md`](portal/apps/bot/README.md)。

## 核心环境变量

完整模板见 [`.env.example`](.env.example)。

### 门户与数据库

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `PORTAL_HOST` | 模板中为 `192.168.0.193` | 浏览器和外部应用访问门户时使用的主机地址，应改为实际 IP 或域名 |
| `PORTAL_WEB_PORT` | `6680` | Nginx 对外门户端口 |
| `PORTAL_WEB_CONTAINER_PORT` | `16680` | Docker 前端仅回环回源端口 |
| `PORTAL_API_PORT` | `6681` | API 宿主机端口 |
| `DB_HOST` | `192.168.40.140` | 正式 PostgreSQL 主机 |
| `DB_PORT` | `5432` | 正式 PostgreSQL 端口 |
| `DB_NAME` | `portal` | 正式数据库名 |
| `DB_USER` | `portal` | 正式数据库用户 |
| `PORTAL_DB_PORT` | `6682` | 旧本地 PostgreSQL 回滚端口 |
| `PORTAL_PUBLIC_BASE_URL` | 空 | JWT 中头像等资源的对外 API 前缀，末尾不加 `/` |
| `DB_PASSWORD` | 模板占位密码 | PostgreSQL 密码，生产必须修改 |
| `JWT_SECRET` | 模板占位值 | JWT HS256 共享密钥，生产必须使用随机强密钥 |
| `JWT_EXPIRE_MINUTES` | `480` | JWT 有效分钟数 |
| `DATABASE_URL` | Compose 自动注入 | 后端数据库连接串，通常无需手工配置 |

### 前端构建

| 变量 | 说明 |
| --- | --- |
| `NEXT_PUBLIC_API_HOST` | Docker 构建参数，浏览器直连 API 时使用的主机地址 |
| `NEXT_PUBLIC_API_PORT` | Docker 构建参数，浏览器直连 API 时使用的端口 |
| `NEXT_PUBLIC_API_BASE_URL` | 非空时浏览器直接使用该 API 地址；空值或同源时可走 Next.js rewrite |
| `API_BASE_URL` | Compose 中设置的服务端 API 内网地址 |

### DeepSeek 与搜索

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `LLM_API_BASE` | `https://api.deepseek.com/v1` | OpenAI 兼容接口地址 |
| `LLM_API_KEY` | 空 | DeepSeek API Key；为空时纯搜索仍可用，AI 回答不可用 |
| `LLM_MODEL` | `deepseek-chat` | 模型名称 |
| `LLM_TIMEOUT` | `60` | 回答生成超时，秒 |
| `LLM_ROUTE_TIMEOUT` | `20` | 意图判定超时，秒 |
| `LLM_HISTORY_MAX_TURNS` | `3` | 保留的历史对话轮数 |
| `SEARCH_STRONG_SCORE` | `2` | 检索结果强命中阈值 |

### 经营分析与领星

| 变量 | 说明 |
| --- | --- |
| `ANALYSIS_API_BASE` | yy021 经营利润分析接口地址 |
| `ANALYSIS_API_TOKEN` | 经营分析接口的 `X-API-Token` |
| `ANALYSIS_API_TIMEOUT` | 经营分析接口超时，秒 |
| `ANALYSIS_CACHE_TTL` | 经营分析结果缓存秒数 |
| `ANALYSIS_MAX_ASINS` | 单次查询最多 ASIN 数，默认 100 |
| `ANALYSIS_HTTP_METHOD` | 经营分析请求方法，默认 `GET` |
| `YY021_API_BASE` | yy021 通用业务工具地址；未设置时回退到 `ANALYSIS_API_BASE` |
| `YY021_API_TOKEN` | yy021 业务工具令牌；未设置时回退到 `ANALYSIS_API_TOKEN` |
| `YY021_TIMEOUT` | yy021 工具超时，秒 |
| `YY021_CACHE_TTL` | yy021 工具结果缓存秒数 |
| `YY021_MAX_CALLS` | 单次规划最多调用数 |
| `LX_PROXY_BASE` | 领星 API 服务站地址 |
| `LX_PROXY_USER_ID` | 领星服务站登录用户 |
| `LX_PROXY_PASSWORD` | 领星服务站密码 |
| `LX_PROXY_ACCOUNT` | 领星查询账号 |
| `LX_PROXY_TIMEOUT` | 领星请求超时，秒 |
| `LX_PROXY_CACHE_TTL` | 领星结果缓存秒数 |
| `LX_PROXY_CONCURRENCY` | 并发请求数 |
| `LX_PROFIT_BATCH_SIZE` | 批量利润查询单批 ASIN 数，默认 20 |
| `LINGXING_CATALOG_TTL` | 领星接口目录缓存秒数，默认 600 |

### 监控与飞书

| 变量 | 说明 |
| --- | --- |
| `IMAGE_MONITOR_API_BASE` | 图片上传监控 API |
| `LOGISTICS_API_BASE` | 物流追踪 API |
| `LOGISTICS_API_TOKEN` | 物流追踪 `X-API-Token` |
| `MONITOR_API_TIMEOUT` | 监控 API 超时，秒 |
| `MONITOR_CACHE_TTL` | 监控结果缓存秒数 |
| `FEISHU_APP_ID` | 飞书应用 App ID |
| `FEISHU_APP_SECRET` | 飞书应用 App Secret |
| `SMTP_HOST` | 忘记密码邮件 SMTP 主机，QQ 邮箱为 `smtp.qq.com` |
| `SMTP_PORT` | SMTP 端口，QQ 邮箱 SSL 推荐 `465` |
| `SMTP_USERNAME` | SMTP 登录邮箱 |
| `SMTP_PASSWORD` | SMTP 授权码，不是邮箱登录密码 |
| `SMTP_FROM_EMAIL` | 验证码邮件发件邮箱 |
| `FORGOT_PASSWORD_SECRET` | 验证码签名密钥；为空时回退到 `JWT_SECRET` |
| `FORGOT_PASSWORD_CODE_TTL_SECONDS` | 验证码有效期，默认 600 秒 |
| `FORGOT_PASSWORD_RESEND_SECONDS` | 同渠道重发间隔，默认 60 秒 |
| `BOT_PORTAL_USERNAME` | 机器人使用的门户服务账号 |
| `BOT_PORTAL_PASSWORD` | 机器人门户服务账号密码 |
| `PORTAL_AGENT_ENABLED` | 是否优先调用 `/api/search/agent`，默认 `true` |
| `PORTAL_PUBLIC_BASE` | 飞书卡片“在门户中打开”的浏览器地址 |
| `BOT_ALLOWED_CHAT_IDS` | 允许的飞书群 ID，逗号分隔；空表示不限 |
| `BOT_REQUIRE_MENTION` | 群聊是否必须 @ 机器人，默认 `true` |
| `BOT_MENTION_NAMES` | 机器人提及名称，逗号分隔 |
| `BOT_HISTORY_TURNS` | 飞书会话保留轮数 |
| `BOT_PORTAL_TIMEOUT` | 机器人调用门户的超时，秒，默认 180 |
| `BOT_LOG_LEVEL` / `LOG_LEVEL` | 机器人日志级别 |

## 认证与单点登录

### 门户本地登录

1. 浏览器调用 `POST /api/auth/login`。
2. API 校验 `iam_user.password_hash`、账号状态、成员关系和限流状态。
3. API 返回 RS256 access token，并写入 HttpOnly refresh 与 `portal_session` Cookie。
4. access token 只保存在浏览器内存；刷新页面时由 refresh cookie 重新获取。
5. 后续请求通过 `Authorization: Bearer <token>` 调用 API。
6. FastAPI 校验签名、`kid`、会话、租户、权限版本并重新计算权限。

JWT 当前字段：

```json
{
  "sub": "<username>",
  "user_id": 1,
  "uid": 31,
  "tid": 1,
  "pv": 3,
  "sid": "<session-id>",
  "jti": "<token-id>",
  "roles": ["admin", "user"],
  "avatar_url": "http://<门户IP>:6681/static/avatars/example.png",
  "exp": 1790000000
}
```

### 外部应用 SSO

外部应用通过一次性 code 换取 JWT：

```text
外部应用
  → 门户 /login?redirect=<外部应用回调地址>
  → 登录成功，得到 sso_code
  → 外部应用 /api/auth/sso/callback?code=...
  → 外部应用后端 POST /api/auth/sso-exchange
  → 得到 JWT，并写入外部应用自己的安全 Cookie
```

相关接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/auth/sso-authorize` | 已登录用户签发一次性 SSO code |
| `POST` | `/api/auth/sso-exchange` | 使用一次性 code 换取 JWT |

SSO code 当前：

- 有效期 60 秒；
- 只能使用一次；
- 保存在 API 进程内存中；
- 仅适合单 API 实例；多实例部署必须迁移到 Redis 或数据库。

完整的 Python、Node.js 和外部应用接入示例见
[`JWT接入开发指南.md`](JWT接入开发指南.md)。

## 小汇智能搜索与智能体

### 推荐调用方式

`POST /api/search/agent` 是完整智能体链路，适合网页、飞书和外部系统：

```http
POST /api/search/agent
Authorization: Bearer <JWT>
Content-Type: application/json

{
  "q": "B0FH2HJBYQ 现在要不要补货",
  "history": []
}
```

响应核心字段：

| 字段 | 说明 |
| --- | --- |
| `answer` | 最终中文回答 |
| `tool_results` | 便于页面或卡片展示的工具结果 |
| `trace` | 工具调用名称、参数和摘要 |
| `steps` | 智能体执行轮数 |
| `answer_mode` | 智能体链路固定为 `agent` |
| `error` | 工具或模型失败时的错误信息 |

智能体单轮最多执行 4 步，每步最多 8 个并行工具调用。详细协议和参数见
[`小汇智能体外部接入指南.md`](小汇智能体外部接入指南.md)。

### 搜索接口

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/api/search?q=` | 纯检索，不调用大模型 |
| `GET` | `/api/search/llm?q=&mode=` | 检索并一次性返回 AI 回答 |
| `POST` | `/api/search/llm/stream` | NDJSON 流式检索和回答 |
| `POST` | `/api/search/agent` | DeepSeek Tool Calling 智能体 |
| `GET` | `/api/search/capabilities` | 能力分类、示例问题、数据源状态 |

`/api/search/llm/stream` 每行一个 JSON 事件：

```json
{"type":"intent"}
{"type":"results"}
{"type":"delta","text":"..."}
{"type":"done","answer":"...","answer_mode":"portal"}
{"type":"error","message":"..."}
```

回答模式：

| 模式 | 含义 |
| --- | --- |
| `portal` | 内部数据强命中，主要依据门户数据回答 |
| `portal-partial` | 弱命中，数据为主并标注通用知识补充 |
| `portal-miss` | 内部数据未命中，说明后使用通用知识 |
| `general` | 通用问题，不依赖内部检索 |

### 智能体工具

| 工具 | 场景 |
| --- | --- |
| `search_portal` | 门户应用、虚拟机、IP 和内部系统入口 |
| `query_business` | 商品、补货、库存、日报、风险、成本、数据质量等 yy021 数据 |
| `query_profit` | ASIN 区间毛利润、毛利率和销量；支持批量与按月 |
| `search_lingxing_api` | 查询领星接口目录和参数 |
| `call_lingxing_api` | 按接口名调用领星服务站 |
| `query_monitor` | 图片上传和物流追踪 |

### 数据源状态

`GET /api/search/capabilities` 会返回门户库、已配置 SQLite/PostgreSQL、图片上传 API 和物流 API 的实时可达状态。不可用数据源通常会被跳过，不影响其他来源。

## 飞书小汇助手

飞书机器人使用 WebSocket 长连接连接飞书开放平台，不要求门户暴露公网回调地址。

启动条件：

- `FEISHU_APP_ID` 和 `FEISHU_APP_SECRET` 已配置；
- 飞书应用已开启机器人能力；
- 已订阅 `im.message.receive_v1` 并选择长连接方式；
- `BOT_PORTAL_USERNAME` / `BOT_PORTAL_PASSWORD` 可登录门户；
- 机器人容器能够访问 `portal-api`。

行为：

- 私聊直接响应；
- 群聊默认只在 @ 机器人时响应；
- 发送“新对话”“清空对话”或 `/reset` 清空该用户在该聊天中的上下文；
- 发送“帮助”“能力清单”等返回能力卡片；
- 查询耗时操作在后台线程中执行，避免飞书事件回调超时。

当前机器人使用统一门户服务账号查询，**不是按飞书用户身份做权限隔离**。群内所有成员也都能看到机器人卡片内容，因此不应在公共群中查询敏感数据。

## API 总览

完整请求/响应模型以运行中的 OpenAPI 为准：

- 可浏览门户文档：`/api-docs`
- Swagger UI：`/api/docs`
- ReDoc：`/api/redoc`
- OpenAPI JSON：`/api/openapi.json`

### 系统与认证

| 方法 | 路径 | 鉴权 | 功能 |
| --- | --- | --- | --- |
| `GET` | `/api/health` | 公开 | 健康检查 |
| `GET` | `/api/auth/check-username` | 公开 | 注册前检查用户名 |
| `POST` | `/api/auth/register` | 默认开放 | 设置 `ALLOW_SELF_REGISTRATION=false` 可关闭 |
| `POST` | `/api/auth/login` | 公开 | 登录；带 `redirect` 时生成 SSO code |
| `POST` | `/api/auth/sso-authorize` | 登录 | 生成一次性 SSO code |
| `POST` | `/api/auth/sso-exchange` | code | code 换 JWT |
| `POST` | `/api/auth/logout` | 公开 | 吊销 refresh/session 并清理 Cookie |
| `POST` | `/api/v1/iam/auth/logout` | Cookie | 退出当前门户会话并清理 Cookie |
| `POST` | `/api/v1/iam/auth/logout-all` | 登录 | 注销该用户全部门户会话 |
| `GET` | `/api/auth/me` | 登录 | 当前用户和角色 |
| `POST` | `/api/auth/change-password` | 登录 | 修改密码并吊销全部会话 |
| `POST` | `/api/auth/forgot-password/channels` | 公开 | 查询账号已绑定的邮箱/飞书找回渠道 |
| `POST` | `/api/auth/forgot-password/send-code` | 公开 | 向邮箱或飞书发送 6 位验证码 |
| `POST` | `/api/auth/forgot-password/reset` | 公开 | 验证码校验通过后重置密码并吊销全部会话 |
| `POST` | `/api/auth/avatar` | 登录 | 上传头像，限制 2 MB |

### 用户与角色

| 方法 | 路径 | 权限 | 功能 |
| --- | --- | --- | --- |
| `GET` | `/api/users` | `admin` | 用户分页和关键字搜索 |
| `POST` | `/api/users` | `admin` | 创建用户 |
| `PUT` | `/api/users/{id}` | `admin` | 修改用户 |
| `PUT` | `/api/users/{id}/roles` | `admin` | 设置用户角色 |
| `DELETE` | `/api/users/{id}` | `admin` | 删除用户 |
| `GET` | `/api/roles` | `admin` / `gm` | 角色列表 |
| `POST` | `/api/roles` | `admin` | 创建角色 |
| `PUT` | `/api/roles/{id}` | `admin` | 修改角色 |
| `DELETE` | `/api/roles/{id}` | `admin` | 删除非系统角色 |

### 应用与虚拟机

| 方法 | 路径 | 权限 | 功能 |
| --- | --- | --- | --- |
| `GET` | `/api/apps` | 登录 | 当前用户可见的应用 |
| `GET` | `/api/apps/all` | `admin` / `gm` | 全部应用，含禁用 |
| `POST` | `/api/apps` | `admin` / `gm` | 创建应用 |
| `PUT` | `/api/apps/{id}` | `admin` / `gm` | 修改应用 |
| `PUT` | `/api/apps/{id}/roles` | `admin` / `gm` | 设置可见角色 |
| `DELETE` | `/api/apps/{id}` | `admin` / `gm` | 删除应用 |
| `GET` | `/api/vms` | 登录 | 当前用户可见的虚拟机 |
| `GET` | `/api/vms/all` | `admin` / `gm` | 全部虚拟机 |
| `POST` | `/api/vms` | `admin` / `gm` | 创建虚拟机 |
| `PUT` | `/api/vms/{id}` | `admin` / `gm` | 修改虚拟机 |
| `PUT` | `/api/vms/{id}/roles` | `admin` / `gm` | 设置可见角色 |
| `DELETE` | `/api/vms/{id}` | `admin` / `gm` | 删除虚拟机 |

### 搜索与通知

| 方法 | 路径 | 权限 | 功能 |
| --- | --- | --- | --- |
| `GET` | `/api/search` | 登录 | 聚合搜索 |
| `GET` | `/api/search/llm` | 登录 | 一次性 AI 问答 |
| `POST` | `/api/search/llm/stream` | 登录 | 流式问答 |
| `POST` | `/api/search/agent` | 登录 | 智能体问答 |
| `GET` | `/api/search/capabilities` | 登录 | 能力清单 |
| `GET` | `/api/notifications` | 登录 | 当前账号通知 |
| `POST` | `/api/notifications/upsert` | 登录 | 写入或更新当前账号通知 |
| `POST` | `/api/notifications/read-all` | 登录 | 全部标记为已读 |
| `POST` | `/api/notifications/{id}/read` | 登录 | 单条已读/未读 |
| `POST` | `/api/notifications/{id}/acknowledge` | 登录 | 确认通知 |

## 数据模型

当前主要表：

```text
users
  用户账号、密码哈希、启用状态和资料

roles
  全局角色字典，包含 admin / gm / user 和自定义角色

user_roles
  用户与角色多对多

apps
  门户外部应用，包含 URL、图标、分类、打开方式、排序和启停

app_roles
  应用与可见角色多对多

vms
  虚拟机名称、IP、端口、连接账号、描述和启停

vm_roles
  虚拟机与可见角色多对多

notifications
  以 username 为账号键的通知、已读和确认状态
```

后端启动时只检查 `iam_user` 是否存在，不再调用 `Base.metadata.create_all()`。结构升级统一执行 Alembic；管理员由存量迁移或受控 bootstrap 命令创建。

## 部署与运维

### 查看服务状态

```bash
docker compose ps
docker compose logs --tail=200 portal-api
```

### 重建服务

后端代码或后端环境变量：

```bash
docker compose up -d --build portal-api
```

前端代码、`NEXT_PUBLIC_*` 或构建参数：

```bash
docker compose up -d --build portal-web
```

全部服务：

```bash
docker compose up -d --build
```

### 持久化卷

| 卷 | 内容 |
| --- | --- |
| `portal_pgdata` | 旧本地 PostgreSQL 回滚数据目录；正式库不在这里 |
| `portal_static` | 门户静态文件，包括上传的头像 |

停止容器不会删除卷。需要保留数据时，不建议执行 `docker compose down -v`。

### 数据库备份

```bash
pg_dump -h 192.168.40.140 -p 5432 -U portal -d portal -Fc -f backups/portal_YYYYMMDD.dump
pg_restore -l backups/portal_YYYYMMDD.dump
```

正式备份必须直接连接 `192.168.40.140:5432`。旧 `docker exec portal-db pg_dump` 只备份本地回滚库，不能再作为正式备份。
建议同时备份 `portal_static` 卷和 `.env` 中的非秘密配置。密钥应单独保存在密钥管理系统中。

### 配置校验

```bash
docker compose config
```

### 日志

```text
docker compose logs -f portal-api
docker compose logs -f portal-web
docker compose logs -f xiaohui-bot
```

不要在生产日志中输出完整 JWT、SSO code、DeepSeek Key、数据库密码或飞书 App Secret。

## 验证与测试

### 基础检查

```bash
python -m compileall portal/apps/api/app portal/apps/api/main.py portal/apps/bot/main.py
cd portal\apps\web
npm run type-check
npm run build
```

### 后端测试

仓库包含 `portal/apps/api/test_*.py`，多数测试使用 pytest 风格。测试依赖通常需要单独安装：

```bash
cd portal\apps\api
pip install pytest
python -m pytest -q
```

部分测试会访问外部经营分析、领星、监控接口或真实数据路径，运行前应先阅读对应测试文件的配置和前置条件。

### 部署后检查

```bash
curl http://<门户IP>:6681/api/health
```

登录后依次验证：

1. `/api/auth/me` 返回当前角色；
2. 普通用户只能看到角色匹配的应用和虚拟机；
3. 管理员可进入用户、角色、应用和虚拟机管理页；
4. 小汇纯搜索无需 LLM Key 也能返回门户结果；
5. 配置 LLM Key 后，`/api/search/agent` 能返回答案和工具轨迹；
6. 飞书机器人能收到消息并回传卡片；
7. SSO code 只能使用一次且 60 秒后失效。

## 安全注意事项

以下事项在生产环境上线前必须逐项处理：

1. 修改管理员密码、数据库密码和 `JWT_SECRET`，并妥善保存 RS256 私钥。
2. 不要把 `.env`、API Key、飞书 Secret 或领星密码提交到 Git。
3. 门户只暴露在内网或 VPN；公网访问必须使用 HTTPS 反向代理。
4. access token 已改为内存存储，refresh 和 `portal_session` 为 HttpOnly Cookie。
5. SSO redirect 已增加 `SSO_ALLOWED_ORIGINS` 服务端白名单；未配置的外部应用会被拒绝。
6. 新 token 使用 RS256 和 JWKS；HS256 仅保留过渡期旧 token 验签。
7. 一次性 SSO code 存在 API 进程内存中，不支持多副本无状态部署。
8. 外部应用只验 JWT 时会使用角色快照；角色或账号变更后，最长可能滞后到 Token 过期。
9. 飞书机器人当前共享一个门户服务账号，飞书用户之间没有独立权限隔离。
10. 虚拟机连接密码目前由接口返回并可供 RDP 脚本使用，不应当作为长期公开凭据；生产建议迁移到密钥托管或短期启动票据。
11. 搜索链路可能返回虚拟机账号和业务数据库内容；多租户改造前必须增加数据源级权限过滤。
12. CORS 已改为显式来源白名单，生产需配置实际门户域名。
13. 结构升级由 Alembic 管理；升级前仍必须执行数据库备份。

## 后续演进建议

建议按以下顺序从当前全局 RBAC 演进为集团多公司模型：

1. 新增租户、租户成员关系和组织部门树。
2. 保持角色为全局能力模板，新增权限点、角色权限和带数据范围的角色授权。
3. 所有租户业务表增加非空 `tenant_id`，统一通过“当前用户 + 当前租户 + 角色 + 数据范围”过滤。
4. 先改后端授权与数据查询，再接前端租户切换、菜单权限和按钮权限。
5. 对小汇、AI 工具、缓存、导出和外部数据源执行同样的租户与数据范围过滤。
6. 引入数据库迁移、审计日志和 PostgreSQL RLS 作为纵深防御。
7. 完成 SSO 回调白名单、JWT 会话撤销、飞书按人授权和多实例认证存储。

## 相关文档

| 文档 | 用途 |
| --- | --- |
| [`JWT接入开发指南.md`](JWT接入开发指南.md) | 外部应用 SSO、JWT 验签、Python/Node.js 示例 |
| [`docs/第三方系统接入与权限点导入指南.md`](docs/第三方系统接入与权限点导入指南.md) | 第三方权限清单格式、门户导入、角色分配与权限接口联调 |
| [`docs/iam-security-hardening-20261124.md`](docs/iam-security-hardening-20261124.md) | flow-svc 令牌、HTTPS、RLS、权限缓存与组织数据范围实施说明 |
| [`接入JWT方案任务列表_20260902_164904.md`](接入JWT方案任务列表_20260902_164904.md) | SSO、飞书身份绑定和安全待办 |
| [`小汇智能体外部接入指南.md`](小汇智能体外部接入指南.md) | `/api/search/agent` 接入、工具和错误处理 |
| [`API查询版-AI机器人.md`](API查询版-AI机器人.md) | 上游业务查询接口说明 |
| [`portal/apps/bot/README.md`](portal/apps/bot/README.md) | 飞书机器人配置与部署 |
| [`企业应用门户_项目方案.md`](企业应用门户_项目方案.md) | 早期总体设计；与当前实现冲突时以代码和本 README 为准 |
| `http://<门户IP>:6680/api-docs` | 门户内置的实时 API 文档页 |
| `http://<门户IP>:6681/api/docs` | 当前代码生成的 Swagger UI |
| `http://<门户IP>:6681/api/openapi.json` | OpenAPI 3.1 契约 |

---

文档校准日期：2026-11-08。若代码与文档不一致，以当前分支代码、数据库模型和 OpenAPI 定义为准。
