# Copilot 项目指令（适配层）

> 完整规范见团队规范库 `.ai/`（v1.1.0）。
> 本仓库布局为平铺包 `app/`（非 `src/`），端口 7609。

## 代码风格与结构

- 一律绝对导入；分层 `routers`(handlers) → `services` → `ports`，具体客户端只在 `app/bootstrap.py` 装配。
- 所有函数必须有完整类型标注（含 `-> None`）；用 Pydantic v2 模型承载外部输入。
- 命名用领域语义；第三方字段名只允许出现在 clients 层（`app/feishu.py`）。
- 不用 `print`；统一 `logging.getLogger(__name__)`，日志格式已含 `run_id`。

## 必须避免（视为缺陷）

- 裸 `except:` / `except Exception: pass` / 无日志的静默降级；
- 把"空结果/字段缺失/解析失败"当作成功返回；
- 硬编码密钥、内网 IP、账号、群 ID；密钥必须用 `SecretStr`；
- 相对导入、`sys.path` 注入；
- 非原子写文件、无锁并发写共享资源；
- 测试连接生产数据库或真实外部账号；
- 直接拼接 SQL / 路径 / shell 命令。

## 错误与重试

- 第三方异常在 clients 层转换为领域异常（`app/exceptions.py`，带错误码）；
- 外部调用必须设置超时，并用 `tenacity` 声明重试（仅可重试异常、指数退避、有上限）；
- **例外**：飞书消息发送非幂等，刻意不做自动重试（见 `docs/project-profile.md`）。

## 日志与可观测

- 每次请求生成 `run_id`，写入日志、落库与响应头 `X-Run-Id`；
- 错误日志带 `exc_info=True`；敏感字段（secret/token/账号）禁止进日志；
- 文件日志必须轮转与保留（`LOG_MAX_BYTES` / `LOG_BACKUP_COUNT`）。

## 数据库

- 结构变更走 Alembic（`alembic/versions/`），`init_schema()` 只是启动兜底；
- 改动 `app/db.py` 表结构时，同步更新 `alembic/versions/` 与 `app/db.py` 的 `SCHEMA`。

## 测试

- 新增/修改逻辑必须补测试；测试离线可跑、用临时目录与测试库；
- 只 mock 边界（网络/文件/时钟/第三方），不要 mock 被测逻辑；
- 不要为了通过而放宽断言；断言要面向行为与产物。

## 提交前

`pytest -q` 全绿；同步 `.env.example`、`CHANGELOG.md`、README / `接口文档.md`。
