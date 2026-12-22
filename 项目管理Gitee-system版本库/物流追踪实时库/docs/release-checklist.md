# 上线检查表 · 物流追踪实时库

> 对应 `.ai/README.md` §3 的 10 项企业级能力。发布前逐项打勾，缺项需 owner 批准并登记例外。

## A. 发布信息

| 项 | 内容 |
| --- | --- |
| 版本 | 2.6.0 |
| 发布类型 | 数据层迁移：SQLite → PostgreSQL 16 |
| 发布人 / 日期 | IT 部 / 2026-11-20 |
| 影响面 | 持久层、Docker Compose、数据库备份恢复；HTTP 接口形状不变 |
| 回滚方式 | 保留切换前 SQLite 备份；`DB_BACKEND=sqlite` → 重启旧镜像 |

## B. 逐项检查

| # | 项 | 通过标准 | 状态 | 证据 |
| --- | --- | --- | --- | --- |
| 1 | 可安装 / 版本 | `pip install -e .` 成功；`import app` 可读版本 | ☑ | `app.__version__ == 2.6.0`（CI 步骤 + 本地验证） |
| 2 | CI/CD | lint → 类型 → 测试 → 覆盖率 → 构建 全绿 | ☑ | `.github/workflows/ci.yml`；本地 `门禁检查.bat`（调用 `scripts/ci_local.ps1`）全绿 |
| 3 | 依赖 | lock 文件存在、来源 HTTPS、无明文 HTTP | ☑ | `requirements.lock`（pypi.org over HTTPS） |
| 4 | 契约/集成测试 | 接口形状变化会导致测试失败；PostgreSQL 真实读写通过 | ☑ | contract 测试 + `tests/integration/test_postgresql.py` |
| 5 | 可观测 | 有 `run_id`、日志轮转、健康检查 | ☑ | `app/logging_setup.py`、`/healthz`、`/readyz`、`/metrics` |
| 6 | 并发/幂等 | 单实例锁 + 事务 + 幂等键；并行/中断演练 | ☑ | `tests/unit/test_lock.py`（含跨进程）、`apply_push` 单事务 |
| 7 | 可追溯 | 产出含 `run_id`/时间/`logic_version`；迁移可查版本 | ☑ | 物流/成本批次表均含 `run_id`，`schema_migrations=1` |
| 8 | 运维开关 | `--dry-run`、优雅退出、限速/超时/批量可配 | ☑ | `cli import-xlsx --dry-run`、推送 `?dry_run=true`、`RATE_LIMIT_PER_MINUTE` 等 |
| 9 | 安全 | 密钥扫描通过；接口有认证；日志无敏感值；响应不含堆栈 | ☑ | 令牌鉴权测试、`hide_input_in_errors`、422 不回显请求体、安全响应头 |
| 10 | 文档 | README 十要素 + 接口契约 + 运行手册 + 适配卡 | ☑ | `README.md`、`docs/` 四份文档 |

## C. 破坏性变更告知（必须通知调用方）

1. **接口默认需要令牌**（`AUTH_MODE=token`）：`/api/v1/*` 与 `/api/ui/*` 均需 `X-API-Token`；推送还需 `X-Push-Token`。
   未配置 `API_TOKEN` 且 `AUTH_MODE=token` 时，`APP_ENV=prod` 拒绝启动。
   *例外*：2026-10-07 起本机临时设为 `AUTH_MODE=open`（上游尚未配令牌），已在 `docs/project-profile.md` §4 登记，**2026-10-21 前收回**。
2. **推送整批被拒不再是成功**：返回 HTTP 422、`code≠0`、`error_code=ALL_RECORDS_REJECTED`。
   被拒批次不占用 `push_id`，修正数据后可用同一 `push_id` 重推。
3. **推送响应新增字段**：`status`、`logic_version`；`rejected[]` 保留原有结构。
4. **响应信封新增 `error_code`**：`code` 仍为 0/非 0（兼容老调用方）。
5. **`--reset` 语义未变**，但导入结果的 `status` 现在可能是 `partial`/`failed`（旧版恒为 `success`）。

## D. 上线后观察（30 分钟）

- [ ] `logistics doctor`：端口监听、健康检查正常，当前基线为历史 7535 / 快照 4178 / 有到货时间 1786 / ASIN 878；
- [ ] PostgreSQL `192.168.40.140:5432` 可连接，`/readyz.schema_version=1`，10 张业务表与迁移快照一致；
- [ ] 用真实 ASIN 调 `/api/v1/arrival/query` 与 `/api/v1/arrival/export`，结果与旧版一致；
- [ ] 上游推送一次真实批次，确认 `inserted/updated` 正常、无 401/422；
- [ ] 检查 `data/logs/server.log` 无 `ERROR`；`/metrics` 计数器正常累加；
- [ ] 浏览器打开网页，右上角填令牌后各页签可用（查询 / 物流表 / 导出 / 记录）。
