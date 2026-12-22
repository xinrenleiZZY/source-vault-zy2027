# PostgreSQL 统一数据架构

## 目标

- PostgreSQL 是系统配置、任务流程、询价业务事实、知识库和账号通知的唯一权威数据源。
- 宿主 SQLite 只作为断网缓冲及快照来源，不再由 API 直接读写为最终数据源。
- 图片、视频和附件仍放在文件系统或对象存储，不写入数据库大字段。

## 数据库结构

| Schema | 内容 |
|---|---|
| `ops` | 账号、设置、名单、作业、流程、配置方案、审计、日志、通知 |
| `business` | 任务、会话、消息、页面价、供应商报价、AI 调用等业务事实 |
| `knowledge` | 知识库预留 schema；现有 `kb_*` 表可逐步迁入 |
| `public` | 历史知识库表及 Alembic 版本表 |

通知使用 `ops.notifications`，按 `username + id` 隔离。每个账号分别保存已读和确认时间。

## 迁移流程

1. 启动 PostgreSQL，并运行：

   ```powershell
   $env:DATABASE_URL='postgresql://ais_kb:password@127.0.0.1:7403/ais_kb'
   python -m alembic -c alembic.ini upgrade head
   ```

2. 应用启动时检查 `ops.sync_state`，首次运行会把旧 `/app/data/api.db`
   导入 `ops`。
3. 宿主代理下载稳定的 SQLite 快照到 `/app/data/im.snapshot.db`。
4. 后端按快照文件版本把业务表同步到 `business`，使用事务和
   `INSERT ... ON CONFLICT`。
5. 全表对账通过后，API 的 `store` 和 `repo` 模块会直接读取 PostgreSQL。
6. 旧 SQLite 文件保留只读备份，不再写入。

## 环境变量

```dotenv
DATABASE_URL=postgresql://ais_kb:password@127.0.0.1:7403/ais_kb
SYSTEM_DB_SCHEMA=ops
BUSINESS_DB_SCHEMA=business
KNOWLEDGE_DB_SCHEMA=knowledge
BUSINESS_SYNC_INTERVAL_SEC=10
```

Docker Compose 会把 `DATABASE_URL` 自动指向 `kb-db:5432`。

## 当前容量结论

截至 2026-10-28，`ais_kb` 数据库总大小约 **95 MB**，主要数据量为：

| 数据 | 当前规模 | 占用或说明 |
|---|---:|---|
| 运行日志 `ops.logs` | 92,075 行 | 约 22 MB |
| 后台作业 `ops.jobs` | 14,153 行 | 约 8.2 MB |
| AI 调用 `business.ai_calls` | 167 行 | 约 23 MB，响应内容占主要空间 |
| 聊天消息 `business.messages` | 972 行 | 约 7.2 MB |
| 账号通知 `ops.notifications` | 10 行 | 按账号隔离并持久化已读/确认状态 |

当前系统只有一个 API 容器和一个串行浏览器执行队列，作业等待时间没有出现积压，
业务写入也未达到 PostgreSQL 单实例的压力边界。因此本阶段决定：

- **不引入 Redis**：队列并发度固定为 1，浏览器和 1688 登录态不能并行抢占；
  作业的持久状态与排队记录已经在 `ops.jobs`，进程内锁配合 PostgreSQL 已满足当前需求。
- **不引入 Kafka / RabbitMQ**：没有跨服务事件流或需要独立扩缩容的生产者、消费者。
- **不引入 ELK / Loki**：当前日志不到 10 万行，PostgreSQL 索引和分页查询足够。
- **继续使用 PostgreSQL 作为唯一权威数据源**：配置、业务事实、流程状态、审计、
  运行日志、账号通知和知识库定义统一持久化；图片与附件继续使用文件系统或对象存储。

上述结论按当前单机、单队列规模成立，不应被理解为永远不需要拆分。出现下列任一条件时，
先做容量评估和索引/归档优化，再按需要引入对应组件：

| 触发条件 | 优先动作 |
|---|---|
| 数据库卷使用率达到 70%，或日志表超过 20 GB | 扩容卷；为日志设置保留周期并按月分区，热表补充 BRIN/时间索引 |
| 日志每天新增超过 100 万行，或日志查询 P95 超过 2 秒 | 先限制查询窗口和归档；达到多来源、长保留需求后再引入 Loki/ELK |
| 作业积压持续 10 分钟超过 100 个，或等待 P95 超过 30 秒 | 先优化批处理与索引；需要多个应用实例或跨机器消费者时再引入 Redis/Celery 或专业消息队列 |
| 独立服务开始产生高频事件，且事件量持续超过每秒 500 条 | 评估 Kafka/RabbitMQ，避免把跨服务事件流塞进业务事务表 |
| 业务核心表超过 1 亿行、写入持续超过每秒 500 次，或调优后查询 P95 超过 500 ms | 先升级 PostgreSQL、增加共享缓冲、复制与分区；仍不足时再拆分读写或引入专门分析存储 |
| 要求 RPO 小于 5 分钟或 RTO 小于 30 分钟 | 增加流复制、WAL 归档和 PITR，并定期做恢复演练 |

扩容决策以监控数据为准，不以单一表行数直接决定。每次扩容前应记录当前数据库大小、
表大小、索引命中率、慢查询、队列等待时间和日志增长率，保留变更前备份。

## 六项迁移验收

1. `ops`、`business`、`knowledge` 多 Schema 已建立，系统状态、业务事实和知识库边界清晰。
2. Alembic 已接管结构版本，生产库当前处于 `20261028_0002`。
3. `store` 与 `repo` 在配置 `DATABASE_URL` 后直接使用 PostgreSQL；旧 SQLite 仅保留回退能力。
4. 旧 `api.db` 已通过 `ops.sync_state.legacy-api-import-v1` 导入且防重复；22 张业务表已与快照全量对账。
5. 宿主代理按稳定 SQLite 快照同步 `business`，容器 API 不再以 SQLite 作为最终写入源。
6. 通知已按账号写入 `ops.notifications`，支持已读、未读、全部已读和【我知道了】；
    Redis、消息队列和日志平台按当前容量评估暂不引入。

## 备份

```powershell
docker exec ais-kb-db pg_dump -U ais_kb -d ais_kb -Fc -f /tmp/ais_kb.dump
docker cp ais-kb-db:/tmp/ais_kb.dump data/backups/
```

建议生产环境启用：

- 每日全量备份；
- WAL 归档和 PITR；
- 每周恢复演练；
- 备份文件异机保存并加密。

## 回滚

代码仍支持未设置 `DATABASE_URL` 时回退 SQLite。生产应急回滚必须先停止写入，
确认 PostgreSQL 中新增数据已导出，再恢复旧 SQLite 文件和旧镜像。
不要同时让两个环境写不同数据库，否则会产生分叉数据。
