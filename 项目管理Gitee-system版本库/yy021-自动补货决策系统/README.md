# AutoReplenishment · 自动补货决策系统

[![CI](https://github.com/xinrenleiZZY/AutoReplenishment/actions/workflows/ci.yml/badge.svg)](https://github.com/xinrenleiZZY/AutoReplenishment/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-Apache--2.0-blue.svg)

基于 **FastAPI + Next.js + PostgreSQL** 构建的跨境电商自动补货决策平台。系统聚合领星 ERP、物流、销量、库存、广告与成本数据，通过规则引擎、销量预测和 AI 辅助评估，输出可解释、可追溯、可调整的采购建议。

> 当前定位是**补货决策支持系统**：生成采购建议、批次规划和运营日报，不直接创建采购订单。

## 目录

- [项目简介](#项目简介)
- [核心能力](#核心能力)
- [系统架构](#系统架构)
- [技术栈](#技术栈)
- [快速开始](#快速开始)
- [环境变量](#环境变量)
- [本地开发](#本地开发)
- [核心业务流程](#核心业务流程)
- [项目结构](#项目结构)
- [API 与页面](#api-与页面)
- [测试与质量门禁](#测试与质量门禁)
- [部署与发布](#部署与发布)
- [安全与数据保护](#安全与数据保护)
- [项目文档](#项目文档)
- [贡献指南](#贡献指南)
- [许可证](#许可证)

## 项目简介

跨境电商补货通常同时受销量趋势、节日与季节窗口、采购工期、运输时效、在途库存、利润和广告表现影响。人工判断容易产生口径不一致、上下文缺失和重复计算。

AutoReplenishment 将这些因素整理为统一的数据与规则链路：

- 自动同步产品、销量、库存、采购、广告和物流数据。
- 每个领星接口使用独立周期和独立服务站账号运行；数据库提交后防抖合并变更并增量刷新基础数据。
- 按产品生命周期、等级和计算频率生成补货任务。
- 结合节日窗口、季节类销售时间轴和运输方式判断采购触发时间。
- 计算销量预测、库存覆盖、建议采购量与分批方案。
- 使用规则评分与 AI 评估辅助裁决，并保留每一步计算依据。
- 将结果输出到运营工作台、数据大屏和飞书日报。

当前业务版本：`V1.11.26`，版本号以 `app/config.py` 和 Git tag 为准。

## 核心能力

| 模块 | 能力 |
| --- | --- |
| 数据接入 | 领星 ERP 产品、采购、销量、库存、标签、箱规、利润与广告活动数据；物流实时到货数据 |
| 产品识别 | 新品/老品与生命周期识别，S/A/B/C/D 分级，节日和季节类匹配 |
| 时间轴 | 普通节日窗口、季节类销售区间、最晚采购日、三种运输方式与淡旺季时效 |
| 销量预测 | 历史销量、同比环比、趋势、季节曲线、老品与新品差异化预测 |
| 库存分析 | 可用库存、在途库存、库存覆盖天数、补货周期与健康度 |
| 决策引擎 | 采购触发、规则建议量、箱规取整、批次规划和多因素评分 |
| AI 辅助 | 采购综合评估、落库后异步复评、自适应分批、语义分类与结果缓存 |
| 风控与门禁 | 数据新鲜度校验、数据闸门、熔断、硬规则拦截、一致性互证 |
| 运维能力 | 独立调度服务、任务持久化、幂等执行、孤儿任务恢复、告警与审计 |
| 运营交付 | 可视化工作台、日报大屏、飞书通知、异步 CSV 导出中心和帮助文档 |

## 系统架构

```mermaid
flowchart LR
    LX["领星 ERP / 物流 / 广告"] --> SYNC["同步与清洗"]
    SCHED["Scheduler\nAPScheduler"] --> SYNC
    SYNC --> DB[(PostgreSQL)]
    DB --> CALC["补货计算引擎"]
    CALC --> RULE["规则与多因素评分"]
    CALC --> AI["DeepSeek AI 辅助评估"]
    RULE --> RESULT["采购建议 / 批次 / 溯源"]
    AI --> RESULT
    RESULT --> WEB["Next.js 运营工作台"]
    RESULT --> REPORT["飞书日报 / 大屏"]
    RESULT --> EXPORT["异步导出中心"]
```

前后端通过 Next.js 服务端代理访问 API。API 与调度器使用同一后端镜像，但作为独立进程运行，避免 API 重启影响定时任务。

## 技术栈

| 层级 | 技术 |
| --- | --- |
| 后端 | Python 3.12、FastAPI、Uvicorn、Pydantic 2 |
| 数据访问 | SQLAlchemy 2 Async、asyncpg、Alembic |
| 数据库 | PostgreSQL 15 |
| 数据处理 | pandas、NumPy、openpyxl、Matplotlib |
| 调度任务 | APScheduler、持久化任务记录与启动巡检 |
| 外部集成 | 领星开放 API/服务站、DeepSeek、飞书、物流实时库、Playwright CDP |
| 前端 | Next.js 15、React 19、TypeScript、Tailwind CSS 4 |
| 部署 | Docker、Docker Compose、PowerShell 发布/回滚脚本 |
| 质量保障 | pytest、pytest-asyncio、Ruff、TypeScript、GitHub Actions |

## 快速开始

### 环境要求

- Python 3.12（建议与 Docker 镜像和 CI 保持一致）
- Node.js 20+（前端镜像使用 Node.js 24）
- PostgreSQL 15+
- Docker Desktop / Docker Engine + Docker Compose v2

### 方式一：Docker Compose（推荐）

1. 准备数据库。当前 `docker-compose.yml` **不包含数据库服务**，默认复用端口 `5433` 上的 PostgreSQL：

   ```powershell
   docker run -d --name auto_replenish_db `
     -e POSTGRES_PASSWORD=postgres `
     -e POSTGRES_DB=auto_replenishment `
     -p 5433:5432 `
     -v auto_replenish_pgdata:/var/lib/postgresql/data `
     postgres:15-alpine
   ```

   已有 PostgreSQL 时可跳过此步。当前 Compose 在 `docker-compose.yml` 中将容器数据库地址固定为 `host.docker.internal:5433`；使用其他地址时需同步修改 Compose 的 `DATABASE_URL`。

2. 创建并编辑环境文件：

   ```powershell
   Copy-Item .env.example .env
   ```

3. 准备不会进入 Git 的构建资产：

   - `.mcp.json`：当前 API Dockerfile 会在构建时复制该文件。
   - `ms-playwright/`：日报大屏截图所需的浏览器二进制，当前 Dockerfile 从构建上下文复制。
   - `.env`：数据库及外部服务凭据。

4. 构建镜像并执行数据库迁移：

   ```powershell
   docker compose build
   docker compose run --rm api alembic upgrade head
   ```

5. 启动服务：

   ```powershell
   docker compose up -d
   docker compose ps
   ```

6. 访问服务：

   | 服务 | 地址 |
   | --- | --- |
   | Web 工作台 | http://127.0.0.1:9100 |
   | API 健康检查 | http://127.0.0.1:9101/health |
   | Swagger API 文档 | http://127.0.0.1:9101/docs |
   | OpenAPI Schema | http://127.0.0.1:9101/openapi.json |

   > Windows Docker Desktop 部署时，Compose 将 `web` 仅发布到
   > `127.0.0.1:9102`，对外 `9100` 由宿主机反向代理监听。原因是 Docker
   > Desktop 端口映射会把客户端来源改写为 Docker 网关 `172.22.0.1`。
   > 首次部署或迁移后执行（管理员 PowerShell）：
   >
   > ```powershell
   > .\scripts\install_host_reverse_proxy.ps1
   > ```
   >
   > 该脚本注册开机计划任务 `YY021_HostReverseProxy_9100`，以 `LOCAL SERVICE`
   > 运行代理，并把真实 TCP 对端 IP 写入 `X-Forwarded-For`。卸载使用
   > `.\scripts\install_host_reverse_proxy.ps1 -Uninstall`。

### 方式二：本地开发

后端：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
alembic upgrade head
uvicorn api.main:app --reload --host 0.0.0.0 --port 8001
```

独立调度器：

```powershell
python -m app.scheduler_service
```

前端：

```powershell
Set-Location web
npm ci
Copy-Item .env.example .env.local
npm run dev
```

开发模式下前端运行在 `http://127.0.0.1:9100`，并将 `/api/*` 代理到 API 服务。

## 环境变量

完整模板见 [.env.example](.env.example)。常用变量如下：

| 变量 | 必需 | 说明 |
| --- | :---: | --- |
| `DATABASE_URL` | 是 | PostgreSQL 异步连接串，必须使用 `postgresql+asyncpg://` |
| `API_AUTH_TOKEN` | 建议 | API 访问令牌；配置后请求需携带 `X-API-Token` |
| `JWT_SECRET` | 内部服务 | 仅用于本系统内部 HS256 服务身份令牌，不用于验证门户用户 JWT |
| `PORTAL_PUBLIC_BASE_URL` | 是 | 门户浏览器入口，当前为 `http://192.168.40.194:6690` |
| `PORTAL_API_BASE_URL` / `SSO_LOGIN_URL` | 是 | 门户 API 与统一登录页地址 |
| `SSO_CALLBACK_URL` | 是 | 本系统浏览器入口对应的 SSO 回调地址 |
| `LX_APP_KEY` / `LX_APP_SECRET` / `LX_COMPANY_ID` | 数据同步 | 领星开放 API 凭据 |
| `LX_STATION_P1_*` … `LX_STATION_P7_*` + `LX_SYNC_STATION_*` | 推荐 | 7 个独立服务站档案与 14 个同步请求路由；完整列表见 [同步接口变量列表](同步接口变量列表.md) |
| `SYNC_DISPATCH_SECONDS` / `SYNC_REFRESH_DEBOUNCE_SECONDS` | 可选 | 独立同步调度扫描间隔与变更合并防抖时间 |
| `DEEPSEEK_API_KEY` | AI 功能 | DeepSeek API 凭据；缺失时 AI 相关功能不可用 |
| `FEISHU_APP_ID` / `FEISHU_APP_SECRET` / `FEISHU_CHAT_ID` | 可选 | 飞书应用机器人日报推送 |
| `FEISHU_WEBHOOK_URL` | 可选 | 飞书自定义机器人备用通道 |
| `PORTAL_JWKS_URL` | 是 | 门户 RS256 公钥地址，当前由 `:6681` API 提供 |
| `PORTAL_JWT_ISSUER` / `PORTAL_JWT_AUDIENCE` | 是 | 当前均为 `portal`，启用强校验 |
| `PORTAL_IAM_PERMISSIONS_ENABLED` | 是 | 开启后页面和功能权限以门户 `aiar:*` 权限点为准 |
| `LOGISTICS_API_URL` / `LOGISTICS_API_TOKEN` | 可选 | 实时库到货数据及按品名匹配的采购成本表；采购成本无匹配或接口不可用时保留 ERP `cg_price` |
| `CALC_FREQUENCIES` | 可选 | 产品等级计算频率，如 `S:1,A:3,B:5,C:7,D:14` |
| `RUN_SCHEDULER_IN_API` | 可选 | Compose 默认 `false`，由独立 scheduler 服务运行定时任务 |
| `EXPORT_DIR` / `EXPORT_JOB_RETENTION_DAYS` | 可选 | 导出文件目录与保留天数 |

生产环境必须替换所有示例凭据，并通过 `ENV_FILE` 选择环境文件：

```powershell
$env:ENV_FILE = "env/.env.staging"
docker compose up -d
```

部分业务参数还可在系统中持久化，并在应用启动时覆盖环境默认值；此类参数会在参数变更审计中记录。

## 核心业务流程

一次补货计算会经历以下主要阶段：

1. **基础校验**：检查产品、销量、库存和成本数据是否满足计算条件。
2. **产品识别**：判断新品/老品、生命周期、等级、节日或季节属性。
3. **销售时间轴**：计算销售阶段、采购窗口、最晚采购日与推荐运输方式。
4. **销量与库存**：分析历史销量和趋势，预测未来需求，计算库存覆盖与在途到货。
5. **规则决策**：判断采购触发、建议数量、箱规取整和分批计划。
6. **评分与 AI**：执行多因素评分、AI 综合评估、三裁判仲裁和落库后异步复评。
7. **结果交付**：写入计算结果和每一步溯源，推送工作台、日报大屏与飞书。

系统保留每一步的计算输入、判定依据和中间结果，便于运营人员解释“为什么需要采购”以及“为什么建议这个数量”。

## 项目结构

```text
.
├── app/
│   ├── api/v1/          # REST API 路由
│   ├── integrations/    # 飞书等外部系统客户端
│   ├── models/          # SQLAlchemy 数据模型
│   ├── schemas/         # Pydantic 请求/响应模型
│   ├── services/        # 数据、预测、计算、AI 与运维服务
│   │   └── calc/        # 补货计算主流程及各计算域
│   └── tasks/           # 调度任务与每日同步编排
├── api/                 # API 容器入口与 Dockerfile
├── alembic/versions/    # 数据库迁移
├── browser_api/         # 浏览器 CDP 与登录态刷新
├── scraper/             # 领星数据采集适配器
├── scripts/             # 数据同步、发布、回滚与数据修复脚本
├── tests/               # 单元测试与集成测试
├── web/                 # Next.js 前端工作台
├── docs/                # 系统、数据字段和发布文档
├── p_id/                # 持久化同步数据（大部分业务数据不入 Git）
├── exports/             # 导出中心生成文件（不入 Git）
├── docker-compose.yml
├── requirements.txt
└── pyproject.toml
```

## API 与页面

API 统一使用 `/api/v1` 前缀，覆盖以下领域：

- 产品、销量、库存、成本与供应商数据
- 补货计算、结果查询、历史版本与步骤溯源
- 节日日历、分类工期、季节时间轴与语义分类
- 同步任务、调度任务、运行状态与运维告警
- 同步页支持全部接口周期配置、自动循环一键启停、08:00–21:00 运行窗口及 P1–P21 全档案并发自检
- AI 评估、飞书日报和运营反馈
- 导出工单、CSV 下载与导出清理

启用 `API_AUTH_TOKEN` 后，后端直连请求需在请求头中携带：

```http
X-API-Token: <your-token>
```

系统同时接入企业门户 JWT 单点登录。浏览器首次访问会将用户带到门户 `:6690` 统一登录页，
登录后通过一次性 SSO code 换取 JWT，经 JWKS 完成 RS256 验签，并写入本系统域下的 `HttpOnly` Cookie。
所有 `/api/v1/*` 业务接口都要求有效门户 JWT（`app-info` 与健康检查除外）。
因此直连 `9101` 时必须同时携带门户 JWT 和 `X-API-Token`；通过 `9100` 的
`/api/*` 同源代理访问时，前端中间件会自动注入 `X-API-Token`，外部用户或机器人
只需携带 `Authorization: Bearer <门户JWT>`。
系统准入范围与门户“自动补货决策系统”应用卡片的可见角色保持一致：
`admin`、`gm`、`运营`。账号至少拥有其中一个角色时可进入本系统，具体页面和操作再由
本系统的身份模板与账号权限决定；其他门户账号即使直接输入 URL 或调用接口，也会返回无权限。

权限判断以门户用户管理和应用可见范围为最终依据：

- 每次进入页面都会重新经过门户授权，门户已切换为其他账号时，本系统会同步切换到新账号。
- 业务请求每 15 秒最多重新读取一次门户当前用户、启用状态、角色和应用可见范围。
- 系统每 300 秒在后台刷新当前用户；从其他标签页返回及页面内操作不会自动跳转门户。
- 业务接口实时读取门户账号状态和应用可见性，15 秒缓存内的正常核对不会触发页面刷新。
- 如需立即同步门户当前登录账号，可使用账号菜单中的“同步门户账号”；整页重新进入时也会自动同步。
- 账号禁用、角色调整或应用可见范围调整后，旧 JWT 不再能够绕过权限。
- 无权限时页面显示 `404 · 请联系管理员授权`，业务接口返回 `403`。

认证流程：

1. 浏览器访问 `GET /api/auth/sso-redirect?path=<站内路径>`。
2. 门户登录成功后回跳 `/api/auth/sso/callback`。
3. 本系统后端调用门户 `POST /api/auth/sso-exchange` 换取 JWT。
4. JWT 写入 `app_session` HttpOnly Cookie，同时下发 CSRF Cookie。
5. 业务写请求校验 CSRF Cookie/Header 和允许来源。
6. 普通退出只清本系统会话；可选择顶层跳转门户 `/logout`。
7. JWT 失效或缺失时，前端自动回到门户登录页。

生产环境必须配置门户 JWKS 地址；门户用户 JWT 不再使用共享 HS256 密钥验签。

前端工作台主要页面包括：

| 分组 | 页面 |
| --- | --- |
| 补货工作台 | 数据大屏、计算结果、库存健康、采购日报、分析报告、方案大厅、任务大厅 |
| 商品管理 | 产品列表、ASIN 列表、产品成本、生命周期 |
| 规则与日历 | 节日日历、销售时间轴、分类工期、语义分类 |
| 数据与导出 | 同步数据、同步日志、数据源、导出中心 |
| 系统管理 | 运营人员、参数设置、权限管理、设置 |
| 支持 | 使用帮助、API 文档（账号菜单） |

## 测试与质量门禁

后端静态检查和确定性单元测试：

```powershell
python -m ruff check .
python -m pytest -m "not integration"
```

依赖真实数据库或外部服务的集成测试：

```powershell
python -m pytest -m integration
```

前端检查：

```powershell
Set-Location web
npm run typecheck
npm run build
```

GitHub Actions 在 `main` 分支 push 和 Pull Request 时执行：

- 后端 Ruff 静态检查。
- 后端非集成测试。
- 前端 TypeScript 类型检查。
- Next.js 生产构建。

## 部署与发布

推荐使用仓库内的发布脚本完成“构建 → 按 commit SHA 打标 → 切换容器 → 冒烟验证”：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\release.ps1
```

回滚到上一发布版本：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\rollback.ps1
```

发布规范：

- 业务版本使用 `APP_VERSION` 和 Git tag，例如 `V1.10.14`。
- 容器制品通过 `APP_BUILD_SHA` 标识实际构建的 commit。
- 发布前应保持工作区干净，并通过后端测试、Ruff 和前端构建。
- 发布后检查 API、Web 与 scheduler 容器版本一致。

详细流程见 [版本与发布规范](docs/版本与发布规范.md)。

### 持久化目录

| 目录/文件 | 用途 | 是否入库 |
| --- | --- | :---: |
| `.env` | 实际运行配置与凭据 | 否 |
| `.mcp.json` | 本地工具连接配置 | 否 |
| `ms-playwright/` | 浏览器运行时 | 否 |
| `playwright_profile/` | 浏览器登录会话 | 否 |
| `p_id/` | 同步数据、历史快照与部分运维脚本 | 按规则 |
| `exports/` | 导出中心生成文件 | 否 |
| `backups/`、`logs/` | 备份与日志 | 否 |

## 安全与数据保护

- 不要提交 `.env`、`web/.env.local`、`.mcp.json`、浏览器 Profile、数据库备份或业务导出文件。
- 生产凭据应使用密钥管理系统或受控环境文件，并定期轮换。
- 暴露到非可信网络时，应配置强 `API_AUTH_TOKEN`、HTTPS、CORS 白名单和反向代理鉴权。
- 导出目录和同步数据目录包含业务信息，需要设置合适的文件权限与保留策略。
- AI 调用可能包含业务数据，应遵循组织的数据合规与外部模型使用规定。
- 系统只生成补货建议，正式采购下单仍需业务审核。

## 项目文档

| 文档 | 内容 |
| --- | --- |
| [系统逻辑说明](docs/系统逻辑说明.md) | 数据来源、处理流程、计算规则与系统能力 |
| [全流程口径与分支逻辑清单](全流程口径与分支逻辑清单.md) | 规则编号、判定顺序和分支口径 |
| [数据字段清单](docs/数据字段清单.md) | 核心数据字段及业务含义 |
| [权限管理说明](docs/权限管理说明.md) | 页面/功能权限目录、内置身份方案与账号覆盖规则 |
| [RBAC 权限点接入方案](docs/RBAC权限点接入方案.md) | 门户 IAM 权限点、影子校验与迁移路线 |
| [修改内容总结报告](修改内容总结报告.md) | 按日期记录需求、实现、验证、发布与回滚 |
| [版本与发布规范](docs/版本与发布规范.md) | 版本号、制品标识、发布与回滚流程 |

## 贡献指南

1. 从 `main` 创建功能分支，建议使用 `codex/<feature>` 或团队约定前缀。
2. 修改业务规则时同步更新文档、测试和必要的数据库迁移。
3. 提交前运行后端测试、Ruff、前端类型检查与构建。
4. Pull Request 中说明业务口径、数据影响、验证方式和回滚方案。
5. 不提交本地凭据、生产数据、临时截图和调试产物。

## 许可证

本项目基于 [Apache License 2.0](LICENSE) 发布。
