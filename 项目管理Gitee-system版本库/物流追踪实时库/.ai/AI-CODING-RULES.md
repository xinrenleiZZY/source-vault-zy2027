# AI 编码规范（主文件）

> 适用：以 Python 为主的内部系统 / 工具 / 服务（Node/TS 参考等价做法）
> 分级：`MUST` 违反阻断合并 ｜ `SHOULD` 默认遵守，偏离需说明 ｜ `MAY` 推荐
> 每条规则给出【验证方式】。无法验证的条目不应写进规范。

---

## CR-1 项目结构（MUST）

```
<project>/
├── pyproject.toml            # [project] 元数据 + ruff/mypy/pytest 配置
├── README.md                 # 见 CR-13
├── CHANGELOG.md
├── .env.example              # 全部配置项 + 默认值注释；绝不放真实值
├── .github/workflows/ci.yml  # 或等价流水线
├── src/<pkg>/                # src-layout：防止"误导入本地目录"
│   ├── __init__.py           # 暴露 __version__
│   ├── config.py             # 配置唯一来源
│   ├── exceptions.py         # 领域异常与错误码
│   ├── models/               # 领域模型（Pydantic），无基础设施依赖
│   ├── services/             # 用例编排，只依赖 models + ports
│   │   └── ports.py          # Protocol 端口（对基础设施的抽象）
│   ├── clients/              # 基础设施与防腐层（HTTP/DB/外部系统）
│   ├── handlers/             # 入口：CLI / API / 任务：收参数 → 调服务 → 结构化响应
│   ├── utils/                # 无状态工具，禁止反向依赖
│   └── bootstrap.py          # 组合根：唯一 import 具体实现的地方
├── tests/                    # unit / integration / contract 分层
└── docs/                     # 契约文档、ADR、运行手册
```

**验证**：`pip install -e .` 成功；在任意工作目录 `python -c "import <pkg>"` 成功。
**MUST NOT**：用 `sys.path.append/insert` 让 import 生效；用 `create_all` 代替迁移工具。

---

## CR-2 导入与包（MUST）

1. **一律绝对导入**：`from <pkg>.models import X`，包内也不例外。
   理由：相对导入把**目录层级编码进代码**——移动文件要改深度、单文件不可执行、grep/AST/重构工具与 AI 批量改名易错、冻结打包需额外兜底。PEP 8 允许显式相对导入，但在"多人 + AI 协作 + 打包分发"场景不是好默认。
2. 依赖方向单向：`handlers → services → (models, ports) ← clients → models`；**MUST NOT** 出现循环依赖、**MUST NOT** 跨层直连（如 handlers 直接查库）。
3. 每个 `__init__.py` 用 `__all__` 声明公共接口；内部实现加 `_` 前缀。
4. import 分组排序交给 ruff `I` 规则，不靠人工。

**验证**：`ruff check --select TID,ICN`；`grep -rn "^\s*from \." src/` 应为空。

---

## CR-3 类型与静态检查（MUST）

1. 所有函数/方法 **100% 类型标注**（含 `-> None`）。
2. `mypy --strict`（或 pyright strict）进 CI；新增代码不得增加错误数。
3. 外部输入用 Pydantic 模型校验，**MUST NOT** 手工 `int()/float()` 强转外部数据。
4. 枚举用 `enum.StrEnum`（Python ≥3.11）；常量用 `typing.Final`；集合类型用内置泛型 `list[str]`；可选类型写 `X | None`。

**验证**：CI 中 `mypy src` 退出码 0。

---

## CR-4 规模与复杂度（SHOULD：看原因指标）

| 指标 | 阈值 | 说明 |
| --- | --- | --- |
| 圈复杂度 | ≤ 10 | 超过即拆分（radon/xenon 度量） |
| 函数参数个数 | ≤ 5 | 超出用请求对象（Pydantic）承载 |
| 嵌套深度 | ≤ 4 | 早返回替代深层 if |
| 函数长度 | ≤ 50 行 | 参考值 |
| 文件行数 | ≤ 300 行（代码文件） | 按职责拆，不按行数切 |
| 单类方法数 | ≤ 20 | 超出说明承担多个职责 |

**MUST NOT**：把内聚的 120 行流程硬拆成两个 60 行函数来"达标"——那会降低内聚、增加跨函数状态传递。拆分依据是职责边界。

---

## CR-5 错误处理（MUST）

1. **MUST NOT** 裸 `except:`；**MUST NOT** 用 `except Exception` 兜底业务逻辑。
2. 只在边界捕获：`clients` 捕获第三方异常 → 转 `exceptions.py` 领域异常；`handlers` 做最后兜底并返回结构化错误。
3. **MUST NOT** 静默吞异常（`except ...: pass`）。允许降级时 **MUST** 记 `logger.warning(..., exc_info=True)`，并在结果/响应中体现降级。
4. 领域异常 **SHOULD** 携带错误码（`ErrorCode` 枚举）；错误码是对外契约的一部分。
5. 外部调用 **MUST** 设超时；**MUST** 用 `tenacity`（或等价）声明重试：仅重试可重试异常（连接/超时/5xx）+ 指数退避 + 上限 + `reraise=True`。
6. **MUST NOT** 出现"失败但报告成功"：查不到数据、解析不到字段、拿到 0 结果，都 **MUST** 与"本来就没有数据"区分并可告警。

> 真实反例：接口 `total` 字段缺失 → 被当作 `0` → 翻页立即返回 → 程序报告 `success=true` 且写入 0 行。

---

## CR-6 配置与密钥（MUST）

1. 配置用 `pydantic-settings.BaseSettings`，**唯一来源**为 `config.py`；业务代码 **MUST NOT** 直接读 `os.environ`。
2. 敏感项 **MUST** 用 `SecretStr`，取值显式 `.get_secret_value()`。
3. `.env` **MUST** 进 `.gitignore`；仓库只提交 `.env.example`（含默认值与说明）。
4. **MUST NOT** 把环境相关值写进源码默认值（内网 IP、公司 ID、群 ID、账号）——这类值放 `.env.example` 或配置模板。
5. 配置校验失败时 **MUST NOT** 直接抛出/记录原始 `ValidationError`（它会回显 `input_value`，即密码）。**MUST** 只保留字段名与原因、丢弃输入值。
6. 配置优先级（环境变量 > .env > 代码默认）**MUST** 明确并文档化。

**验证**：gitleaks/detect-secrets 扫描 + 人为把密码填错，确认日志不含密码。

---

## CR-7 日志与可观测性（MUST）

1. **MUST NOT** 用 `print` 输出业务信息；生产代码一律 logging（或 loguru/structlog）。CLI 唯一例外是"机器可读结果输出 stdout（如 JSON）"，且日志 **MUST** 走 stderr。
2. 分级合理：DEBUG 细节 / INFO 关键节点 / WARNING 降级 / ERROR 失败（带 `exc_info=True`）。
3. **每次运行 MUST 有 `run_id`**（uuid4 或 时间戳+pid），并写入日志、产出数据、错误响应。
4. 日志 **MUST** 脱敏：密码、token、cookie、账号、身份证/手机号 **MUST NOT** 出现在日志。
5. **MUST** 有轮转与保留策略（RotatingFileHandler / logrotate / docker log 配置），禁止无限增长。
6. 服务型项目 **MUST** 提供健康检查；关键任务 **SHOULD** 暴露指标（成功/失败数、耗时、队列深度）。

---

## CR-8 并发、幂等与一致性（MUST）

1. 多进程/多实例可能同时运行时，共享资源（文件、目录、外部账号、配额）**MUST** 有跨进程锁（portalocker/filelock/fcntl/msvcrt）或数据库约束。
2. 写文件 **MUST** 原子：写临时文件 → `os.replace`；**MUST NOT** 长期持有追加句柄并承担崩溃留下半行的风险（除非有事务性追加设计）。
3. 批量任务 **MUST** 可重入：重复执行不产生重复数据（幂等键/唯一约束/去重），中断后可续跑。
4. 数据库写入 **MUST** 在事务内；跨表一致性 **MUST NOT** 依赖执行顺序正确。
5. 对外部系统调用 **SHOULD** 有节流（并发、QPS、间隔可配置）。

**验证**：并行两实例跑同批数据 → 无重复无损坏；`kill -9` 后重跑 → 结果一致。

---

## CR-9 数据可追溯与审计（MUST）

1. 产出数据（CSV/表/报表）**MUST** 至少含：`run_id`、生成/采集时间、规则或代码版本（`logic_version`）。
2. 结构变更 **MUST** 走迁移工具（Alembic/Flyway…），`versions/` 真实存在且有 baseline。
3. 业务口径（公式、阈值）**MUST** 有唯一事实源：常量集中一处；**MUST NOT** 同一系数在代码与配置里各写一份。
4. 口径变更 **MUST** 记入 CHANGELOG 或 ADR（版本 + 影响面）。

---

## CR-10 依赖治理（MUST）

1. **MUST** 有 lock 文件（uv/poetry/pdm/pip-tools），保证可复现构建。
2. 来源 **MUST** 为 HTTPS；私有源 **MUST** 加密通道 + 认证；私有包 **MUST** 锁 commit hash 或受控制品版本，**MUST NOT** 依赖可移动 tag。
3. **MUST** 区分运行依赖与开发依赖。
4. **SHOULD** 在 CI 执行漏洞扫描（pip-audit/safety/Dependabot）。
5. 依赖升级 **MUST** 过 CI；破坏性升级 **MUST** 记 CHANGELOG。

---

## CR-11 交付与发布（MUST）

1. 语义化版本，单一来源（`pyproject.toml`），运行时可读。
2. **MUST** 有 `CHANGELOG.md`（Keep a Changelog）；每次发布对应 git tag。
3. 构建 **MUST** 可复现：干净机器 clone → 一条命令装好并跑起来（README 必须写明这条命令）。
4. 生产变更 **MUST** 有回滚方案（上一版本 tag/镜像可回退）。
5. 容器化 **MUST**：非 root、基础镜像固定版本、healthcheck、日志轮转；**MUST NOT** 把含密钥的 `.env`、`.mcp.json` 等 COPY 进镜像。

---

## CR-12 运维开关（MUST / SHOULD）

1. `MUST` 提供 `--dry-run`：只读不写、不发消息、不改数据，用于参数与权限预检。
2. 长任务（>5 分钟或批量 >50 条）**SHOULD** 支持取消/优雅退出：捕获 SIGINT/SIGTERM，写完已完成进度后退出。
3. 限速、并发、超时、批大小 **MUST** 可配置且 `.env.example` 有说明。
4. 面向人的 CLI/GUI **SHOULD** 输出进度（当前/总数、耗时、剩余预估），而不是只写日志。

---

## CR-13 文档（MUST）

`README.md` **MUST** 包含：1 一句话定位与适用；2 目录结构；3 安装；4 **全部配置项表**（名称/默认值/必填/说明）；5 运行方式（含示例命令）；6 输出说明（产物位置、字段含义、错误码表）；7 测试方式；8 打包/部署；9 已知限制与排障；10 变更记录入口。

对外接口 **MUST** 有契约文档（字段、类型、示例、错误码、版本策略）。
**MUST NOT** 文档与行为不符（如文档写"全量更新"而实现只在指纹变化时更新）。

---

## CR-14 禁止清单（MUST NOT）

| 编号 | 禁止项 | 原因 |
| --- | --- | --- |
| N-1 | `print` 输出业务信息 | 无法分级/采集/脱敏 |
| N-2 | 裸 `except:`、`except Exception: pass` | 掩盖故障，制造静默错误 |
| N-3 | 硬编码密钥、内网地址、账号、群 ID | 泄密、不可移植 |
| N-4 | 相对导入 + `sys.path` 注入 | 打包/导入脆弱，工具失效 |
| N-5 | 测试连生产库或真实外部系统 | 污染数据、不可复现 |
| N-6 | 非原子写共享文件、无锁并发 | 数据损坏 |
| N-7 | 失败报成功 / 空结果不告警 | 最危险的数据链路缺陷 |
| N-8 | 同一常量两处定义 | 口径漂移 |
| N-9 | 只靠 `create_all` 管表结构 | 无法演进与回滚 |
| N-10 | 无 CI 直接合并主分支 | 规范无法执行 |

---

## CR-15 AI 生成代码的附加要求（MUST）

1. **可解释**：提交者 **MUST** 能解释 AI 生成的每段逻辑；"AI 写的、我不清楚"不是可用理由。
2. **有证据**：性能/正确性/"已测试"的声明 **MUST** 附可复现证据（命令 + 输出）。
3. **不做无法验证的重构**：**MUST NOT** 在无测试覆盖区域大规模重写；先补测试再改。
4. **不粘贴可疑代码**：引入外部代码 **MUST** 说明来源与许可证并做安全审查。
5. **与仓库既有约定一致**：本规范优先于模型偏好。

---

## CR-16 例外机制（SHOULD）

无法遵守 `MUST` 时 **MUST NOT** 静默违反，而应：① 在 PR 写「条款编号 + 原因 + 影响面 + 补偿措施 + 失效期限」；② 由规范 owner 批准；③ 到期复审——要么消除例外，要么修订规范（规范错了就改规范）。
