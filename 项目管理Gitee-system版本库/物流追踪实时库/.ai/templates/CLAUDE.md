# CLAUDE.md — 项目级 AI 编码约定（适配层）

> 用法：把本文件拷到项目根目录。它是 `.ai/` 规范库的**薄适配层**，只放红线摘要；
> 完整规范见团队规范库 `.ai/`（`AI-CODING-RULES.md`、`AI-CODE-REVIEW.md`、`AI-SECURITY-RULES.md`、`AI-TESTING-RULES.md`）。
> 规范版本 v1.0.0。与本文件冲突时以 `.ai/` 完整版为准；模型偏好不得覆盖团队规范。

## 你必须遵守的红线（违反即视为未完成）

- 禁止 `print`：生产代码用 `logging`；只有 CLI 的机器可读结果可写 stdout。
- 禁止裸 `except:`、禁止 `except Exception: pass`；只在边界捕获并转领域异常。
- 禁止"失败报成功"：空结果 / 字段缺失 / 解析失败必须与"本来没数据"区分并可告警。
- 禁止硬编码密钥、内网地址、账号、群 ID；敏感项用 `SecretStr`，只提交 `.env.example`。
- 禁止测试连生产库、生产账号、真实外部系统。
- 禁止非原子写共享文件、无锁并发；写文件用 temp + `os.replace`，共享资源加跨进程锁。
- 禁止相对导入与 `sys.path` 注入；一律绝对导入，包必须能 `pip install -e .`。
- 禁止产出数据缺少 `run_id` / 时间 / 规则版本。
- 禁止无 CI 合并主分支；lint → 类型 → 测试 → 覆盖率 → 构建必须全绿。
- 禁止无回滚方案上生产。

## 写代码时的默认约定

- 分层：`src/<pkg>/{models,services,clients,handlers,utils}` + `bootstrap.py`（组合根）+ `config.py` + `exceptions.py`；
  依赖方向：`handlers → services → (models, ports) ← clients → models`，services 不得 import clients。
- 类型：所有函数 100% 标注；`mypy --strict` 通过。
- 规模：圈复杂度 ≤10、参数 ≤5、嵌套 ≤4；函数 ≤50 行、文件 ≤300 行是参考值，**不要为凑指标机械拆分**。
- 外部调用：必须有超时 + `tenacity` 重试（仅可重试异常、指数退避、上限、`reraise=True`）。
- 配置：唯一来源 `pydantic-settings`；业务代码不直接读 `os.environ`；校验失败不得回显输入值。
- 日志：分级正确、失败带 `exc_info`、敏感信息脱敏、必须有轮转与保留。
- 产出：含 `run_id`、生成时间、`logic_version`；业务口径只允许一处定义。

## 交付前必须做

- 跑通：`ruff check .`、`mypy src`、`pytest`；
- 更新 `.env.example`、`CHANGELOG.md`、README 中受影响的章节；
- 在 PR 中给出**验证证据（命令 + 输出）**，并说明风险与回滚方式。

## 例外

无法遵守某条 `MUST` 时不要静默绕过：在 PR 里写明「条款 + 原因 + 影响面 + 补偿措施 + 期限」，由规范 owner 批准。
