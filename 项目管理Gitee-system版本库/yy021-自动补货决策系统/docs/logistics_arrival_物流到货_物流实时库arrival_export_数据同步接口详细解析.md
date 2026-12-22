# logistics_arrival 物流到货（物流实时库 `GET /api/v1/arrival/export`）数据同步接口详细解析

> 任务 key：`logistics_arrival`　｜　调度标签：🚚 物流到货　｜　job_id：`sync_logistics_arrival`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L161-L164)
> 执行入口：[sync_tasks.py::sync_logistics_arrival](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_tasks.py#L252-L294)
> 抓取与解析：[logistics_arrival.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/logistics_arrival.py)
> 落库位置：`logistics_arrival_items`（全量货件到货明细）+ 进程内当日缓存 `{ASIN: 最早到货日}`
> 模型定义：[logistics_arrival.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/logistics_arrival.py#L11-L30)
> 对外导出接口：`GET /api/v1/logistics-arrival/export`、`GET /api/v1/logistics-arrival/summary`（[logistics_arrival.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/logistics_arrival.py#L53-L131)）

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `logistics_arrival` |
| label | 🚚 物流到货 |
| name（调度任务名） | 物流实时到货时间(每日) |
| job_id | `sync_logistics_arrival` |
| runner | `app.tasks.sync_tasks.sync_logistics_arrival` |
| 调度 | 固定时刻 `("fixed", 8, 42)` → **每日 08:42** |
| 依赖（depends_on） | 无（不依赖产品档案；按 ASIN 字符串直接落库） |
| 资源锁（resources） | 无（本任务独占 `logistics_arrival_items`，与其它任务无写冲突） |
| 服务站路由 | 无（不走领星服务站，直连自建「物流实时库」） |
| 环境变量 | `LOGISTICS_API_URL`（默认 `http://192.168.40.34:7650`）、`LOGISTICS_API_TOKEN`（可选，作为 `X-API-Token` 头）、`LOGISTICS_API_TIMEOUT`（默认 15 秒） |
| 日志 sync_type | `logistics_arrival`（`SyncLog(sync_type="logistics_arrival", status="running")`） |
| 落库表 | `logistics_arrival_items`（整表原子替换）+ 模块级内存缓存 `_cache` |
| 原始响应归档 | `api_raw_responses`，`source="logistics_arrival"` |
| 是否进「一键全量同步」 | 是 |
| 关键同步类型 | 是 —— 属于 `CRITICAL_SYNC_TYPES`，连续 3 次非成功触发熔断（[data_gate.py:36-39](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_gate.py#L36-L39)） |

任务体执行顺序（[sync_tasks.py:252-294](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_tasks.py#L252-L294)）：

```
1. 写 SyncLog(sync_type="logistics_arrival", status="running")
2. result = await refresh_arrival_data()
     ├─ _fetch_arrival_export()         GET 物流实时库全量
     ├─ parse_arrival_export(data)      校验/清洗/去重/排序
     ├─ _replace_arrival_items(...)     整表删除 + 分块插入（同一事务）
     └─ build_earliest_arrival_map()    {ASIN: 今天及之后最早到货日}
3. count = len(result["items"])；asin_count = len(result["map"])
4. _finalize(log, session,
             {"total": count, "written": count, "asins": asin_count, "source": "arrival/export"},
             total=count, success=count, source="logistics_arrival")
5. await flush_raw()（落原始响应归档）
6. 任意异常 → _record_result(log, session, "failed", error=e)
```

终态判定：`total=count`、`success=count`，`_finalize` 未传 `error_keys/zero_keys`，因此
- 正常返回（含"接口成功但 0 条"）→ `success`
- 任一环节抛错（未配置 URL、HTTP 非 2xx、code≠0、字段缺失、日期非法）→ `failed`

> 与其它任务的差别：本任务**没有 partial 概念**，要么整表替换成功，要么保留旧数据并记 `failed`。

---

## 二、请求接口

### 2.1 接口基本信息

| 项目 | 内容 |
|---|---|
| URL | `{LOGISTICS_API_URL}/api/v1/arrival/export`（拼接见 [logistics_arrival.py:186-188](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/logistics_arrival.py#L186-L188)） |
| method | `GET` |
| 请求体 | 无 |
| Query 参数 | 无（`params = {}`） |
| 请求头 | `Content-Type: application/json`；配置了 token 时追加 `X-API-Token: {LOGISTICS_API_TOKEN}` |
| 超时 | `settings.LOGISTICS_API_TIMEOUT`（默认 15.0 秒） |
| 分页 | 无 —— 接口一次性返回全量货件 |
| 鉴权 | 自建物流实时库的 `X-API-Token`（可选，内网部署通常为空） |
| 原始归档 | `collect_raw("logistics_arrival", data, url=url, method="GET", params=params, status_code=resp.status_code)` |
| 失败判定 | `resp.raise_for_status()`（HTTP 非 2xx 抛错）；`data["code"] != 0` 抛 `RuntimeError`；结构/字段异常逐条抛 `RuntimeError` |

### 2.2 配置来源

```python
# app/config.py L59-63
LOGISTICS_API_URL: str = "http://192.168.40.34:7650"   # 2026-10 迁移：原 192.168.0.193:7650 已退役
LOGISTICS_API_TOKEN: str = ""
LOGISTICS_API_TIMEOUT: float = 15.0
```

- 未配置 `LOGISTICS_API_URL` → 直接 `RuntimeError("物流实时库未配置 LOGISTICS_API_URL")`，同步记 `failed`。
- 容器内访问宿主机时可用 `http://host.docker.internal:7650`。

---

## 三、请求参数表

本接口无业务请求参数（全量导出）。仅有两项可选传输配置：

| 参数 | 位置 | 取值 | 说明 |
|---|---|---|---|
| `X-API-Token` | Header | `settings.LOGISTICS_API_TOKEN`（空则不带） | 物流库鉴权 |
| `timeout` | httpx 客户端 | `settings.LOGISTICS_API_TIMEOUT`，默认 15s | 全量导出耗时保护 |

---

## 四、返回与落库字段表

### 4.1 响应结构

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [
      {"ASIN": "B0XXXXXXXX", "品名": "xxx", "shipment_id": "FBA15XXXX", "发货量": "1200", "time": "2026-11-20"}
    ],
    "run_id": "…",
    "logic_version": "…",
    "generated_at": "…",
    "total": 12345
  },
  "meta": {"run_id": "…"}
}
```

字段取值兼容中英文键（[`_item_value` L43-46](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/logistics_arrival.py#L43-L46)）：

| 语义 | 优先键 | 回退键 |
|---|---|---|
| ASIN | `ASIN` | `asin`（统一 `.upper()`） |
| 品名 | `品名` | `product_name` |
| 发货量 | `发货量` | `quantity` |
| 货件号 | `shipment_id` | — |
| 到货日期 | `time` | —（必须为 ISO 日期 `YYYY-MM-DD`） |

### 4.2 解析与校验规则（[parse_arrival_export L49-107](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/logistics_arrival.py#L49-L107)）

| 校验 | 不通过时 |
|---|---|
| 响应必须是 JSON 对象 | `RuntimeError("物流到货接口响应不是JSON对象")` |
| `code == 0` | `RuntimeError("物流到货接口返回错误: {message}，code={code}")` |
| `data.items` 是数组 | `RuntimeError("物流到货接口 data.items 不是数组")` |
| 每个 item 是对象 | `RuntimeError("items[i] 不是对象")` |
| `ASIN` 非空 | `RuntimeError("items[i] 缺少ASIN")` |
| `shipment_id` 非空 | `RuntimeError("items[i] 缺少shipment_id")` |
| `time` 非空且可 `date.fromisoformat` | `RuntimeError("items[i] 缺少time" / "time格式无效")` |

- 去重键：`(asin, shipment_id, arrival_date)`，重复行丢弃（[L85-87](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/logistics_arrival.py#L85-L87)）。
- 排序：`(asin, arrival_date, shipment_id)` 升序，保证入库与导出顺序稳定。
- 元信息：`run_id` 取 `data.run_id` 或 `meta.run_id`；`logic_version`、`generated_at`、`source_total` 一并保留。

### 4.3 落库表 `logistics_arrival_items`（[model L11-30](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/logistics_arrival.py#L11-L30)）

| 表字段 | 来源 | 类型 | 说明 |
|---|---|---|---|
| `id` | 自增 | BigInteger | 主键 |
| `asin` | `ASIN`/`asin` 大写 | String(20)，索引 | ASIN |
| `product_name` | `品名`/`product_name` | Text | 品名 |
| `shipment_id` | `shipment_id` | String(128)，索引 | 货件单号 |
| `quantity` | `发货量`/`quantity` | String(64) | **发货量保留原始文本**（含千分位也能存；汇总时再转 Decimal） |
| `arrival_date` | `time` | Date，索引 | 到货日期 |
| `source_run_id` | `data.run_id` / `meta.run_id` | String(64)，索引 | 物流库批次号 |
| `logic_version` | `data.logic_version` | String(255) | 物流库计算口径版本 |
| `synced_at` | `datetime.now()` | DateTime | 本次同步时间 |
| 唯一约束 | `uq_logistics_arrival_asin_shipment_date (asin, shipment_id, arrival_date)` | — | 与去重键一致，防重复 |

### 4.4 派生结果：`{ASIN: 最早到货日}`

[`build_earliest_arrival_map` L110-125](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/logistics_arrival.py#L110-L125)：

```
for item in items:
    if item.arrival_date < today: 跳过      # 只保留今天及以后
    mapping[asin] = min(已有值, arrival_date)
```

- 写入模块级缓存 `_cache` / `_cache_date = today`（[refresh_arrival_data L214-221](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/logistics_arrival.py#L214-L221)），**不落库**。
- 口径：物流库的 `time` 已按「预计到港 + 14 天」计算，系统直接当作"预计上架日"使用。
- 另外还保留 [`summarize_arrival_by_asin_time` L134-162](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/logistics_arrival.py#L134-L162)：按 `(ASIN, time)` 汇总发货量（Decimal 累加，去千分位）与货件数，供 `/summary` 导出。

---

## 五、数据加工与幂等策略

### 5.1 整表原子替换

```python
# _replace_arrival_items L165-181
async with async_session_factory() as session:
    await session.execute(delete(LogisticsArrivalItem))
    for start in range(0, len(records), WRITE_BATCH):          # WRITE_BATCH = 1000
        await session.execute(insert(LogisticsArrivalItem), records[start:start + WRITE_BATCH])
    await session.commit()
```

- `delete + insert` 在**同一事务**：要么整批新数据生效，要么全部回滚保留旧数据。
- 分块 1000 行，避免单条 SQL 参数过多。
- 抓取/解析在删除之前完成，因此"接口异常"不会清空旧表。

### 5.2 每日缓存（按天）

| 函数 | 行为 |
|---|---|
| `refresh_arrival_data()` | 强制抓取 + 替换表 + 重置缓存（同步任务用） |
| `get_arrival_map(force=False)` | 当天已有缓存直接返回；否则抓取；**失败时返回上次缓存或 `{}`，并把原因写入 `_last_error`**（[L233-249](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/logistics_arrival.py#L233-L249)） |
| `refresh_arrival_map()` | 强制刷新，失败时抛错（供需要硬失败的调用方） |
| `get_inbound_arrival_date(asin)` | 单 ASIN 查询；未配置 URL 或 ASIN 为空 → `None` |
| `get_last_error()` | 最近一次失败原因（成功/未请求 → `None`） |

> 设计动机：单个 ASIN 计算时不应各自打接口，所以"全量一次 + 按天缓存"。

### 5.3 统计字段

| 字段 | 含义 |
|---|---|
| `total` | 清洗去重后的货件条数 |
| `written` | 同 `total`（整表替换条数） |
| `asins` | 派生映射的 ASIN 个数（仅有今天及以后到货的 ASIN） |
| `source` | 固定 `"arrival/export"` |

---

## 六、系统内使用位置

### 6.1 计算结果消费（核心）

| 位置 | 用途 |
|---|---|
| [calc/inventory.py:340-382](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L340-L382) | 计算「在途预计上架日」：优先 `get_inbound_arrival_date(asin)`；取到即 `inbound_arrival_source="物流实时库"`；取不到回退估算公式 |
| [calc/inventory.py:402-407](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L402-L407) | 输出 `inbound_arrival_date / inbound_arrival_source / inbound_arrival_formula` 三字段 |
| [calc/flow.py:1000-1029](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1000-L1029) | 计算过程记录 B6「库存健康分析」展示"在途预计上架日"与口径说明 |
| [calc/flow.py:1119-1120](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1119-L1120) | 明细行展示"在途预计上架日 / 口径" |
| [calc/suggest.py:239-250](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/suggest.py#L239-L250) | **节日可售缺口模拟**：以 `inbound_arrival_date` 为上界，逐月累计"到货前销量"，算到货前可售缺口 |
| [calc/suggest.py:301-303](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/suggest.py#L301-L303) | 缺口模拟落盘 json 的"到货日 / 到货天数" |

### 6.2 兜底估算公式（无物流数据时）

[calc/inventory.py:372-382](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L372-L382)：

```
估算到货日 = 今天 + 海运天数 + 上架缓冲 3 天
  海运天数：8~12 月为旺季（settings.SEA_PEAK_DAYS），其余淡季（settings.SEA_SLOW_DAYS）
口径文案：区分两种缺失原因
  - 物流实时库接口异常：{_last_error 前 80 字}
  - 物流实时库未返回 {asin} 的在途记录
```

### 6.3 对外导出接口

| 接口 | 用途 |
|---|---|
| `GET /api/v1/logistics-arrival/export?format=json\|csv` | 导出全部唯一货件，字段与物流库全量接口一致（`ASIN/品名/shipment_id/发货量/time`）；CSV 带 BOM 头（[L53-86](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/logistics_arrival.py#L53-L86)） |
| `GET /api/v1/logistics-arrival/summary?format=json\|csv` | 按 `(ASIN,time)` 汇总发货量与货件数（[L89-131](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/logistics_arrival.py#L89-L131)） |

路由挂载：[main.py:345](file:///e:/ZY2026/yy021-自动补货决策系统/app/main.py#L345-L345) `prefix="/api/v1/logistics-arrival"`。

### 6.4 门禁与运维

| 位置 | 用途 |
|---|---|
| [data_gate.py:36-39](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_gate.py#L36-L39) | `CRITICAL_SYNC_TYPES` 含 `logistics_arrival`；连续 3 次非成功 → 熔断 |
| [data_source_scan.py:44](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L44-L44) | 数据源清单：`logistics_arrival_items` → "物流追踪实时库(全量货件到货) / 网页API每日抓取 / 每日 / 物流" |
| [sync_overview.py:36](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/sync_overview.py#L36-L36) | 同步概览中文名映射："物流到货" |
| [account_notifications.py:49](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/account_notifications.py#L49-L49) | 同步结果通知文案映射 |

---

## 七、异常与兜底

| 场景 | 行为 |
|---|---|
| `LOGISTICS_API_URL` 未配置 | 抛 `RuntimeError` → 同步 `failed`；旧表保留 |
| HTTP 非 2xx / 超时 | `raise_for_status()` / httpx 异常 → `failed`；旧表保留 |
| `code != 0` | `RuntimeError("物流到货接口返回错误…")` → `failed`；旧表保留 |
| `items` 结构异常 / 字段缺失 / 日期非法 | 逐条校验抛错 → 整批不写（**不落残缺批次**）；旧表保留 |
| 接口成功但 `items` 为空 | 表被清空（0 行），映射为空；同步仍记 `success` |
| 计算期单 ASIN 查询失败 | `get_arrival_map` 捕获异常 → 返回上次缓存或 `{}`，不阻断计算；`_last_error` 记录原因 |
| 无该 ASIN 在途记录 | `get_inbound_arrival_date` 返回 `None` → 走估算公式 |
| 进程重启缓存丢失 | `_cache is None` → 首次查询自动触发一次全量抓取 |
| 连续 3 次失败 | `data_gate` 熔断（`BREAKER_THRESHOLD=3`，回看最近 12 条 `sync_logs`） |

---

## 八、关联接口 / 数据源

| 关联对象 | 说明 |
|---|---|
| 物流实时库 `GET /api/v1/arrival/export` | 本任务唯一外部数据源；`time` = 预计到港 + 14 天 |
| `logistics_arrival_items` | 全量货件明细表；`/export`、`/summary` 均从此表读取 |
| `products.purchase_on_order` / `inventory_snapshots` | 与 `purchase_orders`、`purchase_sources` 共同决定"在途合计"：`_inbound_for_arrival = fba_inbound_for_calc + purchase_on_order`（[calc/inventory.py:346](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L346-L346)） |
| `settings.SEA_PEAK_DAYS` / `SEA_SLOW_DAYS` | 物流无数据时的海运天数估算参数 |
| `api_raw_responses` | 原始响应归档，`source="logistics_arrival"` |
| `sync_logs` | `sync_type="logistics_arrival"`，单行记录（无步骤子行） |
