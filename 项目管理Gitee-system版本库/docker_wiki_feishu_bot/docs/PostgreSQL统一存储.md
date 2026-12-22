# PostgreSQL 统一运行数据存储

## 结论

以下四类运行数据不再以本地文件作为生产主存储：

| 原位置 | PostgreSQL 命名空间 | 内容 |
|---|---|---|
| `monitor-data/` | `monitor` | 群监控 JSONL、详细日志、产品缓存、心跳、停止信号、已处理消息 ID |
| `开发部日常问题记录表汇总自动化/_work/` | `kfw` | 调度配置、群成员缓存、任务日志、通知/写入/规范化证据 |
| `jxspace-framework/*.json` | `framework` | `settings.json`、`tasks.json` 及日期备份 |
| `services/product-service/data/*.json` | `product` | 设计跟进快照、模式 1-4 每日分析结果 |

它们共用现有 PostgreSQL 16 实例的 `hzx_manage` 数据库和以下表：

```sql
CREATE TABLE storage_objects (
    namespace TEXT NOT NULL,
    path TEXT NOT NULL,
    content BYTEA NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (namespace, path)
);
```

`content` 保存原始字节，因此 JSON、JSONL、UTF-8 日志和其他文本文件都能无损迁移。
代码通过根目录 [jxspace_storage.py](../jxspace_storage.py) 提供接近 `Path` 的接口。

## 配置

Compose 已为 `jxspace-api`、`monitor-service`、`product-service`、
`feishu-listener` 和 `kfw-service` 注入：

```env
JXSPACE_STORAGE_DATABASE_URL=postgresql://jxspace:密码@jxspace-db:5432/hzx_manage
```

未配置该变量时，本地开发和测试继续使用原来的文件路径。生产环境一旦配置该变量，
数据库错误会直接抛出，不会静默读写本地文件。

## 首次迁移

迁移脚本会复制、回读并逐对象校验 SHA-256：

```powershell
$env:JXSPACE_STORAGE_DATABASE_URL = "postgresql://jxspace:密码@localhost:7502/hzx_manage"
python .\scripts\migrate_files_to_postgres.py
```

默认不会用较旧的本地文件覆盖较新的数据库对象。只有明确需要回灌历史文件时才使用：

```powershell
python .\scripts\migrate_files_to_postgres.py --overwrite
```

## 常用查询

```sql
-- 各命名空间对象数和数据量
SELECT namespace,
       COUNT(*) AS objects,
       pg_size_pretty(SUM(octet_length(content))) AS size
FROM storage_objects
GROUP BY namespace
ORDER BY namespace;

-- 查看某类文件
SELECT path, octet_length(content), updated_at
FROM storage_objects
WHERE namespace = 'product'
ORDER BY path DESC;

-- 读取 JSON 内容
SELECT convert_from(content, 'UTF8')::jsonb
FROM storage_objects
WHERE namespace = 'framework' AND path = 'settings.json';
```

## 备份与恢复

对象表属于 `hzx_manage`，常规 PostgreSQL 备份会一并覆盖：

```powershell
docker exec jxspace-db pg_dump -U jxspace -d hzx_manage -Fc `
  -f /tmp/hzx_manage.dump
docker cp jxspace-db:/tmp/hzx_manage.dump .\backup\hzx_manage.dump
```

恢复前停止写入服务，恢复后再启动：

```powershell
docker cp .\backup\hzx_manage.dump jxspace-db:/tmp/hzx_manage.dump
docker exec jxspace-db pg_restore -U jxspace -d hzx_manage --clean --if-exists `
  /tmp/hzx_manage.dump
```
