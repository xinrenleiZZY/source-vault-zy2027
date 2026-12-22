# sales · 销量同步 · 领星 showOnline 销量快照 · 数据同步接口详细解析

---

## 1. 任务概览

| 项 | 内容 |
|---|---|
| key | `sales` |
| label | 📈 销量同步 |
| 任务名 / job_id | 同步销量数据 / `sync_sales` |
| runner | `app/tasks/sync_tasks.py::sync_sales_data` |
| 调度 | `("main", 16)` → 每日 07:16 |
| 依赖 | 无 |
| 资源锁 | `sales.snapshot` |
| 服务站路由 | `ROUTE_SALES = "sales"` |
| 日志 sync_type | `sales` |
| 口径说明 | 当日全量产品销量快照 → `sales_data` 日明细；同日已抓取则跳过（幂等） |

### 1.1 执行链路

```
sync_tasks.sync_sales_data()
  ├─ asyncio.to_thread(daily_sales_snapshot.take_snapshot, write_db=False)
  │     ├─ 若 p_id/sales_history/YYYY-MM-DD.json 已存在 → 返回 (None, date)（幂等跳过）
  │     ├─ fetch_all(seq=1, station_route=ROUTE_SALES)：服务站 auto_pagination 一次拉全量
  │     ├─ 按 ASIN 合并（merge_asin_records，thirty_volume 保大 + 列级非0合并）
  │     └─ 写 p_id/sales_history/YYYY-MM-DD.json
  ├─ save_snapshots_to_db(snapshots, snap_date)   → 表 daily_sales_snapshots
  ├─ snapshot_to_daily()                          → 表 sales_data（30 天均摊）
  └─ _finalize(...)；若快照已存在 → log.status="skipped"
```

---

## 2. 请求接口

| 项 | 内容 |
|---|---|
| Method | `POST` |
| URL | `https://gw.lingxingerp.com/listing-api/api/product/showOnline` |
| 封装 | `app/services/lx_station.py::station_proxy(url, body, auto_pagination=True, station_route=ROUTE_SALES)` |
| 鉴权 | 服务站登录态注入；无本地直连兜底分支（`fetch_all` 只走服务站） |
| 服务站档案 | 路由 `sales` → `LX_SYNC_STATION_SALES` → `LX_STATION_<PROFILE>_*` |
| 抓取频率 | 每天 1 次；同一天重复触发直接跳过抓取（命中当日 JSON 文件） |
| 原始响应 | `collect_raw("showOnline", resp, ...)` → `api_raw_responses` |

> 与 `product` / `inventory` 同一接口，差异只在**取哪些字段**与**写哪张表**。

---

## 3. 请求参数（`daily_sales_snapshot._build_payload`）

| 参数名 | 类型 | 取值 | 说明 |
|---|---|---|---|
| `offset` | int | 0 | 服务站自动翻页 |
| `length` | int | 200 | `PER_PAGE` |
| `search_field` | str | `"msku"` | 固定 |
| `pvi_ids` | str | `""` | 固定 |
| `exact_search` | int | 1 | 固定 |
| `sids` | str | `""` | 全店铺 |
| `status` | str | `""` | 不过滤状态 |
| `is_pair` | str | `""` | 固定 |
| `fulfillment_channel_type` | str | `""` | 不过滤 |
| `global_tag_ids` | str | `""` | 不按标签过滤 |
| `req_time_sequence` | str | `/listing-api/api/product/showOnline$daily$1` | 防重放 |

---

## 4. 返回字段与落库

### 4.1 提取字段（`SALES_FIELDS`）

| 接口字段 | 含义 | `daily_sales_snapshots` 列 | 类型 |
|---|---|---|---|
| `yesterday_volume` | 昨日销量 | `yesterday_volume` | int |
| `seven_volume` | 近 7 天销量 | `seven_volume` | int |
| `fourteen_volume` | 近 14 天销量 | `fourteen_volume` | int |
| `thirty_volume` | 近 30 天销量 | `thirty_volume` | int |
| `total_volume` | 历史总销量 | `total_volume` | int |
| `average_seven_volume` | 近 7 天日均 | `average_seven_volume` | float |
| `average_fourteen_volume` | 近 14 天日均 | `average_fourteen_volume` | float |
| `average_thirty_volume` | 近 30 天日均 | `average_thirty_volume` | float |
| `yesterday_amount` | 昨日销售额 | `yesterday_amount` | float |
| `seven_amount` | 近 7 天销售额 | `seven_amount` | float |
| `thirty_amount` | 近 30 天销售额 | `thirty_amount` | float |
| `thirty_spend` | 近 30 天广告花费 | `thirty_spend` | float |
| `seven_spend` | 近 7 天广告花费 | `seven_spend` | float |
| `afn_fulfillable_quantity` | FBA 可售 | `afn_fulfillable_quantity` | int |
| `afn_reserved_quantity` | FBA 预留（总） | `afn_reserved_quantity` | int |
| `afn_inbound_shipped_quantity` | 计划入库 | `afn_inbound_shipped_quantity` | int |
| `category_rank` | 类目排名（dict→`rank`） | `category_rank` | int |

主键：`(asin, snapshot_date)`；`asin`、`msku` 来自接口同行。

### 4.2 快照 → 日明细（`scripts/snapshot_to_daily.py`）

`split_to_daily(snap)` 以快照日 D 为基准，把汇总值拆成 30 天：

| 日期 | 取值公式 |
|---|---|
| D-1（昨日） | `yesterday_volume`（真实值） |
| D-2 ~ D-14（13 天） | `(fourteen_volume - yesterday_volume) / 13` |
| D-15 ~ D-30（16 天） | `(thirty_volume - fourteen_volume) / 16` |

> 领星 showOnline 不返回可用的 `seven_volume`，故 7 天区间无法单独拆，用三段覆盖 30 天。

写入 `sales_data`：`{asin, date, sales_qty=round(q), data_source="snapshot_split"}`。

### 4.3 补齐产品档案

`save_snapshots_to_db` 对 `products` 中不存在、且不在 `listing_exclude_asins` 的 ASIN 自动 `INSERT`：`Product(asin, product_name=f"待补全 {asin}", status=True)`。

---

## 5. 数据加工与幂等

1. **同日跳过**：`p_id/sales_history/YYYY-MM-DD.json` 存在 → `take_snapshot` 返回 `(None, date)`，不抓取。
2. **skipped 终态（2026-10-15 修复）**：原实现 `len(None)` 抛 `TypeError`，把「正常跳过」误报 failed；现直接落 `status="skipped"`，`stats_json` 记录 `{"skipped":"今日快照已存在（幂等跳过抓取）"}`。
3. **当日覆盖写**：写 `daily_sales_snapshots` 前 `DELETE WHERE snapshot_date=当日`。
4. **日明细覆盖**：`snapshot_to_daily` 对该 ASIN 的 `data_source="snapshot_split"` 旧记录先删后插；插入用 `ON CONFLICT DO NOTHING (asin, date)`，避免与 `lx`（逐日销量）同日记录冲突导致整批失败。
5. **ASIN 合并**：`utils.asin_merge.merge_asin_records(prev, rec)` —— 以 `thirty_volume` 大的行为基础，基础行为 0 的列取其他 MSKU 非 0 值。
6. **排除列表**：`listing_exclude_asins` 中的 ASIN 不写入快照。

---

## 6. 系统内使用位置（详细）

### 6.1 `daily_sales_snapshots`

| 使用位置 | 用途 |
|---|---|
| [snapshot_to_daily.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/snapshot_to_daily.py) | 唯一转换源，生成 `sales_data` 的 `snapshot_split` 行 |
| [products.py:69-71](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/products.py#L69-L71)、[products.py:82](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/products.py#L82) | 产品列表导出/字段清单中的销量列展示 |
| [p_id/sales_history/*.json](file:///e:/ZY2026/yy021-自动补货决策系统/p_id) | 长期累积后可用 `yesterday_volume` 序列精确覆盖历史日明细 |

### 6.2 `sales_data`（本任务主要产出）

| 使用位置 | 具体说明 |
|---|---|
| [sales_fallback.py:79-110](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/sales_fallback.py#L79-L110) | 双源销量：优先 `daily_sales_stats`，区间内缺失时回退 `sales_data`（`sum_daily_sales_dual` / `get_daily_sales_dual`） |
| [inventory.py:189-210](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L189-L210) | 最近 3 天平均日销量（基准销量口径，取自 `sales_data` 明细） |
| [inventory.py:237-271](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L237-L271) | 近 30 天销量/日均 → 日均销量（`daily_sales`）与补货触发基准 |
| [flow.py:379-402](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L379-L402) | 近 14 天销量趋势（`SalesData` 近 14 天；无记录时回退 `daily_sales_stats`） |
| [common.py:65](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/common.py#L65) | 通用区间销量兜底（双源） |
| [forecast.py:201-202](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L201-L202)、[forecast.py:347-348](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L347-L348) | 预测基线：今年窗口 / 去年窗口逐日销量序列 |
| [forecast.py:365-366](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L365-L366) | 近 30 天与去年同 30 天销量对比（同比） |
| [data_source_scan.py:22](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L22) | 数据源健康扫描：`sales_data` 标注为「领星(showOnline快照拆分)」并统计最新日期/条数 |

### 6.3 `products` 中的销量列

本任务不写 `products`，但 [product](file:///e:/ZY2026/yy021-自动补货决策系统/docs/product_产品同步_领星showOnline_数据同步接口详细解析.md) 同步会把同一批 `*_volume / *_amount / *_spend` 写入 `products`；[score.py:435](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L435)、[score.py:481-482](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L481-L482)、[score.py:628](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L628) 直接读 `inventory["thirty_volume"]`（由快照回填）做新品评分与销量判断。

---

## 7. 异常与兜底

| 场景 | 行为 |
|---|---|
| 当日快照已存在 | 不抓取，`snapshot_to_daily()` 仍执行一次（可能 0 条），日志 `skipped` |
| 服务站调用失败 | `RuntimeError("服务站[产品showOnline]调用失败: ...")` → failed |
| 快照无数据 | `rows[0]` 会抛 IndexError → failed；不会写空日明细 |
| 与 `lx` 日明细冲突 | `ON CONFLICT DO NOTHING` 跳过，不整批失败 |
| 已删除 ASIN 回灌 | 通过 `listing_exclude_asins` 阻断 |

---

## 8. 关联接口 / 数据源

| 关联 | 说明 |
|---|---|
| `daily_sales`（08:34） | 逐日真实销量（`daily_sales_stats`, `data_source="lx"`），覆盖本任务的均摊近似 |
| `product`（07:00） | 同一 showOnline 接口，提供 `products` 基础档案 |
| `inventory`（07:32） | 同一 showOnline 接口，写 FBA 库存字段 |
| 表 `api_raw_responses` | 全量响应归档 |
