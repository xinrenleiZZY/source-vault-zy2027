# AI_RULES.md — 企业级 AI 编码红线（项目副本）

> 用法：拷到项目根目录。完整版见团队规范库 `.ai/`（v1.0.0）；本文件为自包含精简版。
> 分级：`MUST` 阻断合并 ｜ `SHOULD` 偏离需说明 ｜ `MAY` 推荐。

## 一、10 条硬红线

- 禁 `print`（生产代码用 `logging`；CLI 只允许机器可读结果写 stdout）。
- 禁裸 `except:`、禁 `except Exception: pass`；只在边界捕获并转领域异常。
- 禁"失败报成功"：空结果 / 字段缺失 / 解析失败必须与"本来没数据"区分并可告警。
- 禁硬编码密钥、内网地址、账号、群 ID；敏感项用 `SecretStr` + `.env.example`。
- 禁测试连生产库或真实外部账号。
- 禁非原子写共享文件、禁无锁并发。
- 禁相对导入与 `sys.path` 注入；一律绝对导入，包必须能 `pip install -e .`。
- 禁产出数据缺 `run_id` / 时间 / 规则版本。
- 禁无 CI 合并主分支（lint → 类型 → 测试 → 覆盖率 → 构建）。
- 禁无回滚方案上生产。

## 二、10 项企业级能力（合格线）

- 可安装包与版本元数据（`pyproject.toml` + `pip install -e .` + CHANGELOG）；
- CI/CD 门禁（lint + mypy + pytest + 覆盖率 + 构建，失败阻断）；
- 依赖锁定与可信来源（lock 文件 + HTTPS + 私库锁 commit hash）；
- 契约/集成测试（外部接口录制回放或 schema 快照）；
- 可观测性（结构化日志 + `run_id` + `exc_info` + 轮转 + 健康检查）；
- 并发与幂等保护（跨进程锁/事务 + 原子写 + 可重入）；
- 数据可追溯（产出带 `run_id`/时间/`logic_version`；结构变更走迁移工具）；
- 运维开关（`--dry-run` + 可取消 + 限速/并发/超时可配）；
- 敏感面治理（密钥不入库不入镜像 + 日志脱敏 + 导出物权限与保留期）；
- 文档（README 十项俱全且与实现一致）。

## 三、结构与代码约定

- 布局：`src/<pkg>/{config,exceptions}.py` + `models/ services/(ports.py) clients/ handlers/ utils/ bootstrap.py`。
- 依赖方向：`handlers → services → (models, ports) ← clients → models`；services **不得** import clients。
- 类型：所有函数 100% 标注；`mypy --strict` 通过。
- 规模：圈复杂度 ≤10、参数 ≤5、嵌套 ≤4；函数 ≤50 行、文件 ≤300 行为**参考值**，禁止为凑指标机械拆分。
- 外部调用：超时 + `tenacity` 重试（仅可重试异常、指数退避、上限、`reraise=True`）。
- 配置：`pydantic-settings` 唯一来源；不直接读 `os.environ`；校验失败不回显输入值。
- 日志：分级正确、失败带 `exc_info`、敏感信息脱敏、必须轮转与保留。
- 数据：业务口径唯一事实源；产出可追溯；结构变更走 Alembic 等迁移工具。

## 四、评审与测试

- PR 必须含：意图 / 影响面 / **验证证据（命令+输出）** / 风险与回滚 / 例外申请。
- P0（数据损坏、泄密、静默错误）与 P1（违反 MUST）**禁止合并**。
- AI 生成代码：作者必须能解释；必须有可复现证据；禁止无测试大改。
- 测试必须离线可跑、用测试库与临时目录；核心域覆盖 ≥90%，新增代码 ≥90%。
- 不得为让测试变绿而放宽断言（修改断言需在 PR 说明理由）。

## 五、提交前自检

```bash
ruff check . && mypy src && pytest -q
grep -rn "print(" --include=*.py src/          # 应为空
grep -rn "except\s*:" --include=*.py .         # 应为空
grep -rn "run_id" --include=*.py src/ | head   # 应有
```

## 六、例外

无法遵守 `MUST` 时不得静默绕过：写「条款 + 原因 + 影响面 + 补偿措施 + 期限」，由规范 owner 批准。
