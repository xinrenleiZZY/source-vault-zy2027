# 技术栈映射：PostgreSQL

> 派生文件。约束来自 `.ai/AI-CODING-RULES.md`，本文件只做手段替换。
> 适用：PostgreSQL 16（Docker 编排内）。

---

## 1. 工具映射

| 母版要求 | 母版举例 | 本栈等价物 | 必须满足的不变量 |
| --- | --- | --- | --- |
| 结构变更可追溯 | Alembic | Alembic / Flyway / dbmate / goose（任选其一） | `versions/` 真实存在且有 baseline；head 唯一 |
| 迁移执行责任 | — | 独立 job / 一次性容器执行 | **禁止**应用多副本启动时各跑一次 |
| 敏感面治理 | `SecretStr` | 密码单一来源；应用账号**非 superuser** | 密码不进仓库、不进镜像 |
| 并发安全 | 跨进程锁 | 事务 + 唯一约束 + `SELECT ... FOR UPDATE` | 重复执行不产生重复数据 |
| 可观测 | `run_id` 日志 | 审计列 + `pg_stat_statements` + 慢查询日志 | 能用 `run_id` 串起日志与数据 |
| 备份与恢复 | —（母版未写） | `pg_dump` 定期 + **恢复演练** | 没演练过的备份不算备份 |

---

## 2. 本栈特有风险

1. **端口暴露到宿主机**
   `ports: - "8502:5432"` 让数据库直接对宿主（乃至局域网）开放，只靠弱口令守着。**MUST** 删掉，只留编排内网互通；需要调试时用 `docker compose exec` 或临时端口加白名单。
2. **密码来源必须单一**
   若容器读 `${DB_PASSWORD:-默认值}`，而应用连接串里硬编码另一个值，就会出现"改了 `DB_PASSWORD` 反而连不上"的陷阱——这是"同一口径两处定义"的典型现场（母版 CR-9 第 3 条）。两者 **MUST** 同源。
3. **应用账号最小权限**
   不要用 `postgres` 超级用户跑应用；按库/表/序列授予最小权限，禁止 `SUPERUSER`、`CREATEDB`。
4. **DDL 会锁表**
   大表加列带默认值、加索引都会长时间持锁。用 `CREATE INDEX CONCURRENTLY`；加列先加**可空**列，回填后再加约束（对应母版第 9 章"两阶段改列"）。
5. **时区**
   统一用 `timestamptz` 存 UTC，展示时再转本地；**MUST NOT** 用不带时区的 `timestamp` 存事件时间。
6. **备份与恢复**
   必须有定期备份 + **恢复演练记录**（时间、环境、耗时、结果），并写进 `docs/runbook.md`；明确 RPO/RTO。
7. **连接池**
   `max_connections` 要按「应用副本数 × 每副本池大小」留足余量；连接不释放会耗尽，表现为"随机超时"。
8. **镜像与升级**
   固定到 digest（不用 `latest`）；大版本升级（16 → 17）**MUST** 先在 staging 演练 `pg_upgrade`。
9. **审计留痕**
   业务表至少要有 `created_at` / `updated_at`；关键表加 `run_id` / `source`；删除走软删（对应母版第 9 章）。

---

## 3. 落地片段

编排侧的收敛写法（数据库不对外、凭据同源）：

```yaml
services:
  db:
    image: postgres:16-alpine
    # 注意：不要写 ports: —— 只在编排内网可达
    environment:
      - POSTGRES_PASSWORD=${DB_PASSWORD:?DB_PASSWORD 必须显式提供}
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U hzx -d hzx_manage"]

  api:
    environment:
      # 与应用使用同一个变量，保证同源
      - DATABASE_URL=postgresql://hzx:${DB_PASSWORD}@db:5432/hzx_manage
```

> `:?` 的写法是关键：`:-默认值` 会静默使用默认密码（正是母版 CR-6 禁止的"静默降级"），`:?` 则在变量缺失时直接启动失败。

---

## 4. 需要调整的母版条款

| 母版条款 | 本栈如何满足 |
| --- | --- |
| 「迁移工具（Alembic 等）」 | 母版要求的是"有版本、可回滚、能回答现在是哪一版"，不绑定具体工具。本栈任选一种即可，但**执行者必须是独立 job** |
| 「禁明文 HTTP / 锁 commit hash」 | 数据库连接 **MUST** 走内网或 TLS；跨网段连接 **MUST** 启用 `sslmode=require` |
