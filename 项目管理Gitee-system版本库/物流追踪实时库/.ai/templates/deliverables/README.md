# 交付物模板（L3 / Enterprise 模式）

> 这套模板解决一个具体问题：规范要求 Enterprise 模式交付「运行手册 + 上线检查表 + 迁移基线」，但如果没有骨架，AI 与开发者会各自编一份，甚至只写一句"已就绪"就算完。
> **用法**：拷到项目对应位置 → 逐项填写 → 不适用的写 `N/A` 并说明原因。

---

## 1. 目录映射

| 模板 | 拷贝到项目的位置 | 何时必需 |
| --- | --- | --- |
| `docs/runbook.md` | `<project>/docs/runbook.md` | Enterprise（L3）标配 |
| `docs/release-checklist.md` | `<project>/docs/release-checklist.md` | 每次上生产前使用 |
| `alembic/versions/README.md` | `<project>/alembic/versions/README.md` | 项目有数据库时 |

> `alembic/` 那份是**约定说明**，不是迁移脚本本体：它规定命名、baseline 与回滚做法。拷进去以后**不要**用它替换真实的迁移文件（`versions/` 里必须有真实的 `*.py` 迁移）。
> 若项目用 Flyway / Django migrations / Knex 等，把该文件的「目录约定」一节按同类工具改写，结论不变：**结构变更必须走迁移工具，`versions/` 真实存在且有 baseline**。

---

## 2. 使用纪律

1. **不允许空模板交付**：每个 `TODO` 要么填上，要么显式写 `N/A + 原因`。留 `TODO` 视为未交付。
2. **运行手册由实际跑过的人填**：值班电话、日志路径、重启命令必须是真的执行过一遍才写，凭猜写的运行手册在事故当天会失效。
3. **检查表必须附证据**：每项填「执行了什么命令 + 看到什么输出摘要」。**空勾 = 未通过**（对应 `.ai/AI-CODING-RULES.md` 的"不夸大"底线）。
4. **模板随项目演进**：项目新增外部依赖、新增定时任务、新增密钥时，运行手册 **MUST** 同步更新，否则视为文档与实现不符（违反 CR-13）。

---

## 3. 与规范的关系

| 本模板 | 对应条款 |
| --- | --- |
| `docs/runbook.md` | `.ai/README.md` §3 能力 10；`AI-CODE-REVIEW.md` 附录 A 第 10 项 |
| `docs/release-checklist.md` | `AI-CODE-REVIEW.md` 附录 A（本模板是其可勾选扩展版） |
| `alembic/versions/README.md` | `AI-CODING-RULES.md` CR-9（数据可追溯与审计） |
