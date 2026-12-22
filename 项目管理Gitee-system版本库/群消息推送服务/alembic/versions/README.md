# 数据库迁移约定（versions/ 基线说明）

> 本项目结构变更 **MUST** 走 Alembic；`versions/` 里必须有真实的 `*.py` 迁移。
> 本文件只说明约定，不是迁移本体。

---

## 1. 为什么必须有这个目录

`CREATE TABLE IF NOT EXISTS`（`app/db.py` 的 `init_schema()`）只能"建出当前代码期望的表"，它**不能**：

- 表达"从旧结构演进到新结构"；
- 回滚（线上出问题时退回去）；
- 告诉接手的人"现在库处在哪一版"。

因此：**结构变更 MUST 走迁移工具，`versions/` 真实存在且有 baseline**（CR-9.2、N-9）。

> 现状说明：`init_schema()` 仍保留为**启动兜底**（保证单容器冷启动可用），
> 但它不是结构变更的唯一来源。结构变更的权威路径是 Alembic。

---

## 2. 目录约定

```
alembic/
├── alembic.ini            # 只放配置，不放 DSN
├── env.py                 # 从 app.config.settings 读取连接串（禁止硬编码）
├── script.py.mako
└── versions/
    ├── README.md
    └── 20261008090000_baseline.py     # 基线：revision = "20261008090000"
```

**命名**：`<YYYYMMDDHHMM>_<动词>_<对象>.py`，动作用 `add` / `drop` / `alter` / `backfill`。

**链式完整性**：`down_revision` 必须指向上一版；`alembic heads` **MUST** 只有一个 head。

---

## 3. 已有库怎么接入（本项目当前情况）

线上 `data/alerts.db` 已存在，做法：

```bash
# 1) 确认库结构与基线一致（本项目基线已包含 run_id 列）
#    若库中缺 run_id，app/db.py 的 _ensure_columns() 会在启动时幂等补齐
# 2) 把库标记为已处于基线版本
ALERT_DB_PATH=/app/data/alerts.db alembic stamp 20261008090000
# 3) 之后的结构变更从第二个迁移开始
alembic revision -m "add_xxx"
alembic upgrade head
```

---

## 4. 常用命令

```bash
alembic heads                       # 必须只有 1 个 head
alembic upgrade head                # 应用迁移
alembic upgrade head --sql          # 只生成 SQL，人工复核
alembic downgrade -1                # 回滚一步
alembic current                     # 当前版本
```

---

## 5. 迁移纪律

1. 每个迁移 **MUST** 实现 `downgrade()`；不可逆操作必须在 PR 中显式标注影响面。
2. 一次迁移只做一件事：结构变更与数据回填分开。
3. 只加不减优先：新增可为空的列最安全；删列前确认无代码引用（至少一个发布周期）。
4. **MUST NOT** 在 `alembic.ini` / `env.py` 写死账号密码或内网地址。
5. SQLite 的 ALTER 能力有限，`env.py` 已开启 `render_as_batch=True`；改列/加约束请用 batch 模式。
