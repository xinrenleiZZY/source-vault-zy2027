# `saas_jx_system` 目标目录结构与 Nginx 归属方案

- 文档日期：2026-12-10
- 当前生产主目录：`E:\2026ZZY\应用门户系统\saas_jx_system`
- 当前原则：先完成性能修复，后续再调整目录
- 不纳入本项目的独立产品：`HZX-采购数据管家`、`update-server`、`plugins-src`、`plugins-dist`

## 1. 结论

### 1.1 Nginx 如何管理

**仓库中应保存门户专属 `portal.conf`，不应保存整个 `C:\nginx-1.31.3`。**

原因：

1. `C:\nginx-1.31.3` 是共享基础设施，不只服务门户；
2. 同一 Nginx 还代理 Jupyter、图片抓取、其他业务系统等；
3. 如果把整个 Nginx 放进门户仓库，门户发布将与其他系统配置耦合；
4. `portal.conf` 是门户自己的 server 配置，属于门户部署资产，需要版本控制；
5. 实际运行配置仍由发布脚本同步到共享 Nginx，不能直接从 Git 工作区加载。

建议纳入仓库：

- `deploy/nginx/portal.conf`
- `deploy/nginx/portal-https.conf.example`
- `deploy/nginx/README.md`
- `deploy/windows/install-portal-nginx.ps1`
- `deploy/windows/test-portal-nginx.ps1`
- `deploy/windows/rollback-portal-nginx.ps1`

不纳入仓库：

- `nginx.exe`
- 整个 `C:\nginx-1.31.3` 目录
- 共享的 `conf/nginx.conf`
- 其他系统的 server 配置
- Nginx 日志
- 临时文件、缓存
- 证书和私钥
- 宿主环境已有但门户不依赖的静态文件

共享的 `nginx.conf` 只需要保留一次性接入说明：

```nginx
include portal.conf;
```

由宿主基础设施负责人维护。

### 1.2 当前线上与仓库配置已不一致

实测：

- 线上：`C:\nginx-1.31.3\conf\portal.conf`
- 仓库：`saas_jx_system\deploy\nginx\portal.conf`

线上文件比仓库多：

```nginx
location /api/feishu/identity/ {
    proxy_pass http://127.0.0.1:16692;
    ...
}
```

这说明目前“仓库配置文件”不是部署事实来源。后续性能修复期间应把线上已被验证的版本同步回仓库，并纳入发布流程。

### 1.3 目录如何调整

- 当前阶段不移动 `portal-web`、`portal-api`、`xiaohui-bot`；
- 当前阶段不修改根 `docker-compose.yml` 路径；
- 当前阶段只补文档、版本清单和测试目录；
- 完成 P0/P1 性能修复并回归后，再执行 `portal/apps/*` 的物理迁移；
- `update-server`、HZX 桌面程序和插件不从 `saas_jx_system` 管理，未来单独迁到其他工作区。

## 2. 当前阶段目录

为了性能修复期间降低风险，先不搬源码。建议在现有结构上增加：

```text
saas_jx_system/
├── README.md
├── VERSIONS.md
├── .env
├── .env.example
├── .gitignore
├── docker-compose.yml
├── portal-web/                         # 暂时保留现路径
├── portal-api/                         # 暂时保留现路径
├── xiaohui-bot/                        # 暂时保留现路径
├── deploy/
│   ├── nginx/
│   │   ├── portal.conf                 # 与线上同步后的门户专属配置
│   │   ├── portal-https.conf.example
│   │   └── README.md
│   ├── windows/
│   │   ├── install-portal-nginx.ps1
│   │   ├── test-portal-nginx.ps1
│   │   └── rollback-portal-nginx.ps1
│   └── v1/                             # 现有 V1 部署
├── docs/
│   ├── architecture/
│   │   └── current.md                  # 当前实际架构
│   ├── adr/
│   │   └── 0001-*.md                   # 关键设计决策
│   ├── runbooks/
│   ├── integrations/
│   └── 企业级优化/
├── tests/
│   └── performance/                    # 从性能评估迁移/复制复测脚本
├── operations/
│   └── backups/
│       └── README.md                   # NAS/对象存储、保留期、恢复检查
├── secrets/                            # Git 忽略，真实密钥
└── backups/                            # Git 忽略，当前运行备份
```

这个阶段只新增目录或文件，不改变当前应用的构建和运行路径。

## 3. 性能修复后的目标目录

P0/P1 完成并通过回归后，再按以下结构迁移：

```text
saas_jx_system/
├── README.md
├── VERSIONS.md
├── .env.example
├── .gitignore
├── portal/
│   ├── README.md
│   ├── apps/
│   │   ├── web/                        # 原 portal-web
│   │   ├── api/                        # 原 portal-api，含 migrations
│   │   └── bot/                        # 原 xiaohui-bot
│   ├── deploy/
│   │   ├── compose/
│   │   │   └── portal.yml
│   │   ├── nginx/
│   │   │   ├── portal.conf
│   │   │   ├── portal-https.conf.example
│   │   │   └── README.md
│   │   ├── windows/
│   │   │   ├── install-portal-nginx.ps1
│   │   │   ├── test-portal-nginx.ps1
│   │   │   └── rollback-portal-nginx.ps1
│   │   └── v1/
│   ├── docs/
│   │   ├── architecture/
│   │   ├── adr/
│   │   ├── runbooks/
│   │   ├── integrations/
│   │   ├── upgrade/
│   │   └── archive/
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   ├── e2e/
│   │   └── performance/
│   └── scripts/
├── operations/
│   ├── backups/
│   │   └── README.md
│   ├── monitoring/
│   └── certificates/
│       └── README.md
├── secrets/                             # Git 忽略
└── backups/                             # Git 忽略，最终建议迁到 NAS/对象存储
```

### 3.1 为什么保留 `portal/` 一层

- 当前仓库名称是门户平台，但未来可能包含 Web、API、Bot、部署和运维；
- `portal/apps` 可明确表达这些是同一个系统的应用进程；
- `portal/deploy` 将部署资产与业务源码放在同一发布边界；
- 顶层 `operations` 存放主机级备份、监控和证书说明；
- `secrets` 和 `backups` 明确是运行时资产，不进入 Git；
- 以后若拆出独立 IAM 服务或搜索服务，可继续放在 `portal/apps` 下。

### 3.2 不建议在本仓库内放置的内容

- HZX 桌面程序源码；
- HZX 插件源码和插件 ZIP；
- `update-server`；
- 其他业务应用；
- 旧平台克隆；
- 规划方案历史副本；
- 大体积数据库 dump；
- 整个共享 Nginx 安装目录。

这些已经属于其他产品或归档范围。

## 4. Nginx 的推荐治理方式

### 4.1 所有权边界

| 文件/目录 | 所有者 | 是否进门户仓库 |
| --- | --- | --- |
| `C:\nginx-1.31.3\conf\portal.conf` | 门户平台 | **是，作为源文件** |
| `C:\nginx-1.31.3\conf\nginx.conf` | 共享基础设施 | 否，只记录 include 约定 |
| 其他系统 server 配置 | 对应系统/基础设施 | 否 |
| Nginx 二进制 | 共享基础设施 | 否 |
| 证书/私钥 | 运维安全资产 | 否，仅保存说明和模板 |
| Nginx 日志 | 运行资产 | 否 |

### 4.2 推荐发布流程

```text
修改仓库 deploy/nginx/portal.conf
  → 本地检查差异
  → 备份线上 portal.conf
  → 部署新 portal.conf
  → nginx -t
  → 测试失败则自动还原旧文件
  → nginx -s reload
  → 验证 /api/health 和门户登录页
```

建议脚本职责：

```text
install-portal-nginx.ps1
├─ 检查仓库文件存在
├─ 计算仓库文件 SHA256
├─ 备份当前线上 portal.conf
├─ 复制新配置
├─ 执行 nginx -t
└─ 失败自动回滚

test-portal-nginx.ps1
├─ 比较仓库与线上 SHA256
├─ 检测漂移
├─ 执行 nginx -t
└─ 验证门户健康检查

rollback-portal-nginx.ps1
├─ 选择最近备份
├─ 恢复 portal.conf
├─ nginx -t
└─ nginx -s reload
```

### 4.3 是否使用软链接

不建议直接让共享 Nginx include Git 工作区中的文件：

- 开发分支未完成时可能产生无效配置；
- Windows 文件锁和权限问题较多；
- 工作区被移动后线上 Nginx 会失效；
- 回滚不明确。

应把仓库视为“源”，把 `C:\nginx-1.31.3\conf\portal.conf` 视为“部署产物”。

### 4.4 当前 `portal.conf` 的修正

在开始性能改造前或第一批发布时：

1. 先把当前线上已验证的 `portal.conf` 同步回仓库；
2. 确认包含 `/api/feishu/identity/`；
3. 在仓库中提交该差异；
4. 给两个文件记录 SHA256；
5. 再开始修改其他配置。

这属于配置基线修正，不涉及业务逻辑和数据库。

## 5. 当前性能修复阶段建议新增的文件

这些文件跟着性能修复一起落地：

| 文件 | 内容 |
| --- | --- |
| `README.md` | 更新为当前门户应用总入口，说明生产目录、服务、启动方式和文档索引 |
| `VERSIONS.md` | 记录当前 Git commit、后端 Alembic、Compose、Nginx、镜像和数据库版本 |
| `docs/architecture/current.md` | 当前实际链路：Windows Nginx → edge → web/api → PG/Redis/外部系统 |
| `docs/adr/0001-auth-and-compatibility.md` | IAM、旧用户兼容层和“读路径不写旧表”的决策 |
| `tests/performance/probe.mjs` | 浏览器冷加载与请求瀑布 |
| `tests/performance/spa-probe.mjs` | SPA 页面切换 |
| `tests/performance/api-benchmark.py` | API 延迟、SQL 数和并发测试 |
| `tests/performance/README.md` | 运行方式、口径和验收阈值 |
| `deploy/nginx/README.md` | 门户 Nginx 与共享 Nginx 的边界 |
| `deploy/windows/install-portal-nginx.ps1` | 安全同步门户 Nginx 配置 |
| `operations/backups/README.md` | 当前备份位置、NAS/对象存储目标和恢复检查 |

## 6. 迁移顺序

### 第一阶段：性能修复，不搬目录

- 修复重复鉴权；
- 修复用户列表 N+1；
- 修复前端重复请求；
- 移除首次登录阻塞；
- 修复刷新并发；
- 同步 Nginx 配置基线；
- 将性能脚本复制到 `tests/performance`；
- 补充 `README.md`、`VERSIONS.md` 和架构说明。

### 第二阶段：目录规范化

- 将 `portal-web` 移到 `portal/apps/web`；
- 将 `portal-api` 移到 `portal/apps/api`；
- 将 `xiaohui-bot` 移到 `portal/apps/bot`；
- 将部署资产整理到 `portal/deploy`；
- 调整 Compose、Dockerfile、构建上下文和运行命令；
- 保留过渡期兼容入口；
- 完成一次全量回归和容器重建。

### 第三阶段：工作区外整理

- 归档旧 `compose-enterprise-portal-platform`；
- 归档旧设计快照；
- 移走无用备份；
- 将 HZX、update-server、插件源码迁到独立工作区；
- 建立跨项目的上层工作区索引。

第三阶段不属于门户仓库改造。

## 7. 最终判断

当前推荐策略是：

```text
先修复性能
  → 只补门户仓库级文档、版本和测试
  → 把门户 Nginx 配置纳入版本控制
  → 性能稳定后再移动 portal-web/api/bot
  → 最后处理其他产品和归档
```

整个 `C:\nginx-1.31.3` 不应进入仓库。门户仓库只管理 `portal.conf` 及其安全的部署、校验和回滚脚本。
