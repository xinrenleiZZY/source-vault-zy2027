# box_quantity 箱规同步（领星 product/lists）数据同步接口详细解析

> 任务 key：`box_quantity`　｜　调度标签：📦 箱规同步　｜　job_id：`sync_box_quantity`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L123-L128)
> 执行入口：[sync_tasks.py::sync_box_quantity](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_tasks.py#L297-L337)
> 抓取实现：[lingxing_box_qty_scraper.py](file:///e:/ZY2026/yy021-自动补货决策系统/scraper/lingxing_box_qty_scraper.py)

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `box_quantity` |
| label | 📦 箱规同步 |
| 说明 | 同步箱规数据 |
| job_id | `sync_box_quantity` |
| runner | `sync_tasks.sync_box_quantity` |
| 调度 | 每日主任务链 `("main", 64)`，即主任务启动后第 64 分钟（主任务 `SYNC_TIME` 默认 07:00 → 约 **08:04**） |
| 依赖（depends_on） | `product`（产品同步必须先完成，否则 `msku → ASIN` 映射文件不存在） |
| 资源锁（resources） | `products.base`、`products.box_quantity` |
| 服务站路由 | `ROUTE_BOX_QUANTITY`（`LX_SYNC_STATION_BOX_QUANTITY`） |
| 日志 sync_type | `box_quantity` |
| 核心产物 | `products.box_quantity`（单箱数量）、`products.length_cm/width_cm/height_cm/weight_kg`（包装尺寸与单件毛重）、`product_lists_raw`（原始宽表） |

任务链路（`sync_box_quantity` 内部顺序）：

```
1. scraper.lingxing_box_qty_scraper.run_sync()
   ├─ asyncio.to_thread(scrape_all)       抓取 product/lists 全量 → p_id/box_qty_raw.jsonl → 清洗出 box_qty_full.json / package_specs_full.json
   ├─ store_raw_to_db(items)              原始全量覆盖写入 product_lists_raw
   └─ import_to_db()                      box_qty_full.json → products.box_quantity（只更新 >0）
                                        + sync_missing_specs_by_product_name 按品名补尺寸/重量
2. scripts.merge_product_sources.run_merge()   产品管理(ERP) + 产品列表(listing) 合并最全字段
3. sync_missing_specs_by_product_name(session) 再补一次成本表尺寸/重量
4. 统计 products.box_quantity 非空条数 → 写 SyncLog 终态
```

> 并发约定：抓取与文件清洗走工作线程（`asyncio.to_thread`），所有数据库写入回到主事件循环执行，避免跨 loop 连接池冲突（`_async_store_raw` / `_async_import` 注释明确说明不能在工作线程 `asyncio.run`）。

---

## 二、请求接口

| 项目 | 内容 |
|---|---|
| URL | `https://huizhixin.lingxing.com/api/product/lists` |
| Method | `POST` |
| 鉴权 | 领星 API 服务站 `station_proxy`，登录态由服务端注入；服务站不可用时由 `app/services/lx_station.py` 内部回退本地 `LX_AUTH_TOKEN` 直连 |
| 服务站路由 | `station_route=ROUTE_BOX_QUANTITY`（`app/services/station_registry.py` 第 80-81 行，endpoint=`api/product/lists`） |
| 环境变量 | `LX_SYNC_STATION_BOX_QUANTITY` 指向服务站档案键（如 `P1`）；档案键展开为 `LX_STATION_<PROFILE>_BASE_URL / _USER_ID / _PASSWORD / _TIMEOUT / _MAX_CONCURRENCY` |
| 返回结构 | `{"success": true, "total": N, "data": [ {...}, ... ]}`；失败抛 `RuntimeError`（截断 300 字符） |
| 原始归档 | 每次请求调用 `raw_store.collect_raw("product_lists", resp, url, method="POST", params=payload)`，`flush_raw()` 后写入 `api_raw_responses` |

### 接口硬约束（代码注释明确记录的坑）

1. **payload 不能带多余空字段**：`search_field` / `status` 等一旦带上空值，服务端返回 `total=0`。所以只允许 `offset` + `length` 两个键。
2. **分页只能用 `offset` / `length`**：`page` / `page_size` 会被服务端忽略，导致重复返回第一页。
3. **只在服务站不可用时才回退直连**：本地直连依赖 `LX_AUTH_TOKEN`，无 token 时明确报错，不使用硬编码 token。

---

## 三、请求参数

| 参数名 | 类型 | 取值 | 来源 / 说明 |
|---|---|---|---|
| `offset` | int | `0, 500, 1000, ...` | 首页偏移 0；之后 `p * per_page`，`per_page` 取首屏实际返回条数（默认 500） |
| `length` | int | `500` | 单页条数，`fetch_page(offset, length=500)` 默认值 |

分页控制逻辑（`scrape_all`）：

- 首屏 `fetch_page(0)` 得到 `total` 与实际条数 `per_page`；
- `total_pages = ceil(total / per_page)`；
- 逐页请求，页间隔 `time.sleep(0.3)` 限速；
- 单页异常只记录日志并跳过（`logger.error(f"offset={offset} 异常: {e}, 跳过")`），不中断整体抓取。

---

## 四、返回字段与落库字段

### 4.1 使用到的接口字段

| 接口字段 | 类型 | 含义 | 落库去向 |
|---|---|---|---|
| `sku` | str | ERP SKU（产品管理编码） | 用于 `msku → ASIN` 映射（含归一化匹配），不直接落 products |
| `product_name` | str | ERP 品名 | `product_lists_raw.product_name`；`merge_product_sources` 合并为 `products.product_name` |
| `category_name` | str | ERP 分类路径（如 `YPS\K8-塑料类`） | `merge_product_sources.parse_erp_category` → `products.category`（取最后一段并去编号前缀） |
| `status` | int | 1=在售，0=停售 | `product_lists_raw.status`；`sync_missing_specs_by_product_name` 只取 `status == 1` |
| `status_text` | str | 状态文本（在售/停售） | 原始宽表；合并排序用（在售优先） |
| `cg_box_pcs` | int | 单箱数量（装箱数） | `products.box_quantity`（仅 >0 时写入） |
| `cg_package_length` | num | 包装长（cm） | 清洗后 `package_specs_full.json` → 按品名匹配 `products.length_cm` |
| `cg_package_width` | num | 包装宽（cm） | 同上 → `products.width_cm` |
| `cg_package_height` | num | 包装高（cm） | 同上 → `products.height_cm` |
| `cg_product_gross_weight` | num | 单件毛重（g） | `weight_kg = gross_g / 1000` → `products.weight_kg` |
| `cg_box_weight` | num | 整箱重（kg） | 单件毛重缺失时兜底：`weight_kg = cg_box_weight / cg_box_pcs` |
| `is_combo` | int | 是否组合品（1=是） | 组合品用 `sonProducts[0].sku` 反查 ASIN |
| `sonProducts` | list | 组合品子件列表（含 `sku`） | 组合品 ASIN 兜底匹配 |
| `brand_name` | str | 品牌 | `merge_product_sources` → `products.brand` |
| `supplier_name` | str | 供应商 | `merge_product_sources` → `products.supplier_name` |
| `cg_price` | num | 采购价 | `merge_product_sources` 先写入 `products.cost_price`；随后由物流实时库 `costs/by-product` 按完整品名匹配的“采购总成本”优先覆盖，无匹配时保留此值 |
| `product_developer` | str | 产品开发 | `merge_product_sources` → `products.product_developer` |
| `product_creator_realname` | str | 产品创建人 | `merge_product_sources` → `products.product_creator_realname` |
| 其余全部字段 | 任意 | 接口原样返回 | 原样写入 `product_lists_raw` 宽表（字段名与接口一致，不清洗） |

### 4.2 落库表

| 表 | 写入方式 | 说明 |
|---|---|---|
| `product_lists_raw` | **全量覆盖**：先 `DELETE FROM product_lists_raw`，再 `add_all` 当前全量 | 原始宽表，仅保留最新一份；整型/数值列按模型列类型统一转换（`_raw_int` / `_raw_num`），dict/list 存 JSONB |
| `products.box_quantity` | 逐 ASIN `UPDATE ... SET box_quantity = :n WHERE asin = :asin`，**只写 `box_pcs > 0`** | `cg_box_pcs=0` 属正常（ERP 未填写），不覆盖已有值 |
| `products.length_cm / width_cm / height_cm / weight_kg` | `sync_missing_specs_by_product_name` 批量补 | 仅当产品当前尺寸不完整 / 重量 ≤0 时写入，已有值不覆盖 |
| `products.product_name / category / brand / supplier_name / cost_price / product_developer / product_creator_realname / listing_title / msku / shop / marketplace / fnsku / category_id / price` | `merge_product_sources.run_merge` 批量 `UPDATE`（不存在则 `INSERT`） | 维护字段白名单排除：`product_level / life_cycle / product_type / calc_frequency / lead_time / min_order_qty / list_date / profit_rate` |

### 4.3 文件产物（`p_id/` 目录）

| 文件 | 内容 |
|---|---|
| `box_qty_raw.jsonl` | 接口全量原始记录，一行一条 JSON |
| `box_qty_full.json` | `{ASIN: cg_box_pcs}`，同 ASIN 多条时保留首个非 0 值 |
| `package_specs_full.json` | `{ASIN: {length_cm, width_cm, height_cm, weight_kg}}` |
| `msku_id_full.json`（读） | `msku → ASIN` 映射，由 product 任务产出 |

---

## 五、数据加工与幂等策略

### 5.1 SKU → ASIN 映射（`clean_box_qty`）

1. 精确匹配：`msku_map.get(sku)`。
2. 归一化匹配（ERP SKU 与 listing MSKU 命名常不一致，如 `leavesset` vs `leaves set`）：
   - 小写 → 去掉前缀 `yps` / `sku` → 去掉所有非 `[a-z0-9]` → 去掉结尾数字；
   - 用归一化后的 SKU 建 `norm_map`（`setdefault`，先到先得）。
3. 组合品兜底：`is_combo == 1` 且精确/归一化都未命中时，取 `sonProducts[0].sku` 再查 `msku_map`。
4. 仍未命中 → 丢弃该条（不写箱规）。

### 5.2 箱规取值

- 同 ASIN 多条记录：若已存在值为 0 且新值 >0，则替换；否则保留首个。
- 写库阶段再次过滤 `box_pcs <= 0`，避免 0 覆盖已有箱规。

### 5.3 尺寸/重量

- 尺寸：`cg_package_length/width/height`，单位 cm。
- 单件毛重：`cg_product_gross_weight`（g）÷1000 → kg，保留 4 位。
- 毛重缺失且箱规 >0：`cg_box_weight(kg) / cg_box_pcs`。
- `package_specs_full.json` 中同 ASIN 只保留首个有值的记录。

### 5.4 按品名补尺寸/重量（`product_spec_sync.py`）

- 只用 `product_lists_raw.status == 1`（在售）的行；
- 品名规范化：NFKC + 小写 + 只保留中文/字母/数字（`normalize_product_name`）；
- 同一规范化品名出现 **多个不同尺寸或多个不同重量** → 判为 `ambiguous`，跳过（避免变体误配）；
- 唯一值才写入；`products` 尺寸已完整则不覆盖，`weight_kg > 0` 则不覆盖；
- 返回统计：`products / name_matched / dims_updated / weight_updated / ambiguous / unresolved`，写入 `SyncLog.result.spec_matching`。

### 5.5 幂等性

| 环节 | 幂等策略 |
|---|---|
| 原始宽表 | 每次全量 `DELETE` + 重插，永远只保留最新一份快照 |
| `products.box_quantity` | 只更新 >0 值；同值重复更新无副作用 |
| 尺寸/重量 | 已有完整值不覆盖，天然幂等 |
| `merge_product_sources` | 按 ASIN `UPDATE`（不存在才 `INSERT`），可重复执行 |

---

## 六、系统内使用位置

### 6.1 `products.box_quantity` 消费点

| 位置 | 用途 |
|---|---|
| [calc/suggest.py:419-426](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/suggest.py#L419-L426) | 建议采购量向上取整至整箱倍数：`ceil(suggested / box_qty) * box_qty`，再与 `min_order_qty` 取大 |
| [calc/suggest.py:451](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/suggest.py#L451) | v2 建议量计算同样按箱规取整 |
| [calc/suggest.py:502](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/suggest.py#L502) | 节日/长期策略分支的建议量按箱规取整 |
| [calc/score.py:318](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L318) | 评分明细输出「箱规」字段 |
| [calc/score.py:350](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L350) | `_plan_batches` 批次规划：节日品 `suggested_qty > box_qty*2` 才拆两批；每批数量按箱规对齐 |
| [calc/flow.py:413-423](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L413-L423) | 成本表三渠道盈利汇总时，把 `box_quantity` 传入 `new_product_policy.calc_cost_table` |
| [calc/flow.py:1299-1300](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1299-L1300) | 特例加订：首月预测按 `round_to_box` 取整 |
| [calc/flow.py:1450](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1450) | 规则建议量分支按箱规取整 |
| [calc/flow.py:1700-1701](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1700-L1701) | 规则量为 0 时用 AI 建议量兜底，按箱规取整 |
| [calc/flow.py:1714-1716](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1714-L1716) | 规则量/AI 量都为 0 → 用未来 1 个月需求兜底，按箱规取整 |
| [new_product_policy.py:779](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/new_product_policy.py#L779) | 新品策略建议量 `round_to_box(suggested_qty, box_quantity)` |
| [new_product_policy.py:1300-1304](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/new_product_policy.py#L1300-L1304) | `round_to_box()` 实现：`ceil(qty / box_qty) * box_qty`，`box_qty <= 0` 时原样返回 |

### 6.2 `products.length_cm / width_cm / height_cm / weight_kg` 消费点

| 位置 | 用途 |
|---|---|
| 成本表 | 领星单件毛重、物流成本表、领星箱重折算、体积重四源取最大值计算头程运费；显示毛重按业务优先级选择 |
| [ai_eval.py:455](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L455) | AI 评估提示词输出「单箱数量」 |
| [analysis.py:188](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/analysis.py#L188) | 分析接口返回 `box_qty` |
| [products.py:69](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/products.py#L69) | 产品管理字段中文名映射「单箱数量」 |

### 6.3 下游任务

`base_analysis`（🧪 基础数据分析）在 `depends_on` 中显式依赖 `box_quantity`，箱规任务未完成时基础分析会被阻塞（见 [sync_sequence.py:182](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L182)）。

---

## 七、异常与兜底

| 异常场景 | 处理 |
|---|---|
| 服务站不可用 | `station_proxy` 内部回退本地 `LX_AUTH_TOKEN` 直连；无 token 明确报错 |
| 接口 `success=false` | `RuntimeError("领星数据通道[product/lists]调用失败: ...")`，任务置 `failed` 并写 `SyncLog.error_message` |
| 单页抓取异常 | 记录日志并跳过该页，继续后续页（会导致该页产品箱规缺失，但不清空已有值） |
| `msku_id_full.json` 缺失 | `load_msku_map` 报错返回空字典，`clean_box_qty` 直接 return（不生成箱规文件，不写库） |
| `cg_box_pcs=0` | 视为正常（ERP 未填写），只在 `>0` 时更新 `products.box_quantity` |
| 品名匹配歧义 | `ambiguous` 计数并跳过，不写入尺寸/重量 |
| 原始宽表写入 | 全量覆盖；若本次抓取部分页失败，宽表会缺该页数据（但 products 已写入的箱规不会被清空） |
| 并发写库 | 抓取/清洗在工作线程，写库回主事件循环，避免跨 loop 连接池冲突 |

失败终态：`_record_result(log, session, "failed", error=e)`，同步总览按 `box_quantity` → 「箱规同步」展示（`sync_overview.py:27`、`account_notifications.py:42`）。

---

## 八、关联接口 / 数据源

| 关联对象 | 关系 |
|---|---|
| `product`（📦 产品同步） | 上游依赖：产出 `msku_id_full.json`（msku→ASIN）与 `products` 基础档案，本任务才能把箱规落到 ASIN |
| `ROUTE_BOX_QUANTITY` 服务站路由 | `api/product/lists`；与 `purchase_orders`（orderListsV2）、`box_quantity` 共用领星网页 API 通道 |
| `product_lists_raw` | 本任务独有的原始宽表，同时被 `product_spec_sync` 按品名补尺寸/重量复用 |
| `scripts/merge_product_sources.py` | 用 `p_id/box_qty_raw.jsonl`（ERP 产品管理）+ `p_id/msku_id_clean_full.json`（listing）合并产品最全字段 |
| `data_source_scan.py:60` | 数据源清单登记：`("products", "box_quantity") → ("领星(箱规)", "网页API每日抓取", "每日", "产品")` |
| `api_raw_responses` | 每次 `product/lists` 请求的原始响应归档（`collect_raw` / `flush_raw`） |
