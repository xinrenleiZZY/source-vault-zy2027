# profit_report 经营利润报表（领星 `bd/profit/report/report/asin/list`）数据同步接口详细解析

> 任务 key：`profit_report`　｜　调度标签：💹 经营利润报表　｜　job_id：`sync_profit_report`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L143-L148)
> 执行入口：[scheduler.py::sync_profit_report](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L466-L506)
> 抓取实现：[sync_profit_report.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py)
> 落库位置：`profit_report_stats`（明细快照）+ `products.profit_rate`（档案回填）
> 模型定义：[profit_report_stat.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/profit_report_stat.py#L21-L40)
> 服务站路由：[station_registry.py::ROUTE_PROFIT_REPORT](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/station_registry.py#L36-L36)

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `profit_report` |
| label | 💹 经营利润报表 |
| name（调度任务名） | 经营利润报表→profit_rate(每日,主) |
| job_id | `sync_profit_report` |
| runner | `app.tasks.scheduler.sync_profit_report`（协程函数，可被 APScheduler 识别） |
| 调度 | 固定时刻 `("fixed", 8, 28)` → **每日 08:28** |
| 依赖（depends_on） | `("product",)` —— 产品档案先落库，才有 ASIN 可回填 |
| 资源锁（resources） | `("products.profit",)` —— 独占 `products.profit_rate` 写入 |
| 服务站路由 | `ROUTE_PROFIT_REPORT`（= `profit_report`） |
| 环境变量 | `LX_SYNC_STATION_PROFIT_REPORT` 指定服务站档案；档案本体为 `LX_STATION_<PROFILE>_BASE_URL / _USER_ID / _PASSWORD / _ACCOUNT / _TIMEOUT / _MAX_CONCURRENCY` |
| 日志 sync_type | `profit_report`（`SyncLog(sync_type="profit_report", status="running")`，level 默认 `task`） |
| 落库表 | ① `profit_report_stats`（按 ASIN + 截止日）② `products.profit_rate`（回填覆盖） |
| 原始响应归档 | `api_raw_responses`，`source="profit_report"` |
| 是否进「一键全量同步」 | 是（`schedule` 非空即进 `full_sync_steps()`） |
| 手动入口 | 同步中心「💹 经营利润报表」按钮；`sync_logs.sync_type = profit_report` |

任务体执行顺序（[scheduler.py:466-506](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L466-L506)）：

```
1. 写 SyncLog(sync_type="profit_report", status="running")
2. today = date.today()
3. stats = await sync_profit_window(today, days=PROFIT_WINDOW_DAYS(=30), dry_run=False)
     → 抓取「今天-30天 ~ 今天」全部 ASIN 汇总，按 stat_date=今天 先删后写 profit_report_stats
4. written = stats["written"]
5. 仅当 stats 无 errors 且 written > 0：
        bf = await backfill_products_profit_rate(today)
   否则：
        bf = {"skipped": True, "reason": "profit_report 未成功写入，保留原 profit_rate"}
6. _finalize(log, session, stats,
            total=written,
            success=bf["updated"],
            error_keys=("errors",), zero_keys=("written",))
7. 任意异常 → _record_result(log, session, "failed", error=e)
```

终态判定遵循 [scheduler.py::_classify_sync_result](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L66-L100)：

- `errors` 非空且 `written > 0` → `partial`；`errors` 非空且 `written == 0` → `failed`
- 无错误但 `written == 0` → `partial`（提示"关键产物为 0，疑似上游抓取失败或未落库"）
- 其余 → `success`

> 注意：日志里的 `success_count` 记的是 **回填到 `products.profit_rate` 的条数**（`bf["updated"]`），
> 不是报表行数；报表行数在 `total_count`。两者口径不同，排查时不要混看。

---

## 二、请求接口

### 2.1 接口基本信息

| 项目 | 内容 |
|---|---|
| URL | `https://gw.lingxingerp.com/bd/profit/report/report/asin/list` |
| 代码常量 | `API_URL`（[sync_profit_report.py:44](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L44-L44)） |
| Method | `POST`（JSON body） |
| 通道 | `app.services.lx_station.station_proxy(...)`，**首选领星 API 服务站**，本地 `auth-token` 直连兜底 |
| 分页方式 | `auto_pagination=True` —— 服务站按 `offset/length` 自动翻页并合并 `data`，一次调用返回全量 |
| 业务路由 | `station_route=ROUTE_PROFIT_REPORT`，用于选择服务站档案 |
| 路由注册 | `StationRoute(ROUTE_PROFIT_REPORT, "LX_SYNC_STATION_PROFIT_REPORT", "经营利润报表", "bd/profit/report/report/asin/list")`（[station_registry.py:84-85](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/station_registry.py#L84-L85)） |
| 鉴权 | 服务站模式：客户端只带服务站的 `X-User-Id` / `X-User-Token`，领星登录态由服务站服务端注入；直连兜底：`LX_AUTH_TOKEN` + `x-ak-*` 头 |
| 单页步长 | `PAGE_SIZE = 100`（作为 `length`，同时是 `auto_pagination` 翻页步长） |
| 序号起点 | `SEQ_START = 1`（`req_time_sequence` 后缀） |
| 默认公司 | `DEFAULT_MIDS = [1]` |
| 默认店铺 | `DEFAULT_SIDS = []`（空 = 不按店铺过滤） |
| 原始归档 | `collect_raw("profit_report", resp, url=API_URL, method="POST", params=payload)`（[sync_profit_report.py:98](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L98-L98)） |

### 2.2 服务站配置（环境变量）

| 环境变量 | 作用 |
|---|---|
| `LX_SYNC_STATION_PROFIT_REPORT` | 选择本接口使用哪个服务站档案（例如 `P3`）；不配则落到默认档案 |
| `LX_STATION_<PROFILE>_BASE_URL` | 服务站地址（如 `LX_STATION_P3_BASE_URL`） |
| `LX_STATION_<PROFILE>_USER_ID` | 服务站账号 |
| `LX_STATION_<PROFILE>_PASSWORD` | 服务站密码（用于 `POST /api/user/login` 换取 `user_token`，默认 7 天） |
| `LX_STATION_<PROFILE>_ACCOUNT` | 绑定到服务站的领星账号 |
| `LX_STATION_<PROFILE>_TIMEOUT` | 单请求超时（同时是并发槽等待上限） |
| `LX_STATION_<PROFILE>_MAX_CONCURRENCY` | 该服务站并发上限（`BoundedSemaphore`） |
| `LX_AUTH_TOKEN` / `LX_HEADER_AUTH_TOKEN` | 本地直连兜底的静态 auth-token（可留空） |
| `LX_HEADER_COMPANY_ID / LX_HEADER_UID / LX_HEADER_ENV_KEY` | 本地直连的 `x-ak-*` 头 |
| `LX_USERNAME / LX_PASSWORD / LX_CDP_HOST / LX_CDP_PORT` | 直连鉴权失败（8003 / -999 顶号）时，通过本机 CDP 浏览器重登并刷新 token |

> 服务站调用链：`POST {base_url}/api/user/login` → `user_token` → `POST {base_url}/api/proxy`
> `{url | api_name, body, account, auto_pagination}` → `{success,total,pages,data,message}`。
> 详见 [lx_station.py:1-23](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/lx_station.py#L1-L23)。

### 2.3 统计窗口口径

| 项目 | 取值 |
|---|---|
| 截止日 | `endDate = 今天`（`date.today()`，由 `sync_profit_window` 传入） |
| 起始日 | `startDate = 今天 - 30 天`（`_window_start`，[sync_profit_report.py:146-148](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L146-L148)） |
| 窗口常量 | `PROFIT_WINDOW_DAYS = 30`（[sync_profit_report.py:47](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L47-L47)） |
| 示例 | 截止日 2026-10-20 → `startDate=2026-09-20`、`endDate=2026-10-20` |
| 落库日期 | `stat_date = endDate`（窗口截止日），不是单日统计日 |

---

## 三、请求参数表

请求体由 `_build_payload`（[sync_profit_report.py:54-80](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L54-L80)）构造，共 22 个字段：

| # | 参数名 | 取值 | 说明 |
|---|---|---|---|
| 1 | `startDate` | `YYYY-MM-DD` | 统计起始日 = 截止日 - 30 天 |
| 2 | `endDate` | `YYYY-MM-DD` | 统计截止日 = 今天 |
| 3 | `offset` | `0` | 分页偏移量；`auto_pagination` 内部递增 |
| 4 | `length` | `100`（`PAGE_SIZE`） | 每页条数 |
| 5 | `mids` | `[1]`（`DEFAULT_MIDS`） | 公司 ID 列表（默认主公司） |
| 6 | `sids` | `[]`（`DEFAULT_SIDS`） | 店铺 ID 列表，空 = 不限店铺 |
| 7 | `currencyCode` | `""` | 币种，空 = 默认币种（美元口径） |
| 8 | `cids` | `[]` | 分类 ID 列表，空 = 全部分类 |
| 9 | `bids` | `[]` | 品牌 ID 列表，空 = 全部品牌 |
| 10 | `principalUids` | `[]` | 负责人 UID 列表，空 = 不限 |
| 11 | `productDeveloperUids` | `[]` | 产品开发人 UID 列表，空 = 不限 |
| 12 | `searchField` | `"asin"` | 检索字段固定按 ASIN |
| 13 | `searchValue` | `[]` | 检索值，空 = 不筛 ASIN（拉全量） |
| 14 | `sortField` | `"grossProfit"` | 按毛利额排序 |
| 15 | `sortType` | `"desc"` | 降序 |
| 16 | `isDisplayByDate` | `""` | 是否按日期展开；空 = 汇总口径（非按日） |
| 17 | `version` | `""` | 接口版本占位，空 = 默认 |
| 18 | `listingTagIds` | `[]` | Listing 标签过滤，空 = 全部 |
| 19 | `isMonthly` | `False` | 是否月度口径；`False` = 按日粒度但不按日展开 |
| 20 | `orderStatus` | `"Disbursed"` | 订单状态：已结算（只统计已结算订单的利润） |
| 21 | `transactionStatus` | `[]` | 交易状态过滤，空 = 全部 |
| 22 | `req_time_sequence` | `"/bd/profit/report/report/asin/list$$1"` | 领星前端埋点序号，格式 `接口路径$$序号` |

> 分页提示：本接口用 **`offset/length`** 而不是 `page/pageSize`；
> 服务站 `auto_pagination=True` 会以 `length=100` 为步长自动翻页，调用方只拿到合并后的 `data` 全量。

---

## 四、返回与落库字段表

### 4.1 响应结构

服务站/直连统一归一化为：

| 字段 | 类型 | 说明 |
|---|---|---|
| `success` | bool | 业务是否成功；`False` 时抛 `RuntimeError("服务站[经营利润报表]调用失败: ...")` |
| `total` | int | 总条数 |
| `pages` | int | 总页数（`auto_pagination` 合并后） |
| `data` | list[dict] | 扁平记录列表，每条含 `asins` / `grossRate` / ... |
| `message` | str | 失败原因 |

抓取函数只保留 `dict` 记录：`[it for it in (resp.get("data") or []) if isinstance(it, dict)]`（[sync_profit_report.py:99-101](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L99-L101)）。

### 4.2 接口字段 → 落库字段映射

由 `_extract`（[sync_profit_report.py:122-143](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L122-L143)）完成：

| 接口字段 | 落库字段 | 类型转换 | 含义 |
|---|---|---|---|
| `asins`（优先）/ `asin` | `asin` | 原样 | ASIN 编码 |
| `grossRate` | `gross_rate` | `_to_float` | 近 30 天汇总毛利率，0~1（0.3806 = 38.06%） |
| `grossProfit` | `gross_profit` | `_to_float` | 毛利额（美元） |
| `roi` | `roi` | `_to_float` | ROI |
| `totalSalesQuantity` | `sales_quantity` | `_to_int` | 销量 |
| `totalSalesAmount` | `sales_amount` | `_to_float` | 销售额（美元） |
| `totalAdsCost` | `ads_cost` | `_to_float` | 广告费（美元） |
| `totalFbaDeliveryFee` | `fba_delivery_fee` | `_to_float` | FBA 物流费（美元） |
| `platformFee` | `platform_fee` | `_to_float` | 平台费（美元） |
| 整条 `item` | `raw_data` | `json.dumps` | 原始记录兜底，额外写入 `_window_start` / `_window_end` |

数值清洗规则：

- `_to_float`：`None` / `""` → `None`；去掉千分位逗号后 `float()`；失败 → `None`
- `_to_int`：同上，先 `float()` 再 `int()`（兼容 `"1,234"`、`"12.0"`）
- `asin` 同时取不到 → 计入 `skipped_empty`，不写库

### 4.3 `profit_report_stats` 表字段

模型：[profit_report_stat.py:21-40](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/profit_report_stat.py#L21-L40)，表名 `profit_report_stats`，唯一约束 `uq_profit_report_asin_date (asin, stat_date)`。

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | BigInteger PK | 自增主键 |
| `asin` | String(20)，索引 | ASIN（数据源 `records.asins`） |
| `stat_date` | Date，索引 | 近 30 天滚动窗口**截止日** |
| `gross_rate` | Float | 近 30 天汇总毛利率（0~1） |
| `gross_profit` | Float | 毛利额（$） |
| `roi` | Float | ROI |
| `sales_quantity` | Integer | 销量（`totalSalesQuantity`） |
| `sales_amount` | Float | 销售额（$） |
| `ads_cost` | Float | 广告费（$） |
| `fba_delivery_fee` | Float | FBA 物流费（$） |
| `platform_fee` | Float | 平台费（$） |
| `raw_data` | Text | 单条原始响应 JSON（含 `_window_start` / `_window_end`） |
| `created_at` | DateTime | 创建时间（`datetime.now`） |

### 4.4 `products.profit_rate` 回填

字段定义：[product.py:149](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/product.py#L149-L149)（`profit_rate: Mapped[float | None]`，小数口径 0~1）。

`backfill_products_profit_rate`（[sync_profit_report.py:295-334](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L295-L334)）只读取**当日截止日**这一窗口：

```
rows = SELECT asin, gross_rate FROM profit_report_stats
       WHERE stat_date = today AND gross_rate IS NOT NULL
mapping = {asin: gross_rate}
products = SELECT * FROM products WHERE status = true
for p in products:
    g = mapping.get(p.asin)
    if g is None:
        if p.profit_rate is not None: p.profit_rate = None; cleared += 1
        continue
    p.profit_rate = g; updated += 1
commit
```

关键点：**当日窗口缺失的 ASIN 会主动清空旧 `profit_rate`**，避免继续沿用历史单日毛利率；
清空后下游评分会回退到「修正后成本表海运利润率」口径。

---

## 五、数据加工与幂等策略

### 5.1 主流程（`sync_profit_window`，[sync_profit_report.py:151-214](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L151-L214)）

```
end_d   = as_of or date.today()
start_d = end_d - 30 天
stats   = {window_start, window_end, window_days, total, pages, written, skipped_empty, errors}

try:
    lst = await asyncio.to_thread(fetch_all_records, start_s, end_s, page_size, mids, sids)
except Exception as e:
    stats["errors"].append(str(e)); lst = []

stats["pages"] = 1
stats["total"] = len(lst)

for item in lst:
    ext = _extract(item, start_s, end_s)
    if not ext["asin"]: skipped_empty += 1; continue
    ext["stat_date"] = end_d
    records.append(ext)

if dry_run: return stats

if stats["errors"] or not records:
    if not stats["errors"]:
        stats["errors"].append("未获取到利润报表记录，保留旧数据")
    return stats          # ← 不写库，保留上一版

DELETE FROM profit_report_stats WHERE stat_date = end_d
add_all(records); commit
stats["written"] = len(records)
await flush_raw()
```

### 5.2 幂等策略

| 策略 | 实现 |
|---|---|
| 按截止日整体覆盖 | `DELETE ... WHERE stat_date = end_d` 后全量 `add_all`，同一 ASIN 同一截止日只保留一份 |
| 唯一约束兜底 | `uq_profit_report_asin_date (asin, stat_date)` |
| 空结果保护 | `errors` 非空或 `records` 为空 → **直接 return，不删不写**，保留旧数据 |
| 原始响应归档 | 每次 `station_proxy` 后 `collect_raw`，任务末尾 `flush_raw()` 入 `api_raw_responses` |
| 回填保护 | scheduler 仅在 `not errors and written > 0` 时调用 `backfill_products_profit_rate` |
| 重复执行 | 同一天重复执行结果一致（删旧写新），不会累加 |
| 单步超时 | 一键全量/定时由 `SYNC_STEP_TIMEOUT_SECONDS`（默认 7200 秒）兜底，超时记 `TimeoutError` |

### 5.3 历史补录入口

| 函数 / CLI | 用途 |
|---|---|
| `sync_profit_report(stat_date)`（[L217-275](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L217-L275)） | **历史单日模式**：`startDate=endDate=stat_date`，单日全量；生产流程不再使用 |
| `sync_range(start, end)`（[L278-292](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_profit_report.py#L278-L292)） | 区间逐日回填，每天一份 |
| `python scripts/sync_profit_report.py --date 2026-10-20` | 指定截止日，近 30 天滚动窗口 |
| `python scripts/sync_profit_report.py --days 60` | 自定义窗口天数 |
| `python scripts/sync_profit_report.py --start 2026-09-01 --end 2026-09-03` | 区间逐日回填 |
| `python scripts/sync_profit_report.py --dry-run` | 只抓取不写库 |
| `python scripts/sync_profit_report.py --backfill-products` | 抓取后回填 `products.profit_rate` |

> 手动补录历史窗口时注意：`stat_date` 是窗口截止日，历史单日模式下 `stat_date = 该单日`，
> 与每日滚动窗口的语义不同；`raw_data._window_start/_window_end` 可区分两种口径。

---

## 六、系统内使用位置

### 6.1 新品四维评分第②项「毛利率」

- 位置：[calc/common.py::_latest_gross_rate](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/common.py#L169-L196)
- 逻辑：按 `asin` 取 `profit_report_stats` 中 `gross_rate IS NOT NULL` 的**最新 `stat_date` 一行**
  （该行本身就是截止日往前 30 天的汇总值）；报表无该 ASIN → 回退 `products.profit_rate`；都无 → `None`
- 返回：`(毛利率小数, 来源说明)`，来源文案形如「经营利润报表(近30天，截止2026-11-02)」
- 下游：供 `_calc_score` 等计算步骤取用

### 6.2 老品综合评分「利润空间」维度

- 位置：[calc/score.py::_calc_score](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L516-L541)
- 逻辑：`profit_rate = product.profit_rate`；缺失时用 `new_product_policy.calc_cost_table(product)`
  的海运渠道 `margin` 兜底，再缺失按 `0.0`
- 分档（老品，权重 25%）：≥10% → 100；5%~10% → 90；1%~5% → 80；
  -5%~0% → 60；-10%~-5% → 50；<-10% → 0
- 新品不走向量公式，直接用 DeepSeek 综合分（`new_product_profit_score`）

### 6.3 补货计算上下文「广告与利润指标」

- 位置：[calc/flow.py::_product_ad_profit_metrics](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L235-L278)
- 输出字段：`profit_rate`（本报表回填值）、`est_profit_rate`（成本表海运 margin）、`acos_30d`、`cost_table`
- 用途：计算结果详情页/报告展示「实际利润率 vs 预估利润率」对比

### 6.4 采购风险清单「亏损产品」

- 位置：[api/v1/calculation.py::get_purchase_risks](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/calculation.py#L1003-L1074)
- 逻辑：`SELECT Product.asin, product_level, profit_rate`；`profit_rate < 0` 的产品进入 `profit` 风险列表，
  按利润率升序取前 20，文案「利润率-3.2%，处于亏损状态」
- 接口：`GET /api/v1/calculation/risks`

### 6.5 新品利润空间 AI 评分（C1 广告趋势 + C3 毛利）

- 位置：[ai_eval.py::evaluate_new_product_profit_space](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L913-L965)
- C1：取该 ASIN 近 30 天 `profit_report_stats` 的 `ads_cost / sales_amount` 生成日 ACOS 序列
- C3：取 `stat_date` 最新一行，传 `gross_rate / gross_profit / roi / sales_amount / 统计日期`
- 用途：作为 DeepSeek 输入，产出 `profit_score`（0~100）与分项依据

### 6.6 产品档案 AI 评估输入

- 位置：[ai_eval.py::evaluate_purchase](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L444-L448)
- 输入「基础信息.利润率」取 `product.profit_rate`，来源标注「经营利润报表（近30天汇总毛利率）」

### 6.7 数据新鲜度门禁

- 位置：[data_gate.py::FRESHNESS_CHECKS](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_gate.py#L53-L53)
- 条目：`("经营利润报表", ProfitReportStat, ProfitReportStat.stat_date, 1, "按日报，滞后 1 天属正常")`
- 用途：`GET /api/v1/ops/sync-freshness` 展示最新 `stat_date`、滞后天数与是否达标

### 6.8 同步概览页「利润率」数据源

- 位置：[sync_overview.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/sync_overview.py#L162-L174)
- 统计：`profit_filled` = `profit_rate IS NOT NULL` 的产品数；`profit_today` = 今日 `updated_at` 且有利润率的产品数
- 展示：`key="profit"`、`label="利润率"`、`detail="已有利润率 N 个产品"`

### 6.9 字段来源台账

- 位置：[data_source_scan.py:66](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L66-L66)
- 条目：`("products", "profit_rate") → ("领星经营利润报表 grossRate(近30天汇总)", "网页API每日回填", "每日", "产品")`

### 6.10 产品列表展示与导出

- 字段百分比展示：[api/v1/products.py:647](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/products.py#L647-L647)
  （`profit_rate` 与 `cost_sea_margin` 一起按百分比格式输出）
- 计算结果详情/导出：`calculation.py:1679` 输出 `profit_rate`；`calculation.py:858` 注入结果字典

---

## 七、异常与兜底

| 异常场景 | 行为 | 结果 |
|---|---|---|
| 服务站/直连返回 `success=False` | `fetch_all_records` 抛 `RuntimeError("服务站[经营利润报表]调用失败: <message>")` | `stats["errors"]` 非空 → 不写库 |
| 网络异常 / 超时 / 登录态失效 | `sync_profit_window` 捕获 `except Exception`，记入 `errors` | 不写库，保留旧快照 |
| 返回 `data` 为空 | 追加 `errors.append("未获取到利润报表记录，保留旧数据")` | 不写库 |
| 某条记录 `asin` 为空 | `skipped_empty += 1`，跳过该条 | 其他记录正常写入 |
| 数值字段为空/非数字 | `_to_float` / `_to_int` 返回 `None` | 字段留空，不阻断整条 |
| 报表写入成功但回填失败 | 仅 `not errors and written > 0` 才回填；回填内部异常会向上抛，任务记 `failed` | `profit_report_stats` 已写入，`profit_rate` 可能未更新 |
| 回填时某 ASIN 当日窗口缺失 | `p.profit_rate = None`，`cleared += 1` | 评分回退成本表 margin 口径 |
| 抓取失败但历史有数据 | 直接 `return stats`，**不执行 DELETE** | 旧数据完整保留 |
| 单步执行超时（一键全量） | `asyncio.wait_for` 抛 `TimeoutError`，`raised` 记入错误 | 该步 `failed`，其他分支不受影响 |
| 报表口径滞后 1 天 | `data_gate` 允许滞后 1 天 | 新鲜度检查仍为 `ok` |

排障顺序建议：

1. 看 `sync_logs`（`sync_type=profit_report`）的 `status / total_count / success_count / error_message`
2. 看 `api_raw_responses`（`source=profit_report`）的 `response_raw` 是否 `success=true`、`data` 是否为空
3. 看 `profit_report_stats` 是否有 `stat_date = 今天` 的行
4. 看 `products.profit_rate` 覆盖数量，与前一日的差异是否来自「当日窗口缺失清空」

---

## 八、关联接口与数据源

| 关联项 | 关系 |
|---|---|
| 领星 `listing-api/api/product/showOnline` | 上游产品档案来源；`depends_on=("product",)` 保证 ASIN 先存在 |
| `products` 表 | 下游回填目标：`profit_rate` |
| `profit_report_stats` 表 | 本任务主落库表 |
| `api_raw_responses` 表 | 原始响应归档（`collect_raw` / `flush_raw`） |
| `calc/common.py` → `calc/score.py` | 毛利率进入新品四维评分与老品利润空间评分 |
| `calc/flow.py` | 补货计算上下文展示实际/预估利润率 |
| `ai_eval.py` | 新品利润空间 AI 评分（C1 广告趋势 + C3 毛利） |
| `data_gate.py` | 数据新鲜度门禁（允许滞后 1 天） |
| `sync_overview.py` | 同步概览「利润率」数据源统计 |
| `ad_campaign` / `acos` | 与广告口径互补：`ads_cost/sales_amount` 用于 ACOS 趋势，`acos_30d` 另有广告报表回填 |
| `monthly_lingxing` | 月度历史另存 `historical_monthly_stats`，与本表按日窗口口径不同，互不替代 |
| `daily_sales` | 逐日销量明细，与本表销量字段口径不同（本表是近 30 天汇总） |
