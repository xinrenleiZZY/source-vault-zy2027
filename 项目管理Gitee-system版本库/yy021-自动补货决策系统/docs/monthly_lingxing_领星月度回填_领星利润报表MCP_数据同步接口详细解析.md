# monthly_lingxing 领星月度回填（领星利润报表 MCP）数据同步接口详细解析

> **状态（2026-12-11）：已停用。**
> 领星 MCP 服务已不再暴露 `query_order_profit_list` 直调工具，且原 MCP Key 已失效。
> 本任务已移出自动调度和一键全量同步，不再调用外部 MCP。
> 当前销量以 `daily_sales_stats` 为主；当前利润率以经营利润报表网页接口 `profit_report` 为主。

> 任务 key：`monthly_lingxing`　｜　调度标签：📅 领星月度回填　｜　job_id：`sync_monthly_lingxing`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L139-L142)
> 执行入口：[scheduler.py::sync_monthly_lingxing](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L319-L342)
> 抓取实现：[backfill_monthly_history.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/backfill_monthly_history.py)
> MCP 封装：[mcp_client.py::lx_profit_report](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/mcp_client.py#L255-L271)
> 落库模型：[historical_monthly.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/historical_monthly.py)

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `monthly_lingxing` |
| label | 📅 领星月度回填 |
| name（调度任务名） | 领星月度回填(每日) |
| job_id | `sync_monthly_lingxing` |
| runner | `app.tasks.scheduler.sync_monthly_lingxing` |
| 调度 | 固定时刻 `("fixed", 8, 25)` → **每日 08:25** |
| 依赖（depends_on） | 无 |
| 资源锁（resources） | `historical_monthly` |
| 服务站路由 | **无**——数据通过领星 **MCP** 工具获取，不走 `station_proxy` |
| 日志 sync_type | `monthly_lingxing` |
| 落库表 | `historical_monthly_stats`（`source="lingxing"`） |
| 回填窗口 | **最近 14 个月（含当前月）**，`MONTHS_BACK = 14` |
| 数据粒度 | 每个 ASIN × 每个月一条记录（唯一约束 `uq_asin_month_source`） |

任务体逻辑（[scheduler.py:319-342](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L319-L342)）：

```
1. 写 SyncLog(sync_type="monthly_lingxing", status="running")
2. from scripts.backfill_monthly_history import run_backfill
3. stats = await run_backfill()          # {"lingxing": 新增条数}
4. added = stats["lingxing"]
5. _finalize(log, stats, total=added, success=added, error_keys=("errors",))
6. 异常 → _record_result(status="failed")
```

> `run_backfill()` 无参数时：取 `products.status = True` 的全部 ASIN；每个 ASIN 只补「最近 14 个月中尚未存在的月份」。
> 脚本 CLI 支持 `--asins A,B,C` 与 `--limit N`，定时任务不传参。

---

## 二、请求接口

本任务不是 HTTP 直连领星网页 API，而是通过**领星 MCP 服务器**（streamable-http / JSON-RPC 2.0）调用工具 `query_order_profit_list`。

### 2.1 MCP 通道

| 项目 | 内容 |
|---|---|
| 服务器地址 | `https://openmcp.lingxing.com/mcp-servers/lingxing-mcp`（`.mcp.json` → `LingXing-MCP.url`） |
| 传输协议 | `streamable-http`（响应可能是 `application/json` 或 `text/event-stream`） |
| 鉴权 | Header `X-Mcp-Key`（值来自 `.mcp.json`，服务端校验） |
| 初始化 | `POST` `initialize`（`protocolVersion=2025-03-26`）→ 服务端回 `mcp-session-id` → 再发 `notifications/initialized` |
| 调用报文 | `{"jsonrpc":"2.0","id":<毫秒时间戳>,"method":"tools/call","params":{"name":"query_order_profit_list","arguments":{...}}}` |
| 超时 | 初始化 30s；`tools/call` **120s**（外层对本任务单月再加 15s 超时，见第五节） |
| 响应解析 | MCP `result.content[0].text` → `json.loads`；SSE 时取 `data:` 行 |
| 别名 | `mcp_call("lingxing", ...)` 内部映射到服务器 `LingXing-MCP`（`_SERVER_ALIASES`） |

### 2.2 领星工具：`query_order_profit_list`（订单利润报表）

| 项目 | 内容 |
|---|---|
| 工具名 | `query_order_profit_list` |
| 业务含义 | 领星「订单利润报表」，按 ASIN 汇总查询区间内的销量/销售额/毛利/退货/广告 |
| 查询维度 | `search_field=asin`，`search_value=[当前ASIN]` |
| 汇总维度 | `summary_field=msku`，`turn_on_summary=1`（服务端按 MSKU 汇总后给出 `total_sum`） |
| 分页 | `offset=0`、`length=20`（单 ASIN 足够） |
| 排序 | `sort_type=desc` |
| 标记 | `source_service=mcp`、`external_service_mark=1` |

---

## 三、请求参数

`lx_profit_report(msku, start_date, end_date)` 构造（[mcp_client.py:255-271](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/mcp_client.py#L255-L271)）：

| 参数名 | 类型 | 取值 | 来源 / 说明 |
|---|---|---|---|
| `search_field` | str | `asin` | 固定 |
| `search_value` | list[str] | `[asin]` | 由 `run_backfill` 遍历 `products.asin` 传入（参数名虽叫 msku，实际传 ASIN） |
| `start_date` | str | 当月 1 日 `YYYY-MM-01` | `_month_range(month)` 计算 |
| `end_date` | str | 当月最后一天 `YYYY-MM-DD` | `_month_range` 用「下月 1 日 − 1 天」得到，12 月为次年 1 月 1 日减 1 天 |
| `summary_field` | str | `msku` | 固定：按 MSKU 汇总 |
| `turn_on_summary` | str | `1` | 开启汇总（返回 `total_sum`） |
| `sort_type` | str | `desc` | 降序 |
| `length` | int | `20` | 单 ASIN 明细上限 |
| `offset` | int | `0` | 首页 |
| `source_service` | str | `mcp` | 调用来源标记 |
| `external_service_mark` | int | `1` | 外部服务标记 |

月份计算（[backfill_monthly_history.py:24-48](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/backfill_monthly_history.py#L24-L48)）：

| 函数 / 常量 | 说明 |
|---|---|
| `MONTHS_BACK = 14` | 覆盖「去年同月 + 去年上月 + 上月 + 当前月」等同比/环比基准 |
| `_months()` | 从当前月向前取 14 个 `YYYY-MM`，返回时**从旧到新** |
| `_month_range(m)` | 返回 `(YYYY-MM-01, 当月最后一天)`；跨年 12 月单独处理 |

---

## 四、返回与落库字段

### 4.1 响应结构（关键路径）

```json
{
  "data": {
    "data": {
      "total_sum": {
        "volume": 123, "amount": 4567.89,
        "gross_profit": 1000.0, "gross_margin": 0.219,
        "return_quantity": 3, "return_rate": 0.024,
        "spend": 300.0, "ad_sales_amount": 500.0
      }
    }
  }
}
```

代码取值：`r["data"]["data"]["total_sum"]`（[backfill_monthly_history.py:84-93](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/backfill_monthly_history.py#L84-L93)）。

### 4.2 字段映射（`_parse_lx` → `historical_monthly_stats`）

| 接口字段 | 落库字段 | 类型 | 加工规则 |
|---|---|---|---|
| `volume` | `sale_quantity` | Integer | `int(volume or 0)` |
| `amount` | `sale_amount` | Float | 原值（美元） |
| `gross_profit` | `gross_profit` | Float | 原值（美元） |
| `gross_margin` | `gross_margin` | Float | 原值（0-1） |
| `return_quantity` | `return_quantity` | Integer | `int(... or 0)` |
| `return_rate` | `return_rate` | Float | 原值（0-1） |
| `spend` | `ad_spend` | Float | **取绝对值** `abs(...)`，默认 0 |
| `ad_sales_amount` | `ad_sales` | Float | 原值 |
| `spend` / `ad_sales_amount` | `acos` | Float | `spend / ad_sales`，仅当两者都 >0；否则 `None` |
| — | `asin` | String(20) | 循环中的当前 ASIN |
| — | `month` | String(7) | `YYYY-MM` |
| — | `source` | String(10) | 固定 `"lingxing"` |

跳过规则：`total_sum` 为空，或 `volume` 与 `amount` **同时为 0** → 视为无销量月份，不写库。

### 4.3 表字段（[historical_monthly.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/historical_monthly.py)）

| 字段 | 类型 | 含义 |
|---|---|---|
| `id` | BigInteger PK | 自增主键 |
| `asin` | String(20) 索引 | ASIN |
| `month` | String(7) 索引 | `YYYY-MM` |
| `source` | String(10) | `lingxing` / `sif` |
| `sale_quantity` | Integer | 月销量 |
| `sale_amount` | Float | 月销售额（USD） |
| `gross_profit` | Float | 毛利（USD） |
| `gross_margin` | Float | 毛利率（0-1） |
| `return_quantity` | Integer | 退货数量 |
| `return_rate` | Float | 退货率（0-1） |
| `ad_spend` | Float | 广告花费（USD） |
| `ad_sales` | Float | 广告销售额（USD） |
| `acos` | Float | 广告 ACOS（0-1） |
| `sif_bought` / `sif_price` | Float | SIF 竞品趋势字段（**已停用，不再写入**） |
| `created_at` / `updated_at` | DateTime | 创建 / 更新时间 |
| 唯一约束 | `uq_asin_month_source (asin, month, source)` | 同 ASIN 同月同来源只有一条 |

---

## 五、数据加工与幂等策略

1. **断点续传（核心幂等）**：
   - 每个 ASIN 先查已存在的 `month` 集合（`source="lingxing"`），只请求 `months - existing`（[backfill_monthly_history.py:96-100](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/backfill_monthly_history.py#L96-L100)）；
   - 已存在的月份**直接跳过、不更新**（不是 upsert），因此可反复执行而不会重复写入。
2. **并发控制**：单 ASIN 内 `asyncio.Semaphore(8)` 并发查询各月；每次调用 `asyncio.wait_for(..., timeout=15)`，超时则该月跳过（记为 `None`），不影响其他月份。
3. **事务粒度**：**按 ASIN 提交**（`await session.commit()`）；单 ASIN 异常 `rollback()` 后继续下一个 ASIN，不会中断整批。
4. **失败容忍**：`_fetch_month` 捕获异常打印后返回 `(month, None)`，该月不写；`errors` 不由本脚本汇总（`stats` 只有 `lingxing` 计数），因此单月失败通常表现为「新增数为 0」。
5. **原始响应归档**：`mcp_call` 内部调用 `collect_raw("lingxing/query_order_profit_list", result, ...)` 收集，任务结束由框架 `flush_raw()` 写入 `api_raw_responses`。
6. **已知口径限制**：
   - 当前月第一次成功写入后即进入 `existing`，**后续每日不再刷新**，所以当前月数据是「首次抓到时的部分月数据」；
   - 一个月份一旦写入就不会被修正（若领星事后调整利润数据，表内不会同步）；
   - 无销量月份不落行，因此每天都会重试这些月份。

---

## 六、系统内使用位置

### 6.1 月度表数据被哪些计算读取

| 位置 | 读取字段 | 用途 |
|---|---|---|
| [forecast.py:183-215](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L183-L215) | `sale_amount` / `gross_profit` / `ad_spend` / `acos` | 预测/分析中的**金额类同比**：去年同月销售额、毛利、广告花费、ACOS（销量本身改用 `daily_sales_stats` 逐日汇总） |
| [forecast.py:239-274](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L239-L274) | `source="lingxing"` 的去年同月记录 | 无逐日数据时返回零值结构，但仍带出金额字段 |
| [inventory.py:1080-1152](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L1080-L1152) | `sale_quantity` | **节日窗口预估（旧口径兜底）**：取「去年节日窗口各月销量之和」作为窗口基准，再乘同期增长率 G 推今年窗口总销量 |
| [ai_eval.py:368-384](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L368-L384) | `sale_quantity` | AI 评估输入里的同比/环比（上月 vs 去年上月） |
| [report_image.py:85-88](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/report_image.py#L85-L88) | `sale_quantity` | 日报图片/大屏的同比对比数据 |
| [sync_overview.py:144-158](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/sync_overview.py#L144-L158) | 行数统计 | 数据源监控卡片「领星月度历史」：今日更新条数 + 累计覆盖条数 |
| [data_source_scan.py:25](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L25) | 表元信息 | 数据源清单登记（领星利润报表回填） |

### 6.2 与下游任务的关系

- 本任务写入 `historical_monthly` 资源，`base_analysis`（08:45）在 `depends_on` 中显式依赖本任务，基础分析会用到月度历史。
- 与 `profit_report`（08:28）、`daily_sales`（08:34）互不覆盖：本任务给「月粒度金额/毛利/广告」，`daily_sales` 给「日粒度销量」，`profit_report` 给「近 30 天毛利率」。

---

## 七、异常与兜底

| 场景 | 处理 | 影响 |
|---|---|---|
| MCP 未配置 / 服务器不可达 | `mcp_call` 抛异常 → `_fetch_month` 捕获 | 该月 `None`，新增 0 |
| MCP 返回 `error` | `RuntimeError("MCP query_order_profit_list 错误: ...")` | 同上 |
| 单月超过 15s | `asyncio.wait_for` 超时打印并跳过 | 其他月份继续 |
| 单 ASIN 提交失败 | `rollback()` 后 `continue` | 该 ASIN 本月未写入，下次重试 |
| `total_sum` 为空 / 销量与金额都为 0 | `_parse_lx` 返回 `None` | 不写该月 |
| 全量 ASIN 很多、耗时长 | 无整体超时；由调度器单步超时 `SYNC_STEP_TIMEOUT_SECONDS`（默认 7200s）兜底 | 超时记 failed |
| 当前月数据后续变化 | 已被 `existing` 跳过 | **不会刷新**（口径限制） |

---

## 八、关联接口 / 数据源

| 类型 | 名称 | 关系 |
|---|---|---|
| 上游 | 领星 MCP `LingXing-MCP`（`query_order_profit_list`） | 本任务唯一数据源 |
| 上游配置 | `.mcp.json`（服务器 URL + `X-Mcp-Key`） | MCP 通道鉴权 |
| 落库 | `historical_monthly_stats`（`source="lingxing"`） | 月度历史 |
| 下游 | `calc/forecast.py` 金额同比 | 去年同月销售额/毛利/广告/ACOS |
| 下游 | `calc/inventory.py` 节日窗口基准 | 去年窗口各月销量求和 |
| 下游 | `ai_eval.py` 同比环比 | AI 评估输入 |
| 下游 | `report_image.py` / 数据大屏 | 同比展示 |
| 监控 | `sync_overview.py` | 数据源覆盖度 |
| 相邻任务 | `fx_rate`（08:22）→ **`monthly_lingxing`（08:25）** → `profit_report`（08:28） | 定时先后 |
| 同源不同接口 | `profit_report` 用领星网页 API 利润报表（近 30 天毛利率）；本任务用 MCP 订单利润报表（按月历史） | 互补，不重复 |
