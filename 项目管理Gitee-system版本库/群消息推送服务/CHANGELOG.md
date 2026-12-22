# 变更记录（Changelog）

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 与语义化版本。
版本号的唯一来源是 `app/__init__.py` 的 `__version__`。

## [Unreleased]

（暂无待发布变更）

## [2.0.0] - 2026-11-10

### 新增（Added）

- 系统更名为 **群消息推送服务**；原店铺绩效推送保留为内置服务之一。
- 新增 **亚马逊 Coupon 预算监控与过期提醒** 服务，发送接口为
  `POST /api/v1/services/coupon-monitor/send`。
- Coupon 服务接收 `personnel` 和 `warning_stores` 两个业务参数：
  - 人员二维列表读取中间运营名称，并通过服务所选机器人的人员名单匹配飞书用户 ID；
  - 失败店铺列表从列表字面量第一项读取店铺名称并原样展示；
  - 兼容 `glv['当前店铺_pro']` 与 `glv['FailureShop']` 参数名。
- 新增服务运行配置页：飞书应用机器人 CRUD、服务机器人选择、默认群、群 ID 列表及服务参数维护。
- 新增机器人维度人员列表页，支持人员名称、飞书用户 ID、别名和启停状态增删改查。
- 应用机器人、人员和群列表的新增/编辑改为独立弹窗，列表页不再展开编辑表单。
- Coupon 推送台新增 `post`、`post_md`、`card`、`text` 消息形态和目标群选择；
  卡片模式使用支持 `union_id` 的飞书人员组件。
- 接口调试页和接口说明页支持两个服务切换，补齐 Coupon POST 地址、请求体、curl、
  参数表、返回结构及消息模式说明。
- 新增独立开发文档站 `/api-docs.html`，包含更新提示、全文搜索、主/侧边导航、本页目录、
  API 指南、Coupon 与店铺绩效接口、错误码、更新日志和深色模式。
- 新增独立「群列表」页签，按推送服务查看默认群，支持群名称与 Chat ID 的新增、编辑和删除。
- 人员列表新增按机器人一键批量导入：粘贴“姓名 → 飞书用户 ID”JSON，同名人员更新、
  其余新增，并返回新增/更新统计。
- 新增 `robots`、`push_services`、`personnel` 数据表及 Alembic 迁移 `20261110120000`。
- 机器人密钥使用 Fernet 加密落库；查询接口只返回是否已配置，不返回明文。

### 变更（Changed）

- 数据库 `send_batches` 新增 `service_key`、`service_name`，发送记录可按服务筛选。
- 店铺绩效服务新增 `/api/v1/services/shop-performance/send|preview`；
  原 `/api/v1/send|preview` 保持兼容。
- Docker Compose 项目、服务和镜像名称统一为 `group-message-push-service`。
- 环境变量在首次启动时用于初始化服务/机器人/群/人员；页面保存后的配置以 SQLite 为准。

## [1.3.0] - 2026-11-02

### 新增（Added）

- **`post_md` 消息形态**：富文本 post + `md` 标签 GFM 表格，恢复卡片的「店铺 / 负责人 /
  5 项审查结果」三列表格观感；@ 仍用 post 自己的 `at` 元素单独成行（表格外），
  因此 `union_id` 继续可用。已在飞书「测试」群用 2026-11-02 15:34 的真实数据实测
  （message_id `om_x100b61b05aa6b0b4c4eb1598ca07b2c`）。

### 变更（Changed）

- 默认消息形态由 `post` 改为 `post_md`：`.env`、`.env.example`、`docker-compose.yml`、
  `app/config.py::default_mode`、`app/messages.py::normalize_mode` 默认值、控制台「消息形态」默认项。
- `post_md` 的取舍：md 不支持彩色文字，严重度不再有红/橙/绿；单元格内多指标用 `<br>` 换行，
  健康店铺整格显示「健康」。

## [1.2.1] - 2026-10-20

### 修复（Fixed）

- **改名/调岗后 @ 静默失效**：@ 名单的键是「班次-姓名」，人员改名（如
  `运营助理B班-李永琪` → `运营B班-李永琪`）后，请求里的「运营」值与名单键整串不等，
  `at_map.get()` 直接落空——消息照发，但不会 @ 到人，且没有任何告警。现改为三级匹配：
  1. 先按规范化后的完整键精确匹配（NFKC 全角转半角、忽略空格、统一连字符、忽略大小写）；
  2. 精确匹配失败时按「人名」（最后一个连字符之后）兜底，仅当该人名在名单里唯一对应同一个
     用户 ID 时采用；同名对应多个 ID 视为歧义，不 @；
  3. 仍未命中的运营写入 `WARNING` 日志（含名单全貌），并新增接口字段 `at_unmatched`，
     调用方可直接感知，不再静默跳过（CR-5.3）。
- 新增 `tests/test_mentions.py`（8 项）：精确匹配、改名兜底、全角/空格规范化、同名歧义、
  多别名指向同一 ID、未匹配告警与 `at_unmatched` 字段。

### 变更（Changed）

- 接口响应 `data` 新增 `at_unmatched`（数组，向后兼容的纯新增字段）：
  `/api/v1/send`、`/api/v1/preview` 都会返回本次未能匹配到 @ 名单的「运营」文本。

## [1.2.0] - 2026-10-14

### 修复（Fixed）

- **部署启动失败**：`requirements.txt` 漏列 `pydantic-settings` 与 `tenacity`（`app/config.py`、`app/feishu.py`
  实际导入），容器 `docker compose up -d --build` 后直接 `ModuleNotFoundError` 反复重启。已与
  `pyproject.toml` 的运行依赖对齐。
- **老库升级失败**：`app/db.py::init_schema()` 先建索引、后补列，v1.0.0 的库（`send_batches` 无 `run_id`）
  启动即报 `sqlite3.OperationalError: no such column: run_id`。改为「建表 → 补列 → 建索引」，
  并补回归测试 `tests/test_db_schema.py`（老库升级 + 幂等两次调用）。

### 变更（Changed）

- **默认消息形态由飞书交互卡片改为富文本（post）**：卡片 Markdown 的 `<at id=...>` 只支持
  `open_id` / `user_id`，富文本的 `<at user_id="...">` 还额外支持 `union_id`，因此把默认形态
  切到 post，@ 映射（`FEISHU_AT_MAP` / `FEISHU_AT_MAP_FILE`）从此可以填三类 ID 中的任意一种。
  影响面：`DEFAULT_MODE` 默认值（`.env` / `.env.example` / `docker-compose.yml` / `app/config.py`）、
  `app/messages.py::normalize_mode` 默认值、控制台「消息形态」默认选项。显式传 `mode=card`
  的调用方不受影响；`post` 形态不再有卡片的「店铺总数 / 健康店铺 / 待关注」指标行与表格排版。
- **运维**：@ 名单 `app/feishu_name_open_id.json` 的 7 条映射由 `open_id` 换为 `union_id`
  （该文件不入库，此处仅记录变更时点）；同日在两个目标群各发一条 @ 全部 7 人的测试消息，
  拉回消息核对为 7/7 全部解析到人，`post` 形态下 `union_id` 可用。
- 部署与调用地址由 `localhost` / `<服务器IP>` 占位改为本机 IP `192.168.40.34`
  （`README.md`、`接口文档.md`、`docs/runbook.md`）；控制台的最小 curl 示例改为跟随当前访问地址生成，
  避免把内网地址写死进源码。
- `docs/runbook.md` / `docs/project-profile.md`：订正已失效的本地目录（`E:\ZY2026_docker\...` →
  `E:\ZY2026\...`），runbook 增加「本机 IP / 访问地址」一行。

## [1.1.0] - 2026-10-08

### 变更（Changed）

- 架构升级（不改动核心计算逻辑 `app/columns.py` / `app/messages.py`，前端与接口契约保持兼容）。
- 配置改为唯一来源 `pydantic-settings`，敏感项使用 `SecretStr`；校验失败只报告字段名，不回显输入值（CR-6 / SR-1）。
- 新增 `run_id`：每次请求生成，写入日志、落库字段与响应头 `X-Run-Id`（CR-7.3 / CR-9.1）。
- 日志改为 `RotatingFileHandler` 轮转，失败日志补 `exc_info=True`；新增 `app/observability.py`（CR-7.5）。
- 发送客户端抽取到端口层 `app/ports.py`，装配集中到组合根 `app/bootstrap.py`；领域异常集中在 `app/exceptions.py`（CR-2.2 / CR-5.4）。
- 飞书客户端 `tenant_access_token` 增加 `tenacity` 重试（仅连接/超时类可重试异常，指数退避 + 上限）。
- 容器改为非 root 运行，并显式声明 `--workers 1`（与进程内锁一致）（SR-7.1、python-fastapi 栈 §2.2）。
- CORS 改为可配置白名单，移除 `allow_origins=["*"]` 与 `allow_credentials=True` 的组合（SR-3）。
- 控制台接口 `/api/ui/*` 与 `/api/v1/*` 使用同一套可选令牌校验（SR-3）。

### 修复（Fixed）

- 群发（target=all/全部）时审计记录丢失：`batch_no` 有 `UNIQUE` 约束，但每个目标群各插一条记录且 `batch_no` 只生成一次，第二个群起必然主键冲突，写入失败仅记 warning，接口仍返回成功。现改为每个批次写一条汇总记录，各目标群结果存入 `response_json.results`。
- 落库失败不再静默：记录是否写入体现在响应字段 `record_saved` 与日志中。

### 新增（Added）

- `pyproject.toml`：可安装包元数据（`pip install -e .`）与 ruff / mypy / pytest 配置。
- `.gitignore`：`.env`、`data/`、`logs/`、open_id 映射等不入库。
- `tests/`：单元测试、集成测试、飞书契约测试（离线可跑，不连生产库与真实外部系统）。
- `docs/project-profile.md`、`docs/runbook.md`、`docs/release-checklist.md`、`alembic/`（迁移基线）。
- 根目录适配层：`AGENTS.md`、`AI_RULES.md`、`CLAUDE.md`、`.cursorrules`、`.github/copilot-instructions.md`。

### 已知例外（本版登记）

- 暂不接入 CI/CD 门禁（由使用者决策），在 `docs/project-profile.md` 登记为带期限例外。

## [1.0.0] - 2026-09-12

### 新增

- 首版：列表数据 → 飞书群消息渲染与推送，FastAPI + SQLite + 单文件控制台，端口 7609。
