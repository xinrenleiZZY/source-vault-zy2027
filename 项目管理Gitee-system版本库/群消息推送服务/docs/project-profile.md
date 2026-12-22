# 系统适配卡：群消息推送服务

> 本文件登记本系统对 `.ai/` 母版的差异与例外。未列出的条目 = 适用母版默认要求。
> 最后更新：2026-10-08 ｜ 维护人（owner）：IT-钟（待确认）

---

## 1. 基本信息

| 项 | 内容 |
| --- | --- |
| 系统名 / 一句话定位 | 群消息推送服务：统一管理店铺绩效与亚马逊 Coupon 飞书群消息推送 |
| Owner（第一责任人） | IT-钟（待确认） |
| 仓库地址 | 尚未纳入版本库（当前为本地目录 `E:\ZY2026\店铺审查\群消息推送服务`） |
| 形态 | 单应用、多推送服务（2 个内置服务 + 单文件 HTML 控制台） |
| 环境 | prod（本机 Docker Compose 单容器，端口 7609） |
| 是否接生产数据 | 是（店铺绩效/费用口径数据 + 飞书群消息） |

---

## 2. 技术栈

| 层 | 选型 | 对应映射文件 |
| --- | --- | --- |
| 语言 / 运行时 | Python 3.12 | `.ai/stacks/python-fastapi.md` |
| Web 框架 | FastAPI + uvicorn（单 worker） | 同上 |
| 数据校验 | Pydantic v2（入参）；外部响应按字段校验后使用 | 同上 |
| 配置 | pydantic-settings + SecretStr | 同上 |
| 数据库 | SQLite（标准库 sqlite3，WAL） | — |
| HTTP 客户端 | requests（同步，显式 timeout） | — |
| 调度 / 并发 | 无定时任务；进程内 `threading.RLock`（→ 必须单进程） | `.ai/stacks/python-stdlib-sync.md` |
| 前端 | 单文件 HTML（零构建） | — |
| 部署 | Dockerfile + docker-compose（非 root 运行） | — |
| 测试 | pytest + FastAPI TestClient + 边界打桩 | — |

---

## 3. 风险定级

| 项 | 内容 |
| --- | --- |
| 等级 | 现状 **L1**（能力 1、10 满足，已补自动化测试）；目标 **L2** |
| 判定理由 | 能力 2（CI/CD 门禁）与能力 3（依赖锁定）暂缺，故未达 L2 |
| 准入要求 | 持有长期凭据（飞书应用凭证）、对外发送消息、他人依赖 → 至少 L1，目标 L2 |

---

## 4. 例外登记（偏离母版的条款）

| 条款编号 | 原要求 | 本系统做法 | 原因 | 补偿措施 | 失效期限 | 批准人 |
| --- | --- | --- | --- | --- | --- | --- |
| CR-1 / 能力2 | 仓库内必须有 CI 流水线，失败阻断合并 | 暂不接入 CI/CD | 使用者 2026-10-08 决策：暂不需要门禁 | 提供 `pyproject.toml` 与 `tests/`，一条命令（`pytest`）即可本地全量校验；上线前按 `docs/release-checklist.md` 手工执行同等步骤 | 2026-12-31 | 使用者 |
| CR-10.1 / 能力3 | MUST 有 lock 文件（uv/poetry/pdm/pip-tools） | 仅 `requirements.txt` + `pyproject.toml` 版本范围 | 依赖仅 6 个且均为公开 PyPI；暂未引入锁定工具 | 依赖来源为 HTTPS；升级依赖须重跑 `pytest`；发布前在检查表登记 | 2026-12-31 | 使用者 |
| CR-1 | MUST 使用 `src/` 布局 | 保留 `app/` 平铺包 | `.ai/stacks/python-fastapi.md` 第 4 节允许保留现有目录，但要求补齐"可安装" | 已补 `pyproject.toml`，`pip wheel .` / `pip install -e .` 可用 | — | 使用者 |
| CR-5.5 | 外部调用 MUST 用 tenacity 重试 | 仅 `tenant_access_token` 重试；**消息发送不自动重试** | 消息发送非幂等，超时后重试可能造成重复推送（与 CR-8.3 冲突） | 发送失败记录为 `failed` 并可人工重发；token 获取（幂等读）已按退避重试 | 下次评审复审 | 使用者 |
| CR-9.2 | MUST 用迁移工具，禁止只靠 `create_all` | 已补 Alembic + `versions/` 基线；同时保留 `init_schema()` 作为启动兜底 | 单容器冷启动需在无迁移步骤的情况下也能建库 | 结构变更的权威路径为 Alembic；`init_schema()` 只做 `CREATE TABLE IF NOT EXISTS` + 幂等补列 | 下次评审复审 | 使用者 |
| CR-2.1 | MUST 一律绝对导入 | `app/messages.py` 有一处相对导入 `from .columns import ...` 未改 | 使用者要求本次为"架构升级"，**不得改动核心计算/渲染源码**（`columns.py` / `messages.py`） | 该处为纯导入路径、无行为差异；已在 `tests/test_messages.py` 覆盖其行为。待批准后一次性改为 `from app.columns import ...` | 下次评审复审 | 使用者 |

> 除上述外，本系统遵循母版要求。

---

## 5. 本系统特有的高危面

| # | 风险 | 现状 | 必须遵守的动作 | 验证方式 |
| --- | --- | --- | --- | --- |
| 1 | 进程内锁 + 内存 token 缓存依赖单进程 | 使用 `threading.RLock` 与内存 token | **必须** `--workers 1`；禁止直接扩多副本（需先改跨进程锁/共享缓存） | `docker compose logs` 中确认 `--workers 1`；见运行手册 |
| 2 | 群发（target=all）与 `batch_no` 唯一约束冲突 | 已修复为"每批次一条记录" | 新增落库逻辑时必须保持批次唯一；禁止再对同一 `batch_no` 逐群插入 | `tests/test_api.py::test_send_broadcast_persists_exactly_one_record` |
| 3 | 消息发送非幂等 | 无自动重试 | 重发前先查发送记录，避免重复推送 | 发送记录页按 `run_id`/`batch_no` 检索 |
| 4 | 容器非 root 与宿主数据卷 UID 不匹配 | 镜像内 UID/GID 10001 | 宿主 `data/`、`logs/` 必须对该 UID 可写；必要时构建时 `--build-arg APP_UID=<宿主 UID>` | 启动后 `/app/data` 写入自检日志 |
| 5 | 负责人 open_id 映射含个人信息 | 文件 `app/feishu_name_open_id.json`（已 gitignore、已加入 `.dockerignore`） | 通过只读卷挂载；禁止提交到版本库；建议改到 `data/` 并用 `FEISHU_AT_MAP_FILE` 指定 | 检查镜像内不含该文件 |
| 6 | CORS 默认为不开放 | `CORS_ALLOW_ORIGINS` 留空 | 需要跨域时显式配置白名单；禁止 `*` + credentials 组合 | `GET /api/v1/config` 查看 `cors_allow_origins` |

---

## 6. 服务清单

| 服务 | 栈 | 端口 | 状态 | 契约位置 |
| --- | --- | --- | --- | --- |
| group-message-push-service | FastAPI + SQLite | 7609 | 就绪 | `接口文档.md` |
| 店铺绩效群消息推送服务 | 内置业务服务 | 同应用 | 就绪 | `/api/v1/services/shop-performance/*` |
| 亚马逊 Coupon 预算监控与过期提醒 | 内置业务服务 | 同应用 | 就绪 | `/api/v1/services/coupon-monitor/*` |

---

## 7. 运行与交付物

| 项 | 位置 / 状态 |
| --- | --- |
| 运行手册 | `docs/runbook.md` ☑ 已建 |
| 上线检查表 | `docs/release-checklist.md` ☑ 已建 |
| 迁移目录与 baseline | `alembic/versions/20261008090000_baseline.py` ☑（`alembic heads` 单 head） |
| CI 定义 | 未建（见第 4 节例外） |
| 产出数据位置 | `data/alerts.db`（推送记录）、`logs/app.log`（轮转日志） |
| 备份与恢复演练记录 | 备份可用：直接复制 `data/alerts.db`；演练记录：未演练 |
| 可回滚的版本标识 | 镜像 tag `group-message-push-service:2.0.0`；上一版 `shop-perf-alert:1.3.0` |
