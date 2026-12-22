# UPC 使用情况实时库 · 接口文档

> 版本：1.0（2026-09-07）
> 当前服务器地址：`192.168.40.34`
> 基础地址：`http://<服务器>:7640`（对外端口可在 7630–7650 区间内通过 `.env` 的 `APP_PORT` 调整）
> 服务：网页 `/` · 在线调试 `/docs`（OpenAPI/Swagger）· 健康检查 `/healthz`

## 1. 约定

### 1.1 统一响应格式

```json
{
  "code": 0,
  "message": "ok",
  "data": {},
  "meta": {}
}
```

| 字段      | 说明                                           |
| --------- | ---------------------------------------------- |
| `code`    | `0` = 成功；`1` = 失败（业务/参数/同步失败等） |
| `message` | 提示信息                                       |
| `data`    | 业务数据                                       |
| `meta`    | 附加信息，通常含本次请求触发的同步结果 `sync`  |

### 1.2 认证（可选）

- 未配置 `API_TOKEN`：接口完全开放。
- 配置了 `API_TOKEN`：所有请求必须带请求头 `X-API-Token: <token>`，否则返回 HTTP 401。

### 1.3 同步策略说明

1. 服务每小时自动同步一次领星 UPC 全量（启动 3 秒后首次同步）。
2. 除“查询审核记录”与手动同步外的 `/api/v1/*` 接口，**响应前都会先拉取一次最新 UPC 并入库**。
3. 可通过 `.env` 关闭请求触发同步：`SYNC_ON_REQUEST=false`。

### 1.4 通用字段含义

| 字段                               | 含义                                               |
| ---------------------------------- | -------------------------------------------------- |
| `commodity_code`                   | UPC 编码                                           |
| `is_used_desc`                     | `已使用` / `未使用`                                |
| `is_used`                          | 1=已使用，0=未使用                                 |
| `remark`                           | 备注；为空表示未绑定；绑定后通常为 ASIN 或中文品名 |
| `use_time` / `use_user_name`       | 使用时间 / 使用人                                  |
| `gmt_create` / `created_user_name` | 创建时间 / 创建人                                  |
| `pass_token`                       | 分配通行证（UUID）                                 |
| `audit_token`                      | 审核凭证（UUID，通过/不通过都会签发）              |

## 2. 接口总览

| 方法 | 路径                          | 用途                                                       | 请求自动同步 |
| ---- | ----------------------------- | ---------------------------------------------------------- | ------------ |
| POST | `/api/v1/sync`                | 手动触发同步                                               | 本次执行     |
| GET  | `/api/v1/upc`                 | 通用查询 UPC 使用情况                                      | 是           |
| GET  | `/api/v1/upc/unused`          | 查询全部「未使用」UPC                                      | 是           |
| GET  | `/api/v1/upc/available`       | 查询可分配池（未使用且备注空白）                           | 是           |
| POST | `/api/v1/allocate`            | ASIN 列表预分配 UPC，返回分配通行证                        | 是           |
| POST | `/api/v1/audit`               | 审核确认 UPC 使用结果（支持单组 / 多组批量），返回审核凭证 | 是           |
| GET  | `/api/v1/audit/{audit_token}` | 按审核凭证查询审核记录                                     | 否           |
| POST | `/api/v1/import-errors`       | 接收“阶段二上传失败异常 ASIN”JSON 并入库（幂等）           | 否           |
| GET  | `/api/v1/import-errors`       | 拉取导入失败异常 ASIN（可按 ASIN / 批次 / 时间筛选）       | 否           |

网页数据接口（`/api/ui/*`）仅供本项目网页使用，不在本接入文档范围。

## 3. 手动同步

### POST /api/v1/sync

可选查询参数：`reason`（默认 `manual`，仅用于日志标识）。

```bash
curl -X POST "http://localhost:7640/api/v1/sync?reason=manual"
```

响应 `data`：

```json
{
  "run_id": 3,
  "reason": "manual",
  "status": "success",
  "fetched": 838,
  "changed": 0,
  "started_at": "2026-09-07T15:30:00+08:00",
  "finished_at": "2026-09-07T15:30:06+08:00",
  "error": null
}
```

同步失败时 `status=failed`，`error` 描述原因。本项目默认走领星 API 代理网关
（`.env` 的 `PROXY_API_BASE/PROXY_API_USER_ID/PROXY_API_PASSWORD`），
代理登录失败或 Cookie 直连通道未配置都会在 `error` 中提示。

## 4. UPC 查询接口

三个查询接口响应结构相同：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [
      {
        "commodity_code": "730198720076",
        "lingxing_id": 143387,
        "code_type": "UPC",
        "is_used": 1,
        "is_used_desc": "已使用",
        "remark": "B0FR99SCSP",
        "use_time": "2026-09-07T10:00:00+08:00",
        "gmt_create": "2025-11-14T15:40:24+08:00",
        "use_user_name": "运营-吴君怡",
        "created_user_name": "运营-李柳娟",
        "first_seen_at": "2026-09-07T15:28:58+08:00",
        "last_synced_at": "2026-09-07T15:30:06+08:00",
        "last_change_at": "2026-09-07T15:29:40+08:00"
      }
    ],
    "total": 838,
    "page": 1,
    "page_size": 20
  },
  "meta": { "sync": { "status": "success", "run_id": 3 } }
}
```

### GET /api/v1/upc —— 通用查询

| 查询参数       | 必填 | 默认  | 说明                                    |
| -------------- | ---- | ----- | --------------------------------------- |
| `page`         | 否   | 1     | 页码                                    |
| `page_size`    | 否   | 20    | 每页条数，最大 200                      |
| `status`       | 否   | 空    | `used`=已使用；`unused`=未使用；空=全部 |
| `keyword`      | 否   | 空    | 按 UPC / 备注 / 使用人模糊搜索          |
| `remark_blank` | 否   | false | `true` 仅返回备注空白的 UPC             |
| `codes`        | 否   | 空    | UPC 批量精确搜索：多个编码用空格 / 逗号 / 分号 / 换行分隔 |

```bash
# 全部 UPC
curl "http://localhost:7640/api/v1/upc?page=1&page_size=20"

# 已使用且备注含某 ASIN
curl "http://localhost:7640/api/v1/upc?status=used&keyword=B0FR99SCSP"

# 未使用且备注空白
curl "http://localhost:7640/api/v1/upc?status=unused&remark_blank=true"

# UPC 批量精确查询（空格 / 逗号 / 换行分隔均可）
curl "http://localhost:7640/api/v1/upc?codes=730198720076,730198720069"
```

### GET /api/v1/upc/unused —— 全部未使用 UPC

```bash
curl "http://localhost:7640/api/v1/upc/unused?page=1&page_size=20"
```

### GET /api/v1/upc/available —— 可分配池

可分配池条件：`is_used_desc == "未使用"` 且 `remark` 空白。

```bash
curl "http://localhost:7640/api/v1/upc/available?page=1&page_size=20"
```

## 5. 预分配 UPC

### POST /api/v1/allocate

请求体：

```json
{
  "asins": ["B0FR99SCSP", "B0GXVTYSKJ"]
}
```

说明：

- ASIN 为 10 位 B 开头编码（自动转大写、自动去重）。
- 单次最多 200 个 ASIN。
- 服务端先从最新「未使用且备注空白」池里原子锁定 UPC，再为每个 ASIN 生成一个 `pass_token`。
- 同一 ASIN 已存在有效通行证时会直接复用（`reused=true`），不会重复占池。
- 可分配池不足时该 ASIN 返回 `status=no_available_upc`。

curl 示例：

```bash
curl -X POST "http://localhost:7640/api/v1/allocate" \
  -H "Content-Type: application/json" \
  -d '{"asins": ["B0FR99SCSP", "B0GXVTYSKJ"]}'
```

响应示例：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "request_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "batch_token": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "results": [
      {
        "asin": "B0FR99SCSP",
        "upc": "730198720076",
        "pass_token": "b8f2ab8a-6f04-4e2c-93d9-5b1e0f7a1c34",
        "status": "allocated",
        "expires_at": "2026-09-08T15:30:00+08:00",
        "reused": false,
        "message": "预分配成功，请把 UPC 备注写入 ASIN 后调用审核接口"
      },
      {
        "asin": "B0GXVTYSKJ",
        "upc": null,
        "pass_token": null,
        "status": "no_available_upc",
        "expires_at": null,
        "reused": false,
        "message": "当前没有可分配的未使用 UPC（未使用且备注空白）"
      }
    ]
  },
  "meta": { "sync": { "status": "success", "run_id": 3 } }
}
```

### results[].status 取值

| 值                 | 含义                                                    |
| ------------------ | ------------------------------------------------------- |
| `allocated`        | 预分配成功（默认 12 小时有效，`PASS_TTL_SECONDS=43200` 可调） |
| `no_available_upc` | 当前无可分配 UPC                                        |
| `confirmed`        | 该 ASIN 已完成审核，不可再次分配（复用旧结果提示）      |

> 预分配只在本系统“锁定”UPC，不会直接写领星。请把 `pass_token`、`upc` 交给你的业务流程，
> 由它在领星把该 UPC 备注写成对应 ASIN（实际配对动作），随后调用审核接口。

> `request_id` 与 `batch_token` 同值，代表**这一批预分配**的批次号。一次分配了多个 ASIN
> 时，如需整批审核，请保存 `batch_token` 并在批量审核请求里回传。

## 6. 审核确认

### POST /api/v1/audit

请求体（两种格式任选其一）。

**格式 A：单组审核（原有接口，保持不变）**

```json
{
  "pass_token": "b8f2ab8a-6f04-4e2c-93d9-5b1e0f7a1c34",
  "asin": "B0FR99SCSP",
  "upc": "730198720076",
  "usage_result": {
    "is_used_desc": "未使用",
    "remark": "B0FR99SCSP",
    "use_time": "2026-09-07 15:20:00",
    "use_user_name": "自动化系统"
  }
}
```

| 字段           | 必填 | 说明                                           |
| -------------- | ---- | ---------------------------------------------- |
| `pass_token`   | 是   | 预分配返回的通行证                             |
| `asin`         | 是   | 通行证所属 ASIN                                |
| `upc`          | 是   | 通行证所属 UPC                                 |
| `usage_result` | 否   | 你侧记录的“使用结果”；传了会与领星最新数据比对 |

**格式 B：多组批量审核**

```json
{
  "batch_token": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "items": [
    {
      "pass_token": "b8f2ab8a-6f04-4e2c-93d9-5b1e0f7a1c34",
      "asin": "B0FR99SCSP",
      "upc": "730198720076",
      "usage_result": { "is_used_desc": "未使用", "remark": "B0FR99SCSP" }
    },
    {
      "pass_token": "5f3e2c1a-9b44-4d21-8c0e-7d1f2a3b4c5d",
      "asin": "B0GXVTYSKJ",
      "upc": "730198720069",
      "usage_result": { "is_used_desc": "未使用", "remark": "B0GXVTYSKJ" }
    }
  ]
}
```

| 字段                   | 必填   | 说明                                                                                                                                                        |
| ---------------------- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `batch_token`          | 否     | 分配接口返回的批次号（= `request_id`）。提供后：① 校验每组通行证确实属于该批次；② 某组没传 `pass_token` 时，按“批次号 + ASIN + UPC”自动查找该组预分配通行证 |
| `items[].pass_token`   | 视情况 | 该组分配通行证；不传时必须提供 `batch_token` 由服务端自动匹配                                                                                               |
| `items[].asin`         | 是     | ASIN                                                                                                                                                        |
| `items[].upc`          | 是     | UPC                                                                                                                                                         |
| `items[].usage_result` | 否     | 该组使用结果                                                                                                                                                |

批量审核每组独立核验（规则与单组一致），一组失败不影响其他组，每组分别返回凭证。

只带 `batch_token`、由服务端自动匹配各 ASIN 通行证的批量请求示例：

```bash
curl -X POST "http://localhost:7640/api/v1/audit" \
  -H "Content-Type: application/json" \
  -d '{
    "batch_token": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "items": [
      { "asin": "B0FR99SCSP", "upc": "730198720076" },
      { "asin": "B0GXVTYSKJ", "upc": "730198720069" }
    ]
  }'
```

服务端核验链：

1. 通行证存在、未过期、状态为 `allocated`；
2. 通行证归属的 ASIN / UPC 与请求一致；
3. 回传的 `usage_result` 与领星最新 UPC 情况一致（若提供）；
4. 拉取一次最新 UPC 后校验：`remark == ASIN`；

> 说明：默认只校验第 4 步的 `remark == ASIN`，UPC 显示“未使用”也能通过（领星写备注后
> 回读实测状态仍可能为“未使用”）。仅当服务端手动开启 `AUDIT_REQUIRE_USED=true` 时，
> 才额外要求 `is_used_desc == "已使用"`。

curl 示例：

```bash
curl -X POST "http://localhost:7640/api/v1/audit" \
  -H "Content-Type: application/json" \
  -d '{
    "pass_token": "b8f2ab8a-6f04-4e2c-93d9-5b1e0f7a1c34",
    "asin": "B0FR99SCSP",
    "upc": "730198720076",
    "usage_result": {
      "is_used_desc": "未使用",
      "remark": "B0FR99SCSP"
    }
  }'
```

### 审核通过响应

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "audit_token": "c9d4a2e1-7b45-4d8e-a2f3-0f4a6b8c2d5e",
    "pass_token": "b8f2ab8a-6f04-4e2c-93d9-5b1e0f7a1c34",
    "asin": "B0FR99SCSP",
    "upc": "730198720076",
    "result": "passed",
    "reasons": [],
    "remark_confirmed": true,
    "issued_at": "2026-09-07T15:35:00+08:00"
  },
  "meta": { "sync": { "status": "success", "run_id": 4 } }
}
```

`audit_token` 即**审核通过凭证**，可保存作为下游凭证或调用查询接口复核。

批量（格式 B）审核响应结构（`data` 为整批结果，每组独立凭证）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "batch_token": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "summary": { "total": 2, "passed": 1, "failed": 1 },
    "results": [
      {
        "audit_token": "c9d4a2e1-7b45-4d8e-a2f3-0f4a6b8c2d5e",
        "pass_token": "b8f2ab8a-6f04-4e2c-93d9-5b1e0f7a1c34",
        "asin": "B0FR99SCSP",
        "upc": "730198720076",
        "result": "passed",
        "reasons": [],
        "remark_confirmed": true,
        "issued_at": "2026-09-07T15:35:00+08:00"
      },
      {
        "audit_token": "e7f1c3d2-8a56-4f9e-b3c4-1a2b3c4d5e6f",
        "pass_token": "5f3e2c1a-9b44-4d21-8c0e-7d1f2a3b4c5d",
        "asin": "B0GXVTYSKJ",
        "upc": "730198720069",
        "result": "failed",
        "reasons": ["remark_not_written"],
        "remark_confirmed": false,
        "issued_at": "2026-09-07T15:36:00+08:00"
      }
    ]
  },
  "meta": { "sync": { "status": "success", "run_id": 6 } }
}
```

整批通过判断：`summary.failed == 0`；需要逐组凭证时遍历 `results[]` 取 `audit_token`。

### 审核不通过响应

HTTP 仍为 200，业务结果看 `data.result`：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "audit_token": "e7f1c3d2-8a56-4f9e-b3c4-1a2b3c4d5e6f",
    "pass_token": "b8f2ab8a-6f04-4e2c-93d9-5b1e0f7a1c34",
    "asin": "B0FR99SCSP",
    "upc": "730198720076",
    "result": "failed",
    "reasons": ["remark_not_written"],
    "remark_confirmed": false,
    "issued_at": "2026-09-07T15:36:00+08:00"
  },
  "meta": { "sync": { "status": "success", "run_id": 5 } }
}
```

`reasons` 常见值：

| 原因                                                                                                 | 含义                                                                        | 处理                                       |
| ---------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- | ------------------------------------------ |
| `pass_not_found`                                                                                     | 通行证不存在                                                                | 检查 pass_token                            |
| `pass_expired`                                                                                       | 通行证已过期                                                                | 重新调 allocate                            |
| `pass_status_not_allocated:confirmed`                                                                | 该通行证已审核过                                                            | 用原 audit_token 查询即可，勿重复审核      |
| `asin_mismatch`                                                                                      | ASIN 与通行证归属不符                                                       | 检查请求                                   |
| `upc_mismatch`                                                                                       | UPC 与通行证归属不符                                                        | 检查请求                                   |
| `report_asin_mismatch` / `report_upc_mismatch` / `report_remark_mismatch` / `report_status_mismatch` | 回传使用结果与领星不一致                                                    | 以领星实际为准                             |
| `batch_mismatch`                                                                                     | 通行证不属于请求里的批次                                                    | 检查 batch_token 与通行证是否同一次分配    |
| `upc_not_found`                                                                                      | 最新同步里查不到该 UPC                                                      | 稍后重试或人工核对                         |
| `remark_not_written`                                                                                 | 领星最新 remark 还不是该 ASIN                                               | 先完成领星配对再审核                       |
| `upc_not_marked_used`                                                                                | UPC 尚未标记“已使用”（仅当服务端开启 `AUDIT_REQUIRE_USED=true` 时才会出现） | 默认不要求“已使用”，UPC 未使用也能通过审核 |

## 7. 审核记录查询

### GET /api/v1/audit/{audit_token}

```bash
curl "http://localhost:7640/api/v1/audit/c9d4a2e1-7b45-4d8e-a2f3-0f4a6b8c2d5e"
```

响应 `data` 为该次审核的完整记录，包含：`result`、`reasons`、`verified`（核验详情）、
`request_payload`（原始请求）、`certificate`（当时签发的凭证）。

## 8. 阶段二上传失败异常 ASIN（临时接口）

用途：接收透明计划阶段二“领星导入上传失败”回执 JSON，把 `error_list` 中每一条异常 ASIN
直接入库（`request_id + asin + row` 幂等，重复推送不重复插入），并提供拉取接口给其他系统消费。

### POST /api/v1/import-errors —— 接收入库

上游 JSON 可直接原样提交，例如：

```bash
curl -X POST "http://localhost:7640/api/v1/import-errors" \
  -H "Content-Type: application/json" \
  -d '{
    "code": 1,
    "error_list": [
      {
        "asin": "B07MKNJGVF",
        "fnsku": "",
        "gtin": "00700961345508",
        "msg": "未查到该ASIN数据，请检查ASIN是否正确",
        "msku": "",
        "row": 11
      }
    ],
    "fail_num": 1,
    "fileUrl": "https://image.distributetop.com/xxx.xlsx",
    "msg": "操作成功",
    "request_id": "b8159120-849e-49ba-a3af-6bed209b5a11",
    "succ_num": 107
  }'
```

响应 `data`：

```json
{
  "request_id": "b8159120-849e-49ba-a3af-6bed209b5a11",
  "saved": 1,
  "inserted": 1,
  "updated": 0,
  "rows_in_payload": 1
}
```

**Python 示例（标准库 urllib，无需装依赖）**

```python
import json
import urllib.request

BASE = "http://localhost:7640"
HEADERS = {"Content-Type": "application/json"}
# 若服务端配置了 API_TOKEN：HEADERS["X-API-Token"] = "你的令牌"

payload = {
    "code": 1,
    "error_list": [
        {"asin": "B07MKNJGVF", "fnsku": "", "gtin": "00700961345508",
         "msg": "未查到该ASIN数据，请检查ASIN是否正确", "msku": "", "row": 11},
        {"asin": "B07TWW3824", "fnsku": "", "gtin": "00741416703962",
         "msg": "未查到该ASIN数据，请检查ASIN是否正确", "msku": "", "row": 82},
    ],
    "fail_num": 2,
    "fileUrl": "https://image.distributetop.com/xxx.xlsx",
    "msg": "操作成功",
    "request_id": "b8159120-849e-49ba-a3af-6bed209b5a11",
    "succ_num": 107,
}

req = urllib.request.Request(
    f"{BASE}/api/v1/import-errors",
    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
    headers=HEADERS, method="POST",
)
with urllib.request.urlopen(req, timeout=60) as resp:
    print(json.loads(resp.read().decode("utf-8")))
```

**Python 示例（requests）**

```python
import requests

resp = requests.post(
    "http://localhost:7640/api/v1/import-errors",
    json=payload,           # payload 同上
    headers={"X-API-Token": "你的令牌"},  # 未配置 API_TOKEN 时可省略
    timeout=60,
)
print(resp.json())
```

### GET /api/v1/import-errors —— 拉取异常 ASIN

| 查询参数 | 说明 |
| --- | --- |
| `page` / `page_size` | 分页（page_size 最大 500） |
| `asin` | 按 ASIN 精确筛选 |
| `request_id` | 按导入批次筛选 |
| `date_from` / `date_to` | 按入库时间筛选（ISO，如 `2026-09-08T00:00:00+08:00`） |

```bash
curl "http://localhost:7640/api/v1/import-errors?asin=B07MKNJGVF&page_size=50"
curl "http://localhost:7640/api/v1/import-errors?request_id=b8159120-849e-49ba-a3af-6bed209b5a11"
```

**Python 示例**

```python
import requests

r = requests.get(
    "http://localhost:7640/api/v1/import-errors",
    params={"request_id": "b8159120-849e-49ba-a3af-6bed209b5a11", "page_size": 100},
    timeout=60,
).json()

print("异常总数:", r["data"]["total"])
for row in r["data"]["items"]:
    print(row["asin"], row["gtin"], row["err_msg"], "row=", row["row_no"])
```

> 本目录已提供可直接运行的零依赖脚本：
> `examples/import_errors_client.py`
>
> ```bash
> python examples/import_errors_client.py push --demo
> python examples/import_errors_client.py push --file 导入失败回执.json
> python examples/import_errors_client.py pull --asin B07MKNJGVF
> ```

每条记录包含：`asin / gtin / msku / fnsku / err_msg / row_no / request_id /
file_url / succ_num / fail_num / created_at`。

## 9. 推荐接入流程

```
┌──────────────────────────────────────────────────────────────────┐
│ 1. POST /api/v1/allocate  {asins:[...]}                          │
│    → 拿到每个 ASIN 的 upc + pass_token，以及批次号 batch_token   │
├──────────────────────────────────────────────────────────────────┤
│ 2. 你的系统用该 UPC 在领星完成真实配对（remark 写 ASIN，标记使用）│
├──────────────────────────────────────────────────────────────────┤
│ 3. POST /api/v1/audit                                            │
│    单组：{pass_token, asin, upc, usage_result}                   │
│    批量：{batch_token, items:[{asin, upc, ...}]}                 │
│    → result=passed：audit_token 即审核通过凭证                    │
│    → result=failed：按 reasons 处理（修复后重新 allocate→audit）  │
├──────────────────────────────────────────────────────────────────┤
│ 4.（可选）GET /api/v1/audit/{audit_token} 复核凭证                │
└──────────────────────────────────────────────────────────────────┘
```

## 10. 状态机参考

### 通行证（allocation_passes.status）

```
allocated ──审核通过──▶ confirmed ──UPC释放/同步发现──▶ voided
    │
    ├──过期/超时──▶ expired
    └──审核不通过─▶ failed（可重新预分配）
```

`voided`：UPC 在领星被人工删除/释放后（`is_used_desc=未使用` 且 `remark` 空白），
下一次同步自动把该 UPC 的进行中/已确认通行证作废，UPC 恢复可分配；
历史审核记录保留作为追溯依据。

### 使用记录事件（usage_records.event_type）

| 事件               | 含义                                    |
| ------------------ | --------------------------------------- |
| `sync_created`     | UPC 首次从领星同步入库                  |
| `sync_change`      | 同步发现 remark / 使用状态变化          |
| `pre_allocated`    | 系统预分配 UPC                          |
| `usage_confirmed`  | 审核通过，确认 ASIN 使用该 UPC          |
| `usage_rejected`   | 审核不通过                              |
| `pass_invalidated` | UPC 被释放时自动作废通行证（来源 sync） |
| `pass_expired`     | 通行证超时（默认 12 小时）未使用，自动释放 UPC（来源 system） |

### 同步记录（sync_runs.status）

`running` → `success` / `failed`

## 11. 常见问题

| 现象                                                       | 处理                                                                                              |
| ---------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `meta.sync.status=failed`，错误为代理登录失败/未配置数据源 | 检查 `.env` 的 `PROXY_API_BASE/PROXY_API_USER_ID/PROXY_API_PASSWORD`，确认代理可达后重建 app 容器 |
| 列表为空                                                   | 看同步记录（网页“同步记录”页或 `GET` UI 接口），确认最近同步成功                                  |
| 网页 7640 打不开                                           | `docker-compose ps` 确认容器运行；`.env` 中 `APP_PORT` 是否被占                                   |
| 想关掉“请求即同步”                                         | `.env` 设 `SYNC_ON_REQUEST=false`                                                                 |
| UPC 未使用但仅写了备注也要通过                             | 默认即如此（AUDIT_REQUIRE_USED 缺省即 false）；若误开了 true 改回 false 后重建                    |
| 预分配超过 12 小时还没审核                                 | 每次同步会自动置为 expired 并释放 UPC，重新调 allocate 即可（时长可用 PASS_TTL_SECONDS 调整）     |

> 在线调试：打开 http://localhost:7640/docs 可直接点每个接口的 “Try it out”。
