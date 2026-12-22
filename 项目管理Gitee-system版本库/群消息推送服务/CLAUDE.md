# CLAUDE.md — 项目级 AI 编码约定（适配层）

> 本文件是团队规范库 `.ai/`（v1.1.0）的薄适配层，只放红线摘要。
> 完整规范见 `.ai/AI-CODING-RULES.md`、`AI-CODE-REVIEW.md`、`AI-SECURITY-RULES.md`、`AI-TESTING-RULES.md`。
> 与本文件冲突时以 `.ai/` 完整版为准；模型偏好不得覆盖团队规范。

## 你必须遵守的红线（违反即视为未完成）

- 禁止 `print`：生产代码用 `logging`。
- 禁止裸 `except:`、禁止 `except Exception: pass`；只在边界捕获并转领域异常（`app/exceptions.py`）。
- 禁止"失败报成功"：空结果 / 字段缺失 / 解析失败必须与"本来没数据"区分并可告警。
- 禁止硬编码密钥、内网地址、账号、群 ID；敏感项用 `SecretStr`，只提交 `.env.example`。
- 禁止测试连生产库、生产账号、真实外部系统。
- 禁止非原子写共享文件、无锁并发。
- 禁止相对导入与 `sys.path` 注入；一律绝对导入。
- 禁止产出数据缺少 `run_id` / 时间 / 规则版本。
- 禁止无回滚方案上生产（CI 门禁为已登记例外，见 `docs/project-profile.md`）。

## 写代码时的默认约定

- 布局：平铺包 `app/`；分层 `routers`(handlers) → `services` → `ports`；具体客户端只在 `app/bootstrap.py` 装配。
- 配置：唯一来源 `app/config.py`（pydantic-settings + SecretStr）；业务代码**不得**直接读 `os.environ`。
- 类型：所有函数完整标注；`mypy --strict` 已配置。
- 规模：圈复杂度 ≤10、参数 ≤5、嵌套 ≤4；不要为凑指标机械拆分。
- 外部调用：必须有超时 + `tenacity` 重试（仅可重试异常）。**注意**：飞书消息发送刻意不自动重试（非幂等，重试会重复推送）。
- 日志：分级正确、失败带 `exc_info`、敏感信息脱敏、文件日志轮转。
- 数据：结构变更走 Alembic（`alembic/versions/`）；`app/db.py` 的 `init_schema()` 只是启动兜底。
- 不可随意改：`app/columns.py` 与 `app/messages.py` 是核心计算/渲染逻辑，改动必须先补测试。

## 交付前必须做

- 跑通：`pytest -q`（离线即可，不连生产库、不连外网）；
- 改库结构时：`alembic upgrade head` 并确认 `alembic heads` 只有一个 head；
- 同步更新：`.env.example`、`CHANGELOG.md`、README / `接口文档.md` 中受影响的章节；
- 给出**验证证据（命令 + 输出）**，并说明风险与回滚方式。

## 例外

无法遵守某条 `MUST` 时不要静默绕过：登记到 `docs/project-profile.md` 的「例外登记」表（条款 + 原因 + 影响面 + 补偿措施 + 期限）。
