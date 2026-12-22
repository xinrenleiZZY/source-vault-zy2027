# sales_statistics 销售统计（领星 sales-statistics/report/list）数据同步接口详细解析

> 任务 key：`sales_statistics`　｜　调度标签：📊 销售统计　｜　job_id：`sync_sales_statistics`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py)（`SyncStep("sales_statistics", "📊 销售统计", ...)`）
> 执行入口：[scheduler.py::sync_sales_statistics](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L403-L430)
> 抓取实现：[sync_sales_statistics.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_sales_statistics.py)
> 落库模型：[sales_statistics.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/sales_statistics.py)

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `sales_statistics` |
| label | 📊 销售统计 |
| job_id | `sync_sales_statistics` |
| runner | `app.tasks.scheduler.sync_sales_statistics` |
| 调度 | 每日主任务链 `("main", 80)`（`SYNC_TIME` 默认 07:00 + 80 分钟 = **08:20**，在箱规同步之后） |
| 依赖（depends_on） | 无（可与其他任务并行） |
| 资源锁（resources） | `sales_statistics` |
| 服务站路由 | `ROUTE_SALES_STATISTICS`（`LX_SYNC_STATION_SALES_STATISTICS`） |
| 日志 sync_type | `sales_statistics` |
| 落库表 | `sales_statistics_reports` |
| 每日实际请求区间 | **今年 1 月 1 日 ~ 今天**（`start=f"{today.year}-01-01"`，`end=today`），`queryType=volume`，`groupType=asin` |

任务体逻辑（[scheduler.py:403-430](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L403-L430)）：

```
1. 写 SyncLog(sync_type="sales_statistics", status="running")
2. from scripts.sync_sales_statistics import sync_sales_statistics
3. stats = await _sync(start="今年-01-01", end="今天", query_type="volume", group_type="asin")
4. _finalize(log, stats, total=stats.total, success=stats.total,
            error_keys=("errors",), zero_keys=("total",))
   → stats["total"] == 0 视为异常（年初至今销量不应为 0）
5. 异常 → _record_result(..., "failed")
```

---

## 二、请求接口

| 项目 | 内容 |
|---|---|
| URL | `https://gw.lingxingerp.com/sales-statistics/report/list` |
| Method | `POST` |
| 鉴权 | 走领星 API 服务站 `station_proxy`，登录态服务端注入 |
| 翻页 | `auto_pagination=True`，由服务站自动翻 `page/pageSize`（脚本只构造第 1 页请求体） |
| 服务站路由 | `ROUTE_SALES_STATISTICS`（endpoint=`sales-statistics/report/list`） |
| 环境变量 | `LX_SYNC_STATION_SALES_STATISTICS` → 服务站档案；档案展开 `LX_STATION_<PROFILE>_BASE_URL/_USER_ID/_PASSWORD` |
| 原始归档 | `collect_raw("sales_statistics", resp, ...)`；写库后 `flush_raw()` → `api_raw_responses` |
| 与逐日销量的关系 | 本任务与 `daily_sales`（📈 逐日销量）使用**同一个接口**，区别在 `filterDateType`：本任务 `year`（按年区间汇总），逐日任务 `day`（按日区间） |

---

## 三、请求参数

`_build_payload()` 构造（[sync_sales_statistics.py:43-57](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_sales_statistics.py#L43-L57)）：

| 参数名 | 类型 | 取值（每日任务） | 来源 / 说明 |
|---|---|---|---|
| `queryType` | str | `volume` | 查询指标类型（volume=销量；可传 amount 等） |
| `groupType` | str | `asin` | 分组维度（asin） |
| `filterDateType` | str | `year`（每日任务默认） | 统计粒度：`year`=按年区间；`day`=按日区间（近 30 天实抓） |
| `startDate` | str | `今年-01-01` | 调度层传入 |
| `endDate` | str | `今天` | 调度层传入 |
| `sortField` | str | `total` | 汇总值排序字段 |
| `sortOrder` | str | `desc` | 降序 |
| `page` | int | `1` | 首页；`auto_pagination` 自动递增 |
| `pageSize` | int | `500` | 接口支持最大 500 条/页（`PAGE_SIZE`） |
| `req_time_sequence` | str | `/sales-statistics/report/list$$1` | 领星网页 API 防重放序列号 |

> 请求间隔常量 `REQUEST_INTERVAL = 0.3`（秒）；由于使用服务站 `auto_pagination`，实际翻页节奏由服务站控制。

---

## 四、返回与落库字段

### 4.1 响应结构

```json
{ "success": true, "total": 1234, "data": [ { ...单条ASIN汇总... } ] }
```

`success != true` → `RuntimeError("服务站[销售统计report/list]调用失败: message")`。

### 4.2 单条记录字段映射（`_extract`）

| 接口字段 | 落库字段 | 类型 | 含义 |
|---|---|---|---|
| `asin`（数组） | `asin` | String(20) | 取 `asin[0].asin`；为空则 `skipped_empty` 丢弃 |
| `icon` | `icon` | String(10) | 货币符号 |
| `product_name` | `product_name` | Text | 产品名称 |
| `rel_key` | `rel_key` | Text | 关联键 |
| `currency_code` | `currency_code` | String(10) | 币种 |
| `pic_url` | `pic_url` | Text | 产品图片 URL |
| `ps_id` | `ps_id` | String(30) | ps_id |
| `spu` / `spu_name` | `spu` / `spu_name` | String | SPU 编码 / 名称 |
| `developer` | `developer` | String(100) | 开发人 |
| `seller_principal_usernames` | `seller_principal_usernames` | Text | 负责人用户名（逗号分隔） |
| `store_type` | `store_type` | String(50) | 店铺类型 |
| `total.value` | `total_value` | String(50) | **查询指标汇总（volume 口径为销量）** |
| `total.survey_value` | `total_survey_value` | String(50) | 调研值 |
| `avg_total.value` | `avg_total_value` | String(50) | 均值 |
| `avg_total.survey_value` | `avg_total_survey_value` | String(50) | 均值调研值 |
| `sid` | `sid_json` | Text(JSON) | 店铺 ID 列表 |
| `asin` | `asin_json` | Text(JSON) | ASIN 列表原样 |
| `bid` / `cid` | `bid_json` / `cid_json` | Text(JSON) | 品牌 ID / 类目 ID 列表 |
| `marketplace` | `marketplace_json` | Text(JSON) | 站点列表 |
| `inventory` | `inventory_json` | Text(JSON) | 库存明细 |
| `model` | `model_json` | Text(JSON) | 型号列表 |
| `seller_name` | `seller_name_json` | Text(JSON) | 卖家名称列表 |
| `trend_data` | `trend_data_json` | Text(JSON) | 趋势数据（年度/月度） |
| `category_text` | `category_text_json` | Text(JSON) | 类目列表 |
| `product_brand_text` | `product_brand_text_json` | Text(JSON) | 品牌列表 |
| `parent_asin` | `parent_asin_json` | Text(JSON) | 父 ASIN 列表 |
| `local_name` | `local_name_json` | Text(JSON) | 内部品名列表 |
| `local_sku` | `local_sku_json` | Text(JSON) | 本地 SKU 列表 |
| `principal_name` | `principal_name_json` | Text(JSON) | 负责人列表 |
| `local_info` | `local_info_json` | Text(JSON) | local_info |
| `global_tags` | `global_tags_json` | Text(JSON) | 全局标签列表 |
| `sid_mskus` | `sid_mskus_json` | Text(JSON) | 店铺 MSKU 列表 |
| `seller_skus` | `seller_skus_json` | Text(JSON) | 卖家 SKU 列表 |
| `seller_info` | `seller_info_json` | Text(JSON) | 卖家信息 |
| `fnsku` | `fnsku_json` | Text(JSON) | FNSKU 列表 |
| `attribute` | `attribute_json` | Text(JSON) | 商品属性 |
| 整条原始记录 | `raw_data` | Text(JSON) | 原始响应兜底，保证不丢字段 |
| — | `stat_start_date` / `stat_end_date` | String(10) | 本次请求的统计区间 |
| — | `query_type` / `group_type` | String(20) | 本次请求的指标/分组 |
| — | `fetch_date` | Date | 抓取日期（`date.today()`） |

> 嵌套/数组字段统一 `json.dumps(..., ensure_ascii=False, default=str)` 存 JSON 字符串；`total_value` 等数值以字符串落库，读取时 `int(float(v))`。

---

## 五、数据加工与幂等策略

### 5.1 抓取

- 单次 `station_proxy(auto_pagination=True)` 拉全量，脚本内不手工翻页；
- `asyncio.to_thread(fetch_all, ...)` 在工作线程执行同步 HTTP，避免阻塞事件循环。

### 5.2 ASIN 去重

同一 ASIN 可能挂在多个 `sid / seller_sku` 组合下重复返回：

```python
best = {}
for rec in records:
    prev = best.get(rec["asin"])
    if prev is None or int(float(rec["total_value"] or 0)) > int(float(prev["total_value"] or 0)):
        best[rec["asin"]] = rec
records = list(best.values())
```

口径：**同一 ASIN 保留 `total_value` 最大的记录**。

### 5.3 幂等（先删后写）

```python
DELETE FROM sales_statistics_reports
WHERE stat_start_date = :start AND stat_end_date = :end
```

再逐条 `session.add` 全量写入。同一统计区间重复执行结果一致，不会产生重复行；表上另有唯一约束 `uq_sales_stat_asin_range (asin, stat_start_date, stat_end_date)` 兜底。

### 5.4 失败判定

| 情况 | 处理 |
|---|---|
| 抓取异常 | `stats["errors"]` 记录原因并返回（不抛到调度层），`_finalize` 的 `error_keys=("errors",)` 会把任务判为 failed |
| `total == 0` | `zero_keys=("total",)` → 视为异常（年初至今销量不应为 0） |
| 单条 `asin` 为空 | 计入 `skipped_empty`，跳过该条 |

---

## 六、系统内使用位置

### 6.1 AI 评估：去年近 30 天销量

[ai_eval.py::_fetch_last_year_30d](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L173-L217)：

1. 先按 `(asin, stat_start_date, stat_end_date)` 精确读 `sales_statistics_reports` 缓存；
2. 命中且 `total_value` 非空 → `int(float(total_value))` 作为「去年近 30 天销量」返回；
3. 该窗口若已有任意记录（说明已同步过）但本 ASIN 无记录 → 直接返回 `None`（去年该窗口无销量），不重复抓取；
4. 完全无缓存 → 调用 `sync_sales_statistics(..., filter_date_type="day")` **按日区间实抓并幂等落库**，再读一次；
5. 抓取失败 → `logger.warning` 并返回 `None`。

该值进入 AI 评估上下文，用于判断新品/老品的同比表现。

### 6.2 其他登记与展示

| 位置 | 用途 |
|---|---|
| [data_source_scan.py:26](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L26) | 数据源清单：`sales_statistics_reports → 领星(sales-statistics) / 网页API按日区间实抓(近30天/去年近30天) / 每日 / 销量` |
| [sync_overview.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/sync_overview.py) | 同步总览 `sales_statistics → 销售统计` |
| `base_analysis` 任务 | `depends_on` 中显式依赖 `sales_statistics`，基础数据分析在本任务完成后才启动 |

---

## 七、异常与兜底

| 场景 | 处理 |
|---|---|
| 服务站不可用 | `station_proxy` 内部回退本地 `LX_AUTH_TOKEN` 直连；失败抛异常 |
| `success != true` | `RuntimeError`，`stats["errors"]` 记录，任务 failed |
| 接口 `total=0` | 视为异常（调度层 `zero_keys`），任务 failed 提示排查 |
| 单条无 ASIN | 跳过（`skipped_empty`） |
| 抓取部分失败 | `main_cli` 打印「部分失败」，调度层据此判 failed |
| 去年窗口无该 ASIN | 返回 `None`，不视为错误；AI 评估按缺失处理 |
| 重复执行 | 先删同区间再插入 + 唯一约束，幂等 |

---

## 八、关联接口 / 数据源

| 关联对象 | 关系 |
|---|---|
| `daily_sales`（📈 逐日销量） | 同一接口 `sales-statistics/report/list`，`filterDateType=day`，落 `sales_daily_stats`（逐日） |
| `ROUTE_SALES_STATISTICS` | 服务站路由，endpoint `sales-statistics/report/list` |
| `sales_statistics_reports` | 本任务唯一落库表；被 `ai_eval` 读取、被 `data_source_scan` 登记 |
| `api_raw_responses` | 原始响应归档（`collect_raw` / `flush_raw`） |
| `base_analysis`（🧪 基础数据分析） | 下游依赖任务 |
