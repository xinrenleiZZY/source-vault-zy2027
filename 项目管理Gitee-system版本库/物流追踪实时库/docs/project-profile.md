# 系统适配卡：物流追踪实时库

> 填完这份，本系统与母版规范（`.ai/` v1.1.0）的差异就全部落纸。**未填写的项 = 适用母版默认要求。**

## 1. 基本信息

| 项 | 内容 |
| --- | --- |
| 系统名 / 一句话定位 | 物流追踪实时库——汇总物流表，按 ASIN 提供到货查询与含品名、货件号、发货量、到货时间的全量同步 |
| Owner（第一责任人） | 物流单跟踪需求方（IT 部代维护） |
| 仓库地址 | 本机 git 仓库 `E:\ZY2026\物流追踪实时库` |
| 形态 | FastAPI + PostgreSQL 16 + 单文件前端（Docker Compose） |
| 环境 | prod（本机长期在线）/ dev（本机开发） |
| 是否接生产数据 | **是**（真实物流表与货件数据） |

## 2. 技术栈

| 层 | 选型 | 对应映射文件 |
| --- | --- | --- |
| 语言 / 运行时 | Python 3.12 | — |
| Web 框架 | FastAPI 0.141（**同步路由**） | `.ai/stacks/python-fastapi.md` |
| 数据校验 | Pydantic v2 + pydantic-settings | `python-fastapi.md` |
| 数据库 | PostgreSQL 16（psycopg 3） | `.ai/stacks/postgresql.md` |
| HTTP 客户端 | 标准库 `urllib`（仅运维探针） | `python-stdlib-sync.md` |
| 调度 / 并发 | 进程内 `threading` + 跨进程文件锁 + 守护进程 | `python-stdlib-sync.md` |
| 前端 | 单文件 HTML + 原生 JS | `python-stdlib-sync.md` |
| 部署 | Docker Compose：API + PostgreSQL 16 | — |
| 测试 | pytest（unit / integration / contract）+ 覆盖率门禁 | `.ai/AI-TESTING-RULES.md` |

## 3. 风险定级

| 项 | 内容 |
| --- | --- |
| 等级 | **L2（工程化）**，目标 L3 |
| 判定理由 | 能力 1/2/3/4/10 满足；能力 5/6/7/8/9 已实现但尚未做完整上线演练 |
| 准入要求 | 接生产数据 + 他人依赖接口 → 母版要求至少 L2 |

## 4. 例外登记（偏离母版的条款）

| 条款编号 | 原要求 | 本系统做法 | 原因 | 补偿措施 | 失效期限 | 批准人 |
| --- | --- | --- | --- | --- | --- | --- |
| CR-1 | src-layout（`src/<pkg>/`） | 保留 `app/` 包 | `stacks/python-fastapi.md` §4 明确允许保留既有结构 | 补齐 `pyproject.toml` + `pip install -e .`（CI 步骤已验证） | 2027-01-06 | 架构组 |
| CR-9.2 / fastapi 栈 §2.3 | 迁移由独立 job 执行，应用只校验版本 | `AUTO_MIGRATE=true` 时启动顺带迁移 | 单实例部署，无多副本并发迁移风险 | 跨进程文件锁保证同一时刻只有一个实例；也可独立执行 `migrate`；多副本须设 `AUTO_MIGRATE=false` | 改多副本部署前复审 | 架构组 |
| 母版「禁止全局状态」 | 模块级可变状态需说明 | `app/clients/lock.py` 的进程内锁登记表 | 同进程重复取锁必须失败（Windows 字节锁对同进程句柄不设限） | 由 `threading.Lock` 保护，只存已持有锁的路径集合，release 时清理 | 长期有效 | 架构组 |
| stdlib 栈 §2.5（禁 innerHTML） | 一律 `textContent` | 单文件前端保留 `innerHTML` 拼接 | 重建 757 行既有页面的成本与风险高于收益 | 动态值统一经 `esc()`/`ellip()` 转义（文本与属性均转义）；加 CSP 响应头；无外部脚本 | 2027-01-06 | 架构组 |
| SR-3（默认拒绝） | 非公开接口必须有认证 | `AUTH_MODE=open`：**临时**开放全部接口 | 上游"物流单跟踪"（4076 电脑）config.json 的 `api_token`/`push_token` 尚为空，改配置需在其所在电脑操作；为不中断周度推送先放开 | ① 开放是显式配置项而非"清空令牌"，不可能被静默沿用；② 启动日志持续 WARNING；③ `/readyz`、`/metrics` 回报 `auth_mode`；④ 上游令牌已备好（见 `docs/runbook.md` §8）；⑤ 已写入 CHANGELOG ADR | **2026-10-21 前收回**（改回 `AUTH_MODE=token`） | 需求方（口头） |

> 除上述四条外，其余条款一律按母版 REQUIRE。

## 5. 本系统特有的高危面（母版没写、但会出事）

| # | 风险 | 现状 | 必须遵守的动作 | 验证方式 |
| --- | --- | --- | --- | --- |
| 1 | 锁依赖单进程单 worker | `threading.Lock` + 文件锁 | **禁止** `UVICORN_WORKERS>1`（配置校验直接拒绝）、禁止同时起两个实例 | `tests/unit/test_lock.py`（含跨进程用例） |
| 2 | 日期两种"空"混淆 | 字段缺失合法、解析失败必须报错 | 解析失败一律进 `rejected` 并告警，禁止静默写 NULL | `tests/unit/test_dates.py`、`tests/integration/test_api.py` |
| 3 | 推送"整批被拒仍报成功" | 已改为 422 + `ALL_RECORDS_REJECTED` | `rejected == total` 时禁止返回 `code=0` | `test_push_all_rejected_returns_error` |
| 4 | 导入失败被记成成功 | 批次状态按实际结果落库 | 表头缺列、坏文件、0 行都必须产生 `error`/`warnings` 并落库 | `tests/integration/test_ingest_excel.py` |
| 5 | 令牌留空=接口全开 | prod 缺 `API_TOKEN` 拒绝启动 | 生产必须配置令牌；`/api/ui/*` 同样受保护 | `test_production_without_token_is_rejected`、`test_every_api_requires_token` |
| 6 | CORS 通配 + 凭据 | 已改白名单，且永不与凭据同开 | 需要跨域时只填具体来源 | `tests/unit/test_config.py`、`app/server.py` |
| 7 | 配置项"文档写了代码没读" | 由测试强制约束 | `.env.example` 的每个键都必须被 `Settings` 读取 | `test_env_example_keys_all_map_to_fields` |

## 6. 服务清单

| 服务 | 栈 | 端口 | 状态 | 契约位置 |
| --- | --- | --- | --- | --- |
| logistics-api | FastAPI（同步） | 7650 | 就绪 | `docs/物流追踪实时库接口文档.md` |

## 7. 运行与交付物

| 项 | 位置 / 状态 |
| --- | --- |
| 运行手册 | `docs/runbook.md` ☑ 已建 |
| 上线检查表 | `docs/release-checklist.md` ☑ 已建 |
| 迁移目录 | PostgreSQL：`app/migrations/postgresql/`（`schema_migrations`，当前版本 1）；SQLite 旧库：`app/migrations/`（版本 4） |
| CI 定义 | `.github/workflows/ci.yml`（本地等价：`scripts/ci_local.ps1`） |
| 产出数据位置 | PostgreSQL `logistics_realtime`（快照/历史/批次/成本）、`data/logs/` |
| 旧库迁移 | `logistics import-sqlite --sqlite-path <旧库>`；源 SQLite 保持只读，旧文件不删除 |
| 备份与恢复演练记录 | 见 `docs/runbook.md`（PostgreSQL `pg_dump -Fc` / `pg_restore`） |
| 可回滚的版本标识 | git tag `v2.0.0`；回滚基线 tag `baseline-v1.0.0` |
