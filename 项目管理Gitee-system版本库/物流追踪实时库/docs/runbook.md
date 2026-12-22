# 运行手册 · 物流追踪实时库

> 适用版本：v2.6.0 ｜ 形态：Docker API + PostgreSQL 16（局域网访问）｜ Owner：IT 部

## 1. 拓扑与关键约束

```
物流单跟踪电脑 ──(HTTP JSON push)──► 物流追踪实时库 :7650 ──► PostgreSQL 16 192.168.40.140:5432
其他系统        ──(HTTP /api/v1/arrival/export)──►
浏览器(局域网)  ──(网页 /api/ui/*, 需令牌)──►
```

| 约束 | 值 | 违反后果 |
| --- | --- | --- |
| 实例数 | **1**（跨进程文件锁 `data/logistics.lock` 保证） | 启动即失败（`LockUnavailableError`） |
| worker 数 | **1**（`UVICORN_WORKERS`，配置校验强制） | 进程内锁失效、并发写错乱 |
| 接口并发上限 | `THREAD_POOL_SIZE`（默认 32） | 超过则由线程池排队 |
| 写并发 | PostgreSQL 事务与唯一约束 | 高并发时由数据库锁等待；冲突或连接失败报存储错误 |
| 数据库结构版本 | PostgreSQL 1（`schema_migrations`） | 不符时启动直接拒绝（`SCHEMA_MISMATCH`） |

## 2. 日常操作

| 操作 | 命令 |
| --- | --- |
| 启动（后台+守护） | 双击 `start.bat` 或 `python -m app.handlers.service_cli start --port 7650` |
| 停止 | 双击 `stop.bat`（写 `data/STOP_WATCHDOG` 停止守护，再按端口结束进程） |
| 状态自检 | 双击 `状态检查.bat`（端口/健康检查/数据概览/单实例锁/局域网地址） |
| 局域网放行 | 双击 `防火墙放行7650.bat`（需管理员） |
| 开机自启 | 双击 `开机自启_安装.bat`（卸载：`开机自启_卸载.bat`） |
| 导入 Excel | `python -m app.handlers.cli import-xlsx --dir "<目录>" [--dry-run] [--reset]` |
| 立即同步飞书成本表 | `python -m app.handlers.cli sync-feishu`（正常由服务每 60 分钟执行） |
| 结构迁移 | `python -m app.handlers.cli migrate` |
| 旧 SQLite 数据导入 | `python -m app.handlers.cli import-sqlite --sqlite-path <旧库>` |
| 环境自检 | `python -m app.handlers.cli doctor` |
| 版本 | `python -m app.handlers.cli version` |

## 3. 健康与观测

| 端点 | 用途 | 说明 |
| --- | --- | --- |
| `/healthz` | **存活**探针（守护进程用） | 只返回 `{"status":"ok"}`，不查库、不暴露内部信息 |
| `/readyz` | **就绪**探针 | 返回结构版本；库不可用或版本不符返回 503 |
| `/metrics` | 指标 | 请求数、4xx/5xx、限流次数、被拒推送批次数 |
| `data/logs/server.log` | 服务日志 | 每行含 `run_id`；5MB 轮转保留 5 份 |
| `data/logs/watchdog.log` | 守护日志 | 启停/重启；2MB 轮转保留 3 份 |

**按 run_id 追溯**：响应头 `X-Run-Id` 与响应体 `meta.run_id` 是同一次运行的标识；
在日志中检索该值即可看到该请求的全部处理过程；导入/推送的 `run_id` 同时落在 `import_batches`/`push_batches`/历史表。

## 4. 故障处置

| 现象 | 判断 | 处置 |
| --- | --- | --- |
| 页面打不开 | `状态检查.bat` 显示未监听 | 双击 `start.bat`；查 `watchdog.log` 是否有反复重启 |
| 其他电脑打不开 | 本机能开 | 双击 `防火墙放行7650.bat`，确认同网段与 `APP_HOST=0.0.0.0` |
| 启动失败：`生产环境必须配置 API_TOKEN` | 缺令牌 | 在 `.env` 填 `API_TOKEN` 后重启 |
| 启动失败：`已有实例正在运行` | 上一个实例未退出 | `stop.bat` 后重试；确认没有残留 python 进程占用 7650 |
| 启动失败：`数据库结构版本 X 与代码期望 Y 不一致` | 迁移未执行 | 执行 `cli migrate`（或确认 `AUTO_MIGRATE=true`） |
| 接口 401 | 令牌缺失/错误 | 客户端加 `X-API-Token`；网页右上角填令牌 |
| 接口 429 | 触发限流 | 提高 `RATE_LIMIT_PER_MINUTE` 或降低调用频率 |
| 推送 422 `ALL_RECORDS_REJECTED` | 整批被拒 | 看 `data.rejected[].reason`，修正上游字段后**用同一 push_id 重推**（被拒批次不占幂等键） |
| 导入 `status=failed` | 表头缺列/坏文件/空目录 | 看 `import_batches.error` 与响应 `per_file[].warnings` |
| 成本表最近同步 `failed` | 飞书凭证/权限/网络有问题 | 检查 `FEISHU_*` 配置与 `/costs` 状态；修复后点“立即同步”，失败不会清空上一份数据 |
| 数据库不可用 | `Test-NetConnection 192.168.40.140 -Port 5432` | 确认中心 PostgreSQL、网络与 `DATABASE_URL`，再重启 `api` |

## 5. 备份与恢复（含演练记录）

**备份**（建议每天一次，导入/推送前手工做一次）：

```powershell
New-Item -ItemType Directory -Force "E:\ZY2026\物流追踪实时库\data\backups" | Out-Null
docker run --rm -e PGPASSWORD=$env:PGPASSWORD postgres:16-alpine pg_dump -h 192.168.40.140 -p 5432 -U logistics -d logistics_realtime -Fc > "E:\ZY2026\物流追踪实时库\data\backups\logistics_$(Get-Date -Format yyyyMMdd_HHmm).dump"
```

**恢复**：停止 `api` → `pg_restore --clean --if-exists` 恢复备份 → 启动 `api` → 检查 `/readyz` 与数据条数。

**演练记录**

| 日期 | 环境 | 操作 | 结果 | 耗时 |
| --- | --- | --- | --- | --- |
| 2026-10-06 | 本机 prod | 全量目录快照 + `sqlite3.backup` 到 `.backup\baseline_20261006_180138` | 成功，DB 与源码可回滚 | <1 分钟 |
| 2026-10-06 | 本机 prod | 误写入（测试导入 1 行）后按 `run_id` 定位并事务删除，`integrity_check=ok`，计数回到 2669/4409/668 | 成功 | 2 分钟 |

> RPO：最近一次备份；RTO：< 5 分钟（单文件库，本机恢复）。

## 6. 回滚

```powershell
git -C "E:\ZY2026\物流追踪实时库" tag            # 查看可用版本（v2.0.0 / baseline-v1.0.0）
git -C "E:\ZY2026\物流追踪实时库" checkout baseline-v1.0.0   # 回到重构前
```

停止服务 → 切代码 → `start.bat`。数据库已迁移到结构版本 2（新增审计列），v1 代码使用 `SELECT *` 与显式列插入，
**新增列不影响 v1 运行**，因此回滚代码无需回滚数据；如需彻底还原数据，用 §5 的备份覆盖。

## 7. 变更与发布

1. 改代码 → 双击 `门禁检查.bat` 必须全绿（lint/类型/测试/覆盖率）；可用 `LOGISTICS_TEST_DATABASE_URL` 增跑 PostgreSQL 集成测试；
2. 升级版本号（`app/__init__.py`）并写 `CHANGELOG.md`；
3. 备份 PostgreSQL（§5）；
4. `stop.bat` → `git tag vX.Y.Z` → `start.bat`；
5. 按 `docs/release-checklist.md` 逐项打勾；异常则按 §6 回滚。

## 8. 鉴权模式切换（临时开放 ↔ 正常加固）

**当前状态：`AUTH_MODE=open`（临时开放，2026-10-07 起，计划 2026-10-21 前收回）**

| 目标 | 操作 |
| --- | --- |
| 临时开放（上游未配令牌时） | `.env` 里 `AUTH_MODE=open` → `stop.bat` → `start.bat`；启动日志会出现"鉴权已临时关闭"WARNING |
| 收回加固（推荐） | ① 在上游电脑的 `物流单跟踪\config.json` 的 `push_api` 段填入 `api_token` 与 `push_token`；② 本机 `.env` 改 `AUTH_MODE=token` → 重启；③ 让上游跑一次，确认日志出现 `POST /api/v1/records/push -> 200` |
| 确认当前模式 | `GET /readyz` 看 `auth_mode`；或 `状态检查.bat` 的"鉴权模式"行 |

上游需要填入的令牌（与本机 `.env` 一致）：

```json
"push_api": {
  "enabled": true,
  "base_url": "http://192.168.40.34:7650",
  "path": "/api/v1/records/push",
  "api_token": "<API_TOKEN>",
  "push_token": "<PUSH_TOKEN>",
  "source": "物流单跟踪-4076电脑",
  "timeout": 30
}
```

> `push_to_api.py::_build_headers()` 会在配置非空时自动带上 `X-API-Token` / `X-Push-Token`，因此**只改配置、不用改代码**。
> 令牌值见本机 `.env`（不入库、不外发）。
