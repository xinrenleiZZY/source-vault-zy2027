# UPC 使用情况实时库

独立 Docker 项目：把领星 ERP 的 UPC 使用情况定时（每小时）与按需（收到请求立即）同步到
PostgreSQL，对外提供开放 API 与网页查看，支撑“UPC 预分配 + 审核凭证”的自动化工单流程。

> 本文件夹为独立项目，不依赖、不修改工作区其他目录。同步数据源为领星 UPC 管理页内部接口
> `upc.manager/getList`（字段约定已在本目录代码中固化）。

## 1. 核心功能

| 编号 | 功能 | 说明 |
| --- | --- | --- |
| 1 | 每小时自动同步 | 容器启动 3 秒后首次同步，之后默认每 3600 秒检查并同步一次（`SYNC_INTERVAL_SECONDS` 可调） |
| 2 | 收到请求立即同步 | `/api/v1/*` 业务请求响应前先拉取一次最新 UPC 并入库（`SYNC_ON_REQUEST=true` 可关） |
| 3 | UPC 查询 API | 未使用 UPC 情况、可分配池（`未使用` 且 `remark` 空白）等 |
| 4 | 预分配 API | ASIN 列表 → 从最新未使用池逐 ASIN 预分配 UPC，返回分配结果与分配通行证 |
| 5 | 审核确认 API | 核验通行证、ASIN/UPC、回传使用结果与最新 UPC remark/状态，通过则发“审核通过凭证”，失败则发不通过凭证，并写使用记录与审核记录 |
| 6 | 网页 | UPC 库、预分配通行证、使用记录、审核记录、同步记录可视化 |

## 2. 架构

```
┌──────────────┐   每小时调度(内置) + 请求触发   ┌────────────────────┐
│   领星 ERP    │ ──getList(分页)──────────────▶ │ app(FastAPI+uvicorn)│
│ UPC 管理接口  │ ◀───────────────同步──────────  │  - 同步服务/调度循环  │
└──────────────┘                                │  - 预分配/审核业务    │
                                                │  - 开放 API / 网页    │
                                                └─────────┬──────────┘
                                                          │ asyncpg
                                                ┌─────────▼──────────┐
                                                │  PostgreSQL 16      │
                                                │ upc_items           │
                                                │ usage_records       │
                                                │ allocation_passes   │
                                                │ audit_records       │
                                                │ sync_runs           │
                                                └─────────────────────┘
```

### 数据表

| 表 | 内容 |
| --- | --- |
| `upc_items` | UPC 当前使用情况（commodity_code 主键，含状态/备注/使用人/使用时间/同步时间） |
| `usage_records` | 使用记录：首次入库、同步变化、预分配、确认使用、审核未通过 |
| `allocation_passes` | 预分配通行证（allocated / confirmed / voided / failed / expired） |
| `audit_records` | 审核记录与审核凭证（passed / failed + reasons + verified） |
| `sync_runs` | 每次同步的执行记录（状态/拉取数/变化数/错误） |

## 3. 快速开始

### 3.1 配置领星数据源

**数据源一（推荐，已实测）：领星 API 代理网关，只读 UPC 列表，无需 Cookie、不写备注**

```env
PROXY_API_BASE=http://192.168.40.194:7788
PROXY_API_USER_ID=u_ops
PROXY_API_PASSWORD=test123456
```

数据源二（备选）：没有代理时可用领星 Cookie 直连——登录领星 ERP 网页后复制任意
`huizhixin.lingxing.com` 请求的完整 Cookie 填入 `LINGXING_COOKIE`。

### 3.2 配置并启动

```powershell
cd "E:\ZY2026\yy_028 - 透明计划\UPC使用情况实时库"
Copy-Item .env.example .env
# 默认已填好代理：PROXY_API_BASE / PROXY_API_USER_ID / PROXY_API_PASSWORD
# 如需切回 Cookie 直连：清空 PROXY_API_BASE 并填 LINGXING_COOKIE

docker compose up -d --build
docker compose ps
```

- 网页：<http://localhost:7640>
- OpenAPI 文档（含调试面板）：<http://localhost:7640/docs>
- 健康检查：<http://localhost:7640/healthz>
- 查看日志：`docker compose logs -f app`

首次启动后约 3 秒触发 startup 同步；若代理/Cookie 不可用，网页与 API 仍可访问（返回空数据），
同步记录页会显示失败原因。

### 3.3 可选配置

| 环境变量 | 默认 | 说明 |
| --- | --- | --- |
| `PROXY_API_BASE` | 空 | 领星 API 代理网关地址（推荐数据源，例如 http://192.168.40.194:7788） |
| `PROXY_API_USER_ID` / `PROXY_API_PASSWORD` | 空 | 代理网关登录账号 |
| `LINGXING_COOKIE` | 空 | 备选数据源：领星完整 Cookie（未配置代理时使用） |
| `LINGXING_COMPANY_ID` / `LINGXING_UID` | 空 | Cookie 缺失时手动补充请求头 |
| `SYNC_INTERVAL_SECONDS` | 3600 | 自动同步间隔 |
| `SYNC_ON_REQUEST` | true | 业务 API 收到请求先同步一次 |
| `AUDIT_REQUIRE_USED` | false | false：仅校验 remark==ASIN（推荐，领星写备注后 UPC 可能仍为“未使用”）；true：额外要求已为“已使用” |
| `PASS_TTL_SECONDS` | 43200 | 通行证有效期（默认 12 小时；超过未完成审核自动过期释放 UPC） |
| `API_TOKEN` | 空 | 设置后 `/api/v1` 与 `/api/ui` 需带 `X-API-Token`；留空完全开放 |
| `APP_PORT` | 7640 | 对外端口（7630-7650 区间内；容器内部固定 8000） |

## 4. 开放 API

> 完整字段与请求/响应示例见同目录文档 **《UPC使用情况实时库接口文档.md》**。

基础地址：`http://localhost:7640/api/v1`。以下为接入流程与 curl 示例
（如配置了 `API_TOKEN`，每个请求加请求头 `X-API-Token: <token>`）。

### 4.1 手动同步

```bash
curl -X POST "http://localhost:7640/api/v1/sync"
```

### 4.2 查询未使用 UPC / 可分配池

```bash
# 全部未使用
curl "http://localhost:7640/api/v1/upc/unused?page=1&page_size=20"

# 可分配池 = 未使用 且 remark 空白
curl "http://localhost:7640/api/v1/upc/available?page=1&page_size=20"

# 通用查询：status=used/unused，keyword 模糊搜索，remark_blank=true 仅看空白备注
curl "http://localhost:7640/api/v1/upc?status=unused&remark_blank=true"
```

### 4.3 预分配 UPC（返回通行证）

```bash
curl -X POST "http://localhost:7640/api/v1/allocate" \
  -H "Content-Type: application/json" \
  -d '{"asins": ["B0FR99SCSP", "B0GXVTYSKJ"]}'
```

成功响应（每个 ASIN 一个结果）：

```json
{
  "code": 0,
  "data": {
    "request_id": "……",
    "results": [
      {
        "asin": "B0FR99SCSP",
        "upc": "730198720076",
        "pass_token": "……通行证 UUID……",
        "status": "allocated",
        "expires_at": "2026-09-08T14:00:00+08:00",
        "reused": false,
        "message": "预分配成功，请把 UPC 备注写入 ASIN 后调用审核接口"
      }
    ]
  },
  "meta": { "sync": { "status": "success", "run_id": 1 } }
}
```

> 预分配只在本库“锁定”UPC，不会直接写领星。拿到 `pass_token` 后由你的系统把该 UPC
> 备注写成对应 ASIN（走领星 `editRemarkInfo` 等真实配对动作），完成后调用审核接口。

### 4.4 审核确认（换取审核凭证）

审核接口支持**单组**与**多组批量**两种格式。分配返回的 `request_id` / `batch_token`
是整批批次号：批量审核时把多组 ASIN-UPC 放 `items`，每组可带各自的 `pass_token`，
也可只带 `batch_token` 由服务端自动匹配，详见《UPC使用情况实时库接口文档.md》第 6 节。

```bash
curl -X POST "http://localhost:7640/api/v1/audit" \
  -H "Content-Type: application/json" \
  -d '{
    "pass_token": "<第4.3步返回的通行证>",
    "asin": "B0FR99SCSP",
    "upc": "730198720076",
    "usage_result": {
      "is_used_desc": "未使用",
      "remark": "B0FR99SCSP",
      "use_time": "2026-09-07 15:20:00"
    }
  }'
```

服务端核验：

1. 通行证存在、有效且状态为 `allocated`；
2. 请求的 ASIN / UPC 与通行证归属一致；
3. 回传“使用结果”与库内 UPC 情况一致（若提供）；
4. 拉取一次最新 UPC 后校验：`remark == ASIN` 即可通过（不要求状态“已使用”，
   因为领星写备注后 UPC 回读可能仍为“未使用”；如需强制已使用再开 `AUDIT_REQUIRE_USED=true`）。

通过响应：

```json
{
  "code": 0,
  "data": {
    "audit_token": "……审核通过凭证 UUID……",
    "pass_token": "……",
    "asin": "B0FR99SCSP",
    "upc": "730198720076",
    "result": "passed",
    "reasons": [],
    "remark_confirmed": true,
    "issued_at": "……"
  }
}
```

不通过响应：`result: "failed"`，`reasons` 数组给出原因（如 `remark_not_written`、
`pass_expired`、`asin_mismatch` 等），并同样写入审核记录、发不通过凭证。
可用 `audit_token` 调 `GET /api/v1/audit/{audit_token}` 复核。

### 4.5 阶段二上传失败异常 ASIN（临时接收 / 拉取）

```bash
# 接收导入失败回执 JSON（直接入库，request_id+asin+row 幂等）
curl -X POST "http://localhost:7640/api/v1/import-errors" \
  -H "Content-Type: application/json" \
  -d @导入失败回执.json

# 拉取异常 ASIN（按 ASIN / 批次 / 时间筛选）
curl "http://localhost:7640/api/v1/import-errors?asin=B07MKNJGVF"
curl "http://localhost:7640/api/v1/import-errors?request_id=b8159120-849e-49ba-a3af-6bed209b5a11"

# 零依赖 Python 示例脚本（推送 / 拉取）
python examples/import_errors_client.py push --demo
python examples/import_errors_client.py push --file 导入失败回执.json
python examples/import_errors_client.py pull --asin B07MKNJGVF
```

详见《UPC使用情况实时库接口文档.md》第 8 节。

## 5. 网页说明

- **UPC 库**：总览 + 搜索/筛选（状态、可分配池）；每行展示使用人/使用时间/备注等。
- **预分配通行证**：已发通行证状态、过期时间、确认时间。
- **使用记录**：入库、同步变化、预分配、确认使用、审核未通过事件流。
- **审核记录**：每次审核的通过/不通过、原因、核验详情与请求原文。
- **同步记录**：每次自动/请求/手动同步的结果与错误。

顶部“立即同步”手动触发一次全量拉取（按钮转圈直到完成）。

## 6. 常见问题

| 现象 | 处理 |
| --- | --- |
| 同步记录 status=failed，报代理登录失败 | 确认 `.env` 的 `PROXY_API_BASE/USER_ID/PASSWORD` 正确、代理服务可达，然后重建 app 容器 |
| 同步记录 status=failed，报未配置 Cookie | 代理未配置时需填 `LINGXING_COOKIE`，或补上 `PROXY_API_BASE` 走代理通道 |
| 一直返回空 UPC 列表 | 网页同步记录页查看最近一次同步失败原因 |
| 分配不到 UPC | 可分配池已空（网页“可分配”卡片为 0）；或 UPC 被未过期通行证占用（默认 12 小时超时后每次同步自动过期释放） |
| 审核不通过 `remark_not_written` | 你的系统尚未在领星把该 UPC 备注写成 ASIN，或写入未生效 |
| 审核不通过 `upc_not_marked_used` | 仅当你手动开启 `AUDIT_REQUIRE_USED=true` 才会出现；默认只校验 remark，UPC“未使用”也能通过 |
| UPC 被人为释放后还能否再用 | 可以：下次同步发现 UPC 变为“未使用且备注空白”时，会自动把其通行证置 `voided` 并恢复可分配（历史审核记录保留） |

## 7. 数据持久化与备份

- PostgreSQL 数据卷：`upc_pgdata`（`docker compose down` 不删数据；`docker compose down -v` 会清空）。
- 备份建议：

```bash
docker compose exec db pg_dump -U upc upc > upc_backup_$(Get-Date -Format yyyyMMdd_HHmm).sql
```
