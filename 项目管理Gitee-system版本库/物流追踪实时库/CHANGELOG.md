# 变更记录

本文件遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)；版本号遵循语义化版本。

## [2.6.0] - 2026-11-20

### 新增
- 生产持久层新增 PostgreSQL 仓储；Compose 内置 PostgreSQL 16 服务与健康检查。
- 新增 PostgreSQL `schema_migrations` 版本表和独立结构迁移。
- 新增 `logistics import-sqlite`，可将旧 SQLite 业务数据一次导入 PostgreSQL；`--replace` 用于确认覆盖。
- 新增 PostgreSQL 真实数据库集成测试。

### 变更
- `DB_BACKEND=postgresql` 成为生产默认；SQLite 保留用于旧库迁移、回滚和隔离测试。
- API、CLI 与状态命令中的数据库地址不包含账号和密码。
- 生产数据已迁移到中心 PostgreSQL `192.168.40.140:5432/logistics_realtime`；API 不再依赖本地数据库容器。

## [2.5.0] - 2026-11-12

### 新增
- 成本查询响应新增稳定的 `normalized_fields` 对象，固定提供 `采购成本`、`包装规格长`、
  `包装规格宽`、`包装规格高`、`单箱重量`、`单箱计重单位`、`单箱数量`。
- `采购成本` 兼容源字段 `采购成本` / `采购总成本`；`单箱计重单位` 兼容 `单箱重量单位`；
  `单箱数量` 兼容 `单箱数量(pcs)` 及全角括号写法。

### 变更
- 飞书成本表切换至应用“定时任务触发(新)”及新多维表格、数据表和视图；
  数据库结构与既有原字段 `fields` 响应保持不变。

## [2.4.0] - 2026-11-04

### 新增
- 接入飞书多维表格成本表：服务启动时立即同步，此后按 `FEISHU_SYNC_INTERVAL_MINUTES`（默认 60 分钟）自动同步。
- 每条记录同时保存完整 `fields` 原字段 JSON 与整条原始 record JSON；字段名不写死，源表新增或改名后下一轮自动跟进。
- 新增动态字段索引，成本表页面可按每个字段组合筛选，并支持深层原始值提示与当前页 CSV 下载。
- 新增 `/api/v1/costs`、`/api/v1/costs/by-product`、`/api/v1/costs/by-sku` 的 GET/POST
  查询方式，查询结果返回全部原始字段；POST 使用 JSON 请求体，便于只支持 POST 的调用方接入。
- 新增成本表页面 `/costs`、同步状态/字段元数据接口与手动同步按钮。
- 新增 CLI `logistics sync-feishu`，可在不启动服务时执行一次同步。

### 变更
- 数据库结构版本升至 4，新增 `cost_records`、`cost_field_values`、`cost_fields`、`cost_sync_runs`；
  既有物流表数据不受影响。
- 飞书同步为单事务快照替换；单次失败不会清空上一份可用数据，并会记录失败批次供页面查看。

## [2.3.0] - 2026-10-29

### 新增
- 新增面向调用方的可视化 API 文档 `/docs`：左栏导航、全文搜索、接口参数表、cURL/Python/JavaScript 示例、错误码和深浅色主题。
- **全量数据请求审计**：`/api/v1/arrival/export` 与别名 `/api/v1/arrival/all` 每次成功返回数据后，
  都会把请求时间、接口、客户端 IP、User-Agent、筛选条件、返回条数、`run_id` 与 `logic_version`
  写入 `data_requests` 表，服务重启后仍可查询。
- 导出响应 `meta` 增加 `request_log_id`，可直接定位本次审计记录。
- 网页“导入 / 推送 / 请求记录”新增“全量数据请求记录”，仪表盘新增“最近数据请求”卡片。
- 新增只读接口 `GET /api/ui/request-logs`，用于分页查看数据请求审计记录。

### 变更
- 原 Swagger 调试页迁移到 `/swagger`，继续由 `ENABLE_DOCS` 控制；可视化文档始终开放。
- 数据库结构版本升至 3；`AUTO_MIGRATE=true` 的服务启动时会自动创建 `data_requests` 表。
- 全量同步接口的 `items` 扩展为 `ASIN`、`品名`、`shipment_id`、`发货量`、`time` 五个字段；
  记录按 `(ASIN, shipment_id, time)` 去重，同 ASIN 的不同货件分别返回。

## [2.2.0] - 2026-10-13

### 新增
- **Docker 容器化部署**：`Dockerfile` + `docker-compose.yml` + `.dockerignore` + `docs/docker.md`。
  - `restart: unless-stopped`：崩溃、**用户注销会话**、机器重启后由 Docker 自动拉起，替代原来的 Python 守护进程
    （2026-10-12 服务与守护进程随会话一起消失、停机约 20 小时，就是靠这个根治的）。
  - 数据落宿主机 `./data`（容器重建不丢）；日志双份：应用按 `run_id` 写文件 + Docker `json-file` 10MB×3 轮转。
  - `TZ=Asia/Shanghai`：避免容器默认 UTC 导致 `upcoming_only`（只看今天之后到货）与日志时间差 8 小时。
  - 非 root 运行（uid 10001）；**不 COPY `.env`**，密钥由 `env_file` 运行时注入，不进镜像层。
  - 端口 `7650:7650` 原样映射 → 上游推送与补货系统的地址**零改动**。
  - Excel 导入目录 `E:\ZY2026\物流单跟踪\output` 只读挂载到容器 `/imports`，导入在容器内执行。

### 变更
- 部署形态由"Windows 本地进程 + 守护脚本"改为"单容器"；Windows 的 `start.bat`/`stop.bat` 保留为**回滚路径**（两者共用同一份 `data/`，不可同时运行）。

## [2.1.0] - 2026-10-07

### 新增
- 配置项 `AUTH_MODE`：`token`（默认，所有接口需令牌）/ `open`（**显式降级**：临时开放全部接口）。
  - 刻意不做成"把 API_TOKEN 清空就开放"：开放必须是**显式声明**的，且启动日志会 WARNING、`/readyz` 与 `/metrics` 会回报 `auth_mode`，避免"临时"变成永久。
  - 生产环境缺令牌时：`AUTH_MODE=token` 仍拒绝启动；只有 `AUTH_MODE=open` 才允许无令牌启动。
- 网页按服务端 `auth_mode` 自适应：`open` 时隐藏令牌输入框并显示「鉴权：临时开放」标记；`token` 时未授权会显示红色提示条 + 重试按钮（不再只丢一句 `UNAUTHORIZED`）。

### 变更
- 运维自检输出鉴权模式（`cli doctor`、`service_cli status`）。

### 决策记录（ADR 摘要）
- 2026-10-07：上游"物流单跟踪"（4076 电脑）尚未配置推送令牌，为不中断其周度推送，**临时**将本机切到 `AUTH_MODE=open`；
  例外登记见 `docs/project-profile.md` §4；收回条件 = 上游 `config.json` 填入 `api_token`/`push_token` 后改回 `AUTH_MODE=token` 并重启。

## [2.0.0] - 2026-10-06

按 `.ai/` v1.1.0（含 `stacks/python-fastapi.md`、`stacks/python-stdlib-sync.md`）把项目从 L0 提升到工程化水平。
**破坏性变更**：所有接口默认需要访问令牌；调试端点默认关闭；推送批量全部被拒时不再返回成功。

### 修复（静默错误 / P0）
- 推送：整批记录全部被拒时返回非 0 错误码 + HTTP 422，不再报"修改更新成功"。
- 导入：批次状态按实际结果落库（`success`/`partial`/`failed`），失败原因写入 `error` 字段并落日志。
- 解析：日期"缺失"与"解析失败"分离——缺失仍允许为空，解析失败进 `rejected` 并告警。
- Excel：表头缺列、工作表读取失败、文件损坏均产生显式告警，不再静默 0 行。

### 新增（工程能力）
- `pyproject.toml` + 可读版本 + 本 CHANGELOG + 语义化 tag（能力 1）。
- CI 门禁 `.github/workflows/ci.yml`：ruff → mypy --strict → pytest --cov → build（能力 2）。
- 依赖锁定 `requirements.lock`（能力 3）。
- 契约测试与 OpenAPI 快照（能力 4）。
- `run_id` 贯穿请求/导入/推送，结构化日志 + 轮转 + `/healthz` `/readyz` `/metrics`（能力 5）。
- 单实例文件锁、单事务幂等推送、原子写（能力 6）。
- 编号 SQL 迁移 + `PRAGMA user_version` + 审计列（能力 7）。
- 导入/推送 `--dry-run`、限速与超时可配、优雅退出（能力 8）。
- `pydantic-settings` + `SecretStr`、令牌鉴权覆盖全部接口、CORS 白名单、调试端点开关、安全响应头（能力 9）。
- README 十要素、`docs/project-profile.md`、`docs/runbook.md`、`docs/release-checklist.md`（能力 10）。

### 变更
- 目录由扁平 `app/*.py` 改为分层包：`app/{models,services,clients,handlers,utils}` + `bootstrap.py`。
- 配置项改由 `app/config.py` 单一来源，业务代码不再读 `os.environ`。
- 数据库文件与结构不变（旧库可直接迁移，历史数据保留）。
- `PUSH_TOKEN` 之外新增令牌要求：`/api/ui/*` 也必须带 `X-API-Token`；`/docs` 默认关闭（`ENABLE_DOCS=true` 开启）。
- 启动/运维命令改为包内 CLI：`python -m app.handlers.cli`、`python -m app.handlers.service_cli`（`start.bat` 等已同步）。

### 移除（被取代，勿再引用）

| 已移除 | 取代者 |
| --- | --- |
| `app/db.py`、`app/services.py`、`app/schemas.py`、`app/routers/*` | `app/clients/sqlite.py`、`app/services/*`、`app/models/*`、`app/handlers/*` |
| `scripts/service.py`、`scripts/run_server.py` | `app/handlers/service_cli.py`、`app/handlers/cli.py`（`*_cli` 通过 `python -m` 调用） |
| `scripts/import_xlsx.py` | `python -m app.handlers.cli import-xlsx` |
| `tests/smoke_api.py`（打真实服务、无鉴权） | `tests/` 下的 pytest 套件（临时库 + TestClient） |
| 根目录《物流追踪实时库接口文档.md》 | `docs/物流追踪实时库接口文档.md`（内容升级到 v2） |

## [1.0.0] - 2026-09-21

- 首个可用版本：Excel 一次性导入、ASIN 到货时间查询、`[ASIN,time]` 导出、JSON 推送、单页网页查询。
