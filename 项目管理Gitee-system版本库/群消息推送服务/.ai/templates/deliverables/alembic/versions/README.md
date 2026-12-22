# 数据库迁移约定（versions/ 基线说明）

> 拷到 `<project>/alembic/versions/README.md`。
> 本文件是**约定说明**，不是迁移本体 —— `versions/` 里必须有真实的 `*.py` 迁移文件。
> 用 Flyway / Django migrations / Knex 的项目，把「目录约定」按同类工具改写即可，结论不变。

---

## 1. 为什么必须有这个目录

`Base.metadata.create_all()` 只能"建出当前代码期望的表"，它**不能**：

- 表达"从旧结构演进到新结构"；
- 回滚（线上出问题时退回去）；
- 告诉接手的人"现在库处在哪一版"。

所以规范要求：**结构变更 MUST 走迁移工具，`versions/` 目录真实存在且有 baseline**（`.ai/AI-CODING-RULES.md` CR-9）。空目录、只有 `.gitkeep`、或装了 Alembic 却从没生成过迁移，均视为不达标。

---

## 2. 目录约定

```
alembic/
├── alembic.ini
├── env.py                 # 读取 settings 里的 DSN；禁止硬编码连接串与密码
├── script.py.mako
└── versions/
    ├── README.md          # 本文件
    ├── 20260101090000_baseline.py        # 基线：revision = "20260101090000"
    └── 20260115143000_add_run_id_to_orders.py
```

**命名**：`<YYYYMMDDHHMM>_<动词>_<对象>.py`，动作用 `add` / `drop` / `alter` / `backfill`，一眼能看出这次改了什么。

**链式完整性**：`down_revision` 必须指向上一版；`alembic heads` **MUST** 只有一个 head，出现多个说明有并发分支未合并。

---

## 3. baseline 怎么做

**新库**：第一个迁移就是 baseline，用 `alembic revision --autogenerate -m "baseline"` 生成后**人工复核**再提交。

**已有库（表已经存在）**：不要 autogenerate，否则会生成一堆"重复建表"的语句。做法是：

1. 写一个空的 baseline 迁移（`upgrade()` / `downgrade()` 都是 `pass`）；
2. 对现有库执行 `alembic stamp <baseline_revision>`，标记"库已处于该版本"；
3. 之后的变更从第二个迁移开始正常生成。

---

## 4. 最小配置要点

`alembic.ini`（关键项）：

```ini
[alembic]
script_location = alembic
# 不要把真实 DSN 写在这里，留空由 env.py 从 settings 读取
sqlalchemy.url =
```

`env.py` 要点：

```python
from app.config import get_settings          # 复用项目配置，禁止硬编码
from app.models import Base                  # target_metadata 必须指向真实 Base

config.set_main_option("sqlalchemy.url", get_settings().dsn.get_secret_value())
target_metadata = Base.metadata
```

**MUST NOT**：在 `env.py` / `alembic.ini` 里写死账号密码或内网地址（对应 CR-6）；这些属于 `.env`，不进仓库。

---

## 5. 迁移纪律

1. **可回滚**：每个迁移 **MUST** 实现 `downgrade()`；不可逆操作（删列、删表）要么避免，要么在 `downgrade()` 里写明"不可逆"并在 PR 中显式标注影响面。
2. **两阶段改列**：把「新增列 + 回填 + 切换读写 + 删除旧列」拆成多次发布，避免一次锁表或回滚时数据丢失。
3. **autogenerate 必须人工复核**：它会漏掉索引命名、约束、服务器默认值、数据回填。**MUST NOT** 盲信生成的脚本。
4. **只加不减优先**：新增可为空的列最安全；删列前先确认无代码引用（至少一个发布周期）。
5. **一次迁移只做一件事**：结构变更与数据回填分开，便于定位失败与单独回滚。
6. **CI 校验**：

```bash
alembic heads                      # 必须只有 1 个 head
alembic upgrade head --sql         # 生成 SQL 供人工复核
alembic upgrade head && alembic downgrade -1 && alembic upgrade head   # 在测试库验证可逆
```

---

## 6. 常见坑

| 坑 | 后果 | 规避 |
| --- | --- | --- |
| 装了 Alembic 但 `versions/` 一直空着 | 线上结构靠 `create_all` 漂移，无法回滚 | CI 校验 `versions/` 存在且 head 唯一 |
| 直接改线上表再补脚本 | 多人环境结构不一致 | 先写迁移、再执行，禁止手工改表 |
| `downgrade()` 写 `pass` | 回滚时以为成功，实际结构没退 | 显式标注不可逆 + 上线检查表登记 |
| 大表加列带默认值 | 锁表、业务中断 | 先加可空列 → 后台回填 → 再加约束 |
| 迁移里带了业务数据修正却没记录 | 数据来源不可追溯 | 数据修正单独成迁移并写入 CHANGELOG |
