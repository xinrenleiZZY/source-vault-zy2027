# AGENTS.md — 多智能体协作约定（适配层）

> 本文件是团队规范库 `.ai/`（v1.1.0）的薄适配层，只写红线与工作流摘要。
> **冲突时以 `.ai/` 完整版为准**；母版为 `.ai/AI-CODING-RULES.md`。

## 本仓库事实（先读这条）

- 布局：平铺包 `app/`（**不是** `src/`；团队规范允许保留现有目录，但要求 `pyproject.toml` 可安装）。
- 端口：7609；部署：`docker compose up -d --build`。
- 核心计算逻辑在 `app/columns.py`（解析/严重度）与 `app/messages.py`（渲染），**改动需特别谨慎并补测试**。
- 本地校验（无需 Docker、无需外网）：`pytest -q`。
- 规范正文：`.ai/AI-CODING-RULES.md`、`.ai/AI-CODE-REVIEW.md`、`.ai/AI-SECURITY-RULES.md`、`.ai/AI-TESTING-RULES.md`。

## 协作原则

- **改动前先读规范与代码**：理解现有分层与约定再动笔；禁止在无测试覆盖区域做大规模重写。
- **小步提交**：一次只做一件事；禁止把格式化/重构混进功能变更。
- **证据优先**：任何"已测试/已修复/性能更好"的结论必须附命令与输出。
- **不做无法解释的代码**：提交者必须能解释 AI 生成的每一段逻辑。

## 红线

- 禁 `print`；禁裸 `except` / `except Exception: pass`；
- 禁"失败报成功"（空结果/字段缺失必须可告警）；
- 禁硬编码密钥/内网地址/账号/群 ID；敏感项用 `SecretStr`，只提交 `.env.example`；
- 禁测试连生产库或真实外部系统（本仓库测试用临时库 + 打桩网络边界）；
- 禁非原子写共享文件、禁无锁并发；
- 禁相对导入与 `sys.path` 注入（一律绝对导入）；
- 禁产出数据缺 `run_id`/时间/规则版本；
- 禁无 CI 合并主分支、禁无回滚方案上生产（当前 CI 为已登记例外）。

## 工作流

1. 探索：读 README、`.ai/`、目标模块与 `tests/`；
2. 计划：写清改动范围、影响面、验证方式；
3. 实施：保持既有分层（handlers=routers → services → ports ← 组合根装配 clients）；
4. 验证：`pytest -q`；改库结构时 `alembic upgrade head`；必要时 dry-run；
5. 交付：同步更新 `.env.example` / `CHANGELOG.md` / README / `接口文档.md`；
6. 例外：无法遵守 `MUST` 时登记到 `docs/project-profile.md`，不得静默绕过。

## 禁止行为

- 为了让测试变绿而放宽或删除断言；
- 把生产数据、真实凭据、客户信息写入代码、日志、测试样本或提交信息；
- 修改 `.ai/` 规范本身（需 owner 评审）。
