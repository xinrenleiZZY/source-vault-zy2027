# inventory · 库存同步 · 领星 showOnline + FBA 库存 · 数据同步接口详细解析

---

## 1. 任务概览

| 项 | 内容 |
|---|---|
| key | `inventory` |
| label | 📋 库存同步 |
| 任务名 / job_id | 同步库存数据 / `sync_inventory` |
| runner | `app/tasks/sync_tasks.py::sync_inventory` |
| 调度 | `("main", 32)` → 每日 07:32 |
| 依赖 | `product` |
| 资源锁 | `products.inventory`、`inventory.snapshots` |
| 服务站路由 | `ROUTE_INVENTORY = "inventory"` |
| 日志 sync_type | `inventory` |
| 口径说明 | showOnline 优先 → MCP 兜底 → 再失败重试 showOnline 最多 3 次 |

### 1.1 三通道优先级（2026-08-24 调整）

```
① scripts.sync_fba_stock_web.sync_fba_stock_web()   # showOnline，与销量同源
        ↓ count<=0 或抛异常
② scripts.sync_fba_stock.sync_fba_stock()           # 领星 MCP
        ↓ count<=0
③ sync_fba_stock_web() × 最多 3 次重试
        ↓ 仍为 0
RuntimeError("FBA库存同步全部通道失败（showOnline×1+MCP+showOnline×3）")
```

`source` 会写入 `sync_logs.stats_json`：`showOnline` / `MCP` / `showOnline重试N`。

---

## 2. 通道①：showOnline（主）

| 项 | 内容 |
|---|---|
| Method / URL | `POST https://gw.lingxingerp.com/listing-api/api/product/showOnline` |
| 封装 | `scripts.daily_sales_snapshot.fetch_all(1, station_route=ROUTE_INVENTORY)` → `station_proxy(auto_pagination=True)` |
| 请求参数 | 与销量同步完全一致（见 `sales` 文档第 3 节），仅 `req_time_sequence` 固定 `...$daily$1` |
| 服务站档案 | `LX_SYNC_STATION_INVENTORY` |

### 2.1 字段映射（`STOCK_FIELD_MAP`）

| 接口字段 | 中间字段 | 含义（领星页面口径，2026-10-20 修正） |
|---|---|---|
| `afn_fulfillable_quantity` | `fba_available` | FBA 可售 |
| `afn_reserved_quantity` | `fba_reserved` | 预留（总） |
| `reserved_fc_transfers` | `fba_fc_transfers` | 待调仓 |
| `reserved_fc_processing` | `fba_fc_processing` | 预留（买家订单占用） |
| `reserved_customerorders` | `fba_customerorders` | 预留（仓内处理中） |
| `afn_inbound_shipped_quantity` | `fba_inbound_shipped` | 计划入库 |
| `afn_unsellable_quantity` | `fba_unsellable` | 不可售 |
| `afn_inbound_working_quantity` | `fba_inbound_working` | 标发在途 |
| `afn_inbound_receiving_quantity` | `fba_inbound_receiving` | 入库中 |

### 2.2 ASIN 聚合

`extract_stock`：同 ASIN 多 MSKU → 以 `fba_available` 最大行为基础，基础行为 0 的列取其他非 0 值（`merge_asin_records(vol_key="fba_available")`）。

### 2.3 写库

| 目标 | 内容 |
|---|---|
| `products` | `update_products_fba_stock`（`app/services/db_bulk.py`）：`afn_fulfillable_quantity / afn_reserved_quantity / reserved_* / afn_inbound_* / afn_unsellable_quantity / fba_available_days…` 等明细列 |
| `inventory_snapshots` | `replace_inventory_snapshot(factory, today, {...})`：`fba_available`、`fba_reserved`、`fba_inbound = 标发在途 + 入库中`、`fba_inbound_shipped = 计划入库`（两列互斥，避免重复计数） |

> 只写 `products` 中已存在的 ASIN；`listing_exclude_asins` 之外的已删除 ASIN 不会被重新引入。

---

## 3. 通道②：领星 MCP（兜底）

| 项 | 内容 |
|---|---|
| 工具 | `mcp_call("lingxing", "query_fba_valid_list", {length:200, offset})`，分页至不足 200 |
| 第二工具 | `mcp_call("lingxing", "get_fba_stock_list", {offset, length:500, sort_field:"asc", sort_type:"asc", is_cost_page:"0"})` |
| 用途 | 补货建议全量 + FBA 库存列表（补充 `historical_days_of_supply`，覆盖率更高） |

### 3.1 字段映射

| 接口路径 | 落库 | 说明 |
|---|---|---|
| `stockQuantityInfo.overseaStock` | `available_stock` → `products.afn_fulfillable_quantity` / `inventory_snapshots.fba_available` | 海外仓可用 |
| `stockQuantityInfo.stockTotal` | `stock_total` → `afn_inbound_shipped_quantity = max(0, total - available)` / `fba_inbound = total - available` | 总库存 |
| `suggestInfo.availableSaleDaysFba` | `fba_available_days` | FBA 可售天数 |
| `suggestInfo.outStockDate` | `stockout_date` | 断货预警日期 |
| `suggestInfo.estimatedSaleAvgQuantity` | `estimated_daily_sales` | 预计日均销量 |
| `suggestInfo.quantitySugPurchase` | `suggest_qty` | 建议补货量（仅展示/交叉验证，不计入可用） |
| `suggestInfo.outStockFlag` | `out_stock_flag` | 断货标记 |
| `displayInfo.asinList[]` | `asin` | 一个补货建议可映射多个 ASIN |
| `get_fba_stock_list.available_total` | `available_stock`（多仓求和） | 第二通道 |
| `get_fba_stock_list.total` | `stock_total` | |
| `get_fba_stock_list.historical_days_of_supply` | `fba_available_days`（取最大） | |

### 3.2 写库

- 补齐缺失产品档案（跳过 `listing_exclude_asins`）；
- `UPDATE products` 上述列 + `updated_at`；
- `DELETE inventory_snapshots WHERE snapshot_date=today` 后逐条 `INSERT`；
- `inventory_snapshots` 中 `fba_reserved=0、local_stock=0、purchase_on_order=0`（该通道不提供，避免与其它任务重复计数）。

---

## 4. 落库表结构要点

### 4.1 `inventory_snapshots`

| 列 | 来源（通道①/②） |
|---|---|
| `asin`、`snapshot_date` | 主键 |
| `fba_available` | ①`afn_fulfillable_quantity` / ②`overseaStock` |
| `fba_reserved` | ①`afn_reserved_quantity` / ②0 |
| `fba_inbound` | ①标发在途+入库中 / ②`stockTotal-overseaStock` |
| `fba_inbound_shipped` | ①`afn_inbound_shipped_quantity` / ②0 |
| `local_stock` | ①不写 / ②0 |
| `purchase_on_order` | 由 `purchase_orders` 任务另行写入 |
| `fba_available_days`、`stockout_date`、`estimated_daily_sales` | 仅通道②提供 |

### 4.2 批量写策略

`app/services/db_bulk.py`：
- `update_products_fba_stock`：分块短事务、按 `asin` 升序、`lock_timeout` + 死锁重试；
- `replace_inventory_snapshot`：同一事务内按日期整体替换，避免「先清后写」造成空窗。

---

## 5. 数据加工与幂等

1. **每日快照**：`inventory_snapshots` 以 `(asin, snapshot_date)` 唯一，重复执行即覆盖当日。
2. **products 实时值**：分析侧优先读 `products` 最新值（`calc/inventory.py`），不依赖历史快照。
3. **多通道去重**：同一 ASIN 多 MSKU 统一合并，避免重复计数。
4. **不写未知 ASIN**：仅更新 `products` 已存在 ASIN。

---

## 6. 系统内使用位置（详细）

### 6.1 `inventory_snapshots`

| 使用位置 | 用途 |
|---|---|
| [calc/inventory.py:55-62](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L55-L62)、[calc/inventory.py:130-180](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L130-L180) | 库存口径：可用库存 = FBA可售 + FBA预留 + FBA在途 + 本地库存 + 采购待到货（`available_stock`） |
| [db_bulk.py:228-268](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/db_bulk.py#L228-L268) | `replace_inventory_snapshot`：同事务内按日期整体替换快照 |
| [data_source_scan.py:24](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L24) | 数据源健康扫描：标注「领星(库存明细)」并统计最新日期/条数 |
| [flow.py:1020-1022](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1020-L1022)、[flow.py:1849-1851](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1849-L1851) | 计算结果的库存周转 / 可售天数 / 领星口径交叉验证输出 |

### 6.2 `products` 库存列

| 字段 | 使用位置 | 用途 |
|---|---|---|
| `afn_fulfillable_quantity` | [calc/inventory.py:137](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L137)、[db_bulk.py:172](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/db_bulk.py#L172)（`update_products_fba_stock`） | FBA 可售，参与可用库存与库存健康评分 |
| `afn_reserved_quantity` | [calc/inventory.py:141](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L141) | 预留（已含买家订单占用，不再单列） |
| `afn_inbound_shipped_quantity` / `afn_inbound_working_quantity` / `afn_inbound_receiving_quantity` | [calc/inventory.py:59-61](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L59-L61) | 在途与入库链路（`fba_inbound_for_calc`） |
| `fba_available_days` | [calc/inventory.py:221-222](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L221-L222)、[flow.py:1020](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1020)、[flow.py:1849](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1849)、[ai_eval.py:481](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L481)、[data_source_scan.py:68](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L68) | 可售天数（领星口径交叉验证） |
| `stockout_date` | [calc/inventory.py:333-335](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L333-L335)（公式模式不做推算，仅取领星字段）、[flow.py:1022](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1022)、[flow.py:1850](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1850)、[ai_eval.py:482](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L482) | 领星预估售罄日（仅交叉验证展示，不参与下单推算） |
| `estimated_daily_sales` | [calc/inventory.py:227-228](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L227-L228)、[calc/inventory.py:568](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L568)、[flow.py:1021](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1021)、[flow.py:1851](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1851) | 领星预估日销（与自算日均交叉验证） |
| `afn_unsellable_quantity` | [products.py:61](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/products.py#L61)、[schemas/product.py:107](file:///e:/ZY2026/yy021-自动补货决策系统/app/schemas/product.py#L107) | 不可售库存展示/导出 |

### 6.3 与采购待到货的关系

[calc/inventory.py:171-179](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L171-L179)、[288](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L288)、[297](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L297)、[330](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L330)、[347](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L347)、[400](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L400)、[588](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L588)：
`可用库存 = FBA可售 + FBA预留 + FBA在途 + 本地库存 + products.purchase_on_order`。
其中 `purchase_on_order` 由 `purchase_orders`（07:48）与 `purchase_sources`（08:40）写入，二者共享资源锁 `products.purchase_on_order` / `inventory.snapshots`，避免互相覆盖。

---

## 7. 异常与兜底

| 场景 | 行为 |
|---|---|
| 通道① 抛异常 | 记 WARN，继续通道② |
| 通道① 返回 0 条 | 继续通道② |
| 通道② 失败 | 进入重试循环（最多 3 次 showOnline） |
| 全部失败 | 抛 `RuntimeError`，日志 failed，旧数据保留 |
| 已删除 ASIN 出现 | 过滤（只写已存在 ASIN） |
| MCP 返回结构差异 | `data.data` / `data` 两种结构都兼容 |

---

## 8. 关联接口 / 数据源

| 关联 | 说明 |
|---|---|
| `sales`（07:16） | 同一 showOnline 接口，共享 `fetch_all` |
| `purchase_orders`（07:48） | 写 `inventory_snapshots.purchase_on_order`，与库存快照共用日期行 |
| `logistics_arrival`（08:42） | 提供 `get_inbound_arrival_date(asin)`，与在途库存联动 |
| `base_analysis`（08:45） | 依赖库存数据完成等级/生命周期重算 |

---

## 9. 2026-12-25：共享抓取、故障切换与库存时点

- `sales` 与 `inventory` 通过 `scripts/show_online_shared.py` 共用一次 `showOnline`
  全量抓取；共享 gzip 缓存默认有效 285 秒（`SHOW_ONLINE_CACHE_SECONDS`），并用跨进程
  文件锁避免两个任务同时请求领星。
- `token_expired`、`pagination_busy`、`server_busy` 会按站点档案+路由短时熔断并快速
  切换下一个站点，避免重复请求已失效站点。
- `GET /api/v1/ops/inventory-status` 返回库存数据时点、最近成功时间、同步状态、
  数据年龄及是否过期（`INVENTORY_STALE_MINUTES`，默认 15 分钟）；页面统一显示“库存时点”
  和过期徽标。
