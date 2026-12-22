# PostgreSQL 数据层与迁移手册

## 1. 当前拓扑

```text
FastAPI :7650
  └─ DATABASE_URL
      └─ PostgreSQL 16.16 192.168.40.140:5432
          └─ database=logistics_realtime, user=logistics
```

生产 API 直接通过 `.env` 的 `DATABASE_URL` 连接中心 PostgreSQL。连接密码只保存在
`.env` 中，不写代码、接口、日志或本文档。

## 2. 结构

- PostgreSQL 结构：`app/migrations/postgresql/*.sql`
- 版本表：`schema_migrations`
- 业务表：`shipment_items`、`logistics_history`、`import_batches`、`push_batches`、
  `data_requests`、`cost_sync_runs`、`cost_records`、`cost_field_values`、`cost_fields`、`meta`
- SQLite 的 `0001`-`0004` 迁移仍保留，仅用于旧库检查、迁移和测试。

## 3. 首次迁移

```powershell
cd "E:\ZY2026\物流追踪实时库"

# 先确保中心 PostgreSQL 已创建 logistics_realtime 数据库和 logistics 用户
.\.venv\Scripts\python.exe -m app.handlers.cli migrate

# 把旧 SQLite 导入空目标库
.\.venv\Scripts\python.exe -m app.handlers.cli import-sqlite `
  --sqlite-path "data\logistics.db"
```

迁移命令使用 SQLite 的单一读快照，并在 PostgreSQL 单事务内复制全部表。
旧文件不会被删除或修改。目标库已有数据时会拒绝执行；确认覆盖时显式加
`--replace`。

## 4. 校验

```powershell
.\.venv\Scripts\python.exe -m app.handlers.cli doctor

docker run --rm -e PGPASSWORD=$env:PGPASSWORD postgres:16-alpine `
  psql -h 192.168.40.140 -p 5432 -U logistics -d logistics_realtime -c "
SELECT 'shipment_items', count(*) FROM shipment_items
UNION ALL SELECT 'logistics_history', count(*) FROM logistics_history
UNION ALL SELECT 'cost_records', count(*) FROM cost_records;"
```

## 5. PostgreSQL 到中心库同步

历史 SQLite 切换已通过 `import-sqlite` 完成。后续本机 PostgreSQL 与中心 PostgreSQL
同步使用一致性逻辑快照：

```powershell
# 先停止 API 写入，并对目标库做保护性备份
docker compose stop api

# 从源库导出 custom-format 快照；目标库恢复前也应先 pg_dump 备份
# 将源库快照 pg_restore 到目标库
docker run --rm -e PGPASSWORD=$env:PGPASSWORD postgres:16-alpine `
  pg_restore -h 192.168.40.140 -p 5432 -U logistics -d logistics_realtime `
  --clean --if-exists --no-owner --no-privileges --exit-on-error source.dump

# 将 .env 的 DATABASE_URL 指向中心库，再启动 API
docker compose up -d --build api
docker compose ps
curl.exe http://127.0.0.1:7650/readyz
```

恢复完成后必须比对全部表的行数和内容校验和；任何不一致都不应切换 API。

## 6. 备份与恢复

```powershell
New-Item -ItemType Directory -Force "data\backups" | Out-Null
docker run --rm -e PGPASSWORD=$env:PGPASSWORD postgres:16-alpine `
  pg_dump -h 192.168.40.140 -p 5432 -U logistics -d logistics_realtime -Fc `
  > "data\backups\logistics_$(Get-Date -Format yyyyMMdd_HHmm).dump"
```

恢复前停止 `api`，再使用 `pg_restore --clean --if-exists`；恢复后检查结构版本、
各表条数、`/readyz` 和业务查询。

## 7. 接入中心数据库

当前即使用中心库。切换目标时只需修改 `DATABASE_URL` 并执行 `logistics migrate`。
中心库若启用 TLS、连接池或只读副本，应把相应参数放入连接串，
并由平台通过环境变量注入，禁止提交真实连接串。

当前仓储每次调用建立独立 psycopg 连接。高并发接入中心库前应评估连接上限，后续可替换为
`psycopg_pool.ConnectionPool`，业务层和 SQL 无需变化。
