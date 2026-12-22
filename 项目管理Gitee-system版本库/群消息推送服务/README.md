# 群消息推送服务

统一管理多个飞书群消息推送服务。当前内置：

- **店铺绩效群消息推送服务**：接收店铺绩效缺陷列表，渲染为飞书富文本或卡片。
- **亚马逊 Coupon 预算监控与过期提醒**：接收人员列表与失败店铺列表，按应用机器人
  的人员名单解析用户 ID，并推送失败重跑提醒。

机器人、群 ID、默认群、消息参数和机器人维度人员名单均可在控制台维护。

- 部署端口：**7609**
- 技术栈：FastAPI + uvicorn + SQLite + 单文件前端
- 当前版本：**2.0.0**（版本唯一来源：`app/__init__.py`；变更见 [CHANGELOG.md](CHANGELOG.md)）
- 参考项目：`E:\ZY2026\物流追踪实时库`

---

## 1. 快速开始

### 1.1 Docker 部署（推荐）

```bash
cd 群消息推送服务

# 1) 配置环境变量
copy .env.example .env
#    编辑 .env，至少填写下列之一：
#      FEISHU_APP_ID / FEISHU_APP_SECRET    （自建应用，可发任意群）
#      FEISHU_WEBHOOK_URL                   （群机器人，只发它所在的群）
#    并填写目标群：
#      FEISHU_DEFAULT_CHAT_ID=oc_xxxxxxxx

# 2) 构建并启动
docker compose up -d --build

# 3) 查看状态
docker compose ps
docker compose logs -f
```

启动后访问：

| 地址 | 说明 |
| --- | --- |
| http://192.168.40.34:7609/ | 前端控制台（本机亦可用 http://localhost:7609/） |
| http://192.168.40.34:7609/api-docs.html | 独立 API 开发文档（指南、搜索、参数、错误码、更新日志） |
| http://192.168.40.34:7609/docs | Swagger 接口文档 |
| http://192.168.40.34:7609/healthz | 健康检查 |

> 容器以**非 root 用户（UID 10001）**运行。宿主的 `data/`、`logs/` 目录需要对该 UID 可写；
> 若 UID 不匹配，用 `docker compose build --build-arg APP_UID=$(id -u) --build-arg APP_GID=$(id -g)` 重新构建。
>
> 容器固定 `--workers 1`：应用使用进程内锁与内存 token 缓存，多 worker 会让锁失效（见 `docs/runbook.md`）。

### 1.2 Windows 本地运行

双击 `start.bat`，或手动执行：

```powershell
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 0.0.0.0 --port 7609 --workers 1
```

### 1.3 安装为包（可选）

```bash
pip install -e .            # 运行依赖
pip install -e ".[dev]"     # 追加 pytest / ruff / mypy / alembic
python -c "import app; print(app.__version__)"
```

---

## 2. 服务与接口

### 服务清单

| 服务 | 新接口 | 兼容接口 |
| --- | --- | --- |
| 店铺绩效群消息推送服务 | `POST /api/v1/services/shop-performance/send` | `POST /api/v1/send` |
| 亚马逊 Coupon 预算监控与过期提醒 | `POST /api/v1/services/coupon-monitor/send` | — |

对应预览接口只需把 `/send` 改为 `/preview`。

### `POST /api/v1/send` — 推送群消息

接收列表数据，渲染成飞书消息发送到群，返回已发送的响应。

**最小用法：请求体直接就是一个二维列表**

```bash
curl -X POST "http://localhost:7609/api/v1/send" \
  -H "Content-Type: application/json" \
  -d "[[\"Easyplay子账号\",\"运营-XXX\",\"Shipment placement issues\",\"1.28%\",\"APR 6.83%\",\"6 Outstanding defects\",\"\$110.40 in fees\"]]"
```

**完整用法**

```json
{
  "rows": [
    ["Easyplay子账号", "运营-XXX", "Shipment placement issues", "1.28%", "APR 6.83%", "6 Outstanding defects", "$110.40 in fees"],
    ["Easyplay子账号", "运营-XXX", "On-time arrival", "7.26%", "APR 23.57%", " All defects resolved"]
  ],
  "title": "店铺绩效缺陷预警",
  "target": "运营一组",
  "mode": "post_md",
  "only_issues": false,
  "at": true,
  "source": "performance-report"
}
```

**返回（已发送）**

```json
{
  "code": 0,
  "message": "群消息已发送",
  "data": {
    "batch_no": "SP20260912153000-a1b2c3",
    "run_id": "20261008174208-71b0ea27",
    "status": "sent",
    "sent": true,
    "record_saved": true,
    "channel": "app",
    "target": { "chat_id": "oc_xxxxxxxx", "name": "运营一组" },
    "mode": "post_md",
    "message_id": "om_xxxxxxxxxxxx",
    "sent_summary": {
      "row_count": 6,
      "account_count": 2,
      "outstanding_total": 8,
      "fee_total_text": "$142.78"
    }
  },
  "meta": { "port": 7609, "max_rows": 1000, "run_id": "20261008174208-71b0ea27" }
}
```

其余接口见 [接口文档.md](接口文档.md)。

### 亚马逊 Coupon 推送

Coupon 服务只有两个业务参数：

```json
{
  "personnel": [
    ["Easyplay子账号", "运营-何紫欣", "Easyplay"],
    ["Jollylife2", "运营-李柳娟", "JollylifeDirect"]
  ],
  "warning_stores": [
    "['Easyplay子账号', '运营-何紫欣', 'Easyplay']",
    "['Jollylife2', '运营-李柳娟', 'JollylifeDirect']"
  ],
  "mode": "post_md"
}
```

- `personnel`：二维列表时读取中间一列的运营名称，也可直接传运营名称数组；
  系统用服务所选机器人的人员名单匹配飞书 `user_id`。
- `warning_stores`：每个列表字面量读取第一个元素作为店铺名称；允许传空数组。
- `mode`：可选 `post` / `post_md` / `card` / `text`，控制台可直接选择。
- `target`：可选；不传时使用 Coupon 服务配置的默认群。
- 失败店铺为空：发送成功查询文案。
- 失败店铺非空：在成功查询文案后追加“失败店铺已重跑”和原店铺名。
- 实际发送方式为 `POST /api/v1/services/coupon-monitor/send`；失败店铺使用同一行的
  空格分隔格式，例如 `上一轮失败店铺如下：【店铺A】 【店铺B】`。

接口兼容 `glv['当前店铺_pro']`、`glv['FailureShop']` 作为参数名，也支持
`at_personnel`、`stores` 等别名。

---

## 3. 数据格式约定

默认按 **7 列顺序** 解析每一行：

| 位置 | 字段 | 说明 |
| --- | --- | --- |
| 0 | 店铺账号 | 分组维度一 |
| 1 | 运营 | 分组维度二，可 @ 到人 |
| 2 | 缺陷项 | 条目名称 |
| 3 | 缺陷率 | 用于严重度判定 |
| 4 | APR | 明细展示 |
| 5 | 状态 | 解析 `N Outstanding defects` |
| 6 | 费用 | 解析 `$110.40 in fees` → `110.40` |

列顺序不同时，在请求里传 `columns` 覆盖：

```json
{
  "rows": [["Easyplay子账号", "运营-XXX", "1.28%"]],
  "columns": ["店铺", "运营", "缺陷率"]
}
```

### 严重度判定

| 等级 | 条件 | 卡片色 |
| --- | --- | --- |
| 严重 high | 缺陷率 ≥ `SEVERITY_HIGH_PCT`（默认 1.0%） | 红 |
| 关注 warn | 缺陷率 ≥ `SEVERITY_WARN_PCT`（默认 0.5%） | 橙 |
| 正常 good | 缺陷率为 0 或状态为 No defects / resolved | 绿 |

---

## 4. 前端控制台

| 页签 | 功能 |
| --- | --- |
| 仪表盘 | 推送总量、成功率、今日推送、累计费用等 KPI + 最近 10 次推送 |
| 店铺绩效推送 | 粘贴列表数据 → 实时预览消息 → 一键发送 |
| Coupon 推送 | 人员二维列表 + 失败店铺列表 → 预览 / 发送 |
| 发送记录 | 按服务、状态筛选，支持搜索、分页、详情、导出 CSV |
| 服务配置 | 弹窗新增/编辑应用机器人；弹窗管理群列表；配置服务所用机器人、默认群和服务参数 |
| 群列表 | 按服务查看群名称、Chat ID、默认群，并支持新增、编辑、删除 |
| 人员列表 | 按机器人维护人员；支持粘贴“姓名 → 用户 ID”JSON 一键批量导入，同名更新、其余新增 |
| 接口调试 | 选择店铺绩效或 Coupon 服务，查看 POST 地址、请求体、curl、返回示例和运行配置 |
| 接口说明 | 选择服务查看完整入参结构、参数表、消息模式、返回示例与注意事项 |

控制台支持 **Python 列表字面量**（单引号、尾逗号）直接粘贴，无需手动转 JSON。
配置了 `API_TOKEN` 时，在页面顶部 Token 输入框填入即可（会记住在 localStorage）；
此时控制台自身的 `/api/ui/*` 查询接口同样需要该令牌。

---

## 5. 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `APP_PORT` | `7609` | 服务端口 |
| `FEISHU_APP_ID` | — | 飞书自建应用 App ID |
| `FEISHU_APP_SECRET` | — | 飞书自建应用 App Secret（敏感，`SecretStr`） |
| `FEISHU_WEBHOOK_URL` | — | 群自定义机器人 Webhook（敏感） |
| `SEND_CHANNEL` | `auto` | 通道选择 `auto` / `app` / `webhook` |
| `FEISHU_DEFAULT_CHAT_ID` | — | 默认目标群 chat_id |
| `FEISHU_GROUPS` | — | 群列表，供前端下拉 |
| `FEISHU_AT_MAP` | — | `运营名:open_id` 映射，用于 @ 运营 |
| `FEISHU_AT_MAP_FILE` | `app/feishu_name_open_id.json` | @ 映射文件路径（建议放到 `data/`） |
| `DEFAULT_TITLE` | `店铺绩效缺陷预警` | 默认消息标题 |
| `DEFAULT_MODE` | `post_md` | 默认消息形态（`post_md` 富文本表格 / `post` 富文本纯列表 / `card` 卡片 / `text` 纯文本） |
| `MAX_ROWS` | `1000` | 单次请求最大行数 |
| `SEVERITY_WARN_PCT` | `0.5` | 关注阈值 |
| `SEVERITY_HIGH_PCT` | `1.0` | 严重阈值 |
| `API_TOKEN` | 空 | 填写后 `/api/v1/*` 与 `/api/ui/*` 都需带 `X-API-Token` |
| `LOG_PAYLOAD` | `false` | 是否完整存储消息原文 |
| `LOG_MAX_BYTES` | `10485760` | 单个日志文件上限（字节） |
| `LOG_BACKUP_COUNT` | `7` | 日志保留份数 |
| `CORS_ALLOW_ORIGINS` | 空 | 跨域白名单（逗号分隔）；留空=不开放跨域 |
| `RUN_ID_HEADER` | `X-Run-Id` | 请求追踪头名称（请求可自带，响应会回写） |
| `ALERT_DB_PATH` | `data/alerts.db` | SQLite 路径 |
| `ALERT_LOG_PATH` | `logs/app.log` | 日志路径 |
| `CONFIG_KEY_PATH` | 数据库同目录 `.config.key` | 机器人密钥的本地加密主密钥 |

> 配置优先级：环境变量 > `.env` > 代码默认值。配置校验失败时只打印字段名，不回显取值。

---

## 6. 目录结构

```
群消息推送服务/
├── main.py                    # FastAPI 入口（含 run_id 中间件、CORS、生命周期）
├── pyproject.toml             # 可安装包元数据 + ruff/mypy/pytest 配置
├── requirements.txt           # 运行依赖（供 Dockerfile 使用）
├── CHANGELOG.md               # 变更记录
├── Dockerfile                 # 多阶段构建 + 非 root 运行
├── docker-compose.yml         # 端口 7609
├── entrypoint.sh              # 容器启动脚本（优雅退出、--workers 1）
├── start.bat                  # Windows 本地一键启动
├── .env / .env.example        # 环境变量（.env 不入库）
├── .gitignore / .dockerignore
├── README.md / 接口文档.md / 任务列表.md
├── docs/                      # project-profile / runbook / release-checklist
├── alembic/                   # 数据库迁移（versions/ 有真实 baseline）
├── tests/                     # pytest：单元 / 集成 / 契约测试
├── data/                      # SQLite（数据卷）
├── logs/                      # 运行日志（数据卷，自动轮转）
└── app/
    ├── config.py              # 配置唯一来源（pydantic-settings + SecretStr）
    ├── exceptions.py          # 领域异常与错误码
    ├── ports.py               # 端口（Protocol）
    ├── bootstrap.py           # 组合根：装配具体客户端
    ├── observability.py       # run_id + 日志轮转
    ├── security.py            # 令牌校验（常量时间比较）
    ├── columns.py             # 列表解析与严重度判定（核心计算）
    ├── messages.py            # 飞书卡片 / 富文本 / 文本渲染（核心渲染）
    ├── feishu.py              # 飞书发送客户端（双通道）
    ├── db.py                  # SQLite 存储 + 幂等补列
    ├── catalog.py             # 服务、机器人与机器人维度人员配置
    ├── coupon.py              # Coupon 消息模板渲染
    ├── secret_store.py        # 机器人密钥加密存储
    ├── schemas.py             # 请求模型
    ├── services.py            # 业务编排
    ├── routers/
    │   ├── api.py             # /api/v1 对外接口
    │   └── ui.py              # /api/ui 前端接口
    └── static/
        ├── index.html          # 单文件控制台
        └── api-docs.html       # 独立 API 开发文档站
```

---

## 7. 测试与质量校验

测试**离线可跑**，使用临时数据库与打桩的网络边界，**不连生产库、不连真实飞书**。

```bash
pip install -e ".[dev]"
pytest -q                      # 全量：单元 + 集成 + 契约
```

| 测试 | 覆盖内容 |
| --- | --- |
| `tests/test_columns.py` | 数值/缺陷解析、严重度阈值、汇总口径 |
| `tests/test_messages.py` | 卡片/富文本/纯文本渲染与过滤 |
| `tests/test_config.py` | 群列表与 @ 映射三种写法解析 |
| `tests/test_feishu_contract.py` | 飞书接口契约：请求形状、错误码、字段缺失不静默成功、超时转领域异常 |
| `tests/test_api.py` | 接口集成：预览、群发只落一条记录（回归）、dry-run、失败落库、令牌校验、配置不泄露密钥 |
| `tests/test_coupon.py` | Coupon 参数解析、空/非空失败店铺文案、人员 ID 匹配与落库 |
| `tests/test_catalog.py` | 两个内置服务初始化、机器人/人员 CRUD、自定义群与服务配置 |

数据库结构变更（已接入 Alembic，`versions/` 有真实 baseline）：

```bash
alembic heads                  # 必须只有 1 个 head
alembic upgrade head           # 应用迁移
alembic upgrade head --sql     # 需人工复核时
```

---

## 8. 常见问题

**Q：发送返回「未指定推送目标群」**
在 `.env` 里配置 `FEISHU_DEFAULT_CHAT_ID`，或在请求里传 `target`。

**Q：怎么获取群的 chat_id？**
把机器人拉进目标群后，用 `GET /open-apis/im/v1/chats` 列出机器人所在的群；或临时把 `SEND_CHANNEL=webhook` 用群机器人 Webhook 发到固定群。

**Q：消息里没有 @ 到运营**
需要配置 `FEISHU_AT_MAP` 或 `FEISHU_AT_MAP_FILE`，把运营名映射到其 ID。
匹配规则：先按整串精确匹配（忽略空格、全角/半角、大小写），失败后按「人名」（最后一个
`-` 之后）兜底，但同名对应多个 ID 时视为歧义、不 @。
仍未命中的运营会写 `WARNING` 日志，并通过响应字段 `data.at_unmatched` 返回，不会静默跳过。

**Q：映射里能用 union_id / user_id 吗？**
默认的 `post_md` / `post` 富文本都支持 `open_id`（`ou_`）、`union_id`（`on_`）、`user_id`（`u_`）三种；
`card` 卡片只支持 `open_id` / `user_id`，填 `union_id` 不会被识别。

**Q：接口返回 401 / 控制台空白**
`.env` 配置了 `API_TOKEN` 时，调用方需带 `X-API-Token`；控制台在顶部 Token 输入框填入即可。

**Q：怎么把一次请求的日志串起来？**
响应头 `X-Run-Id`（或响应体 `meta.run_id`）就是本次运行的 `run_id`，
用 `grep "<run_id>" logs/app.log` 可以查到该次请求的全部日志；调用方也可自带该请求头。

**Q：群发时每个群都有一条记录吗？**
不是。一个批次（`batch_no`）只落**一条**记录，各目标群的结果在 `response_json.results` 里。

**Q：应用通道报权限错误**
在飞书开放平台给应用开通 `im:message`（发送单聊/群聊消息）权限，并发布版本。

**Q：数据会丢吗？**
`send_batches` 表记录每次推送回执，`data/` 与 `logs/` 已挂载为数据卷，容器重建不丢。

**Q：机器人密钥保存在哪里？**
通过页面填写的 App Secret / Webhook 会使用 Fernet 加密后写入 SQLite；
主密钥默认是数据库同目录的 `.config.key`。查询接口只返回“是否已配置”，不会回显明文。
备份数据库时必须同时备份 `.config.key`，否则已保存的机器人密钥无法解密。

---

## 9. 运维命令

```bash
docker compose up -d --build     # 构建并启动
docker compose logs -f           # 跟踪日志
docker compose restart           # 重启
docker compose down              # 停止并移除容器
docker compose down -v           # 连同数据卷一起清理（慎用）
```

运行手册、上线检查表与规范差异登记见 `docs/`；团队 AI 规范见 `.ai/`。
