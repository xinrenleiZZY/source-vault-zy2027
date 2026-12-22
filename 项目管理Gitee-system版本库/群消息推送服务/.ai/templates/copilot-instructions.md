# Copilot 项目指令（适配层）

> 用法：拷到 `.github/copilot-instructions.md`。完整规范见团队规范库 `.ai/`（v1.0.0）。

## 代码风格与结构

- Python：绝对导入；`src/` 布局；分层 `models / services(+ports) / clients / handlers / utils`，装配放 `bootstrap.py`。
- 所有函数必须有完整类型标注（含 `-> None`）；使用 Pydantic v2 模型承载数据。
- 命名用领域语义，不要直接暴露第三方字段名（第三方字段名只允许出现在 `clients/` 的映射模块）。
- 不用 `print`；统一 `logging.getLogger(__name__)`。

## 必须避免（视为缺陷）

- 裸 `except:` / `except Exception: pass` / 无日志的静默降级；
- 把"空结果/字段缺失/解析失败"当作成功返回；
- 硬编码密钥、内网 IP、账号、群 ID；
- 相对导入、`sys.path` 注入；
- 非原子写文件、无锁并发写共享资源；
- 测试连接生产数据库或真实外部账号；
- 直接拼接 SQL / 路径 / shell 命令。

## 错误与重试

- 第三方异常在 `clients/` 层转换为项目领域异常（带错误码）；
- 外部调用必须设置超时，并用 `tenacity` 声明重试策略（仅可重试异常、指数退避、有上限）。

## 日志与可观测

- 每次运行生成 `run_id` 并写入日志与产出数据；
- 错误日志带 `exc_info=True`；敏感字段（密码/token/账号）禁止进日志；
- 日志必须有轮转与保留策略。

## 测试

- 新增/修改逻辑必须补测试；测试必须离线可跑、用临时目录与测试库；
- 只 mock 边界（网络/文件/时钟/第三方），不要 mock 被测逻辑；
- 不要为了通过而放宽断言；断言要面向行为与产物。

## 提交前

`ruff check . && mypy src && pytest -q` 全绿；同步 `.env.example`、`CHANGELOG.md`、README。
