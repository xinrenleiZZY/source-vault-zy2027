# 正反例代码索引

每个例子都对应 `.ai/` 规范中的具体条款；**反例全部来自本团队真实项目审计**（已脱敏）。

## good-examples/

| 文件 | 对应条款 | 说明 |
| --- | --- | --- |
| `pyproject.toml` | CR-1 / CR-3 / CR-10 / CR-11 | 可安装包、版本单一来源、依赖与 dev 分组、ruff/mypy/pytest 配置 |
| `ci.yml` | CR-11 / TS-8 / RV-5 | 门禁流水线：lint → 类型 → 测试+覆盖率 → 构建 |
| `imports_layout.py` | CR-2 | 绝对导入、分层依赖方向、组合根注入、`ports.py` 端口 |
| `error_handling.py` | CR-5 | 领域异常 + 错误码、边界捕获、tenacity 重试、不静默 |
| `config_secrets.py` | CR-6 | `BaseSettings` + `SecretStr`、校验失败不回显输入值、无环境硬编码 |
| `observability.py` | CR-7 / CR-9 | `run_id`、结构化日志、脱敏、轮转、产出可追溯 |
| `atomic_write.py` | CR-8 | temp + `os.replace` 原子写 + 跨进程锁 + 幂等 |
| `test_isolation.py` | TS-2 / TS-5 | 临时库/临时目录/假时钟/仅 mock 边界 |
| `batch_idempotent.py` | CR-8 / CR-9 / CR-12 | 批量可重入、断点续跑、dry-run、审计列 |

## bad-examples/

| 文件 | 违反条款 | 真实后果 |
| --- | --- | --- |
| `relative_import_and_cwd_path.py` | CR-2 / N-4 | 移动文件即失效；换工作目录即找不到路径 |
| `bare_except_silent.py` | CR-5 / N-2 | 故障被吞，页面显示"无数据"而非报错 |
| `secret_leak.py` | SR-1 / CR-6 / N-3 | 真实 token 进 Git；密码回显进日志 |
| `silent_empty_result.py` | CR-5 / N-7 | 接口字段缺失被当 0，程序报成功且写入 0 行 |
| `nonatomic_shared_file.py` | CR-8 / N-6 | 中断留半行、并发重复写、Excel 科学计数法 hack 污染数据 |
| `test_hits_prod.py` | TS-2 / N-5 | 单测读生产库，结果随数据波动且可能污染数据 |
| `print_no_runid.py` | CR-7 / N-1 | 无 run_id 无法追溯，日志无法采集与脱敏 |

> 建议用法：新人培训时先给反例让人找问题，再对照正例，最后跑一遍 `.ai/README.md` §7 的五分钟自检。
