# AI_RULES.md — 企业级 AI 编码红线（项目副本）

> 完整版见团队规范库 `.ai/`（v1.1.0）；本文件为自包含精简版。
> 分级：`MUST` 阻断合并 ｜ `SHOULD` 偏离需说明 ｜ `MAY` 推荐。

## 一、10 条硬红线

- 禁 `print`（生产代码用 `logging`）。
- 禁裸 `except:`、禁 `except Exception: pass`；只在边界捕获并转领域异常。
- 禁"失败报成功"：空结果 / 字段缺失 / 解析失败必须与"本来没数据"区分并可告警。
- 禁硬编码密钥、内网地址、账号、群 ID；敏感项用 `SecretStr` + `.env.example`。
- 禁测试连生产库或真实外部账号。
- 禁非原子写共享文件、禁无锁并发。
- 禁相对导入与 `sys.path` 注入；一律绝对导入，包必须能 `pip install -e .`。
- 禁产出数据缺 `run_id` / 时间 / 规则版本。
- 禁无 CI 合并主分支（本仓库为已登记例外，用 `pytest` 本地校验替代）。
- 禁无回滚方案上生产。

## 二、10 项企业级能力（合格线）

1. 可安装包与版本元数据（`pyproject.toml` + CHANGELOG）—— 已满足；
2. CI/CD 门禁 —— **例外未接入**（见 `docs/project-profile.md`）；
3. 依赖锁定与可信来源 —— 部分满足（无 lock，来源 HTTPS）；
4. 契约/集成测试 —— 已满足（`tests/test_feishu_contract.py`）；
5. 可观测性（`run_id` + `exc_info` + 轮转 + 健康检查）—— 已满足；
6. 并发与幂等保护 —— 单进程 + 事务 + 群发落库回归测试；
7. 数据可追溯（`run_id` + Alembic `versions/` 基线）—— 已满足；
8. 运维开关（`dry_run` + 超时/行数可配）—— 已满足；
9. 敏感面治理（SecretStr + 不入镜像 + 日志脱敏）—— 已满足；
10. 文档（README 十项俱全且与实现一致）—— 已满足。

## 三、结构与代码约定

- 分层：`routers`(handlers) → `services` → `ports`；具体客户端只在 `app/bootstrap.py` 装配。
- 依赖方向单向，禁止循环依赖与跨层直连数据库。
- 类型：函数 100% 标注；`mypy --strict` 已配置（工具未装时为待办）。
- 规模：圈复杂度 ≤10、参数 ≤5、嵌套 ≤4；函数/文件长度是参考值，禁止为凑指标机械拆分。
- 外部调用：超时 + `tenacity` 重试（仅可重试异常、指数退避、上限、`reraise=True`）。
- 配置：`pydantic-settings` 唯一来源；业务代码不读 `os.environ`；校验失败不回显输入值。
- 日志：分级正确、失败带 `exc_info`、敏感信息脱敏、必须轮转与保留。
- 数据：业务口径唯一事实源；结构变更走 Alembic。

## 四、评审与测试

- PR 必须含：意图 / 影响面 / 验证证据（命令+输出）/ 风险与回滚 / 例外申请。
- P0（数据损坏、泄密、静默错误）与 P1（违反 MUST）禁止合并。
- AI 生成代码：作者必须能解释；必须有可复现证据；禁止无测试大改。
- 测试必须离线可跑、用测试库与临时目录；核心域覆盖 ≥90%，新增代码 ≥90%。
- 不得为让测试变绿而放宽断言。

## 五、提交前自检

```bash
pytest -q                                              # 全部用例应通过
rg -n "print\(" --glob "*.py" app/                    # 应为空
rg -n "except\s*:|except Exception:\s*pass" --glob "*.py" app/   # 应为空
rg -n "os\.environ" --glob "*.py" app/ | rg -v config.py         # 应为空
rg -c "run_id" --glob "*.py" app/                     # 应有
```

## 六、例外

无法遵守 `MUST` 时不得静默绕过：写「条款 + 原因 + 影响面 + 补偿措施 + 期限」，登记到 `docs/project-profile.md`。
