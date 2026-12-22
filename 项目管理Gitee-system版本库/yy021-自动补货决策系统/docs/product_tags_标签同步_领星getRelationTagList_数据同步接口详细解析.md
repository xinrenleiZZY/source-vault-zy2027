# product_tags · 标签同步 · 领星 getRelationTagList · 数据同步接口详细解析

---

## 1. 任务概览

| 项 | 内容 |
|---|---|
| key | `product_tags` |
| label | 🏷️ 标签同步 |
| 任务名 / job_id | 同步产品标签 / `sync_product_tags` |
| runner | `app/tasks/sync_tasks.py::sync_product_tags` |
| 调度 | `("main", 12)` → 每日 07:12（`SYNC_TIME`+12 分钟） |
| 依赖 | `product`（必须读到本次最新的 `p_id/msku_id_full.json`） |
| 资源锁 | `products.tags` |
| 服务站路由 | `ROUTE_PRODUCT_TAGS = "product_tags"` |
| 日志 sync_type | `product_tags` |
| 口径说明 | 按最新 MSKU+店铺全量请求标签 → 写回 `products.tags` 并重算 `festival/product_type`；任一批次失败则不覆盖正式缓存 |

### 1.1 执行链路

```
sync_tasks.sync_product_tags()
  ├─ asyncio.to_thread(scraper.lingxing_tag_scraper.scrape_all_tags)
  │     ├─ read_all_products()             # 读 msku_id_full.json，ASIN→[msku,store_id]
  │     ├─ 分批(50) POST getRelationTagList → msku_tags_raw.jsonl.tmp
  │     ├─ 全部批次成功 → os.replace 为 msku_tags_raw.jsonl
  │     └─ clean_tags()                    # (sid,msku)→ASIN，标签并集 → tags_full.json
  └─ scripts.import_lingxing_data.apply_product_tags()
        └─ 只更新 products.tags / festival / product_type
```

---

## 2. 请求接口

| 项 | 内容 |
|---|---|
| Method | `POST` |
| URL | `https://gw.lingxingerp.com/global-tag/global/tag/relation/getRelationTagList` |
| 封装 | `station_proxy(url, body, station_route=ROUTE_PRODUCT_TAGS)` |
| 鉴权 | 服务站注入登录态；失败且允许直连 → `direct_fetch(..., auto_pagination=False)`（本地 `LX_AUTH_TOKEN`） |
| 服务站档案 | 路由 `product_tags` → 环境变量 `LX_SYNC_STATION_PRODUCT_TAGS` → 档案 `LX_STATION_<PROFILE>_BASE_URL/USER_ID/PASSWORD` |
| 批量 | `BATCH_SIZE = 50`，批间 `sleep(0.3)` |
| 原始响应 | 每批 `collect_raw("getRelationTagList", ...)` → `api_raw_responses` |

---

## 3. 请求参数

| 参数名 | 类型 | 取值 | 来源 |
|---|---|---|---|
| `bindDetail` | array | `[{"sid": store_id, "relationId": msku}, ...]` | 由 `msku_id_full.json` 中每行的 `store_id` + `msku` 构成，每批最多 50 组 |

### 3.1 参与请求的产品筛选（`read_all_products`）

| 规则 | 说明 |
|---|---|
| 必填 | `msku`、`asin`、`store_id` 三者齐全 |
| 状态过滤 | `status_text ∈ {"在售","停售"}` 或 `status ∈ {1,0}`；剔除 `2=已删除` |
| 去重 | 按 `(msku, store_id)` 去重；同一 ASIN 的全部 MSKU 取并集 |

---

## 4. 返回字段与落库

### 4.1 响应结构

```
{ "data": [ {"relationId": "<msku>", "sid": <store_id>, "sku": "...", "tagInfos": [ {...}, ... ]}, ... ] }
```

### 4.2 标签项字段（`tagInfos[]`）

| 字段 | 用途 |
|---|---|
| `globalTagId` | 标签唯一键，同一 ASIN 多 MSKU 合并时去重首选键 |
| `tagName` | 标签名（`globalTagId` 缺失时作去重键；最终写库内容） |

### 4.3 文件产物

| 文件 | 内容 |
|---|---|
| `p_id/msku_tags_raw.jsonl` | 每行 `{"products": [{sid,relationId}], "data": [...], "error"?}` |
| `p_id/tags_full.json` | `{ASIN: [tagInfo, ...]}`，按 `globalTagId`/`tagName` 去重并集 |

### 4.4 落库表：`products`

| 字段 | 取值 |
|---|---|
| `tags` | `json.dumps([tagName, ...], ensure_ascii=False)`；同 ASIN 多 MSKU 取并集 |
| `festival` | `tag_festival.classify_product(...)` 推出（具体节日优先，其次季节类） |
| `product_type` | 命中 `product_type_long_tags` → 「长期产品」；命中节日/季节标签 → 「节日产品」；否则「长期产品」 |

> `apply_product_tags` 只做三列比对更新；标签缓存为空时直接抛 `RuntimeError`，拒绝清空全库 `products.tags`。

### 4.5 匹配规则

1. 优先 `(str(sid), relationId)` → ASIN（`bind_to_asin`），避免跨店铺同 MSKU 串号；
2. 响应缺 `sid` 时回退 `msku → ASIN`（`msku_to_asin`，兼容个别代理响应）；
3. 同一 ASIN 的多个 MSKU 标签按 `globalTagId`（fallback `tagName`）去重合并。

---

## 5. 数据加工与幂等

1. **临时文件 + 原子替换**：原始 JSONL 写 `.tmp`，全部批次成功才 `os.replace`；任一批失败 → 删除 tmp 并抛错，正式缓存不被覆盖。
2. **清洗原子替换**：`tags_full.json` 同样 `.tmp → os.replace`。
3. **重试语义**：失败批次会记录 `error` 行，但只要有一批失败即整体失败（避免生成缺标签的缓存）。
4. **Token 过期**：命中 `8003` / `鉴权` / `token` 时记录 ERROR 并写入空 data + error，仍计入失败。
5. **写库幂等**：只更新有变化的行（三列 tuple 比对），重复执行无副作用。

---

## 6. 系统内使用位置（详细）

| 落库字段 | 使用位置 | 用途 |
|---|---|---|
| `products.tags` | [assign_festival_from_tags.py:37](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/assign_festival_from_tags.py#L37)（读 tags 推节日/类型）、[products.py:633](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/products.py#L633)（列表标签筛选）、[sync_overview.py:91-98](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/sync_overview.py#L91-L98)（同步总览「标签已同步」计数）、[import_lingxing_data.py:185-188](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/import_lingxing_data.py#L185-L188)（三列比对后写回） | 标签展示与筛选；派生节日/产品类型 |
| `products.festival` | [foundation.py:42-51](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/foundation.py#L42-L51)（`resolve_festival` → `lifecycle_by_festival`）、[festival_lifecycle.py:247](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/festival_lifecycle.py#L247)、[festival_lifecycle.py:261](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/festival_lifecycle.py#L261) | 决定生命周期阶段区间（节日产品的热卖期/备货期等） |
| `products.product_type` | [foundation.py:35-40](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/foundation.py#L35-L40)（`=="长期产品" → life_cycle="热卖期"`）、[products.py:453](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/products.py#L453)（产品类型筛选）、[ai_eval.py:444](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L444)（AI 评估上下文） | 长期品与节日品走不同生命周期/排期逻辑 |
| `products.listing_title`（非本任务写，但同表） | [semantic_classify.py:71-104](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/semantic_classify.py#L71-L104)（AI 装饰/非装饰判定） | 决定缓存天数（装饰品 14 天 / 非装饰品 3 天），见 [semantic_classify.py:37-39](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/semantic_classify.py#L37-L39) |
| `products.category` / `product_name`（非本任务写，但同表） | [category_semantic.py:138-161](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/category_semantic.py#L138-L161)（纸质印刷类二级分类，命中写 `sub_category='纸灯笼'`） | 影响大货工期（`resolve_lead_time` 命中 `category_leadtimes`） |

### 6.1 在派生计算中的具体位置

- [foundation.py:18](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/foundation.py#L18) `refresh_foundation` 第 2 步：[assign_festival_from_tags.py:22](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/assign_festival_from_tags.py#L22) `run_assign_festival` 直接用 `products.tags` 回填节日与产品类型，内部调 [tag_festival.py:144](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/tag_festival.py#L144) `classify_product`（五级优先级：具体节日 > 季节类 > 长期标签 > 默认）。
- [foundation.py:33-51](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/foundation.py#L33-L51) 第 3 步：`product_type == "长期产品"` → `life_cycle = "热卖期"`；否则 `resolve_festival` + `lifecycle_by_festival`，无阶段区间 → 「下降期」。
- [calc/schedule.py:54](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/schedule.py#L54) `get_product_level` 与 [calc/schedule.py:61](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/schedule.py#L61) `get_calculation_frequency_days`：按等级/频率决定计算排期，间接依赖本任务回填的 `product_level`（由 `base_analysis` 用节日/类型信息推导）。

### 6.2 与产品同步的关系

- 产品同步（07:00）内也会用 **上一轮** `tags_full.json` 预填 `tags/festival/product_type`；
- 标签同步（07:12）用 **本次最新标签** 覆盖并重算 → 两者结果通常一致，若标签变更则以本任务为准。

---

## 7. 异常与兜底

| 场景 | 行为 |
|---|---|
| `msku_id_full.json` 不存在 / 无可请求产品 | `RuntimeError("标签同步失败：没有可请求的产品/MSKU")` |
| 任一批次失败 | 删除 tmp，抛错，日志 failed，正式缓存保持旧值 |
| `tags_full.json` 为空 | `apply_product_tags` 抛错，拒绝清空 `products.tags` |
| 服务站失败 | 允许直连则 `direct_fetch`，否则抛错 |
| 响应 `data` 非 list | `ValueError("服务站 data 类型异常")` |

---

## 8. 关联接口 / 数据源

| 关联 | 说明 |
|---|---|
| `product`（07:00） | 上游：提供 `msku_id_full.json` |
| `base_analysis`（08:45） | 下游：`refresh_foundation` 用 `tags/festival/product_type` 重算等级/生命周期 |
| 表 `api_raw_responses` | 每批原始响应归档 |
