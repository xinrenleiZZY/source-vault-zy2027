# product · 产品同步 · 领星 showOnline · 数据同步接口详细解析

> 同步清单单一事实来源：`app/tasks/sync_sequence.py::daily_sync_steps()` 第 1 项。
> 本文按「接口 → 参数 → 字段 → 加工 → 系统内使用位置」逐层说明。

---

## 1. 任务概览

| 项 | 内容 |
|---|---|
| key | `product` |
| label | 📦 产品同步 |
| 任务名 / job_id | 同步产品数据 / `sync_products` |
| runner | `app/tasks/sync_tasks.py::sync_products`（async def） |
| 调度 | `("main", 0)` → 每日 `SYNC_TIME`（默认 07:00）+0 分钟 |
| 依赖 | 无（主数据批次第一个） |
| 资源锁 | `products.base` |
| 服务站路由 | `ROUTE_PRODUCT = "product"` |
| 日志 sync_type | `product` |
| 口径说明 | showOnline 全量 listing → 导入基础字段（不覆盖等级/工期/箱规等维护字段）；抓取方式可配 |

### 1.1 执行链路

```
sync_tasks.sync_products()
  ├─ 读 config_params: listing_sync_mode / listing_create_start / listing_create_end
  ├─ asyncio.to_thread(scraper.lingxing_product_scraper.scrape_all[, begin, end])
  │     └─ 分页 POST showOnline → 流式写 p_id/msku_id_full.jsonl
  ├─ asyncio.to_thread(merge_jsonl_to_json)
  │     └─ p_id/msku_id_full.json（全量）+ p_id/msku_id_clean_full.json（KEEP_FIELDS 精简）
  ├─ scripts.import_lingxing_data.import_products(p_id/msku_id_full.json)
  └─ _finalize(log, total=count, success=count, zero_keys=("total",)) + flush_raw()
```

---

## 2. 请求接口

| 项 | 内容 |
|---|---|
| Method | `POST` |
| URL | `https://gw.lingxingerp.com/listing-api/api/product/showOnline` |
| 协议封装 | `app/services/lx_station.py::station_proxy(url, body, station_route=ROUTE_PRODUCT)` |
| 鉴权方式 | 领星 API 服务站：登录态由服务站服务端注入（账号/密码见 `LX_STATION_<PROFILE>_*`），规避本地 auth-token 被顶号（8003 / -999） |
| 直连兜底 | 服务站失败时，若 `direct_fallback_allowed(ROUTE_PRODUCT)` 为真 → `direct_fetch(API_URL, payload, auto_pagination=False)`，使用本地 `LX_AUTH_TOKEN` |
| 服务站档案 | 路由键 `product` → 环境变量 `LX_SYNC_STATION_PRODUCT`（值为档案名，如 `P1`）；档案本身由 `LX_STATION_P1_BASE_URL / USER_ID / PASSWORD` 定义；旧配置 `LX_STATION_BASE_URL/USER_ID/PASSWORD` 等价于 P1 |
| 分页方式 | 客户端 offset/length 翻页（每页 200），页间 `sleep(0.3)` |
| 原始响应归档 | 每页 `collect_raw("showOnline_scraper", ...)` → 表 `api_raw_responses`，由 `flush_raw()` 落库 |

---

## 3. 请求参数

### 3.1 固定参数（`scraper/lingxing_product_scraper.py::fetch_page`）

| 参数名 | 类型 | 取值 | 来源 / 说明 |
|---|---|---|---|
| `offset` | int | 0, 200, 400 … | 当前页起始偏移 |
| `length` | int | 200 | `PER_PAGE` 常量 |
| `search_field` | str | `"msku"` | 固定 |
| `pvi_ids` | str | `""` | 固定空 |
| `exact_search` | int | 1 | 固定 |
| `sids` | str | `""` | 不过滤店铺 |
| `status` | str | `""` | 不过滤状态（在售/停售/已删除都拉，落库后再判定） |
| `is_pair` | str | `""` | 固定空 |
| `fulfillment_channel_type` | str | `""` | 不过滤配送方式 |
| `global_tag_ids` | str | `""` | 不按标签过滤 |
| `req_time_sequence` | str | `/listing-api/api/product/showOnline$${seq}` | 领星防重放序号，每页 +1 |
| `begin_date` | str | `listing_create_start` | 仅 `listing_sync_mode=by_create_time` 时附加 |
| `end_date` | str | `listing_create_end` | 同上 |

> 服务端不支持按创建时间过滤时，`scrape_all` 会自动回退为「全量抓取 + 客户端按 `erp_create_create_time` 过滤」。

### 3.2 控制参数（`config_params`）

| 参数名 | 默认值 | 作用 |
|---|---|---|
| `listing_sync_mode` | `full` | `full` 全量；`by_create_time` 按创建时间区间 |
| `listing_create_start` / `listing_create_end` | 空 | by_create_time 区间（含端点） |
| `listing_keep_asins` | 空 | 保留列表：导入不覆盖其 `status/status_text`，也不会被「已删除」标记 |
| `listing_exclude_asins` | 空 | 排除列表：落库后强制 `status=False, status_text="已排除"` |
| `product_type_long_tags` | `长期,西部牛仔` | 产品类型判定：命中即「长期产品」 |
| `product_type_festival_tags` | 空 | 追加的节日类标签 |

---

## 4. 返回字段与落库

### 4.1 响应结构

服务站返回 `{success: true, data: [ ...产品行 ], total: N}`；直连返回领星原始 `{code, data:[...], total}`。
一行 = 一个 **MSKU（店铺级 listing）**，同一 ASIN 可能多行。

### 4.2 落库表：`products`

`scripts/import_lingxing_data.py::import_products` 逐行构造 `values`，按 ASIN 合并后写 `products`。

| 分组 | 接口字段 → 落库字段 |
|---|---|
| 身份标识 | `id→lx_id`、`store_id→store_id`、`msku→msku`、`local_sku→local_sku`、`fnsku→fnsku`、`mid→mid`、`amz_product_id→amz_product_id`、`amz_product_id_type_text→amz_product_id_type_text`、`parent_asin→parent_asin`、`product_id→product_id`、`product_relation_id→product_relation_id`、`id_hash→id_hash` |
| 名称描述 | `local_name / product_name / item_name` 依次兜底 → `product_name`；`item_name→listing_title`、`local_name→local_name`、`model→model`、`variant→variant(JSON)`、`variant_text→variant_text`、`remark→remark`、`amz_product_type→amz_product_type` |
| 价格费用 | `listing_price`（优先）或 `price→price`；`listing_price`、`landed_price`、`regular_price`、`list_price`、`b2b_price`、`b2b_price_discount(JSON)`、`fba_fee`、`report_fba_fee`、`referral_fee`、`shipping`、`points`、`history_price`、`history_price_source`、`currency_symbol` 原样落库 |
| 销量金额 | `total_volume`、`yesterday_volume`、`seven_volume`、`fourteen_volume`、`thirty_volume`、`average_seven_volume`、`average_fourteen_volume`、`average_thirty_volume`、`yesterday_amount`、`seven_amount`、`fourteen_amount`、`thirty_amount` |
| 广告花费 | `yesterday_spend`、`seven_spend`、`fourteen_spend`、`thirty_spend` |
| FBA 库存 | `afn_fulfillable_quantity`、`afn_reserved_quantity`、`reserved_fc_transfers`、`reserved_fc_processing`、`reserved_customerorders`、`afn_inbound_shipped_quantity`、`afn_unsellable_quantity`、`afn_inbound_working_quantity`、`afn_inbound_receiving_quantity`、`quantity` |
| 排名表现 | `rank`、`seller_rank`、`category_rank(JSON)`、`small_rank`（解析为文本）、`seller_category`、`category_url`、`stars`、`reviews_num` |
| 时间 | `open_date_time`、`first_order_time`、`first_order_type`、`first_order_update`、`on_sale_time`、`create_time`、`update_time`；`open_date→list_date`（date） |
| 分类品牌 | `category_id`、`brand_id`、`product_brand_text→brand_name`、`seller_brand→brand`、`category_text→category / sub_category`（`parse_category_text`） |
| 店铺运营 | `shop`、`marketplace`、`seller_name`、`store_type`、`fulfillment_channel_type`、`status_text`、`is_delete`、`principal_list(JSON)`、`principal_uids(JSON)`、`permission_user_info(JSON)`、`product_creator_realname`、`product_developer`、`icon` |
| 内部派生 | `tags`（来自 `tags_full.json`）、`festival` / `product_type`（`tag_festival.classify_product`）、`status`（`status_text=="在售"`）、`operator / primary_operator`（`primary_operator_columns` 清洗主负责人） |

### 4.3 文件产物

| 文件 | 内容 |
|---|---|
| `p_id/msku_id_full.jsonl` | 原始行，一行一个 MSKU |
| `p_id/msku_id_full.json` | 全量数组，供 `import_products`、标签同步 `read_all_products` 使用 |
| `p_id/msku_id_clean_full.json` | 仅 `KEEP_FIELDS`：`id, store_id, msku, asin, item_name, status, price, fulfillment_channel_type, marketplace_id, amz_product_type, store_type, local_sku, local_name, category_id, parent_asin, seller_category, seller_brand, small_rank, amz_product_id, fnsku, shop, currency_symbol, mid, marketplace, seller_name, asin_url, icon, category_rank` |

---

## 5. 数据加工与幂等

1. **安全更新**：已存在 ASIN → `UPDATE` 基础字段（不覆盖 `product_level / calc_frequency / box_quantity / 大货工期` 等维护字段）；不存在 → `INSERT`。
2. **同 ASIN 多 MSKU 合并**：`utils.asin_merge.merge_asin_records` —— 在售优先 → 近30天销量大者为基础行 → 基础行为 0 的数值列取其他行非 0 值（避免「可售 75 + 在途 521」被 0 覆盖）。
3. **已删除推导**（仅 `full` 模式）：库中存在但本次报表不存在的 ASIN → `status=False, status_text="已删除"`（保留列表除外）。
4. **排除列表**：`listing_exclude_asins` → 强制 `status=False, status_text="已排除"`。
5. **保留列表**：`listing_keep_asins` 的 ASIN 不覆盖 `status/status_text`，保护人工「保留」结果。
6. **空值不覆盖**：`values` 中 `None` 被过滤，避免接口缺字段把库内值清空。
7. **终态**：任一步异常 → `_record_result(log, "failed")`，`flush_raw()` 不执行；正常 → `zero_keys=("total",)` 表示 total=0 也判失败。

---

## 6. 系统内使用位置（详细）

### 6.1 作为其它同步任务的前置

`sync_sequence.py` 中 `depends_on=("product",)` 的任务：
`product_tags`、`inventory`、`purchase_orders`、`box_quantity`、`profit_report`、`daily_sales`、`purchase_sources`、`base_analysis`。
产品同步失败 → 这些步骤在一键全量中标记 `blocked`（`_run_all_daily_sync_impl` 的 `failed_dependencies` 分支）。

### 6.2 落库字段的具体消费点

| 字段 | 使用位置（文件:函数:行号） | 用途 |
|---|---|---|
| `asin` | 全系统主键：[calc/flow.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py)、[calc/inventory.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py)、各同步脚本 | 所有表与计算都以 ASIN 关联 |
| `status`（在售） | [sync_daily_sales.py:162](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_daily_sales.py#L162)（只保留 `status=True`）、[backfill_monthly_history.py:96](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/backfill_monthly_history.py#L96)、[sync_profit_report.py:295](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L295) | 决定哪些 ASIN 参与销量/利润回填与计算 |
| `product_name` | [sync_purchase_orders.py::_pick_best_name_match:144](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_orders.py#L144)、[sync_pending_stock.py:96-126](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_pending_stock.py#L96-L126) | 采购单/库存明细按品名「包含」匹配回 ASIN |
| `local_sku / msku / fnsku` | 同上两个脚本的 `sku_lookup`（[sync_purchase_orders.py:104](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_orders.py#L104)） | SKU 精确匹配兜底 |
| `list_date`（open_date） | [assign_product_levels.py::run_assign_levels:108](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/assign_product_levels.py#L108)、[product_stage.py::is_new_product_basic:58](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/product_stage.py#L58)、[lifecycle.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/lifecycle.py) | 判定新品/老品与生命周期起点 |
| `product_type / festival / tags` | [foundation.py::refresh_foundation:18](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/foundation.py#L18)、[tag_festival.py::classify_product:144](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/tag_festival.py#L144)、[calc/schedule.py:54](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/schedule.py#L54) | 节日产品排期、生命周期阶段 |
| `price / listing_price / currency_symbol` | [calc/flow.py:244](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L244)（售价基准）、[new_product_policy.py:261-264](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/new_product_policy.py#L261-L264)（优先取 `listing_price`，弃用 `price`）、[ai_eval.py:453](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L453) | 货值、售价、利润测算 |
| `fba_fee / referral_fee / shipping` | [calc/flow.py:414-420](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L414-L420)（与成本表费用合并）、`calc/score.py` | 费用与利润空间计算 |
| `thirty_volume / average_thirty_volume` | [calc/inventory.py:237-271](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L237-L271)（日均销量口径）、[calc/forecast.py:479](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L479) | 补货天数、预测 |
| `thirty_spend / thirty_amount` | [calc/score.py:435](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L435)、[calc/score.py:481-482](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L481-L482)、[calc/common.py::_fetch_acos:155](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/common.py#L155)（ACOS 兜底） | 广告指标与 ACOS |
| `category / sub_category` | [category_semantic.py:138](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/category_semantic.py#L138)（纸质印刷类）、[time_axis.py::resolve_lead_time:515](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/time_axis.py#L515)（大货工期） | 工期与排期 |
| `principal_* / operator` | [app/api/v1/products.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/products.py)、权限过滤、通知 | 负责人维度筛选与消息推送 |
| `brand_name / seller_name / shop / marketplace` | [api/v1/sync_overview.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/sync_overview.py)、列表筛选、报表聚合 | 维度分析 |

### 6.3 导入后立即产生的派生字段

`import_products` 内直接调用：
- `classify_product`（`app/services/tag_festival.py`）→ `festival` / `product_type`
- `parse_category_text` → `category` / `sub_category`
- `parse_open_date` → `list_date`
- `parse_small_rank` → `small_rank`

等级 / 生命周期不在本步骤重算，由 `base_analysis`（08:45）统一 `refresh_foundation` 完成。

---

## 7. 异常与兜底

| 场景 | 行为 |
|---|---|
| 服务站返回 `success=false` | 记录 WARN；若允许直连 → `direct_fetch`；否则抛 `RuntimeError` → 任务 failed |
| 服务端不支持 `begin_date/end_date` | 自动改为全量抓取 + 客户端过滤 |
| 单页异常 | 该页跳过（`continue`），继续后续页；最终条数可能少于 total |
| auth-token 被顶号（8003 / -999） | 服务站模式下不会发生；直连模式抛错并在日志体现 |
| 全量模式漏 ASIN | 被判「已删除」，故 `listing_keep_asins` 是人工保护手段 |
| 单条解析异常 | `errors++`，跳过该 ASIN（最多打印 5 条） |

---

## 8. 关联接口 / 数据源

| 关联 | 说明 |
|---|---|
| `product_tags`（07:12） | 读取本次产出的 `msku_id_full.json` 构造 MSKU+店铺绑定关系 |
| `box_quantity`（08:04） | `scripts/merge_product_sources.run_merge` 会再次用产品管理 + listing 合并刷新字段 |
| 表 `product_lists_raw` | 箱规同步时全量覆盖，与本任务同源（`api/product/lists`）但不同接口 |
| 表 `api_raw_responses` | 本任务每页原始响应归档 |
