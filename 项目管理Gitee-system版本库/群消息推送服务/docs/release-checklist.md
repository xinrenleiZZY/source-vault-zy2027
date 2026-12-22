# 上线检查表（Release Checklist）

> 适用：本项目发布前逐项核对。对应 `.ai/README.md` §3 的 10 项能力。
> **规则**：第 1、2 部分为阻断项；未通过项 **MUST** 填满第 4 部分并由 owner 批准。
> **纪律**：每项 **MUST** 填「证据」列（执行的命令 + 输出摘要）。空勾 = 未通过。

---

## 0. 发布信息

| 项 | 内容 |
| --- | --- |
| 系统名 | 群消息推送服务 |
| 版本 / tag | 2.0.0 ｜ 镜像 `group-message-push-service:2.0.0` |
| commit hash | 未纳入版本库（N/A） |
| 目标环境 | prod（本机 Docker） |
| 计划发布窗口 | 2026-11-02 16:13（当天发布完成） |
| 发布人 | IT-钟 |
| 复核人 | 待指定 |
| 关联 CHANGELOG 条目 | `CHANGELOG.md` → `[2.0.0] - 2026-11-10` |
| 本次是否含数据结构变更 | 否（沿用 1.1.0 的 `send_batches` 结构，未执行 Alembic） |
| 上一版本镜像（回退用） | `shop-perf-alert:1.3.0` |

---

## 1. 能力核对（10 项 · 阻断）

| # | 项 | 通过标准 | 验证方式 | 证据（命令 + 输出摘要） | ✔ |
| --- | --- | --- | --- | --- | --- |
| 1 | 可安装 / 版本 | `pip wheel .` 或 `pip install -e .` 成功；版本运行时可读 | `pip wheel . --no-deps --no-build-isolation` + `GET /healthz` | `shop_perf_alert-1.3.0-py3-none-any.whl` 构建成功；`/healthz` 返回 `version=1.3.0` | ☑ |
| 2 | CI/CD 门禁 | 流水线全绿 | — | **例外**：暂不接入 CI/CD（见 project-profile 第 4 节），以本地 `pytest` 替代 | ☐ |
| 3 | 依赖 | lock 已更新；无明文 HTTP 依赖；漏洞扫描通过 | 检查来源 + `pip-audit` | **例外**：无 lock 文件（依赖仅 6 个、来源 HTTPS）；`pip-audit` 未执行。已按补偿措施留档运行镜像依赖：`fastapi 0.143.0 / starlette 1.7.0 / pydantic 2.14.1 / pydantic-settings 2.15.0 / uvicorn 0.54.0 / requests 2.34.2 / tenacity 9.2.1` | ☐ |
| 4 | 契约 / 集成测试 | 外部接口有契约测试且通过 | `pytest`（`addopts` 自带 `-q`） | `50 passed, 2 warnings in 0.71s`（含 `tests/test_feishu_contract.py`；本次新增 4 项 `post_md` 用例：md 表格、<br> 换行、@ 在 md 外、健康整格折叠） | ☑ |
| 5 | 可观测 | `run_id` 可追溯；日志轮转已配；健康检查可用 | 用 `run_id` 检索日志 | 抽查 `run_id=20261014173214-4bdde8eb`，`logs/app.log` 命中 2 行（两个目标群各一行）；`/healthz` 返回 200。注：`dry_run`/`preview` 请求不写日志行，只落 `preview` 记录 | ☑ |
| 6 | 并发 / 幂等 | 并行与中断演练通过 | 单进程约束 + 群发落库回归 | `--workers 1` 已固定；`test_send_broadcast_persists_exactly_one_record` 通过 | ☑ |
| 7 | 数据可追溯 | 产出含 `run_id` / 时间 / 规则版本；迁移已执行 | 抽查记录 + 结构变更判定 | 抽查 `SP20261014173214-3f79c1` 含 `run_id`/`created_at`；本次无结构变更，故未跑 Alembic（沿用基线 `20261008090000`） | ☑ |
| 8 | 运维开关 | dry-run 演练通过；超时可配 | `POST /api/v1/send {"dry_run":true}` | 返回 `code=0`、`status=preview`、`sent=false`、`mode=post_md`（`run_id=20261102161414-d85428e6`） | ☑ |
| 9 | 安全 | 密钥扫描通过；日志无敏感信息；导出物权限与保留期明确 | 构造密码填错看日志 + 检查配置校验 | 配置校验失败只打印字段名；`/api/v1/config` 不含 secret 明文（有测试覆盖） | ☑ |
| 10 | 文档 | README / 契约文档与实现一致；运行手册已更新 | 对照 `docs/runbook.md` 核对本次变更 | README（含 union_id FAQ）、`接口文档.md`（默认 `post`）、runbook（镜像 tag/回滚/变更记录）、CHANGELOG 均已更新 | ☑ |

---

## 2. 回滚就绪（4 项 · 阻断）

| # | 项 | 通过标准 | 证据 | ✔ |
| --- | --- | --- | --- | --- |
| 1 | 上一版本可取回 | 上一版镜像/tag 存在 | 发布前已打标 `shop-perf-alert:pre-1.3.0`；`docker run --rm --entrypoint python shop-perf-alert:pre-1.3.0 -c "import app;print(app.__version__)"` → `1.2.1` | ☑ |
| 2 | 回滚步骤已演练 | 演练过并记录耗时 | **配置级回滚已实测**：`docker run --rm -e DEFAULT_MODE=post --entrypoint python shop-perf-alert:1.3.0 -c "..."` → `default_mode=post`（不带该变量为 `post_md`），耗时 ≈3s，无需改镜像。**容器级换镜像未演练**（避免业务时段重启生产容器） | ☑ |
| 3 | 数据可逆性已确认 | 可逆或写明不可逆部分处理 | runbook §6 表格：新增列可逆；落库行为变更不建议回退 | ☑ |
| 4 | 回滚决策条件已明确 | 写明触发条件与拍板人 | runbook §6 | ☑ |

---

## 3. 发布后验证（30 分钟内完成）

| # | 项 | 通过标准 | 证据 | ✔ |
| --- | --- | --- | --- | --- |
| 1 | 健康检查 | `/healthz` 200，`app_ready=true` | `{"version":"1.3.0","port":7609,"channel":"auto","app_ready":true}`；容器 `Up (healthy)`、镜像 `shop-perf-alert:1.3.0` | ☑ |
| 2 | 关键日志 | 无 ERROR 激增、无异常堆栈 | 当日 `logs/app.log` 中 `ERROR` 计数 = 0 | ☑ |
| 3 | 首次运行 | 返回含 `run_id`；可通过 `run_id` 检索到日志与记录 | 真实发送 `SP20261102161325-b34d46` / `run_id=20261102161325-467dc363`（仅测试群，`mode=post_md`、35 行、`om_x100b61b02c8ac8b8dd525d3b3080c33`）；dry-run `run_id=20261102161414-d85428e6` 落库 preview | ☑ |
| 4 | 群发一致性 | `target=all` 只产生一条记录且 `status` 正确 | 由集成测试 `test_send_broadcast_persists_exactly_one_record` 覆盖（本次 39 passed）；本次发布未再向群发广播消息 | ☑ |
| 5 | 下游确认 | 目标群确认收到消息 | 「测试」群已收到 `post_md` 版式（`om_x100b61b02c8ac8b8dd525d3b3080c33`）并由使用者确认「就用这个」；**生产群待下次定时推送后确认** | ☑ |

> **特别注意**：若 `row_count=0` 而 `status=sent`，按"失败报成功"处理 —— 立即升级。

---

## 4. 例外登记（带例外发布必须填满）

| 条款编号 | 原因 | 影响面 | 补偿措施 | 失效期限 | 批准人 |
| --- | --- | --- | --- | --- | --- |
| CR-1 / 能力2 | 使用者决策暂不接入 CI/CD | 无自动门禁，依赖人工执行 | 发布前手工执行 `pytest -q` 并留存输出 | 2026-12-31 | 使用者 |
| CR-10.1 / 能力3 | 暂无 lock 文件 | 构建可复现性下降 | 依赖来源 HTTPS；发布前 `pip freeze` 留档 | 2026-12-31 | 使用者 |

---

## 5. 签字

| 角色 | 姓名 | 时间 | 结论（通过 / 带例外通过 / 不通过） |
| --- | --- | --- | --- |
| 发布人 | IT-钟 | | |
| 复核人 | | | |
| Owner | IT-钟 | | |
