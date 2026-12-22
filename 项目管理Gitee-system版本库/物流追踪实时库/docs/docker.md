# Docker 部署手册 · 物流追踪实时库

> 适用版本：2.6.0+ ｜ 形态：API 容器 + 中心 PostgreSQL 16（另含单页前端）
> 与 Windows 本地部署的关系：**二选一**，不能同时占用 7650（端口冲突 + 数据库双写）。

## 1. 为什么容器化

| 问题（本地进程部署） | 容器化后 |
| --- | --- |
| 服务 + 守护进程都在用户会话里，**注销/被清理后一起消失、没人拉起**（2026-10-12 真实发生，停了约 20 小时） | `restart: unless-stopped`：崩溃、注销、机器重启后 Docker 自动拉起 |
| 依赖装在 `.venv`，底座 python 换了环境就崩 | 镜像自带 python:3.12-slim，与宿主机环境无关 |
| 依赖版本靠文本约束 | 镜像按 `requirements.txt`（全部 `==`）构建，构建即锁定 |
| 部署要人工拷源码 + 建 venv + 装依赖 | `docker compose up -d --build` 一条命令 |

## 2. 构建与启动

```powershell
cd "E:\ZY2026\物流追踪实时库"

# 首次或代码更新后
docker compose up -d --build

# 查看状态（应看到 healthy）
docker compose ps
docker inspect --format "{{.State.Health.Status}}" logistics-realtime-api

# 日志（应用结构化日志同时写 ./data/logs/server.log）
docker compose logs -f --tail 100
```

启动后自检：

```powershell
curl.exe http://127.0.0.1:7650/healthz
curl.exe http://127.0.0.1:7650/readyz
curl.exe "http://127.0.0.1:7650/api/v1/arrival/query?asins=B08DNLTQQ3"
```

## 3. 关键设计

| 项 | 做法 | 原因 |
| --- | --- | --- |
| 数据 | 中心 PostgreSQL `192.168.40.140:5432/logistics_realtime` | API 容器重建/换镜像不丢业务数据 |
| 旧库与本地文件 | `./data:/app/data`，`LOGISTICS_DB_PATH=/app/data/logistics.db` | 保留日志、锁、PID 和 SQLite 迁移源 |
| 日志 | 应用写 `./data/logs/*.log`；Docker 侧 `json-file` 10MB×3 轮转 | 双份日志：应用内可按 `run_id` 追溯，Docker 侧防无限增长 |
| 时区 | `TZ=Asia/Shanghai` | `upcoming_only`（只看今天之后到货）与日志时间依赖本地日期，容器默认 UTC 会差 8 小时 |
| 密钥 | **不 COPY `.env`**，由 `env_file` 运行时注入 | 密钥不入镜像层（SR-1）；`.dockerignore` 也排除了 `.env` |
| 运行用户 | 非 root（`appuser`，uid 10001） | 最小权限（SR-7） |
| 单实例 | 单容器单进程 + 应用内文件锁 `data/logistics.lock` | 与进程内锁的前提一致（`UVICORN_WORKERS=1` 仍强制） |
| 端口 | `7650:7650` | 上游推送与补货系统都指向 `http://192.168.40.34:7650`（容器仍映射宿主 7650，调用方除 IP 外**零改动**） |
| Excel 导入 | 宿主机 `E:\ZY2026\物流单跟踪\output` 只读挂载到 `/imports` | 导入写入 PostgreSQL；源 Excel 保持只读 |
| 飞书成本表 | 应用内定时任务按 `FEISHU_SYNC_INTERVAL_MINUTES` 自动同步，启动时立即同步一次 | 不需要宿主机计划任务；凭证由 `.env` 在运行时注入 |

## 4. 常用运维操作

```powershell
# 结构迁移（正常不用手动，AUTO_MIGRATE=true 启动时自动做）
docker compose exec api python -m app.handlers.cli migrate

# 首次切换：把旧 SQLite 数据导入 PostgreSQL（目标非空时需确认 --replace）
docker compose exec api python -m app.handlers.cli import-sqlite --sqlite-path /app/data/logistics.db

# 环境自检
docker compose exec api python -m app.handlers.cli doctor

# 一次性导入 Excel（先 dry-run 预检）
docker compose exec api python -m app.handlers.cli import-xlsx --dir /imports --dry-run
docker compose exec api python -m app.handlers.cli import-xlsx --dir /imports

# 立即同步一次飞书成本表（正常由服务每小时自动执行）
docker compose exec api python -m app.handlers.cli sync-feishu

# 重启 / 停止 / 升级
docker compose restart
docker compose down
docker compose up -d --build

# 版本
docker compose exec api python -m app.handlers.cli version
```

## 5. 备份与恢复

```powershell
# 逻辑备份中心 PostgreSQL（stdout 重定向到宿主机文件）
docker run --rm -e PGPASSWORD=$env:PGPASSWORD postgres:16-alpine pg_dump -h 192.168.40.140 -p 5432 -U logistics -d logistics_realtime -Fc > "E:\ZY2026\物流追踪实时库\data\backups\logistics_$(Get-Date -Format yyyyMMdd_HHmm).dump"
```

恢复：停止 `api` → 用 `pg_restore --clean --if-exists` 恢复到中心库 → 启动 `api` → 检查 `/readyz`。

## 6. 与 Windows 本地部署互切（回滚路径）

```powershell
# 切到容器（先停 Windows 侧，避免抢 7650）
.\stop.bat                                  # 或：python -m app.handlers.service_cli stop --port 7650
docker compose up -d --build

# 回滚到本地进程
docker compose down
.\start.bat
```

两边共用同一份 `data/` 与同一个中心 PostgreSQL，因此**不要同时运行**；应用内的 `data/logistics.lock`
文件锁会让第二个实例启动时直接失败（`LockUnavailableError`）。

## 7. 排障

| 现象 | 检查 | 处置 |
| --- | --- | --- |
| 容器起不来 | `docker compose logs --tail 100` | 常见：`.env` 里 `APP_ENV=prod` 且 `AUTH_MODE=token` 但未配 `API_TOKEN` → 配令牌，或临时 `AUTH_MODE=open` |
| `unhealthy` | `docker inspect --format "{{json .State.Health}}" logistics-realtime-api` | `/readyz` 失败多为结构版本不符 → `docker compose exec api python -m app.handlers.cli migrate` |
| 数据库无法连接 | `Test-NetConnection 192.168.40.140 -Port 5432` | 确认网络、中心 PostgreSQL 状态与 `.env` 的 `DATABASE_URL` |
| 7650 被占用 | `netstat -ano \| findstr :7650` | Windows 侧服务还在跑 → `stop.bat` |
| 宿主 `./data` 写不进去 | 日志里出现 `Permission denied` | 确认 Docker Desktop 对该盘有文件共享权限；必要时在 project-profile 登记例外后改回 root |
| 局域网访问不通 | 本机能通、别的电脑不通 | 沿用 `防火墙放行7650.bat`（容器端口映射到宿主机，规则不变） |
| 上游推送 401 | `docker compose logs api \| findstr records/push` | `AUTH_MODE=token` 时上游需带 `X-API-Token`；临时可 `AUTH_MODE=open` |

## 8. 自愈能力与边界（已实测）

**会自愈的情况**（2026-10-13 实测）：

```powershell
# 在容器内让主进程退出（模拟崩溃）
docker exec logistics-realtime-api sh -c "kill -TERM 1"
# 6 秒后：status=running restarts=1
# 28 秒后：status=running health=healthy，/readyz 正常
```

- 进程异常退出 → Docker 自动拉起（实测 `RestartCount` 0 → 1）；
- 机器重启 / 用户注销 → Docker Desktop 随登录自启（本机已配置 `HKCU\...\Run\Docker Desktop`），容器按 `unless-stopped` 自动恢复；
- 这正是 2026-10-12「服务 + 守护进程随会话一起消失，停机约 20 小时」的根治手段。

**不会自愈的情况**（Docker 的设计语义，别误判）：

- `docker stop` / `docker kill` 属于**人工停止**，`unless-stopped` **不会**自动拉起 —— 需要 `docker compose up -d` 或 `docker start`；
- 容器内 **PID 1 对来自容器内部的 SIGKILL 免疫**（内核保护），所以杀进程要杀业务进程或用 SIGTERM。

**自检命令**：

```powershell
docker inspect --format "status={{.State.Status}} health={{.State.Health.Status}} restarts={{.RestartCount}}" logistics-realtime-api
```
