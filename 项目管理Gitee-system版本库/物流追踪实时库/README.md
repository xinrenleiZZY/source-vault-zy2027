# 物流追踪实时库

**定位**：把物流单跟踪产出的 Excel / JSON 汇总成一份可查的"到货时间实时库"——按 ASIN 查到货时间、
对外提供包含品名、货件号、发货量与到货时间的全量同步、接收其他电脑推送的物流表数据。
**适用**：公司内部跨电脑共享的物流数据服务（局域网单实例部署），下游是"物流单跟踪 / 补货决策"等系统。
**风险等级**：L2（工程化）——接生产数据、他人依赖其接口，详见 `docs/project-profile.md`。

> 到货时间口径：**到货时间 = 预计到港时间 + `ARRIVAL_OFFSET_DAYS`（默认 14）天**。
> 口径版本见 `app/constants.py` 的 `LOGIC_VERSION`，随产出一起落库。

---

## 1. 目录结构

```
物流追踪实时库/
├── pyproject.toml              # 包元数据 + ruff/mypy/pytest/coverage 配置（能力 1）
├── requirements.txt            # 运行时依赖（精确版本）
├── requirements.lock           # 完整锁定清单（CI 按此安装）
├── requirements-dev.txt        # 开发/门禁依赖
├── CHANGELOG.md                # 变更记录（Keep a Changelog）
├── .env.example                # 全部配置项样例（不含真实值）
├── .github/workflows/ci.yml    # CI 门禁（能力 2）
├── main.py                     # 兼容入口（uvicorn main:app），装配在 app/server.py
├── app/
│   ├── __init__.py             # 版本号唯一来源 __version__
│   ├── config.py               # 配置唯一来源（pydantic-settings + SecretStr）
│   ├── constants.py            # 业务常量与 LOGIC_VERSION
│   ├── exceptions.py           # 领域异常 + ErrorCode（对外契约）
│   ├── logging_setup.py        # run_id + 结构化日志 + 轮转
│   ├── middleware.py           # run_id / 访问日志 / 限流 / 体积上限 / 安全响应头
│   ├── migrate.py              # PostgreSQL / SQLite 编号结构迁移
│   ├── migrations/             # SQLite 迁移 + migrations/postgresql/
│   ├── models/                 # 领域实体与请求模型（Pydantic v2）
│   ├── services/               # 用例层（arrival / ingest / records / costs + ports）
│   ├── clients/                # 基础设施（postgres / sqlite / excel / lock / feishu）
│   ├── handlers/               # 入口（api / ui / ops / cli / service_cli）
│   ├── utils/                  # 无状态工具（atomic / retry）
│   ├── bootstrap.py            # 组合根：唯一装配具体实现的地方
│   ├── server.py               # FastAPI 应用装配 + 进程入口
│   ├── static/index.html       # 物流网页（到货查询 / 物流表 / 全量同步 / 记录）
│   └── static/costs.html       # 成本表网页（任意字段组合筛选 / 手动同步）
├── scripts/
│   ├── ci_local.ps1            # 本地门禁（与 CI 一致）
│   └── windows/                # 开机自启、防火墙放行
├── tests/                      # unit / integration / contract 三层
├── docs/                       # 接口文档 / 适配卡 / 运行手册 / 上线检查表
├── start.bat / stop.bat / 状态检查.bat   # 日常启停与自检
└── data/                       # 日志、锁、PID 和旧版 logistics.db（PostgreSQL 数据在 DB 卷）
```

## 2. 安装（干净机器一条命令）

```powershell
cd "E:\ZY2026\物流追踪实时库"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock   # 精确版本，可复现
.\.venv\Scripts\python.exe -m pip install -e . --no-deps         # 可安装包（能力 1）
```

验证：`python -c "import app; print(app.__version__)"` 应输出 `2.6.0`。

## 3. 配置项表

配置唯一来源是 `app/config.py`，业务代码不直接读 `os.environ`。优先级：**环境变量 > `.env` > 代码默认值**。
复制 `.env.example` 为 `.env` 后修改（`.env` 已 gitignore，禁止提交真实值）。

| 变量 | 默认值 | 必填 | 说明 |
| --- | --- | --- | --- |
| `APP_ENV` | `prod` | 否 | `prod` 必须配置 `API_TOKEN` 否则拒绝启动；本机开发可设 `dev` |
| `APP_HOST` | `0.0.0.0` | 否 | 监听地址；只听本机改 `127.0.0.1` |
| `APP_PORT` | `7650` | 否 | 监听端口 |
| `THREAD_POOL_SIZE` | `32` | 否 | 同步路由线程池上限 = **接口并发上限** |
| `UVICORN_WORKERS` | `1` | 否 | **必须为 1**：进程内锁与单实例锁的前提 |
| `DB_BACKEND` | `postgresql` | 否 | `postgresql`（生产）或 `sqlite`（旧库迁移/隔离测试） |
| `DATABASE_URL` | 空 | PostgreSQL 时必填 | PostgreSQL 连接串；生产建议只放 `.env` 或环境变量 |
| `DATABASE_CONNECT_TIMEOUT_SECONDS` | `10` | 否 | PostgreSQL 建连超时 |
| `LOGISTICS_DB_PATH` | `data/logistics.db` | 否 | 旧 SQLite 路径；`import-sqlite` 的默认数据源 |
| `ARRIVAL_OFFSET_DAYS` | `14` | 否 | 到货时间 = 预计到港时间 + 该天数 |
| `AUTO_MIGRATE` | `true` | 否 | 启动时自动迁移；多副本部署须设 `false` 并独立执行迁移 |
| `AUTH_MODE` | `token` | 否 | `token`=默认拒绝（推荐）；`open`=**显式降级**，临时开放全部接口（启动告警，`/readyz` 与 `/metrics` 会标注） |
| `API_TOKEN` | 空 | **`AUTH_MODE=token` 且 prod 必填** | 请求头 `X-API-Token`；缺失时拒绝启动 |
| `PUSH_TOKEN` | 空 | 否 | 推送接口额外要求的请求头 `X-Push-Token` |
| `CORS_ORIGINS` | 空 | 否 | 跨域白名单，逗号分隔；留空=不启用 CORS（同源访问不受影响） |
| `ENABLE_DOCS` | `false` | 否 | 是否开放 `/docs` 与 `/openapi.json` |
| `RATE_LIMIT_PER_MINUTE` | `0` | 否 | 单 IP 每分钟请求上限，0=不限流 |
| `MAX_REQUEST_BYTES` | `8388608` | 否 | 单请求体积上限（字节） |
| `MAX_ASINS` | `200` | 否 | 单次查询 ASIN 上限 |
| `MAX_PUSH_RECORDS` | `20000` | 否 | 单次推送记录上限 |
| `IMPORT_DIR` | `E:\ZY2026\物流单跟踪\output` | 否 | Excel 导入源目录（也可用 `--dir` 覆盖） |
| `FEISHU_APP_ID` | 空 | 同步时是 | 飞书自建应用 App ID |
| `FEISHU_APP_SECRET` | 空 | 同步时是 | 飞书应用 Secret（`SecretStr`，只在服务端使用） |
| `FEISHU_BITABLE_APP_TOKEN` | 空 | 同步时是 | 多维表格 URL `/base/` 后的 app token |
| `FEISHU_BITABLE_TABLE_ID` | 空 | 同步时是 | 数据表 `table=` 参数 |
| `FEISHU_BITABLE_VIEW_ID` | 空 | 否 | 只同步指定视图；空=整表 |
| `FEISHU_SYNC_ENABLED` | `false` | 否 | 是否启用每小时自动同步；本机 `.env` 当前为 `true` |
| `FEISHU_SYNC_START_ON_LAUNCH` | `true` | 否 | 服务启动后是否立即同步一次 |
| `FEISHU_SYNC_INTERVAL_MINUTES` | `60` | 否 | 同步间隔（分钟） |
| `FEISHU_REQUEST_TIMEOUT_SECONDS` | `30` | 否 | 单次飞书 HTTP 请求超时 |
| `FEISHU_PAGE_SIZE` | `500` | 否 | 飞书分页大小，最大 500 |
| `LOG_LEVEL` | `INFO` | 否 | 日志级别 |
| `LOG_DIR` | `data/logs` | 否 | 日志目录 |
| `LOG_MAX_BYTES` | `5242880` | 否 | 单文件上限（轮转） |
| `LOG_BACKUP_COUNT` | `5` | 否 | 日志保留份数 |

当前飞书成本表源：

- 应用机器人：`定时任务触发(新)`，App ID `cli_aa63224f03381d0f`
- 文档：[飞书成本数据实时查询](https://acn2rcrjqm27.feishu.cn/base/KpD6bzjw8apqEZsiJ7acseJ0nEh?table=tblArawl3nNvatHb&view=vew5a7D90p)
- `FEISHU_BITABLE_APP_TOKEN=KpD6bzjw8apqEZsiJ7acseJ0nEh`
- `FEISHU_BITABLE_TABLE_ID=tblArawl3nNvatHb`
- `FEISHU_BITABLE_VIEW_ID=vew5a7D90p`

成本查询响应同时返回完整原字段 `fields` 和稳定业务字段 `normalized_fields`。后者固定提供
采购成本、包装规格长/宽/高、单箱重量、单箱计重单位和单箱数量，供下游系统直接读取。

## 4. 运行方式

```powershell
# 日常：双击 start.bat（后台运行 + 守护重启 + 打开浏览器）；等价命令行：
.\.venv\Scripts\python.exe -m app.handlers.service_cli start --port 7650 --open-browser
.\.venv\Scripts\python.exe -m app.handlers.service_cli status      # 状态自检
.\.venv\Scripts\python.exe -m app.handlers.service_cli stop        # 停止

# 导入物流表（--dry-run 预检 / --reset 全量重导）
.\.venv\Scripts\python.exe -m app.handlers.cli import-xlsx --dir "E:\ZY2026\物流单跟踪\output" --dry-run
.\.venv\Scripts\python.exe -m app.handlers.cli import-xlsx --dir "E:\ZY2026\物流单跟踪\output"

# 立即同步一次飞书成本表（定时任务由服务进程每小时自动执行）
.\.venv\Scripts\python.exe -m app.handlers.cli sync-feishu

# 结构迁移、环境自检、版本
.\.venv\Scripts\python.exe -m app.handlers.cli migrate
.\.venv\Scripts\python.exe -m app.handlers.cli doctor
.\.venv\Scripts\python.exe -m app.handlers.cli version

# 一次性把旧 SQLite 搬进 PostgreSQL（目标库需为空；确认覆盖加 --replace）
.\.venv\Scripts\python.exe -m app.handlers.cli import-sqlite --sqlite-path "data\logistics.db"
```

访问地址：物流网页 `http://<本机IP>:7650`；成本表 `http://<本机IP>:7650/costs`；探针 `/healthz`（存活）、`/readyz`（就绪）、`/metrics`（指标）；
可视化 API 文档 `/docs`（始终开放）；Swagger 交互调试 `/swagger`（默认关闭，需 `ENABLE_DOCS=true`）。

**鉴权两种模式**：

- `AUTH_MODE=token`（推荐）：`/api/v1/*` 与 `/api/ui/*` 都需请求头 `X-API-Token`，推送还需 `X-Push-Token`；网页在右上角填一次令牌即可（浏览器会记住），未带令牌返回 `401 UNAUTHORIZED`。
- `AUTH_MODE=open`（临时过渡）：全部接口无需令牌；网页会隐藏令牌框并显示「鉴权：临时开放」标记。
  这种状态属于**已登记的限时例外**（见 `docs/project-profile.md` §4），启动日志会持续告警，请尽快切回 `token`。

> 当前本机状态：`AUTH_MODE=open`（2026-10-07 为不中断上游周度推送而临时开放，收回条件见 CHANGELOG 的 ADR 摘要）。

## 5. 输出说明

| 产物 | 位置 | 说明 |
| --- | --- | --- |
| 快照表 `shipment_items` | PostgreSQL `logistics_realtime` | 唯一键 `(shipment_id, asin)`，用于到货查询与导出 |
| 历史表 `logistics_history` | 同上 | 每次导入/推送**只追加不覆盖**，含 `capture_at`/`source_file`/`run_id` |
| 批次表 `import_batches` / `push_batches` | 同上 | 每次导入/推送的账目：状态、条数、拒绝数、`run_id`、`logic_version` |
| 数据请求表 `data_requests` | 同上 | 每次成功获取全量货件到货记录的时间、调用方、筛选条件、条数、`run_id` |
| 成本快照 `cost_records` | 同上 | 飞书每条记录的完整 `fields` 原字段 JSON + 整条原始 record JSON |
| 成本字段索引 `cost_field_values` / `cost_fields` | 同上 | 支持任意原字段组合筛选，保存字段类型与选项 |
| 成本同步批次 `cost_sync_runs` | 同上 | 定时/手动同步的状态、时间、新增/更新/未变/删除条数 |
| 服务日志 | `data/logs/server.log`（5MB×5 轮转） | 每行带 `run_id`，可用它串起一次运行 |
| 守护日志 | `data/logs/watchdog.log`（2MB×3 轮转） | 启停/重启记录 |
| CSV 导出 | 浏览器下载 | 各页签的"下载 CSV"（明细 / 当前页 / 全量到货记录） |

**错误码表**（对外契约；`code=0` 成功、非 0 失败，另有机器可读 `error_code`）：

| HTTP | `error_code` | 含义 |
| --- | --- | --- |
| 200 | `OK` | 成功 |
| 400 | `INVALID_INPUT` | 参数不合法（日期格式、`has_eta` 取值、ASIN 缺失等） |
| 401 | `UNAUTHORIZED` | 令牌缺失或错误 |
| 413 | `INVALID_INPUT` | 请求体超过 `MAX_REQUEST_BYTES` |
| 422 | `INVALID_INPUT` | 请求体校验失败（只回字段名与原因，不回显内容） |
| 422 | `ALL_RECORDS_REJECTED` | 推送记录**全部**被拒（数据未入库） |
| 429 | `RATE_LIMITED` | 触发限流 |
| 500 | `INTERNAL_ERROR` | 服务内部错误（细节只在日志里） |
| 503 | `SCHEMA_MISMATCH` / `STORAGE_ERROR` | 库结构版本不符 / 存储不可用 |

## 6. 测试方式

```powershell
双击 门禁检查.bat                            # 一条命令跑完门禁（等价：powershell -ExecutionPolicy Bypass -File .\scripts\ci_local.ps1）

# 或分别执行
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing
```

测试全部使用**临时库 + 临时目录 + 假数据**，不连生产库、不需要外网与生产凭据；
设置 `LOGISTICS_TEST_DATABASE_URL` 后会额外运行 PostgreSQL 集成测试。
契约测试会在接口形状变化时变红。覆盖率门禁 70%，当前约 80%。

## 7. 打包与部署

**推荐：Docker 容器（当前生产方式）**

```powershell
cd "E:\ZY2026\物流追踪实时库"
docker compose up -d --build      # 启动/升级
docker compose ps                 # 应为 healthy
docker compose logs -f --tail 100 # 日志
```

- 自愈：`restart: unless-stopped` + Docker Desktop 随登录自启 → 崩溃、注销、重启后自动恢复（实测见 `docs/docker.md` §8）；
- 业务数据在中心 PostgreSQL `192.168.40.140:5432/logistics_realtime`，API 通过 `.env` 的 `DATABASE_URL` 连接；
- 日志、PID、锁和旧 SQLite 仍在宿主机 `./data`；服务端口仍为 `7650:7650`，上游地址**零改动**；
- 成本表每 60 分钟从飞书当前视图同步；页面 `/costs` 可按每个原字段组合筛选，开放 API 的 GET/POST 均支持按品名或 SKU 返回完整原字段及采购/包装业务字段；
- 密钥不进镜像：`.env` 由 `env_file` 运行时注入，`.dockerignore` 排除；
- PostgreSQL 结构、旧库搬迁、备份恢复和中心库接入：[docs/postgresql.md](docs/postgresql.md)；
- 详细手册（构建、导入、备份、排障、与本地进程互切）：[docs/docker.md](docs/docker.md)。

**备选/回滚：Windows 本地进程**

- `start.bat` / `stop.bat` / `状态检查.bat`（`python -m app.handlers.service_cli`）；两者共用同一份 `data/`，**不可同时运行**；
- 切回方式：`docker compose down` → `start.bat`；
- 局域网访问需先双击 `防火墙放行7650.bat`（容器方式同样沿用该规则）；
- 构建产物：`python -m build` 生成 wheel（CI 中执行）；`pip install -e .` 后可执行 `logistics` 命令；
- 单实例：`UVICORN_WORKERS=1` + 运行期文件锁 `data/logistics.lock`，第二个实例会被直接拒绝；
- 回滚代码：`git checkout <上一个 tag>`；数据库迁移向后兼容，回滚代码无需回滚数据（见 `docs/runbook.md`）。

## 8. 已知限制与排障

**限制**

1. PostgreSQL 连接按请求建立：当前没有连接池，突增并发时连接开销高于 pooled 实现。
2. 单实例单 worker：不支持多副本横向扩展（`workers>1` 会让进程内锁失效，配置层直接拒绝）。
3. 同步阻塞栈：接口并发上限 = `THREAD_POOL_SIZE`（默认 32）。
4. `/metrics` 是进程内计数器，重启后归零。
5. Excel 一次性导入依赖源目录结构（`*.xlsx`，表头需含 `ASIN` 与 `货件单号`）。
6. 单文件前端使用 `innerHTML` + 统一转义（见 `docs/project-profile.md` 例外登记）。
7. 飞书同步采用"当前快照替换"语义：源表删除的记录会在下一轮同步后从 PostgreSQL 成本表移除。

**排障顺序**

1. 双击 `状态检查.bat`：看"端口状态 / 健康检查 / 数据概览 / 单实例锁"；
2. 没监听 → 双击 `start.bat`；
3. 本机能开、别的电脑打不开 → 双击 `防火墙放行7650.bat`，确认同网段；
4. 接口 401 → 检查 `API_TOKEN` 与请求头 `X-API-Token`（网页右上角填令牌）；
5. 推送 422 `ALL_RECORDS_REJECTED` → 看响应 `data.rejected[].reason`（如"缺少 ASIN"、"eta_date 无法解析"）；
6. 仍异常 → 把 `data\logs\server.log`（含 `run_id`）与 `watchdog.log` 发给维护方。

## 9. 变更记录

见 [CHANGELOG.md](CHANGELOG.md)。当前版本 `2.6.0`。
