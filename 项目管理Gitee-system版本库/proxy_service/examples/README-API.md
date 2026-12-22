# 领星API服务站 — 接口文档

服务对外默认监听 `0.0.0.0:7788`（Docker 部署时宿主机 7788 映射到容器内 5000）。局域网访问用 `http://<主机IP>:7788`。

## 鉴权方式

- **注册/登录**：获得 `user_token`
- **业务接口**：请求头带 `X-User-Id` + `X-User-Token`

## 接口清单

### 1. 用户管理（增删改查）

| 接口 | 方法 | 说明 | 请求体 |
|------|------|------|--------|
| `/api/user/register` | POST | 注册 | `{user_id, password}` |
| `/api/user/login` | POST | 登录，返回 user_token | `{user_id, password}` |
| `/api/user/info` | GET | 查自己的信息 | - |
| `/api/user/list` | GET | 查所有用户（管理） | - |
| `/api/user/update` | POST | 改自己信息 | `{company_id?, uid?, status?}` |
| `/api/user/delete` | POST | 删用户（管理） | `{user_id}` |
| `/api/user/logout` | POST | 登出 | - |

**系统预置账号**（服务启动时自动创建，幂等，已存在则跳过）：

| user_id | 用途 | 密码 |
|---------|------|------|
| `auto_replenish` | 自动补货系统 | `replenish123` |
| `purchase_name_sync` | 采购品名同步系统 | `sync123456` |

### 2. 领星登录态（多账号管理）

| 接口 | 方法 | 说明 | 请求体 |
|------|------|------|--------|
| `/api/auth/login` | POST | 传领星账号密码，服务端自动登录并绑定该账号（1-3分钟） | `{username, password}` |
| `/api/auth/verify` | POST | 账号开启二次验证时提交验证码，继续完成登录 | `{verify_session, code}` |
| `/api/auth/accounts` | GET | 列出已绑定的领星账号 + 当前账号 | - |
| `/api/auth/switch` | POST | 切换当前领星账号（**同公司多账号用 username 精确指定**） | `{username}` 或 `{company_id}` |
| `/api/auth/refresh` | POST | 手动刷新当前账号登录态 | - |
| `/api/auth/status` | GET | 所有领星账号登录态检测状态（每小时自动检测结果） | - |
| `/api/auth/check` | POST | 手动触发登录态检测：`{}` 全量后台检测；`{"username":"..."}` 同步检测单账号 | `{}` 或 `{username}` |
| `/api/token/check` | GET | 检查当前账号是否有登录态 | - |

**二次验证流程（账号开启登录二步验证时）：**
```bash
# 1. 登录返回 two_factor_required，含 verify_session
POST /api/auth/login  {"username": "账号A", "password": "..."}
# → {"success": false, "error": "two_factor_required",
#    "verify_session": "xxx", "masked_contact": "180****0843"}
# 2. 收到短信验证码后提交
POST /api/auth/verify  {"verify_session": "xxx", "code": "123456"}
# → 登录继续完成并保存登录态
```

**多账号使用流程：**
```bash
# 绑定第一个账号（自动设为当前）
POST /api/auth/login  {"username": "账号A", "password": "..."}
# 绑定第二个账号（自动切到新账号；同公司多账号按用户名隔离，互不覆盖）
POST /api/auth/login  {"username": "账号B", "password": "..."}
# 查看已绑定账号
GET /api/auth/accounts
# 切换账号取数（推荐用 username；同公司多账号 company_id 相同必须用 username）
POST /api/auth/switch  {"username": "账号A"}
# 之后 /api/proxy 自动用当前账号的登录态
```

**登录态自动检测（看门狗）：**
服务启动后每小时自动探测一次所有已登录领星账号的 `auth-token`/cookie 有效性
（默认探测接口见 `.env` 的 `LOGIN_CHECK_PROBE_URLS`）。过期账号会自动尝试恢复：
先从账号浏览器重捕 cookie，失败则用已保存的账号密码自动重登；触发二次验证的账号
标记为 `needs_2fa`，等待人工提交验证码。

```bash
# 查看所有账号的登录态状态（ok / expired / error / needs_2fa / unchecked）
GET /api/auth/status

# 立即全量检测（后台执行，稍后查 status）
POST /api/auth/check  {}

# 立即检测单个账号（同步，含自动恢复，可能耗时数分钟）
POST /api/auth/check  {"username": "xiazhanggui"}
```

`/api/auth/status` 返回示例：
```json
{
  "success": true,
  "enabled": true,
  "interval": 3600,
  "recovery": true,
  "next_check_at": "2026-08-18T12:00:00",
  "statuses": [
    {
      "username": "xiazhanggui",
      "company_id": "90136117059997696",
      "uid": "11054904",
      "has_token": true,
      "status": "ok",
      "checked_at": "2026-08-18T11:00:00",
      "next_check_at": "2026-08-18T12:00:00",
      "message": "探测有效（...showOnline，code=1）"
    }
  ]
}
```

### 3. 代理调用（核心）

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/proxy` | POST | 调用领星接口，认证/刷新/翻页自动处理 |
| `/api/proxy/batch` | POST | 批量调用多个接口 |

`/api/proxy` 请求体：
```json
{
  "url": "https://gw.lingxingerp.com/listing-api/api/product/showOnline",
  "body": {"offset": 0, "length": 200},
  "auto_pagination": true
}
```

### 4. 配额 / 日志 / 数据 / 浏览器

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/quota` | GET | 今日/每分钟调用配额 |
| `/api/logs?limit=50` | GET | 调用日志（兼容旧调用，时间倒序） |
| `/api/logs?scope=all&page=1&page_size=20` | GET | 调用日志分页查询：`scope=self\|all`、`user=<user_id>`、`status=all\|success\|fail`、`start=YYYY-MM-DD`、`end=YYYY-MM-DD`、`keyword=xxx`、`tz=<分钟偏移>`；`page_size` 支持 20/30/50/100/200 |
| `/api/logs/users` | GET | 有调用日志的用户列表（日志筛选下拉数据） |
| `/api/data/tables` | GET | 已入库的数据表（按领星账号） |
| `/api/data/query?account=90136117059997696&limit=100` | GET | 查询某账号入库数据 |
| `/api/browser/status` | GET | 各领星账号独立浏览器状态（CDP 端口） |
| `/api/browser/release` | POST | 释放账号浏览器端口 `{username}` |
| `/api/browser/restart` | POST | 重建账号浏览器 `{username}` |

### 5. 接口库 / AI 解析

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/api-lib/list` | GET | 接口库列表 |
| `/api/api-lib/add` | POST | 添加接口 `{name, url, method, params, description, kind, meta}` |
| `/api/api-lib/update` | POST | 更新接口 `{api_id, ...}` |
| `/api/api-lib/delete` | POST | 删除接口 `{api_id}` |
| `/api/api-lib/export` | GET | 导出接口库（JSON 数组） |
| `/api/api-lib/import` | POST | 批量导入接口 `{apis: [...]}` |
| `/api/ai/parse` | POST | DeepSeek 解析接口 `{text}`，返回接口定义 |

代理调用支持从接口库选择：
```json
{"api_id": "接口id", "body": {...}, "auto_pagination": true}
{"api_name": "接口名称", "body": {...}}
```

**预置接口库**：服务启动时会自动写入《自动补货系统需求接口及其参数.md》和
《采购品名同步系统需求接口及其参数.md》中的全部接口（共 21 个），
并额外预置 Amazon 刊登队列列表，合计 22 个。
按「名称+URL」幂等写入——已存在则跳过，不会覆盖你手动修改过的定义：

- 领星网页 API（8 个）：`showOnline` 产品全量、`product/lists` 箱规同步、
  `sales-statistics/report/list` 销售统计、`purchase/orderListsV2` 待到货采购订单、
  `getRelationTagList` 产品标签、刊登结果查询、`product/lists` 品名高级搜索、
  `AmazonPublishQueue/list` Amazon 刊登队列列表。
- 领星 MCP 工具（9 个）：订单利润/毛利报表、FBA 库存/补货建议、产品表现、
  广告活动/商品报告、关键词排名、店铺列表。
- SIF MCP 工具（5 个）：月度销量趋势、销量列表、市场画像、广告结构、关键词信号。

**MCP 接口调用**：MCP 工具（`kind="mcp"`）走 JSON-RPC / streamable-http 通道，
从接口库按 `api_id`/`api_name` 选择即可，请求体（`body`）即工具参数；
服务端自动完成 initialize 握手、会话缓存复用，并兼容 JSON / SSE 响应：
```json
{"api_name": "FBA库存列表（get_fba_stock_list）", "body": {"search_value": "MSKU001", "length": 20}}
```
注意：MCP 接口使用文档中配置的 `X-Mcp-Key` / `secret-key` 鉴权，无需绑定领星浏览器登录态。

### 6. 健康检查 / 开发文档

| 接口 | 说明 |
|------|------|
| `/health` | 服务状态：redis / browser 连接 |
| `/docs` | 开发文档（多语言接入示例） |

## 调用示例（Python）

```python
import requests

SERVER = "http://192.168.1.100:5000"

# 1. 登录
r = requests.post(f"{SERVER}/api/user/login",
                  json={"user_id": "zhangsan", "password": "123456"}).json()
H = {"X-User-Id": "zhangsan", "X-User-Token": r["user_token"]}

# 2. 领星自动登录（只需一次）
requests.post(f"{SERVER}/api/auth/login",
              json={"username": "xiazhanggui", "password": "xxx"},
              headers=H, timeout=600)

# 3. 代理调用
r = requests.post(f"{SERVER}/api/proxy",
                  json={"url": "https://gw.lingxingerp.com/listing-api/api/product/showOnline",
                        "body": {"offset": 0, "length": 200},
                        "auto_pagination": True},
                  headers=H, timeout=600).json()
print(r["total"], len(r["data"]))
```

### UPC 透明计划（UPC列表 / UPC写备注）

接口库已内置两条：**`UPC列表`**（GET）与 **`UPC写备注`**（POST），直接用 `api_name` 调用：

```python
# ── UPC列表：分页读 UPC 池（length 最小 20）──
r = requests.post(f"{SERVER}/api/proxy",
                  json={"api_name": "UPC列表", "method": "GET", "body": {
                      "offset": 0, "length": 100,
                      "search_date_type": 1,
                      "sort_field": "gmt_create", "sort_type": "desc",
                      "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
                  }}, headers=H, timeout=120).json()
# 按 UPC 精确查单条：body 加 "search_code": "730198720076"
print(r["success"], r["total"], r["data"][0])
# → data[i] 字段：id / commodity_code(UPC) / remark(备注) / is_used_desc(未使用/已使用)

# ── UPC写备注：给 UPC 写备注（=ASIN，透明计划配对）⚠️ 写操作
r = requests.post(f"{SERVER}/api/proxy",
                  json={"api_name": "UPC写备注", "method": "POST", "body": {
                      "id": 188590,          # 来自 UPC列表 返回的 id（优先）
                      "remark": "B0FR99SCSP",# 要写入的 ASIN
                      "req_time_sequence": "/api/module/listingPublish/upc.manager/editRemarkInfo$$1",
                  }}, headers=H, timeout=120).json()
print(r["success"], r["message"])
# 拿不到 id 时可用 {"commodity_code": "UPC码", "remark": "ASIN", "req_time_sequence": "..."}
```

要点：
- 两个接口都自动附加当前领星账号会话（auth-token / x-ak-company-id / x-ak-uid 等），**无需手动带头**
- GET 接口的 `body` 参数由服务端自动转成 URL query
- `req_time_sequence` 是领星防重放标识，**原样保留 `$$7` / `$$1`**，勿改
- `UPC列表` 返回 `code` 为 1 表示成功；remark 为空且 `is_used_desc=未使用` 表示该 UPC 可分配
- 服务端对偶发网络异常（SSL/超时）自动重试 3 次，业务错误不重试

更多示例见 `lx_api_example.py`（含 `--upc-search` 精确查、`--upc-id/--upc-remark` 写备注参数）。

### Amazon 刊登队列列表（刊登任务查询）

接口库已内置：**`Amazon刊登队列列表（AmazonPublishQueue/list）`**（POST），按刊登时间区间查询 Amazon
刊登队列任务——返回每条 MSKU/ASIN 及父体、站点、店铺、刊登状态、队列类型、失败原因、调整内容等。

- **URL**：`https://gw.lingxingerp.com/listing-publish-api/api/AmazonPublishQueue/list`
- **鉴权**：领星登录态 + 请求头（`auth-token` / `x-ak-company-id` / `x-ak-uid` 等）由服务端自动注入，**无需手动携带**

请求参数：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `offset` | int | 是 | 起始偏移，从 `0` 开始 |
| `length` | int | 是 | 每页条数（实测 20 条/页） |
| `start_time` / `end_time` | string | 是 | 刊登时间区间 `YYYY-MM-DD HH:MM:SS`，**需随调用日期更新** |
| `country_id` | int[] | 否 | 站点 ID 列表，`[1]`=美国；空数组=不限 |
| `store_id` | int[] | 否 | 店铺 ID 列表（多选），空数组=不限 |
| `queue_type` | int[] | 否 | 队列类型（多选），空数组=不限 |
| `status` | int[] | 否 | 刊登状态（多选），空数组=不限 |
| `user_id` | int[] | 否 | 操作人 ID（多选），空数组=不限 |
| `is_archive` | int | 否 | `0`=查询未归档 |
| `req_time_sequence` | string | 是 | 防重放标识 `/listing-publish-api/api/AmazonPublishQueue/list$$2`；报错时可改末尾序号 `$$N` |

响应：领星原始返回 `{code, msg, data:{total, data:[...]}}`，代理已归一化为 `{success, total, data:[...]}`。
`data[i]` 常用字段：`msku` / `asin`、`parent_sku` / `parent_asin`、`fnsku` / `product_unique_id`、
`item_name`、`asin_url` / `main_image_url`、`marketplace_id` / `country_name`、`store_name`、
`status` / `status_name`（刊登状态）、`queue_type` / `queue_type_name`（队列类型）、`sub_type` / `sale_type`、
`queue_unique_id`、`user_name`、`operate_time` / `finish_time`、`failure_reason`（失败原因）、
`adjust_content`（调整内容）。

Python 示例：

```python
import requests

SERVER = "http://192.168.40.194:7788"
HEADERS = {"X-User-Id": "my_user", "X-User-Token": "登录返回的 user_token"}

# 按接口库 api_name 调用：接口库默认参数作为 base，body 覆盖同名参数（通常只需传时间区间）
r = requests.post(f"{SERVER}/api/proxy", headers=HEADERS, json={
    "api_name": "Amazon刊登队列列表（AmazonPublishQueue/list）",
    "account": "xiazhanggui",              # 可选：直接指定领星账号，用其登录态
    "body": {
        "start_time": "2026-08-03 00:00:00",
        "end_time":   "2026-09-16 23:59:59",
        "offset": 0, "length": 20,
        # country_id / status / queue_type / store_id / user_id / is_archive
        # / req_time_sequence 由接口库默认值补齐，按需覆盖
    },
    # "auto_pagination": True,             # 需要全量时打开，服务端按 total 自动翻页合并
}).json()

print("success:", r["success"], "total:", r["total"])
for it in r["data"]:
    print(it["msku"], it["asin"], it["country_name"], it["store_name"],
          it["status_name"], it["queue_type_name"], it["failure_reason"])
```

要点：
- 只传 `api_name` 即可，接口库默认参数会自动补齐；`body` 里传的同名参数会**覆盖**默认值。
- 可用 `account` 直接指定领星账号（如 `xiazhanggui`），无需先绑定/切换账号。
- `start_time` / `end_time` 必须随日期更新，否则查不到新任务。
- 需要全量时给 `/api/proxy` 请求体加 `"auto_pagination": True`，服务端按 `total` 自动翻页并合并结果。
- 也可用 `api_id`（`4833dfb271cb`）或直接传 `url` 调用（传 `url` 时绕过接口库，需自备完整 `body`）。

## 接入新接口：需要提供的信息（规范格式）

给本系统新增接口时，按下面格式给信息即可直接入库、试调、跑通：

| 类别 | 内容 |
|------|------|
| 必填 | `name`（全局唯一，调用方按 `api_name` 调用）、`kind`（`web`/`mcp`）、`url`、`method`、`params`、`description` |
| MCP 额外必填 | `meta.tool`、`meta.auth_header`、`meta.auth_value`、`meta.server_kind` |
| 建议提供 | 调用账号、分页方式、需动态生成的字段、需替换的占位符、权限点、返回字段与落库位置、成功判定规则、真实样例请求与期望返回、调用频率 |

- 完整规范（含填报表 / JSON / AI 解析三种提交格式、验收流程、常见坑）：见仓库 `docs/新接口接入规范.md`，或开发文档页面「接入新接口」。
- 入库接口：`POST /api/api-lib/add`（单条）、`POST /api/api-lib/import`（批量，同名+同 URL 视为更新）、`GET /api/api-lib/export`（备份）。
- 试调不占配额：`POST /api/ai/trial`；文档/抓包交给 AI 解析：`POST /api/ai/parse`（`trial: true`）。
