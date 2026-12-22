# 图片上传监控系统 · PostgreSQL 数据库迁移信息

> 2026-11-21 迁移完成：SQLite 的 8 张表已完整导入远端 PostgreSQL 16.16，应用已切换到 `192.168.40.140:5432/image_monitor` 并恢复调度。
> 本次迁移保留全部主键、IDENTITY 序列、时间字段、会话关联和消息审计记录。

## 0. 结论与精简信息

### 0.1 当前数据库精简信息

```text
系统：图片上传监控系统
数据库类型：PostgreSQL 16.16
主机：192.168.40.140
端口：5432
数据库：image_monitor
Schema：public
用户名：image_monitor
密码：见项目 .env
数据库大小：约 10 MB
表数量：8
迁移后基线行数：3,698
当前状态：服务健康，调度运行中，进行中跟进任务 0 个
```

### 0.2 迁移源信息

```text
数据库类型：SQLite 3.50.4
数据库：E:\ZY2026\图片上传监控系统\data\monitor.db
文件大小：1,736,704 字节
SHA256：9056e83d2dd93231fd5b816a93528e7b002334e0953bcbc31216dea5231c3add
完整性检查：ok
```

正式数据已经迁移到 PostgreSQL；SQLite 文件继续保留用于回滚核对，但不再是当前运行数据库。

### 0.3 本次迁移结果

| 表 | 迁移后基线行数 |
| --- | ---: |
| `meta` | 17 |
| `settings` | 8 |
| `poll_runs` | 2,231 |
| `publish_records` | 319 |
| `record_status_history` | 404 |
| `follow_sessions` | 50 |
| `follow_events` | 298 |
| `feishu_messages` | 371 |
| **合计** | **3,698** |

迁移后检查：

- 8 张表行数与源 SQLite 完全一致。
- 5 个 IDENTITY 序列已按最大 ID 校准。
- 会话、消息、状态历史的逻辑孤儿记录均为 0。
- 重复 `active` ASIN 为 0。
- 应用恢复调度后首次自动取数成功，远端 PostgreSQL 可正常新增轮询记录。

## 1. 盘点范围与时间

| 项目 | 信息 |
| --- | --- |
| 盘点时间 | 2026-11-20 13:51（Asia/Shanghai） |
| 源数据库 | `data/monitor.db` |
| SQLite 版本 | 3.50.4 |
| 页面健康状态 | `ok` |
| 调度线程 | 运行中 |
| 最近成功取数 | 2026-11-20 13:17:42 |
| 进行中跟进任务 | 0 |

数据行数会随调度继续变化，本文计数是上述盘点时间附近的一致性快照。

## 2. 当前数据库概况

### 2.1 文件与引擎

| 项目 | 值 |
| --- | --- |
| 文件路径 | `E:\ZY2026\图片上传监控系统\data\monitor.db` |
| Docker 内路径 | `/app/data/monitor.db` |
| 文件大小 | 1,732,608 字节 |
| 页面数 | 423 |
| 页面大小 | 4,096 字节 |
| 空闲页 | 0 |
| Journal 模式 | `DELETE` |
| WAL/SHM 文件 | 当前不存在 |
| 字符编码 | UTF-8 |
| 自动 Vacuum | 未开启 |
| SQLite 外键开关 | 连接时开启，但当前表结构未声明外键 |

### 2.2 表与行数

| 表 | 行数 | 用途 |
| --- | ---: | --- |
| `meta` | 17 | 调度时间、最近数据源、最近错误等元信息 |
| `settings` | 8 | 网页保存的参数覆盖值 |
| `poll_runs` | 2,230 | 每次取数运行日志 |
| `publish_records` | 318 | 领星上传队列历史累计快照 |
| `record_status_history` | 403 | 新记录及状态变化历史 |
| `follow_sessions` | 50 | ASIN 跟进会话 |
| `follow_events` | 298 | 跟进任务审计事件 |
| `feishu_messages` | 371 | 飞书消息及发送结果 |
| **合计** | **3,695** | 8 张业务表 |

当前最大表按行数是 `poll_runs`，但其字段较少；主要文本体积来自 `publish_records.raw_json`。

### 2.3 主要数据时间范围

| 数据 | 最早 | 最晚 |
| --- | --- | --- |
| 上传队列操作时间 | 2026-08-03 15:11:52 | 2026-11-20 09:39:29 |
| 上传队列完成时间 | 2026-08-03 15:20:19 | 2026-11-20 09:46:01 |
| 记录首次采集 | 2026-09-16 16:46:04 | 2026-11-20 10:16:39 |
| 取数运行 | 2026-09-16 16:46:03 | 2026-11-20 13:17:37 |
| 跟进会话 | 2026-09-16 16:46:08 | 2026-11-19 17:58:47 |
| 飞书消息 | 2026-09-16 17:30:12 | 2026-11-19 18:11:40 |

### 2.4 数据质量检查

| 检查项 | 结果 |
| --- | ---: |
| 跟进事件引用不存在的会话 | 0 |
| 飞书消息引用不存在的会话 | 0 |
| 状态历史引用不存在的队列记录 | 0 |
| 同一 ASIN 同时存在多个 `active` 会话 | 0 |
| 空 `queue_unique_id` 的上传记录 | 0 |
| 空 `parent_asin` 的上传记录 | 65 |
| SQLite 外键检查异常 | 0 |

注意：当前数据库没有声明数据库级外键，因此“外键检查异常为 0”并不能替代逻辑引用检查。上述逻辑引用检查均已通过。

65 条上传记录的 `parent_asin` 为空，迁移时应原样保留，不应在迁移阶段直接删除。迁移后需要业务确认这些记录是否只使用 `child_asin`，再决定是否补充父 ASIN 或清理。

### 2.5 敏感数据提示

`settings` 表当前包含以下键：

```text
fallback_as_primary
fallback_auto_login
fallback_enabled
fallback_user_id
fallback_user_password
fallback_user_token
follow_start_at
notify_dry_run
```

其中 `fallback_user_password` 和 `fallback_user_token` 是敏感值，迁移导出、传输和临时文件中必须进行访问控制。本文不展示这些值。

## 3. 完整源表结构

以下字段名、默认值、可空性和索引与当前 SQLite 库一致。

### 3.1 `meta`

| 字段 | SQLite 类型 | 可空 | 默认值 | 约束 |
| --- | --- | --- | --- | --- |
| `key` | TEXT | 是 | 无 | 主键 |
| `value` | TEXT | 是 | 无 |  |

### 3.2 `settings`

| 字段 | SQLite 类型 | 可空 | 默认值 | 约束 |
| --- | --- | --- | --- | --- |
| `key` | TEXT | 是 | 无 | 主键 |
| `value` | TEXT | 是 | 无 |  |
| `updated_at` | TEXT | 是 | 无 |  |

### 3.3 `poll_runs`

| 字段 | SQLite 类型 | 可空 | 默认值 | 约束 |
| --- | --- | --- | --- | --- |
| `id` | INTEGER | 是 | 自增 | 主键 |
| `trigger_name` | TEXT | 否 | `schedule` |  |
| `started_at` | TEXT | 否 | 无 |  |
| `finished_at` | TEXT | 是 | 无 |  |
| `status` | TEXT | 否 | `running` |  |
| `window_start` | TEXT | 是 | 无 |  |
| `window_end` | TEXT | 是 | 无 |  |
| `http_requests` | INTEGER | 否 | `0` |  |
| `api_total` | INTEGER | 否 | `0` |  |
| `fetched` | INTEGER | 否 | `0` |  |
| `inserted` | INTEGER | 否 | `0` |  |
| `updated` | INTEGER | 否 | `0` |  |
| `changed` | INTEGER | 否 | `0` |  |
| `processing` | INTEGER | 否 | `0` |  |
| `success` | INTEGER | 否 | `0` |  |
| `failed` | INTEGER | 否 | `0` |  |
| `error` | TEXT | 是 | 无 |  |
| `detail` | TEXT | 是 | 无 |  |

索引：

```text
idx_poll_runs_started (started_at DESC)
```

### 3.4 `publish_records`

| 字段 | SQLite 类型 | 可空 | 默认值 | 约束 |
| --- | --- | --- | --- | --- |
| `queue_unique_id` | TEXT | 是 | 无 | 主键 |
| `parent_asin` | TEXT | 否 | `''` |  |
| `child_asin` | TEXT | 否 | `''` |  |
| `msku` | TEXT | 否 | `''` |  |
| `fnsku` | TEXT | 否 | `''` |  |
| `item_name` | TEXT | 否 | `''` |  |
| `store_name` | TEXT | 否 | `''` |  |
| `country_name` | TEXT | 否 | `''` |  |
| `marketplace_id` | TEXT | 否 | `''` |  |
| `queue_type` | INTEGER | 是 | 无 |  |
| `queue_type_name` | TEXT | 否 | `''` |  |
| `status` | INTEGER | 是 | 无 |  |
| `status_name` | TEXT | 否 | `''` |  |
| `status_text` | TEXT | 否 | `''` |  |
| `failure_reason` | TEXT | 否 | `''` |  |
| `user_name` | TEXT | 否 | `''` |  |
| `operate_time` | TEXT | 是 | 无 |  |
| `finish_time` | TEXT | 是 | 无 |  |
| `asin_url` | TEXT | 否 | `''` |  |
| `main_image_url` | TEXT | 否 | `''` |  |
| `is_archive` | INTEGER | 否 | `0` |  |
| `revision` | TEXT | 否 | `''` |  |
| `raw_json` | TEXT | 否 | `''` |  |
| `first_seen_at` | TEXT | 否 | 无 |  |
| `last_seen_at` | TEXT | 否 | 无 |  |
| `status_changed_at` | TEXT | 是 | 无 |  |

索引：

```text
idx_records_parent_asin (parent_asin)
idx_records_status (status)
idx_records_operate (operate_time)
idx_records_last_seen (last_seen_at DESC)
```

### 3.5 `record_status_history`

| 字段 | SQLite 类型 | 可空 | 默认值 | 约束 |
| --- | --- | --- | --- | --- |
| `id` | INTEGER | 是 | 自增 | 主键 |
| `queue_unique_id` | TEXT | 否 | 无 |  |
| `parent_asin` | TEXT | 否 | `''` |  |
| `child_asin` | TEXT | 否 | `''` |  |
| `status` | INTEGER | 是 | 无 |  |
| `status_name` | TEXT | 否 | `''` |  |
| `status_text` | TEXT | 否 | `''` |  |
| `failure_reason` | TEXT | 否 | `''` |  |
| `operate_time` | TEXT | 是 | 无 |  |
| `finish_time` | TEXT | 是 | 无 |  |
| `change_kind` | TEXT | 否 | `status_change` |  |
| `observed_at` | TEXT | 否 | 无 |  |

索引：

```text
idx_history_asin (parent_asin, observed_at DESC)
idx_history_queue (queue_unique_id)
```

### 3.6 `follow_sessions`

| 字段 | SQLite 类型 | 可空 | 默认值 | 约束 |
| --- | --- | --- | --- | --- |
| `id` | INTEGER | 是 | 自增 | 主键 |
| `parent_asin` | TEXT | 否 | 无 |  |
| `source` | TEXT | 否 | `api_request` |  |
| `state` | TEXT | 否 | `active` |  |
| `owner` | TEXT | 否 | `''` |  |
| `request_ts` | TEXT | 是 | 无 |  |
| `request_payload` | TEXT | 否 | `''` |  |
| `attempts` | INTEGER | 否 | `0` |  |
| `max_attempts` | INTEGER | 否 | `5` |  |
| `round_started_at` | TEXT | 是 | 无 |  |
| `round_deadline_at` | TEXT | 是 | 无 |  |
| `next_tick_at` | TEXT | 是 | 无 |  |
| `last_tick_at` | TEXT | 是 | 无 |  |
| `baseline_revision` | TEXT | 是 | 无 |  |
| `baseline_observed_at` | TEXT | 是 | 无 |  |
| `action_revision` | TEXT | 是 | `''` |  |
| `last_revision` | TEXT | 是 | 无 |  |
| `last_observed_at` | TEXT | 是 | 无 |  |
| `last_status` | INTEGER | 是 | 无 |  |
| `last_status_name` | TEXT | 否 | `''` |  |
| `last_status_text` | TEXT | 否 | `''` |  |
| `last_failure_reason` | TEXT | 否 | `''` |  |
| `observed_since_round` | INTEGER | 否 | `0` |  |
| `notify_on_failure` | INTEGER | 否 | `1` |  |
| `messages_sent` | INTEGER | 否 | `0` |  |
| `opened_at` | TEXT | 否 | 无 |  |
| `success_at` | TEXT | 是 | 无 |  |
| `closed_at` | TEXT | 是 | 无 |  |
| `close_reason` | TEXT | 否 | `''` |  |
| `notes` | TEXT | 否 | `''` |  |
| `created_at` | TEXT | 否 | 无 |  |
| `updated_at` | TEXT | 否 | 无 |  |

索引：

```text
idx_sessions_state (state, next_tick_at)
UNIQUE idx_sessions_active_asin (parent_asin) WHERE state = 'active'
```

### 3.7 `follow_events`

| 字段 | SQLite 类型 | 可空 | 默认值 | 约束 |
| --- | --- | --- | --- | --- |
| `id` | INTEGER | 是 | 自增 | 主键 |
| `session_id` | INTEGER | 是 | 无 | 逻辑引用 `follow_sessions.id` |
| `parent_asin` | TEXT | 否 | `''` |  |
| `event` | TEXT | 否 | 无 |  |
| `detail` | TEXT | 否 | `''` |  |
| `actor` | TEXT | 否 | `''` |  |
| `created_at` | TEXT | 否 | 无 |  |

索引：

```text
idx_events_session (session_id, id DESC)
```

### 3.8 `feishu_messages`

| 字段 | SQLite 类型 | 可空 | 默认值 | 约束 |
| --- | --- | --- | --- | --- |
| `id` | INTEGER | 是 | 自增 | 主键 |
| `kind` | TEXT | 否 | `text` |  |
| `parent_asin` | TEXT | 否 | `''` |  |
| `session_id` | INTEGER | 是 | 无 | 逻辑引用 `follow_sessions.id` |
| `targets` | TEXT | 否 | `''` |  |
| `content` | TEXT | 否 | `''` |  |
| `ok` | INTEGER | 否 | `0` |  |
| `error` | TEXT | 否 | `''` |  |
| `dedupe_key` | TEXT | 否 | `''` |  |
| `created_at` | TEXT | 否 | 无 |  |
| `retried_at` | TEXT | 否 | `''` |  |

索引：

```text
idx_feishu_created (created_at DESC)
idx_feishu_asin (parent_asin, kind, created_at DESC)
```

## 4. PostgreSQL 推荐表结构

为降低首次迁移风险，建议首版 PostgreSQL 保留当前应用的文本时间语义和整数标志语义：

- 时间字段先保持 `TEXT`，避免 `COALESCE(next_tick_at, '')` 等 SQL 立即失效。
- `raw_json` 先保持 `TEXT`，避免当前 Python 代码对 JSON 字符串的处理改变。
- 0/1 标志先保持 `INTEGER`，避免 Python 布尔适配和页面显示变化。
- 自增主键改为 `BIGINT GENERATED BY DEFAULT AS IDENTITY`。
- 数据稳定后，再单独安排 `TIMESTAMPTZ`、`BOOLEAN`、`JSONB` 的原生类型升级。

以下 DDL 使用 `public` 模式：

```sql
BEGIN;

CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE settings (
    key        TEXT PRIMARY KEY,
    value      TEXT,
    updated_at TEXT
);

CREATE TABLE poll_runs (
    id            BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    trigger_name  TEXT NOT NULL DEFAULT 'schedule',
    started_at    TEXT NOT NULL,
    finished_at   TEXT,
    status        TEXT NOT NULL DEFAULT 'running',
    window_start  TEXT,
    window_end    TEXT,
    http_requests INTEGER NOT NULL DEFAULT 0,
    api_total     INTEGER NOT NULL DEFAULT 0,
    fetched       INTEGER NOT NULL DEFAULT 0,
    inserted      INTEGER NOT NULL DEFAULT 0,
    updated       INTEGER NOT NULL DEFAULT 0,
    changed       INTEGER NOT NULL DEFAULT 0,
    processing    INTEGER NOT NULL DEFAULT 0,
    success       INTEGER NOT NULL DEFAULT 0,
    failed        INTEGER NOT NULL DEFAULT 0,
    error         TEXT,
    detail        TEXT
);

CREATE TABLE publish_records (
    queue_unique_id   TEXT PRIMARY KEY,
    parent_asin       TEXT NOT NULL DEFAULT '',
    child_asin        TEXT NOT NULL DEFAULT '',
    msku              TEXT NOT NULL DEFAULT '',
    fnsku             TEXT NOT NULL DEFAULT '',
    item_name         TEXT NOT NULL DEFAULT '',
    store_name        TEXT NOT NULL DEFAULT '',
    country_name      TEXT NOT NULL DEFAULT '',
    marketplace_id    TEXT NOT NULL DEFAULT '',
    queue_type        INTEGER,
    queue_type_name   TEXT NOT NULL DEFAULT '',
    status            INTEGER,
    status_name       TEXT NOT NULL DEFAULT '',
    status_text       TEXT NOT NULL DEFAULT '',
    failure_reason    TEXT NOT NULL DEFAULT '',
    user_name         TEXT NOT NULL DEFAULT '',
    operate_time      TEXT,
    finish_time       TEXT,
    asin_url          TEXT NOT NULL DEFAULT '',
    main_image_url    TEXT NOT NULL DEFAULT '',
    is_archive        INTEGER NOT NULL DEFAULT 0,
    revision          TEXT NOT NULL DEFAULT '',
    raw_json          TEXT NOT NULL DEFAULT '',
    first_seen_at     TEXT NOT NULL,
    last_seen_at      TEXT NOT NULL,
    status_changed_at TEXT
);

CREATE TABLE record_status_history (
    id               BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    queue_unique_id  TEXT NOT NULL,
    parent_asin      TEXT NOT NULL DEFAULT '',
    child_asin       TEXT NOT NULL DEFAULT '',
    status           INTEGER,
    status_name      TEXT NOT NULL DEFAULT '',
    status_text      TEXT NOT NULL DEFAULT '',
    failure_reason   TEXT NOT NULL DEFAULT '',
    operate_time     TEXT,
    finish_time      TEXT,
    change_kind      TEXT NOT NULL DEFAULT 'status_change',
    observed_at      TEXT NOT NULL
);

CREATE TABLE follow_sessions (
    id                    BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    parent_asin           TEXT NOT NULL,
    source                TEXT NOT NULL DEFAULT 'api_request',
    state                 TEXT NOT NULL DEFAULT 'active',
    owner                 TEXT NOT NULL DEFAULT '',
    request_ts            TEXT,
    request_payload       TEXT NOT NULL DEFAULT '',
    attempts              INTEGER NOT NULL DEFAULT 0,
    max_attempts          INTEGER NOT NULL DEFAULT 5,
    round_started_at      TEXT,
    round_deadline_at     TEXT,
    next_tick_at          TEXT,
    last_tick_at          TEXT,
    baseline_revision     TEXT,
    baseline_observed_at  TEXT,
    action_revision       TEXT DEFAULT '',
    last_revision         TEXT,
    last_observed_at      TEXT,
    last_status           INTEGER,
    last_status_name      TEXT NOT NULL DEFAULT '',
    last_status_text      TEXT NOT NULL DEFAULT '',
    last_failure_reason   TEXT NOT NULL DEFAULT '',
    observed_since_round  INTEGER NOT NULL DEFAULT 0,
    notify_on_failure     INTEGER NOT NULL DEFAULT 1,
    messages_sent         INTEGER NOT NULL DEFAULT 0,
    opened_at             TEXT NOT NULL,
    success_at            TEXT,
    closed_at             TEXT,
    close_reason          TEXT NOT NULL DEFAULT '',
    notes                 TEXT NOT NULL DEFAULT '',
    created_at            TEXT NOT NULL,
    updated_at            TEXT NOT NULL
);

CREATE TABLE follow_events (
    id          BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    session_id  BIGINT,
    parent_asin TEXT NOT NULL DEFAULT '',
    event       TEXT NOT NULL,
    detail      TEXT NOT NULL DEFAULT '',
    actor       TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE feishu_messages (
    id          BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    kind        TEXT NOT NULL DEFAULT 'text',
    parent_asin TEXT NOT NULL DEFAULT '',
    session_id  BIGINT,
    targets     TEXT NOT NULL DEFAULT '',
    content     TEXT NOT NULL DEFAULT '',
    ok          INTEGER NOT NULL DEFAULT 0,
    error       TEXT NOT NULL DEFAULT '',
    dedupe_key  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    retried_at  TEXT NOT NULL DEFAULT ''
);

CREATE INDEX idx_poll_runs_started
    ON poll_runs (started_at DESC);

CREATE INDEX idx_records_parent_asin
    ON publish_records (parent_asin);
CREATE INDEX idx_records_status
    ON publish_records (status);
CREATE INDEX idx_records_operate
    ON publish_records (operate_time);
CREATE INDEX idx_records_last_seen
    ON publish_records (last_seen_at DESC);

CREATE INDEX idx_history_asin
    ON record_status_history (parent_asin, observed_at DESC);
CREATE INDEX idx_history_queue
    ON record_status_history (queue_unique_id);

CREATE INDEX idx_sessions_state
    ON follow_sessions (state, next_tick_at);
CREATE UNIQUE INDEX idx_sessions_active_asin
    ON follow_sessions (parent_asin)
    WHERE state = 'active';

CREATE INDEX idx_events_session
    ON follow_events (session_id, id DESC);

CREATE INDEX idx_feishu_created
    ON feishu_messages (created_at DESC);
CREATE INDEX idx_feishu_asin
    ON feishu_messages (parent_asin, kind, created_at DESC);

COMMIT;
```

DDL 暂未声明数据库外键。若希望 PostgreSQL 层面强制引用完整性，可在数据核验后增加：

```sql
ALTER TABLE follow_events
    ADD CONSTRAINT fk_follow_events_session
    FOREIGN KEY (session_id) REFERENCES follow_sessions(id);

ALTER TABLE feishu_messages
    ADD CONSTRAINT fk_feishu_messages_session
    FOREIGN KEY (session_id) REFERENCES follow_sessions(id);
```

当前没有队列记录删除逻辑，可以先不增加 `record_status_history.queue_unique_id` 外键，避免未来归档数据造成约束冲突。

## 5. 数据类型映射

| SQLite | PostgreSQL | 迁移建议 |
| --- | --- | --- |
| `TEXT` | `TEXT` | 直接映射 |
| `INTEGER` 主键 | `BIGINT ... IDENTITY` | 保留原 ID，导入后同步序列 |
| `INTEGER` 计数/状态 | `INTEGER` | 直接映射 |
| 0/1 标志字段 | 首版 `INTEGER` | 后续可改 `BOOLEAN` |
| ISO 时间文本 | 首版 `TEXT` | 后续可改 `TIMESTAMPTZ` |
| `raw_json` 文本 | 首版 `TEXT` | 后续可评估 `JSONB` |
| `AUTOINCREMENT` | `GENERATED BY DEFAULT AS IDENTITY` | 使用 `RETURNING id` 获取新 ID |
| 部分唯一索引 | 部分唯一索引 | PostgreSQL 原生支持 |

## 6. 迁移顺序

由于当前库没有物理外键，导入顺序没有强制依赖，但建议按以下顺序保留逻辑关系：

1. `meta`
2. `settings`
3. `poll_runs`
4. `publish_records`
5. `record_status_history`
6. `follow_sessions`
7. `follow_events`
8. `feishu_messages`

必须保留以下 ID，不能重新生成：

- `poll_runs.id`
- `record_status_history.id`
- `follow_sessions.id`
- `follow_events.id`
- `feishu_messages.id`

否则 `follow_events.session_id` 和 `feishu_messages.session_id` 的关联会失效。

导入后执行序列校准：

```sql
SELECT setval(
    pg_get_serial_sequence('poll_runs', 'id'),
    COALESCE((SELECT MAX(id) FROM poll_runs), 1),
    true
);

SELECT setval(
    pg_get_serial_sequence('record_status_history', 'id'),
    COALESCE((SELECT MAX(id) FROM record_status_history), 1),
    true
);

SELECT setval(
    pg_get_serial_sequence('follow_sessions', 'id'),
    COALESCE((SELECT MAX(id) FROM follow_sessions), 1),
    true
);

SELECT setval(
    pg_get_serial_sequence('follow_events', 'id'),
    COALESCE((SELECT MAX(id) FROM follow_events), 1),
    true
);

SELECT setval(
    pg_get_serial_sequence('feishu_messages', 'id'),
    COALESCE((SELECT MAX(id) FROM feishu_messages), 1),
    true
);
```

## 7. 备份与导出建议

### 7.1 迁移前备份

必须先停止服务写入，再复制 SQLite 文件：

```powershell
docker stop image-upload-monitor
Copy-Item -LiteralPath "E:\ZY2026\图片上传监控系统\data\monitor.db" `
  -Destination "E:\ZY2026\图片上传监控系统\data\monitor.before-postgresql-20261120.db"
```

确认备份文件存在后，再执行导出和 PostgreSQL 导入。

### 7.2 敏感内容

`settings` 表包含自建站密码和令牌。导出时不要把该表内容提交到代码仓库、聊天工具或普通共享目录。

### 7.3 导入后验证

建议至少核对：

```sql
SELECT 'meta', COUNT(*) FROM meta
UNION ALL SELECT 'settings', COUNT(*) FROM settings
UNION ALL SELECT 'poll_runs', COUNT(*) FROM poll_runs
UNION ALL SELECT 'publish_records', COUNT(*) FROM publish_records
UNION ALL SELECT 'record_status_history', COUNT(*) FROM record_status_history
UNION ALL SELECT 'follow_sessions', COUNT(*) FROM follow_sessions
UNION ALL SELECT 'follow_events', COUNT(*) FROM follow_events
UNION ALL SELECT 'feishu_messages', COUNT(*) FROM feishu_messages;
```

逻辑引用验证：

```sql
SELECT COUNT(*) AS orphan_follow_events
FROM follow_events e
WHERE e.session_id IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM follow_sessions s WHERE s.id = e.session_id
  );

SELECT COUNT(*) AS orphan_feishu_messages
FROM feishu_messages m
WHERE m.session_id IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM follow_sessions s WHERE s.id = m.session_id
  );

SELECT COUNT(*) AS orphan_status_history
FROM record_status_history h
WHERE NOT EXISTS (
    SELECT 1 FROM publish_records p
    WHERE p.queue_unique_id = h.queue_unique_id
);
```

三项均应为 `0`。

重复活动会话验证：

```sql
SELECT COUNT(*) AS duplicate_active_asins
FROM (
    SELECT parent_asin
    FROM follow_sessions
    WHERE state = 'active'
    GROUP BY parent_asin
    HAVING COUNT(*) > 1
) t;
```

结果应为 `0`。

## 8. 应用代码改造状态

应用数据库适配已经完成，PostgreSQL 16 与 SQLite 两种模式的端到端自测均为 80/80。

### 8.1 已完成改造

| 位置 | 完成内容 |
| --- | --- |
| `app/db.py` | PostgreSQL / SQLite 双后端、统一 `?` 占位符转换、PostgreSQL DDL |
| `app/db.py` | `INSERT ... RETURNING id`、PostgreSQL 连接池、事务与 schema `search_path` |
| `app/db.py` | SQLite PRAGMA 仅保留在回滚模式 |
| `app/services.py` | PostgreSQL 使用 `strpos`，SQLite 使用 `instr` |
| `app/config.py` | `DB_ENGINE`、`DATABASE_URL`、PostgreSQL 分项参数、连接池参数 |
| `app/routers/api.py` | 配置自检返回数据库引擎和不含密码的连接目标 |
| `requirements.txt` | 增加 `psycopg[binary]` 和 `psycopg_pool` |
| `docker-compose.yml` | 默认设置 `DB_ENGINE=postgresql`，保留 SQLite 卷用于回滚 |
| `scripts/smoke_test.py` | 支持 SQLite 和 PostgreSQL 专用测试库 |
| `scripts/diagnose.py` | 通过统一数据库层兼容两种后端 |

### 8.2 配置建议

不要将完整数据库密码写进代码。建议增加：

```text
DB_ENGINE=postgresql
POSTGRES_HOST=...
POSTGRES_PORT=5432
POSTGRES_DB=...
POSTGRES_USER=...
POSTGRES_PASSWORD=...
POSTGRES_SCHEMA=public
POSTGRES_SSLMODE=require
POSTGRES_POOL_MIN=1
POSTGRES_POOL_MAX=5
```

或者使用单一连接串：

```text
DATABASE_URL=postgresql://<user>:<password>@<host>:<port>/<database>?sslmode=<mode>
```

连接串和密码应通过 secrets、Docker secret 或受控 `.env` 注入，不应出现在 Markdown、接口响应或日志中。

容器环境验证结果：

```text
PostgreSQL 16：建表、索引、IDENTITY、UPSERT、状态机和页面接口通过
SQLite 回滚：完整端到端回归通过
两种模式：各通过 80/80 项检查
DATABASE_URL 方式：连接和查询验证通过
```

### 8.3 事务与并发

- 当前业务是单实例、低并发，但 PostgreSQL 仍有连接建立开销，建议使用小型连接池。
- 保留现有取数锁和跟进判定锁，避免同一实例重复执行。
- 多实例部署时，还需增加数据库租约锁或独立调度器，不能仅依赖进程内锁。
- 数据库连接超时、语句超时和重试策略应显式配置。

## 9. 建议的切换流程

1. 确认目标 PostgreSQL 版本、主机、端口、库名、schema、用户名、密码和 SSL。
2. 在目标库创建独立的监控系统 schema。
3. 执行 PostgreSQL DDL。
4. 停止 `image-upload-monitor` 容器，确保无新写入。
5. 备份 `data/monitor.db`。
6. 导出 8 张表并记录每张表行数。
7. 按顺序导入 PostgreSQL，保留所有整数 ID。
8. 校准 5 个 IDENTITY 序列。
9. 执行行数、逻辑引用和重复活动会话校验。
10. 配置应用 PostgreSQL 连接参数（代码改造已完成）。
11. 在测试库启动应用，执行端到端自测。
12. 检查概览、记录、跟进会话、轮询日志、飞书消息和设置页面。
13. 执行一次手动取数，并确认没有重复创建记录。
14. 发送测试通知并确认消息审计写入 PostgreSQL。
15. 切换正式配置，保留 SQLite 文件和旧镜像用于回滚。

代码和临时 PostgreSQL 16 测试已完成；正式切换仍需提供目标连接参数并执行现有数据迁移。

## 10. 迁移耗时估算

| 工作 | 预计耗时 |
| --- | --- |
| SQLite 备份 | 1～3 分钟 |
| 导出、导入 3,695 行数据 | 1～5 分钟 |
| PostgreSQL 建表和索引 | 1～2 分钟 |
| 数据行数与逻辑关系校验 | 5～10 分钟 |
| 应用数据库驱动和 SQL 兼容改造 | 已完成 |
| PostgreSQL 16 / SQLite 80 项端到端回归 | 已完成 |
| 正式数据导入、校验和切换 | 约 15～30 分钟 |
| 整体剩余迁移窗口 | 通常 30 分钟内 |

当前数据体量很小，代码兼容和回归测试已经完成，剩余瓶颈是正式数据导出、导入和结果核验。

## 11. 回滚要求

- 保留迁移前 `monitor.db` 备份。
- 保留当前 `image-upload-monitor:1.0.0` 镜像。
- 保留旧 `.env` 和 `docker-compose.yml`。
- PostgreSQL 切换后不要立即删除 SQLite 数据。
- 若测试失败，恢复旧 Compose 配置并启动原容器。
- 若 PostgreSQL 已有新写入，回滚前需评估这段时间的数据是否反向同步，不能直接用旧 SQLite 覆盖。

## 12. 仍需确认的目标信息

```text
PostgreSQL 版本：
主机：
端口：
数据库：
schema：
用户名：
密码：
SSL 模式：
是否需要连接池：
目标数据库是否专用于本系统：
是否允许创建表和索引：
切换时间窗口：
测试库地址：
回滚责任人：
```
