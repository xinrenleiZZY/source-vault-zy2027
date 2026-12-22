# daily_sales 逐日销量（领星 `sales-statistics/report/list`，`filterDateType=day`）数据同步接口详细解析

> 任务 key：`daily_sales`　｜　调度标签：📈 逐日销量　｜　job_id：`sync_daily_sales`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L149-L154)
> 执行入口：[scheduler.py::sync_daily_sales](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L433-L463)
> 抓取实现：[sync_daily_sales.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_daily_sales.py)
> 复用请求层：[sync_sales_statistics.py::fetch_all](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_sales_statistics.py#L60-L80)
> 落库位置：`daily_sales_stats`
> 模型定义：[daily_sales_stat.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/daily_sales_stat.py#L19-L31)
> 服务站路由：[station_registry.py::ROUTE_DAILY_SALES](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/station_registry.py#L37-L37)

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `daily_sales` |
| label | 📈 逐日销量 |
| name（调度任务名） | 逐日销量(每日) |
| job_id | `sync_daily_sales` |
| runner | `app.tasks.scheduler.sync_daily_sales`（协程函数） |
| 调度 | 固定时刻 `("fixed", 8, 34)` → **每日 08:34** |
| 依赖（depends_on） | `("product",)` —— 只抓系统跟踪产品（`products.status=True`） |
| 资源锁（resources） | `("daily_sales",)` |
| 服务站路由 | `ROUTE_DAILY_SALES`（= `daily_sales`） |
| 环境变量 | `LX_SYNC_STATION_DAILY_SALES` 指定服务站档案；档案本体 `LX_STATION_<PROFILE>_*` |
| 日志 sync_type | `daily_sales`（`SyncLog(sync_type="daily_sales", status="running")`） |
| 落库表 | `daily_sales_stats`（唯一约束 `uq_daily_stat_asin_date`） |
| 原始响应归档 | `api_raw_responses`，`source="sales_statistics"`（复用同一抓取层） |
| 是否进「一键全量同步」 | 是（`schedule` 非空即进 `full_sync_steps()`） |
| 手动入口 | 同步中心「📈 逐日销量」按钮；`sync_logs.sync_type = daily_sales` |
| CLI | `python scripts/sync_daily_sales.py --backfill / --daily / --start ... --end ...` |

任务体执行顺序（[scheduler.py:433-463](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L433-L463)）：

```
1. 写 SyncLog(sync_type="daily_sales", status="running")
2. if await needs_backfill():          # 表为空 或 最早 stat_date > 今天-30天
        stats = await backfill()       # 去年 1/1 ~ 今天（首次全量）
   else:
        stats = await daily_update()   # 今天-6天 ~ 今天（近 7 天增量）
3. written = stats["written"]
4. _finalize(log, session, stats, total=written, success=written,
             error_keys=("errors",), zero_keys=("written",))
5. 任意异常 → _record_result(log, session, "failed", error=e)
```

> 口径更正：函数 docstring 写「增量更新近三天」，但代码实际是
> `start = today - timedelta(days=6)`、`end = today`，即**近 7 天（含今天）**。
> 以 [sync_daily_sales.py:177-189](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_daily_sales.py#L177-L189) 代码为准。

---

## 二、请求接口

### 2.1 接口基本信息

| 项目 | 内容 |
|---|---|
| URL | `https://gw.lingxingerp.com/sales-statistics/report/list` |
| 代码常量 | `API_URL`（[sync_sales_statistics.py:38](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_sales_statistics.py#L38-L38)） |
| Method | `POST`（JSON body） |
| 通道 | `station_proxy(url, body, auto_pagination=True, station_route=ROUTE_DAILY_SALES)` |
| 分页 | `auto_pagination=True`；接口用 `page/pageSize`，服务站自动翻页并合并 `data` |
| 每页条数 | `PAGE_SIZE = 500`（接口支持的最大值，[sync_sales_statistics.py:39](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_sales_statistics.py#L39-L39)） |
| 请求间隔 | `REQUEST_INTERVAL = 0.3`（秒，脚本常量） |
| 序号 | `SEQ_START = 100`（[sync_daily_sales.py:34](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_daily_sales.py#L34-L34)，与销售统计报表的序号段错开） |
| 业务路由 | `ROUTE_DAILY_SALES` → `LX_SYNC_STATION_DAILY_SALES` → 服务站档案 |
| 路由注册 | `StationRoute(ROUTE_DAILY_SALES, "LX_SYNC_STATION_DAILY_SALES", "逐日销量", "sales-statistics/report/list")`（[station_registry.py:86-87](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/station_registry.py#L86-L87)） |
| 鉴权 | 同其他领星接口：服务站注入登录态；直连兜底 `LX_AUTH_TOKEN` + `x-ak-*` |
| 原始归档 | `collect_raw("sales_statistics", resp, url=API_URL, method="POST", params=body)` |

### 2.2 关键请求参数：`filterDateType=day`

`filterDateType` 决定返回结构：

| 取值 | 返回形态 | 用途 |
|---|---|---|
| `year` | 区间聚合值（`total.value`） | 销售统计报表（`sales_statistics` 任务） |
| `day` | 每个 ASIN 一条记录，`trend_data.main = {日期: {value: 单日销量}}` | **本任务**：一次请求拿到区间内全部单日销量 |

### 2.3 统计区间

| 模式 | 触发条件 | 区间 |
|---|---|---|
| 首次全量回填 `backfill()` | `needs_backfill()` 为真（表为空或最早日期 > 今天-30 天） | `去年 1/1 ~ 今天` |
| 每日增量 `daily_update()` | 表内已有历史 | `今天-6 天 ~ 今天`（近 7 天，覆盖平台延迟结算/回溯改数） |
| 手动区间 `manual_update(start, end, asins)` | CLI `--start/--end` 或单 ASIN 回填 | 用户指定，含首尾 |

---

## 三、请求参数表

请求体由 [sync_sales_statistics.py::_build_payload](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_sales_statistics.py#L43-L57) 构造：

| # | 参数名 | 本任务取值 | 说明 |
|---|---|---|---|
| 1 | `queryType` | `"volume"` | 查询指标：销量 |
| 2 | `groupType` | `"asin"` | 分组维度：ASIN |
| 3 | `filterDateType` | `"day"` | **按日区间**（逐日销量关键开关） |
| 4 | `startDate` | 区间起（见 2.3） | 统计开始日 `YYYY-MM-DD` |
| 5 | `endDate` | 区间止（见 2.3） | 统计结束日 `YYYY-MM-DD` |
| 6 | `sortField` | `"total"` | 按合计销量排序 |
| 7 | `sortOrder` | `"desc"` | 降序 |
| 8 | `page` | `1` | 起始页；服务站内部递增 |
| 9 | `pageSize` | `500` | 每页条数 |
| 10 | `req_time_sequence` | `"/sales-statistics/report/list$$100"` | 领星前端埋点序号（本任务起点 100） |

> `queryType` / `groupType` / `seq` / `station_route` 通过 `fetch_all(start, end, "volume", "asin", "day", 100, ROUTE_DAILY_SALES)` 传入
> （[sync_daily_sales.py:70-79](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_daily_sales.py#L70-L79)）。

---

## 四、返回与落库字段表

### 4.1 响应结构

| 字段 | 类型 | 说明 |
|---|---|---|
| `success` | bool | `False` → 抛 `RuntimeError("服务站[销售统计report/list]调用失败: ...")` |
| `total` | int | 总条数（`fetch_all` 返回 `total`） |
| `pages` | int | 总页数 |
| `data` | list[dict] | 每个 ASIN 一条聚合记录 |
| `message` | str | 失败原因 |

### 4.2 单条记录解析（`extract_daily`）

位置：[sync_daily_sales.py:37-58](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_daily_sales.py#L37-L58)

| 接口字段 | 解析结果 | 说明 |
|---|---|---|
| `asin` | `asin` | 列表结构：`item["asin"][0]["asin"]`；为空 → 跳过该条 |
| `trend_data.main` | `{日期: 单日销量}` | 字典结构：`{dstr: {"value": 数值}}`；非 dict → 该 ASIN 空字典 |
| `trend_data.main[*].value` | `int(float(str(value)))` | `None`/`""` → 0；转换失败 → 0 |

过滤：仅保留 `asin in products.status=True` 的集合（`collect_daily` 入参 `product_asins`）。

### 4.3 `daily_sales_stats` 表字段

模型：[daily_sales_stat.py:19-31](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/daily_sales_stat.py#L19-L31)，表名 `daily_sales_stats`，唯一约束 `uq_daily_stat_asin_date (asin, stat_date)`。

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | BigInteger PK | 自增主键 |
| `asin` | String(20)，FK `products.asin`，索引 | ASIN |
| `stat_date` | Date，索引 | 统计日期（`trend_data.main` 的键） |
| `sales_qty` | Integer，默认 0 | 单日销量 |
| `data_source` | String(20)，默认 `"lx"` | 数据来源：领星 |
| `created_at` | DateTime | 创建时间 |
| `updated_at` | DateTime | 更新时间（`onupdate`） |

---

## 五、数据加工与幂等策略

### 5.1 写入流程（`write_daily`，[sync_daily_sales.py:97-131](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_daily_sales.py#L97-L131)）

```
if not asin_daily: return 0

DELETE FROM daily_sales_stats
 WHERE stat_date BETWEEN start AND end
   [AND asin IN scope_asins]        # 有 scope 时只删这些 ASIN

rows = []
for asin, daily in asin_daily.items():
    for dstr, qty in daily.items():
        d = date.fromisoformat(dstr)   # 解析失败跳过
        rows.append(DailySalesStat(asin, stat_date=d, sales_qty=qty, data_source="lx"))

分批 BATCH = 20000 add_all + flush
commit
return added
```

### 5.2 幂等策略

| 策略 | 实现 |
|---|---|
| 区间先删后写 | `DELETE ... WHERE stat_date BETWEEN start AND end` 后全量写入 |
| 单 ASIN 回填隔离 | `scope_asins` 非空时 DELETE 追加 `asin IN (...)`，避免误删其他 ASIN 历史 |
| 唯一约束兜底 | `uq_daily_stat_asin_date (asin, stat_date)` —— 同一 ASIN 同一天只保留一行 |
| 首轮判定 | `needs_backfill()`：`MIN(stat_date)` 为空或晚于今天-30 天 → 全量回填 |
| 分批写 | 每 20000 行 `add_all` + `flush`，避免大区间事务过大 |
| 原始归档 | `collect_raw` + 任务末尾 `flush_raw()`（本抓取层内部完成） |
| 单步超时 | 一键全量由 `SYNC_STEP_TIMEOUT_SECONDS`（默认 7200 秒）兜底 |

### 5.3 手动补录

| 入口 | 行为 |
|---|---|
| `manual_update(start, end, asins)` | 指定区间（可指定 ASIN 集合），只删除这些 ASIN 的历史行 |
| `python scripts/sync_daily_sales.py --start 2025-01-01 --end 2026-09-01` | 区间回填全部跟踪产品 |
| `python scripts/sync_daily_sales.py --start ... --end ... --asin B0XXXX` | 单 ASIN 区间回填 |
| `python scripts/sync_daily_sales.py --backfill` | 强制首次全量（去年 1/1 ~ 今天） |
| `python scripts/sync_daily_sales.py --daily` | 强制近 7 天增量 |

---

## 六、系统内使用位置

本表是销量分析的**优先数据源**，通过统一封装 [sales_fallback.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/sales_fallback.py) 对外提供：
`daily_sales_stats` 有记录则优先；该区间无任何记录才回退 `sales_data` 明细。

### 6.1 销量解析统一入口

| 函数 | 位置 | 说明 |
|---|---|---|
| `sum_daily_sales_fallback` | [sales_fallback.py:26-46](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/sales_fallback.py#L26-L46) | 区间销量合计；无记录返回 `None` |
| `get_daily_sales_fallback` | [sales_fallback.py:49-75](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/sales_fallback.py#L49-L75) | 逐日字典；`use_zero=True` 时空天补 0 |
| `sum_daily_sales_dual` | [sales_fallback.py:82-100](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/sales_fallback.py#L82-L100) | 双源求和：优先本表，空则回退 `sales_data` |
| `get_daily_sales_dual` | [sales_fallback.py:103-128](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/sales_fallback.py#L103-L128) | 双源逐日：优先本表，空则回退 `sales_data` |

### 6.2 库存与补货周期计算

| 位置 | 用途 |
|---|---|
| [calc/inventory.py:198-203](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L195-L203) | `sales_data` 近 3 天无记录时，用双源逐日补近 3 天 → `recent_3_days_avg` |
| [calc/inventory.py:207-217](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L207-L217) | 销量覆盖天数取 `daily_sales_stats` 与 `sales_data` 的较大值（≥20 天才启用系统公式） |
| [calc/inventory.py:236-249](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L233-L249) | 近 30 天序列 / 去年同期序列，用于日均销量与真实库存覆盖天数 |
| [calc/inventory.py:1172-1176](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L1172-L1176) | 节日窗口同比/环比销量基准 |

### 6.3 销量预测

| 位置 | 用途 |
|---|---|
| [calc/forecast.py:202](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L202-L202) | 预测主序列（窗口逐日销量） |
| [calc/forecast.py:348](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L348-L348) | 去年同期逐日序列 |
| [calc/forecast.py:365-366](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L365-L366) | 近 30 天 / 去年近 30 天销量合计（同比基数） |
| [calc/forecast.py:420](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L420-L420) | 去年同窗口逐日序列 |
| [calc/forecast.py:437-438](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L437-L438) | 同比销量对照 |
| [calc/forecast.py:828](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L828-L828) | 预测兜底区间合计 |
| [services/forecast.py:184](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/forecast.py#L184-L184) | 去年同期历史销量兜底 |

### 6.4 生命周期判定

| 位置 | 用途 |
|---|---|
| [lifecycle.py:63](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/lifecycle.py#L63-L63) | 生命周期窗口销量合计，判断启动/增长/热卖/成熟/下降 |

### 6.5 计算上下文与 AI 评估

| 位置 | 用途 |
|---|---|
| [calc/common.py:54-69](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/common.py#L54-L69) | `_recent_daily_orders`：近 N 天逐日销量，`sales_data` 空时回退本表 |
| [calc/flow.py:400](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L400-L400) | 计算结果上下文近 N 天销量序列 |
| [ai_eval.py:347](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L347-L347) | AI 评估「近 30 天日销量」序列（双源） |
| [ai_eval.py:406](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L406-L406) | AI 评估「去年近 30 天」销量合计 |

### 6.6 数据新鲜度门禁

- 位置：[data_gate.py:47](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_gate.py#L47-L47)
- 条目：`("逐日销量", DailySalesStat, DailySalesStat.stat_date, 1, "领星 sales-statistics 逐日")`
- 用途：`GET /api/v1/ops/sync-freshness` 展示最新 `stat_date`、滞后天数（允许滞后 1 天）

---

## 七、异常与兜底

| 异常场景 | 行为 | 结果 |
|---|---|---|
| 服务站/直连 `success=False` | `fetch_all` 抛 `RuntimeError` | `collect_daily` 未捕获 → 任务 `except` → `failed` |
| 全量回填接口失败 | `backfill()` 异常向上抛 | `daily_sales_stats` **保持不变**（DELETE 在抓取之后才执行） |
| 抓取成功但无任何记录 | `asin_daily` 为空 → `write_daily` 返回 0 | `written=0` → `_finalize` 判 `partial` |
| 某 ASIN `asin` 字段为空 | `extract_daily` 返回 `(None, {})` → 跳过 | 其他 ASIN 正常 |
| 某 ASIN `trend_data.main` 非字典 | 返回 `(asin, {})` → 无行可写 | 该 ASIN 当日不更新 |
| 日期键非法 | `_parse_date` 返回 `None` → 跳过该天 | 不影响其他日期 |
| 销量值非数字 | 记 0 | 该天写入 0 |
| 平台延迟结算/回溯改数 | 每日重抓近 7 天并先删后写 | 近 7 天数据自动修正 |
| 非跟踪产品 | `collect_daily` 过滤掉 | 不入库 |
| 大区间内存压力 | 每 20000 行分批 `flush` | 避免单事务过大 |
| 单步超时（一键全量） | `asyncio.wait_for` 抛 `TimeoutError` | 该步 `failed`，其他分支不受影响 |

排障顺序：

1. `sync_logs`（`sync_type=daily_sales`）的 `status / total_count / error_message`
2. `api_raw_responses`（`source=sales_statistics`）确认 `success`、`data` 条数
3. `daily_sales_stats` 检查 `MAX(stat_date)` 是否到昨天/今天、覆盖 ASIN 数
4. 若 `needs_backfill()` 误判（历史被清空）→ 会触发全量回填，耗时会明显变长，属预期

---

## 八、关联接口与数据源

| 关联项 | 关系 |
|---|---|
| 领星 `sales-statistics/report/list` | 本任务唯一数据源（`filterDateType=day`） |
| `sales_statistics` 任务 | **同接口不同口径**：`filterDateType=year`、按年区间 → `sales_statistics_reports` |
| `sales_data` 表 | 旧销量明细快照（`showOnline` 转化）；双源兜底中的次选源 |
| `sales_fallback.py` | 双源解析统一封装（本表优先，`sales_data` 兜底） |
| `calc/inventory.py` | 日均销量、库存覆盖天数、节日同比 |
| `calc/forecast.py` | 销量预测主序列与同比基数 |
| `lifecycle.py` | 产品生命周期判定 |
| `ai_eval.py` | AI 评估输入的近 30 天销量序列/同比 |
| `data_gate.py` | 数据新鲜度检查（允许滞后 1 天） |
| `products` 表 | `asin` 外键；只抓 `status=True` 的跟踪产品 |
| `api_raw_responses` 表 | 原始响应归档 |
