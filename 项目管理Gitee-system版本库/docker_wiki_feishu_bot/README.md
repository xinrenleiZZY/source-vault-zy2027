# JXSpace 企业应用平台

JXSpace 企业应用平台面向采购、产品、开发和运营部门，提供飞书群消息监控、业务提醒、任务自动化、插件发布、版本回滚和统一应用运行状态。

当前系统采用：

> **统一 Web 外壳 + FastAPI 接入层 + 独立功能服务 + 独立数据存储**

## 企业门户登录与页面权限

`jxspace-web` 已接入企业应用门户的 SSO + JWT（RS256 / JWKS）：

- 未登录访问会进入 `/api/auth/sso-redirect`，通过一次性 `sso_code` 换取 JWT；
- 回调在 Next.js 服务端完成 JWKS 验签，并写入应用自己的 HttpOnly Cookie；
- 页面访问权限以门户 `GET /api/v1/iam/auth/me` 返回的 `permissions` 为准；
- 导航只显示已授权入口，中间件同时在服务端拦截无权限页面；
- “退出本系统”只清除 JXSpace 会话；右上角“退出企业门户”会进入门户单点退出。

门户侧需要完成两项配置：

1. 在门户应用管理中登记 JXSpace，应用地址使用 JXSpace Web 的公开地址，并确保该 origin 在 SSO 回调白名单内。默认回调地址为 `http://<JXSpace主机>:7500/api/auth/sso/callback`。
2. 导入 [`jxspace-web/config/jxspace-permissions.json`](jxspace-web/config/jxspace-permissions.json) 的权限目录，再按角色分配所需页面权限。应用编码固定为 `jxspace`。

门户和回调地址可通过 `PORTAL_PUBLIC_BASE_URL`、`PORTAL_API_BASE_URL`、`JXSPACE_PUBLIC_BASE_URL`、`JXSPACE_SSO_CALLBACK_URL` 调整；HTTPS 环境设置 `APP_COOKIE_SECURE=true`。

新功能接入请先阅读 **[JXSpace 开发指南](docs/development-guide/README.md)**；
历史环境和迁移细节见 [指南.md](指南.md)。

当前五个业务模块已有独立服务；采购、监控和产品保留 `legacy` 回滚，开发部问题记录和新人带教跟踪使用独立服务。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Next.js 15、React 19、TypeScript、Tailwind CSS 4 |
| 主 API | FastAPI、SQLAlchemy、APScheduler |
| 独立服务 | FastAPI、APScheduler、Docker |
| 数据库 | PostgreSQL 16 |
| 消息与文档 | 飞书开放平台、飞书多维表格、飞书机器人 |
| 部署 | Docker Compose |

## 系统架构

```text
浏览器
  │  http://服务器:7500
  ▼
┌──────────────────────────────────────┐
│ jxspace-web                              │
│ Next.js 页面壳 / 动态菜单 / 模块面板  │
└──────────────────┬───────────────────┘
                   │ /api/*
                   ▼
┌──────────────────────────────────────┐
│ jxspace-api                              │
│ BFF、模块注册、健康检查、代理、鉴权入口 │
└──────────────────┬───────────────────┘
                   │ Docker 内网
                   ├── purchase-service   -> hzx_purchase
                   ├── monitor-service    -> hzx_manage / monitor
                   ├── product-service    -> hzx_product
                   ├── kfw-service        -> hzx_manage / kfw
                   ├── newbie-track-service -> hzx_newbie_track / volume
                   └── feishu-listener    -> 飞书事件长连接

主系统核心数据和 legacy 数据：hzx_manage
```

### 请求链路

| 页面 | 主系统接口 | 独立服务 | 数据存储 |
|---|---|---|---|
| `/purchase` | `/api/purchase/*` | `purchase-service` | `hzx_purchase` |
| `/monitor`、`/procurement/*` | `/api/monitor/*` | `monitor-service` | PostgreSQL `hzx_manage` / `monitor` |
| `/product/*` | `/api/product/*` | `product-service` | `hzx_product` |
| `/development/*` | `/api/kfw/*` | `kfw-service` | PostgreSQL `hzx_manage` / `kfw` |
| `/newbie-track` | `/api/newbie-track/*` | `newbie-track-service` | `hzx_newbie_track` 或本地 volume |
| `/settings/modules` | `/api/modules` | 聚合全部已注册模块的 `/meta` 和 `/health` | 无业务数据 |

`jxspace-web` 的左侧菜单由 `/api/modules` 自动生成。模块服务异常时，页面会显示降级或不可用状态；注册表不可用时保留静态菜单兜底。

### 搜索中心与功能中心

- `/dashboard/search`：按功能、页面、任务和关键词搜索，并直接跳转。
- `/functions`：按部门查看系统全部功能及任务。
- `GET /api/catalog`：稳定功能目录，不触发模块健康检查。
- `GET /api/search?q=...`：检索功能目录。
- `/settings/modules`：应用版本、健康检查、蓝绿发布和回滚管理。

新插件可以用独立镜像同时发布 API 和 iframe 页面，版本切换后门户自动更新入口，
浏览器统一通过 `/api/<module-id>/*` 访问业务接口。需要随主站发布的 Next.js 原生
页面仍必须重建 `jxspace-web`。完整契约见 [插件热发布与运行规范](docs/插件热发布与运行规范.md)。

第三方源码放入 `services/<module-id>-service/` 后，可在 `/settings/modules`
一键构建、创建容器、完成健康检查并热注册；最小模板位于
`services/_module-template/`。

## 目录结构

```text
docker_wiki_feishu_bot/
├─ jxspace-web/                         # Next.js 前端
│  ├─ src/app/                      # 页面路由
│  ├─ src/components/NavSidebar.tsx # 动态左侧菜单
│  └─ src/lib/module-api.ts         # 模块注册表客户端
│
├─ jxspace-api/                         # 主系统 FastAPI
│  ├─ main.py                       # 主 API、模块开关、注册表
│  └─ app/
│     ├─ core/                      # 统一 HTTP 客户端、模块注册表
│     ├─ integrations/              # purchase/monitor/product/kfw 适配层
│     ├─ routers/                   # legacy 路由
│     ├─ services/                  # legacy 业务逻辑
│     └─ models/                    # legacy SQLAlchemy 模型
│
├─ services/
│  ├─ purchase-service/             # 采购采购进度独立服务
│  ├─ monitor-service/              # 群监控独立服务（API + worker）
│  └─ product-service/              # 产品部设计跟进独立服务
│
├─ 开发部日常问题记录表汇总自动化/    # 开发部问题记录独立服务
│
├─ monitor-data/                    # 群监控迁移来源/本地回退，生产读写 PostgreSQL
├─ scripts/                         # 数据库迁移和回滚脚本
├─ docs/                            # 架构、接入规范和迁移文档
├─ jxspace-framework/                     # 设置/任务的迁移来源、旧桌面程序和共享数据
├─ 产品采购进度提醒项目/              # 采购服务包装的原始脚本
├─ 产品部功能源码/                    # 产品部原始参考源码
├─ jxspace-monitor/                     # 旧监控容器代码，保留但不运行
├─ record_product.py                # 群监控 worker
├─ feishu_client.py                 # 共享飞书客户端
├─ feishu_api_bot.py                # 共享飞书发送模块
├─ download_wiki.py                 # 云文档下载脚本
├─ import_cg_work.py                # 云表格导入脚本
├─ docker-compose.yml               # Docker 编排
└─ .env.example                     # 环境变量示例
```

## 快速开始

### 1. 准备配置

复制环境变量模板并填写真实配置：

```bash
cp .env.example .env
```

至少需要确认：

- 飞书应用 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`
- 接收人和机器人 ID
- 服务间 Token
- PostgreSQL 密码（如修改了默认值）

`.env` 包含敏感信息，不应提交到 Git。

> 当前仓库的 `docker-compose.yml` 也被 `.gitignore` 忽略。部署环境需要确保该文件存在，或单独维护一份脱敏后的部署模板。

### 2. 启动数据库

```bash
docker compose up -d jxspace-db
```

全新安装先创建两个空数据库：

```powershell
.\scripts\init_module_databases.ps1
```

如果是已有 `hzx_manage` 数据迁移到独立数据库，先停止采购和产品服务，再执行：

```powershell
docker compose stop purchase-service product-service
.\scripts\migrate_module_databases.ps1
```

初始化脚本只创建数据库；随后各服务启动时会自动创建自己的表。

### 3. 构建并启动全部服务

```bash
docker compose up -d --build
```

启动后访问：

- 管理系统：<http://localhost:7500>
- 主系统健康检查：<http://localhost:7501/api/health>
- 模块状态面板：<http://localhost:7500/settings/modules>

### 4. 检查状态

```bash
docker compose ps
docker compose logs -f jxspace-api
docker compose logs -f purchase-service
docker compose logs -f monitor-service
docker compose logs -f product-service
```

主系统健康检查应显示：

```json
{
  "status": "ok",
  "purchase_backend": "service",
  "monitor_backend": "service",
  "product_backend": "service",
  "legacy_scheduler_jobs": 0
}
```

## 服务与端口

| 服务 | 宿主机端口 | 容器内部端口 | 说明 |
|---|---:|---:|---|
| `jxspace-web` | 7500 | 3000 | Next.js 前端 |
| `jxspace-api` | 7501 | 8000 | 主系统 API |
| `jxspace-db` | 7502 | 5432 | PostgreSQL |
| `purchase-service` | 无 | 8000 | 仅 Docker 内部访问 |
| `monitor-service` | 无 | 8000 | API 和 worker 同一容器 |
| `product-service` | 无 | 8000 | 仅 Docker 内部访问 |
| `kfw-service` | 无 | 6200 | 仅 Docker 内部访问 |

独立服务默认不映射宿主机端口。需要调试时，可以临时添加 `ports`，或通过 `docker exec` 从 `jxspace-api` 容器访问内部服务名。

## 功能模块

### 产品采购进度

- 页面：`/purchase`、`/purchase/tasks`、`/purchase/persons`、`/purchase/logs`
- 服务：`services/purchase-service`
- 数据库：`hzx_purchase`
- 定时任务：由 `purchase-service` 负责
- 原始脚本：`产品采购进度提醒项目/cgjd_main.py`
- 任务中心：09:00 填表检查、09:30 到期提醒、17:00 收尾检查、23:00 汇总表同步与历史清理，四项任务支持独立启停并持久化

### 采购群监控

- 页面：`/monitor`、`/procurement/products`、`/procurement/config`
- 服务：`services/monitor-service`
- 数据：PostgreSQL `hzx_manage.storage_objects` 的 `monitor` 命名空间
- 工作进程：`record_product.py`，运行在 `monitor-service` 容器内
- 旧 `jxspace-monitor` 容器已移除，目录仅保留作参考

### 产品部设计跟进

- 页面：`/product`、`/product/logs`、`/product/schedules`、`/product/persons`、`/product/group-chats`、`/product/abnormal`、`/product/data`
- 服务：`services/product-service`
- 数据库：`hzx_product`
- 定时任务：由 `product-service` 负责

### 开发部日常问题记录

- 页面：`/development`、`/development/config`、`/development/schedules`、`/development/logs`
- 服务：`开发部日常问题记录表汇总自动化`
- 数据：PostgreSQL `hzx_manage.storage_objects` 的 `kfw` 命名空间
- 调度：由 `kfw-service` 自带 APScheduler 负责
- 当前 Compose 默认 `KFW_RUN_DRY_RUN=false`，已开启真实发送；排练时临时设为 `true`
- 配置中心可编辑完整 `.env`，保存后下一次任务使用新业务参数
- 配置中心可一键重启 `kfw-service` 容器，并自动等待服务恢复

### 模块状态

页面 `/settings/modules` 会聚合：

- 模块名称、部门和版本
- `legacy` / `service` 运行模式
- 健康状态
- 数据库、配置文件和调度器状态
- 模块菜单入口

后端接口：

```text
GET /api/modules
GET /api/modules/{module_id}
```

## 数据存储

| 数据 | 位置 |
|---|---|
| 主系统核心数据和 legacy 数据 | PostgreSQL `hzx_manage` |
| 采购进度模块 | PostgreSQL `hzx_purchase` |
| 产品部模块 | PostgreSQL `hzx_product` |
| 群监控日志、产品缓存、控制文件 | PostgreSQL `hzx_manage.storage_objects` / `monitor` |
| 开发部问题记录运行态数据 | PostgreSQL `hzx_manage.storage_objects` / `kfw` |
| 系统设置、任务和 JSON 备份 | PostgreSQL `hzx_manage.storage_objects` / `framework` |
| 产品每日快照与分析结果 | PostgreSQL `hzx_manage.storage_objects` / `product` |

四类运行数据统一使用 `storage_objects(namespace, path, content, updated_at)`。
本地 `monitor-data/`、`_work/`、`jxspace-framework/*.json` 和
`services/product-service/data/*.json` 仅保留作首次迁移来源及未配置数据库时的本地开发回退，
生产容器通过 `JXSPACE_STORAGE_DATABASE_URL` 直接读写 PostgreSQL。

详细结构、查询和备份命令见
[PostgreSQL 统一存储](docs/PostgreSQL统一存储.md)。

### 数据迁移

把上述四类历史文件导入 PostgreSQL（幂等，数据库内较新的对象不会被旧文件覆盖）：

```powershell
$env:JXSPACE_STORAGE_DATABASE_URL = "postgresql://jxspace:密码@localhost:7502/hzx_manage"
python .\scripts\migrate_files_to_postgres.py
```

从 `hzx_manage` 复制到独立数据库：

```powershell
.\scripts\migrate_module_databases.ps1
```

把独立数据库的数据复制回 `hzx_manage`：

```powershell
.\scripts\rollback_module_databases.ps1
```

迁移脚本会重建目标表，并复制当前数据。迁移期间应先停止对应的采购/产品服务，避免出现并发写入。

## 模块开关与回滚

采购、监控和产品支持 `legacy` / `service` 两种模式；开发部固定使用 `service`：

```env
PURCHASE_BACKEND=service
MONITOR_BACKEND=service
PRODUCT_BACKEND=service
KFW_BACKEND=service
```

回滚到主系统旧实现：

```env
PURCHASE_BACKEND=legacy
MONITOR_BACKEND=legacy
PRODUCT_BACKEND=legacy
```

然后重启相关服务：

```bash
docker compose up -d jxspace-api purchase-service monitor-service product-service kfw-service
```

开发部没有旧实现，`KFW_BACKEND=legacy` 只会关闭主系统的 `/api/kfw/*` 路由，不用于回滚。

如果采购或产品已经使用独立数据库写入新数据，回滚前应先执行：

```powershell
.\scripts\rollback_module_databases.ps1
```

### 调度归属

- `PURCHASE_BACKEND=service`：采购定时任务由 `purchase-service` 负责。
- `PRODUCT_BACKEND=service`：产品部定时任务由 `product-service` 负责。
- `KFW_SCHEDULER_ENABLED=true`：开发部任务由 `kfw-service` 自带调度器负责。
- 主系统在服务模式下不再注册对应 job，`/api/health` 的 `legacy_scheduler_jobs` 应为 `0`。
- 不要让主系统和独立服务同时调度同一个业务任务。

## 模块接入规范

新功能先判断是扩展现有服务还是新建独立模块。独立模块的最小契约：

```text
GET /health
GET /meta
GET /openapi.json
模块自己的运行历史接口，例如 /api/purchase/logs
```

源码模块放在 `services/<module-id>-service/`，目录名去掉 `-service` 必须与
`module.json.id` 一致。源码模块不需要修改 `docker-compose.yml` 或
`jxspace-api/main.py`，可在 `/settings/modules` 完成构建、启动、健康检查、热注册、
重建和移除。

如果新增固定业务路径或需要从旧实现灰度迁移，主系统适配层放在：

```text
jxspace-api/app/integrations/<module>/
├─ client.py
├─ router.py
└─ schemas.py
```

可独立热更新的插件页面由插件容器通过 `ui.mode=iframe` 提供；需要随主站发布的页面
放在 `jxspace-web/src/app/`。浏览器统一通过 `/api/<module>/*` 访问，不直接调用模块服务。
数据库、调度和前端路径必须与 `module.json` 声明一致；`tasks` 只用于目录展示，
不会自动创建调度器。

详细规范见 [模块接入规范](docs/模块接入规范.md)。

## 本地开发

### 前端

```bash
cd jxspace-web
npm install
npm run dev
```

### 主 API

```bash
cd jxspace-api
python -m pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

### 独立服务

```bash
cd services/purchase-service
python -m pip install -r requirements.txt
python -m app.main
```

```bash
cd services/monitor-service
python -m pip install -r requirements.txt
python -m app.entrypoint
```

```bash
cd services/product-service
python -m pip install -r requirements.txt
python -m app.main
```

本地开发时如果不设置 `DATABASE_URL`，服务会使用本地 SQLite。生产环境应配置独立 PostgreSQL 数据库。

## 运维命令

```bash
# 查看容器
docker compose ps

# 查看日志
docker compose logs -f jxspace-api
docker compose logs -f monitor-service

# 只重启主 API
docker compose up -d --build jxspace-api

# 重启某个独立服务
docker compose up -d --build product-service

# 停止全部应用服务（不删除数据库卷）
docker compose stop
```

### Web 端口代理看门狗

Windows + Docker Desktop + WSL2 在 WSL 网络重建后，可能出现宿主机 7500
端口可连接但 HTTP 返回空响应。系统提供宿主机看门狗：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File .\scripts\watchdog-web.ps1
```

脚本只有在以下条件同时成立时才重建 `jxspace-web`：

- 宿主机 `127.0.0.1:7500` 可连接
- 宿主机 HTTP 探测失败
- 容器内部 `3000` 端口 HTTP 正常

Windows 计划任务名为 `JXSpace-Web-Port-Watchdog`，每 120 分钟执行一次，恢复冷却
时间为 10 分钟。日志位于 `log/jxspace-web-watchdog.log`。

```powershell
Get-ScheduledTask -TaskName JXSpace-Web-Port-Watchdog
Get-ScheduledTaskInfo -TaskName JXSpace-Web-Port-Watchdog
```

## 安全说明

- 当前系统尚未实现统一登录和 RBAC 权限。
- 独立服务通过 Docker 内部网络访问，默认不暴露宿主机端口。
- 服务间 Token 当前可以为空，生产环境建议设置随机长字符串。
- 不要把飞书应用密钥、数据库密码或服务 Token 提交到 Git。
- 普通用户访问模块页面时的权限，后续需要由主系统的 Auth/RBAC 层统一处理。

## 故障排查

### 模块状态页面显示不可用

```bash
docker compose ps
docker compose logs --tail 100 <service-name>
```

再从主 API 容器检查内部地址：

```bash
docker exec jxspace-api curl -fsS http://<service-name>:8000/health
```

### 采购/产品数据为空

检查服务实际连接的数据库：

```bash
docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' purchase-service
docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' product-service
```

确认分别是 `hzx_purchase` 和 `hzx_product`，并检查迁移脚本是否执行成功。

### 群监控没有心跳

```bash
docker compose logs --tail 100 monitor-service
curl http://localhost:7501/api/monitor/status
```

检查 `storage_objects` 中 `monitor/.monitor_stop` 是否存在，以及
`monitor/.monitor_heartbeat` 的 `updated_at` 是否持续更新。

### 主系统提示模块认证失败

确认 `jxspace-api` 和对应独立服务使用相同的 `*_SERVICE_TOKEN`，并重启两边。

## 相关文档

- [系统详细信息](docs/系统详细信息.md)
- [模块化改造总览](docs/模块化改造总览.md)
- [模块接入规范](docs/模块接入规范.md)
- [插件热发布与运行规范](docs/插件热发布与运行规范.md)
- [JXSpace 开发指南](docs/development-guide/README.md)
- [采购进度模块迁移说明](docs/采购进度模块迁移说明.md)
- [群监控模块迁移说明](docs/群监控模块迁移说明.md)
- [产品部模块迁移说明](docs/产品部模块迁移说明.md)
- [开发部模块接入说明](docs/开发部模块接入说明.md)
- [系统拆解重组方案](系统拆解重组方案.md)

## 当前已知限制

- 旧实现仍保留在 `jxspace-api` 中，作为 `legacy` 回滚路径。
- 群监控仍通过 `record_product.py` 子进程运行，后续可改为纯事件 worker。
- 采购和产品服务仍复用根目录的飞书客户端模块。
- 现有服务型模块仍保留 Compose 固定编排，尚未逐个迁入版本化发布器。
- 任务型插件当前使用独立常驻容器，尚未实现按任务弹性的 Worker 池。
- 现有 PostgreSQL 物理库名保留 `hzx_*`，需要单独的数据迁移窗口改名。
- `docker-compose.yml` 被 `.gitignore` 忽略，部署配置需要单独管理。
