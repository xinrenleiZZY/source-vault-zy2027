# purchase_orders · 采购待到货 · 领星 orderListsV2 + storage/lists · 数据同步接口详细解析

---

## 1. 任务概览

| 项 | 内容 |
|---|---|
| key | `purchase_orders` |
| label | 🚚 采购待到货 |
| 任务名 / job_id | 同步待到货量 / `sync_purchase_orders` |
| runner | `app/tasks/sync_tasks.py::sync_purchase_orders` |
| 调度 | `("main", 48)` → 每日 07:48 |
| 依赖 | `product` |
| 资源锁 | `products.purchase_on_order`、`inventory.snapshots` |
| 服务站路由 | `ROUTE_PURCHASE_ORDERS`、`ROUTE_PENDING_STOCK` |
| 日志 sync_type | `purchase_orders` |
| 口径说明 | 采购订单 orderListsV2 全量；未匹配到数据则回退库存明细 storage/lists 的 `pending_num` |

### 1.1 双通道

```
① scripts.sync_purchase_orders.main()      # orderListsV2，status=2（待到货）
        ↓ stats["asins"] == 0 或抛异常
② scripts.sync_pending_stock.sync_pending_stock()  # storage/lists，pending_num
        ↓ 仍无匹配
终态 total=0, source="none"，errors 写入 stats_json
```

`source` 取值：`purchase_order` / `pending_stock` / `none`。

---

## 2. 通道①：采购订单 orderListsV2

| 项 | 内容 |
|---|---|
| Method / URL | `POST https://huizhixin.lingxing.com/api/purchase/orderListsV2` |
| 封装 | `station_proxy(url, body, auto_pagination=True, station_route=ROUTE_PURCHASE_ORDERS)` |
| 服务站档案 | `LX_SYNC_STATION_PURCHASE_ORDERS` |
| 页大小 | `PAGE_SIZE = 50`（本脚本），服务站自动翻页 |
| 原始响应 | `collect_raw("orderListsV2", ...)` |

### 2.1 请求参数

| 参数名 | 取值 | 说明 |
|---|---|---|
| `offset` | 0 | 起点 |
| `length` | 50 | 页大小 |
| `expect_arrive_time_status` | `""` | 不按预计到货状态过滤 |
| `sort_field` / `sort_type` | `create_time` / `desc` | 按创建时间倒序 |
| `status_shipped` | `[]` | 不按发货状态过滤 |
| `status` | `2` | **2 = 待到货**（只拉待到货订单） |
| `pay_status` | `[]` | 不按付款状态过滤 |
| `search_field_time` | `create_time` | 时间字段 |
| `search_field` | `order_sn` | 搜索字段 |
| `search_value` | `""` | 不过滤 |
| `wid` / `sid` | `[]` | 不按仓库/店铺过滤 |
| `gtag_ids` | `""` | 不按标签过滤 |
| `permission_uid_list` | `[]` | 不按权限用户过滤 |
| `senior_search_list` | `[]` | 高级搜索空 |
| `is_urgent` / `change_order_status` / `is_bad` / `is_tax` / `is_logistics` | `""` | 不筛选 |
| `is_associate_return` / `is_associate_exchange` | `0` | 不关联退货/换货 |
| `supplier_ids` / `bids` / `cids` | `[]` | 不按供应商/品牌/分类过滤 |
| `is_transparency` | `""` | 不按透明计划过滤 |
| `record_tag_ids` / `record_tag_condition` | `[]` / `"equal"` | 标签条件 |
| `search_options` | `[]` | 空 |
| `max_item_number` | `10` | 每单最多返回明细数（本任务按品名汇总，10 足够） |
| `req_time_sequence` | `/api/purchase/orderListsV2$${seq}` | 防重放 |

### 2.2 响应与提取

响应 `data[]` 为订单扁平行，每行含 `order_sn`、`status_text`、`item_list[]`。
按 `order_sn` 去重；仅保留 `status_text == "待到货"`。

每条 `item_list` 明细字段：

| 字段 | 用途 |
|---|---|
| `sku` | SKU 精确匹配兜底 |
| `product_name` | 品名匹配（主） |
| `price` | 价格阈值剔除（`should_discard_purchase_detail`） |
| `quantity_receive` | **待到货量**（本任务核心数值） |

### 2.3 匹配规则（品名优先，SKU 兜底）

1. **品名清洗** `clean_po_product_name`：
   - 含 `子-` → 去掉 `子-` 前缀，再取第一个 `-` 之前内容；
   - 不含 `子-` → 原样。
2. **品名包含匹配** `_pick_best_name_match`：`ASIN 品名` 包含清洗后的采购单品名 → 命中多个取**品名最短**（最具体）的 ASIN。
3. **SKU 精确匹配**：`sku_lookup`（由 `local_sku / msku / fnsku` 小写映射）。
4. **剔除规则**：品名命中 `采购明细品名舍弃匹配词`（`EXCLUDE_KEYWORDS_PARAM`）或 `price < 采购明细价格舍弃阈值`（`PRICE_THRESHOLD_PARAM`）→ 该明细按 0 计，不计入。
5. 未匹配明细记录到 `unmatched`，仅打印前 10 条。

### 2.4 写库

| 目标 | 方式 |
|---|---|
| `products.purchase_on_order` | `db_bulk.update_products_purchase_on_order(factory, pending_by_asin)`（分块短事务、按 asin 排序、死锁重试） |
| `inventory_snapshots.purchase_on_order` | 当日行存在 → `UPDATE`；不存在 → `INSERT`（其余库存列置 0，等待库存任务/其它任务补齐） |

---

## 3. 通道②：库存明细 storage/lists（兜底）

| 项 | 内容 |
|---|---|
| Method / URL | `POST https://huizhixin.lingxing.com/api/storage/lists` |
| 封装 | `station_proxy(auto_pagination=True, station_route=ROUTE_PENDING_STOCK)` |
| 服务站档案 | `LX_SYNC_STATION_PENDING_STOCK` |
| 页大小 | `PAGE_SIZE = 500` |

### 3.1 请求参数

| 参数名 | 取值 |
|---|---|
| `wid_list` / `mid_list` / `sid_list` / `cid_list` / `bid_list` / `principal_list` / `product_type_list` | `""` |
| `inventoryOwnership` | `-1` |
| `product_attribute` / `product_status` | `""` |
| `search_field` / `search_value` | `product_name` / `""` |
| `is_sku_merge_show` / `is_hide_zero_stock` | `0` / `0` |
| `offset` / `length` | `0` / `500` |
| `sort_field` / `sort_type` | `""` |
| `gtag_ids` / `permission_uid_list` / `country_code_list` | `""` |
| `senior_search_list` | `"[]"` |
| `has_statistic` | `False` |
| `req_time_sequence` | `/api/storage/lists$$1` |

### 3.2 提取与匹配

| 字段 | 用途 |
|---|---|
| `pending_num` | **待到货量** |
| `sku` | SKU 匹配 |
| `product_name` | 品名匹配（必填，用于 `clean_product_name` 清洗） |
| `warehouse_name` | 仓库过滤：仅保留 `同和 / 久辉 / 义乌`（`ALLOWED_WAREHOUSES`） |

匹配顺序：
1. `name_lookup[clean_product_name(pn)]`（清洗规则：去首尾英文/数字段、去尾部 `亚拼/亚版`、去掉 `XX版`）；
2. `sku_lookup`；
3. 品名以 `子-` 开头 → `match_sub_item_asin`（包含关系优先，否则最长公共子串 ≥4）。

### 3.3 完整性校验

`fetch_all_items`：若 `total > len(items)` → `RuntimeError("库存明细拉取不完整（x/y），中止写入，走兜底通道")`，避免写半量数据。

### 3.4 写库

- `products`：`db_bulk.replace_purchase_on_order`（**原子替换**：本次未出现的 ASIN 会被置 0，确保口径一致）；
- `inventory_snapshots`：当日行 `UPDATE`，无则 `INSERT`。

---

## 4. 落库字段汇总

| 表.字段 | 通道① | 通道② |
|---|---|---|
| `products.purchase_on_order` | Σ`quantity_receive`（按 ASIN） | Σ`pending_num`（按 ASIN） |
| `inventory_snapshots.purchase_on_order` | 同上 | 同上 |
| `sync_logs.stats_json` | `{orders, pending, asins}` | `{ok, total_items, matched_asins, unmatched_items, pending_total, sample, errors}` |

---

## 5. 数据加工与幂等

1. **全量重算**：每次按通道全量汇总，通道②用 `replace_purchase_on_order` 原子替换，避免残留旧值。
2. **同 ASIN 累加**：多条采购明细/多 SKU 命中同一 ASIN → 数量累加。
3. **先删后写**：`inventory_snapshots` 当日行按 ASIN 逐条 UPSERT。
4. **两通道互斥写入**：资源锁 `products.purchase_on_order` / `inventory.snapshots` 与 `purchase_sources`（08:40）互斥，一键全量中不会并发写同一字段。
5. **必有终态**：两通道都无数据也会 `_finalize(total=0, source="none")`，不会永远停在 `running`（Phase 0 / G-14）。

---

## 6. 系统内使用位置（详细）

| 使用位置 | 说明 |
|---|---|
| [calc/inventory.py:171-179](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L171-L179) | 可用库存 = FBA可售 + FBA预留 + FBA在途 + 本地库存 + **`purchase_on_order`** |
| [calc/inventory.py:288](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L288)、[297](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L297)、[330](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L330)、[347](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L347)、[400](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L400)、[588](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L588) | 补货天数、缺口、建议量计算中的待到货扣减 |
| [flow.py:1026](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1026) | 计算详情输出「采购待到货」字段 |
| [flow.py:1528](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1528)、[1589](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1589) | 建议量扣减待到货、结果快照 `purchase_on_order` 展示 |
| [db_bulk.py:95](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/db_bulk.py#L95) | `update_products_purchase_on_order`（通道① 分块短事务写入） |
| [db_bulk.py:141](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/db_bulk.py#L141) | `replace_purchase_on_order`（通道② 原子替换，未出现 ASIN 置 0） |
| [data_source_scan.py:71](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L71) | 数据源健康扫描：`products.purchase_on_order` 标注「领星(采购待到货)」 |
| [data_gate.py:51-52](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_gate.py#L51-L52)、[ops.py:33-43](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/ops.py#L33-L43) | 出建议前的数据闸门：采购计划明细 / 采购单看板新鲜度检查（`/ops/data-gate`） |
| [sync_purchase_sources.py:427-516](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L427-L516) | 08:40 任务按采购计划另算一份待到货（`sync_asin_wait_quantity`），最终同样写 `products.purchase_on_order`（与任务互斥） |

> 计算引擎读取 `products.purchase_on_order`（最新值），历史快照列主要用于趋势/审计。

---

## 7. 异常与兜底

| 场景 | 行为 |
|---|---|
| 通道① 无匹配 ASIN | `attempts.append("采购订单通道未匹配到数据")` → 进入通道② |
| 通道① 抛异常 | 记 WARN → 进入通道② |
| 通道② `ok==0` | 写 `total=0, success=0, source="none"`，`errors` 进 `stats_json` |
| 通道② 抛异常 | 同上，并记录异常文本 |
| 库存明细拉取不完整 | 抛错 → 不写入半量数据 |
| 采购单明细 `quantity_receive<=0` | 跳过 |
| 命中舍弃词/低于价格阈值 | 该明细按 0 计，不参与匹配 |

---

## 8. 关联接口 / 数据源

| 关联 | 说明 |
|---|---|
| `purchase_order_items`（08:43） | 同一 `orderListsV2` 接口，落 **明细表** `purchase_order / purchase_order_item`，不改待到货口径 |
| `purchase_sources`（08:40） | 采购计划 `listNew` + 采购单看板，另算待到货（品名级汇总） |
| `inventory`（07:32） | 共享 `inventory_snapshots` 当日行 |
| `logistics_arrival`（08:42） | 与在途/到货时间结合判断补货紧迫度 |
