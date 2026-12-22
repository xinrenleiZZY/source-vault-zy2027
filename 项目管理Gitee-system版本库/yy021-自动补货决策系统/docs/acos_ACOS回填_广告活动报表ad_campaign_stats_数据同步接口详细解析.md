# acos ACOS 回填（来源：广告活动报表 ad_campaign_stats）数据同步任务详细解析

> 任务 key：`acos`　｜　调度标签：🎯 ACOS回填(兜底)　｜　job_id：`sync_acos`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L186-L190)
> 执行入口：[scheduler.py::sync_acos](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L286-L316)
> 核心实现：[scripts/sync_acos.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_acos.py)

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `acos` |
| label | 🎯 ACOS回填(兜底) |
| name（调度器 job name） | `ACOS回填(每日09:00兜底,来源:广告活动报表)` |
| job_id | `sync_acos` |
| runner | `app.tasks.scheduler.sync_acos` |
| 调度 | 每日固定时刻 `("fixed", 9, 0)`，即 **09:00**（兜底） |
| 依赖（depends_on） | `ad_campaign`（广告活动报表必须先完成） |
| 资源锁（resources） | `products.acos`（与 `ad_campaign` 共享，避免两条入口并发清洗同一批字段） |
| 服务站路由 | **无**（本任务只读本地表 `ad_campaign_stats`，不发 HTTP） |
| 日志 sync_type | `acos` |
| 终态判定 | `_finalize(..., total=updated, success=updated, error_keys=("errors",), zero_keys=("updated",))`：有 `errors` 且 `updated==0` → `failed`；有 `errors` 但有更新 → `partial`；无错误但 `updated==0` → `partial` |
| 步骤级子日志 | **无**（`stats` 无 `steps` 键，不写 `level="step"` 子行） |
| 核心产物 | `products.acos_30d`（30 天广告 ACOS，小数口径：`0.2883 = 28.83%`） |

**两条触发入口**（同一实现，互为兜底）：

| 入口 | 时刻 | 调用方式 | 说明 |
|---|---|---|---|
| ① 串联入口 | 08:44 广告活动报表成功后 | [scheduler.py::sync_ad_campaign_report](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L509-L546) 内 `await backfill_acos(force=True)` | 主路径：报表刚落库立刻复算，`force=True` 绕过「报表同步进行中」保护 |
| ② 兜底入口 | 09:00 | `sync_acos` 任务 → `backfill_acos(limit=100000, offset=0, all_=True)` | 串联失败/跳过时补算 |

> 串联入口的触发条件（`scheduler.py:509-546`）：仅当 `_sync(days=30)` 返回 `stats` 且 `not stats.get("errors")` 时才串联；否则 `logger.warning("广告活动报表同步有错误，跳过串联 ACOS 回填")`。

---

## 二、数据来源

### 2.1 本任务不发起 HTTP 请求

输入全部来自 [ad_campaign](file:///e:/ZY2026/yy021-自动补货决策系统/docs/ad_campaign_广告活动报表_领星ad_report_profile_campaign_数据同步接口详细解析.md) 任务已落库的 `ad_campaign_stats` 表。

| 读取的表 / 列 | 含义 |
|---|---|
| `ad_campaign_stats.period_start` / `period_end` | 统计区间（由接口 `report_date` 左右值派生，近 30 天含今天） |
| `ad_campaign_stats.is_summary` | 是否 `data[0]` 汇总行；本任务**只取 `False`**（明细行） |
| `ad_campaign_stats.asin` | 从 `name` 文本提取的 ASIN（派生列） |
| `ad_campaign_stats.spends` | 广告花费 `$` |
| `ad_campaign_stats.sales` | 广告销售额 `$` |

### 2.2 上游接口（由 ad_campaign 任务抓取，此处仅登记）

| 项目 | 内容 |
|---|---|
| URL | `https://gw.lingxingerp.com/pb-newad-web/v2/ad_report/profile/campaign/index` |
| Method | `POST` |
| 鉴权 | 领星 API 服务站 `station_proxy` |
| 服务站路由 | `ROUTE_AD_CAMPAIGN`（`LX_SYNC_STATION_AD_CAMPAIGN`） |
| 统计区间 | 近 30 天（含今天） |
| 落库口径 | 147 个接口字段 1:1 建列 + 派生列 `asin` / `period_start` / `period_end` / `is_summary` / `raw_data` / `synced_at` |
| 幂等 | 同一 `(period_start, period_end)` 先删旧数据再全量写入 |

表结构定义：[ad_campaign_stat.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/ad_campaign_stat.py#L35-L51)。

### 2.3 口径说明（重要）

- **唯一来源**：`ad_campaign_stats`。脚本已明确不再使用领星利润报表 / `historical_monthly_stats` / MCP 作为 ACOS 来源（见 [sync_acos.py 文件头](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_acos.py#L1-L24)）。
- **统计范围 = 全部状态广告活动**：`fetch_asin_totals` 只过滤 `is_summary.is_(False)` 与 `asin IS NOT NULL`，**不按 `state` 过滤**。
  > ⚠️ 历史文档与部分 docstring（`scheduler.sync_acos` 与 `aggregate_acos`）仍写着「投放中（state='enabled'）」或「行已按 enabled 过滤」，属于**过时描述**，一律以代码为准：**全部状态汇总**。
- **ACOS 定义**：`ACOS = Σ花费(spends) / Σ广告销售额(sales)`，按 ASIN 跨广告活动求和后相除（**先求和再相除**，不是各行 ACOS 求平均）。
- **落库精度**：`round(s / a, 6)`，小数口径；`0.2883` 表示 `28.83%`。

---

## 三、参数

### 3.1 任务调用参数（`scheduler.sync_acos`）

| 参数 | 取值 | 说明 |
|---|---|---|
| `limit` | `100000` | 兼容旧签名保留，当前**总是全量重算** |
| `offset` | `0` | 同上 |
| `all_` | `True` | 同上 |
| `keep_missing` | `False`（未传，走默认） | 无报表数据的 ASIN **清空** `acos_30d` |
| `force` | `False`（未传，走默认） | 09:00 兜底入口默认受「报表同步进行中」保护 |

### 3.2 `backfill()` 完整签名（[sync_acos.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_acos.py#L141-L198)）

```python
async def backfill(limit=100000, offset=0, all_=False,
                   keep_missing=False, dry_run=False, force=False) -> dict
```

| 参数 | 默认 | 作用 |
|---|---|---|
| `keep_missing` | `False` | `True` 时无报表数据的 ASIN **保留原值**（不清空人工值） |
| `dry_run` | `False` | 只统计不写库（CLI `--dry-run`） |
| `force` | `False` | 报表同步进行中也强制执行（串联入口固定传 `True`） |

### 3.3 CLI（`python -m scripts.sync_acos`）

| 参数 | 说明 |
|---|---|
| `--limit` / `--offset` / `--all` | 兼容旧参数，当前总是全量重算 |
| `--keep-missing` | 无广告报表数据的 ASIN 保留原值 |
| `--dry-run` | 只统计不写库 |
| `--force` | 报表同步进行中也强制执行 |

### 3.4 下游阈值参数（非本任务参数，但决定 ACOS 的判定后果）

| 参数 | 默认 | 位置 |
|---|---|---|
| `acos_max` | `0.55`（55%） | [new_product_policy.py:59](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/new_product_policy.py#L59)，可被系统参数覆盖（L183-185） |
| `pass_score` | `85` | 四维评分总分门槛（`calc/score.py`） |

---

## 四、返回字段与落库字段

### 4.1 `backfill()` 返回的 `stats` 结构（写入 `sync_logs.stats`）

| 键 | 含义 |
|---|---|
| `source` | 固定 `"ad_campaign_stats"` |
| `period` | 实际使用的统计区间，如 `"2026-10-05 ~ 2026-11-03"` |
| `asins` | 报表中出现的 ASIN 去重数（`fetch_asin_totals` 返回行数） |
| `no_sales` | Σ销售额 ≤ 0 而无法计算 ACOS 的 ASIN 数（分母为 0） |
| `scanned` | 成功算出 ACOS 的 ASIN 数 = `len(mapping)` |
| `updated` | 实际回填到 `products.acos_30d` 的记录数（`rowcount` 累计） |
| `cleared` | 无报表数据被清空为 `NULL` 的记录数 |
| `no_data` | 产品表中有、报表中没有的 ASIN 数（`len(missing)`） |
| `failed` | 失败计数（当前实现恒为 0，异常走外层 `except`） |
| `errors` | 错误信息列表（保护跳过、报表为空等） |

任务级终态：`total = success = stats["updated"]`，`zero_keys=("updated",)`，`error_keys=("errors",)`。

### 4.2 写入字段

| 表.字段 | 类型 | 写入逻辑 |
|---|---|---|
| `products.acos_30d` | `Float` | 命中报表的 ASIN 写入 `Σspends/Σsales`（6 位小数）；无报表数据的 ASIN 写 `NULL`（`keep_missing=True` 时跳过） |

字段定义：[product.py:128](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/product.py#L128)（注释：30 天广告 ACOS，可手动填写）。

> 只更新 `acos_30d` 一列，**不动**任何其它产品字段。

---

## 五、数据加工与幂等策略

### 5.1 处理流水线

```
1. 并发保护   ad_campaign_sync_running(session, stale_minutes=60)
              → sync_logs 中 sync_type='ad_campaign' 且 status='running' 且 started_at >= now-60min
              → 命中且 force=False：写入 errors 并直接返回（不写库）
2. 取最新区间 latest_period(session)
              → ORDER BY period_end DESC, period_start DESC LIMIT 1
              → 无数据：写入 errors 并返回
3. 按 ASIN 汇总 fetch_asin_totals(period_start, period_end)
              → WHERE period_start=?, period_end=?, is_summary IS FALSE, asin IS NOT NULL
              GROUP BY asin → SUM(spends), SUM(sales)
4. 计算      aggregate_acos() → compute_acos(spends, sales) = round(spends/sales, 6)
              → Σsales <= 0 或 Σspends < 0 → 丢弃（该 ASIN 不进入 mapping）
5. 命中集    covered = mapping ∩ products.asin   → 写值
              missing = products.asin - mapping   → 清空（除非 keep_missing）
6. 批量写    _apply_updates()：每 500 条一个 UPDATE ... SET acos_30d = CASE WHEN asin=a THEN v ... END
              → 逐批 commit，rowcount 累计为 updated
7. 清理      missing 每 500 条一段 UPDATE ... SET acos_30d = NULL
              → 仅清 acos_30d 非空的记录，rowcount 累计为 cleared
8. 归档刷新  flush_raw()（本任务自身不产生原始响应，此处为统一收尾）
```

### 5.2 幂等

- **全量覆盖式重算**：每次执行都以「最新统计区间」为唯一输入，`products.acos_30d` 被完整重写一遍，重复执行结果一致；
- **只改命中列**：`_apply_updates` 的 `case(...)` 只对 `chunk` 内 ASIN 赋值，`WHERE asin IN (...)` 保证不会误改其它产品；
- **清空是显式设计**：`missing` 的 ASIN 会被置空，用于清洗历史旧来源（利润报表口径）残留的脏值；若需保留人工填写值，用 `--keep-missing`；
- **非严格全局事务**：按 500 条分批 `commit`，中途失败会留下部分已提交结果，下次执行自动纠正（收敛到同一结果）。

### 5.3 与 ad_campaign 的协同

| 机制 | 说明 |
|---|---|
| 资源锁 `products.acos` | `ad_campaign` 与 `acos` 两个 SyncStep 共享该资源，不会被并发编排同时启动 |
| 进行中保护（60 分钟 stale） | 报表同步耗时约 7 分钟，中途 `ad_campaign_stats` 是「已删 + 部分写入」状态；此时复算会按半截数据大量误清空，故默认跳过 |
| 串联 `force=True` | 串联发生在报表同步的**同一函数内**，此时 `sync_logs` 里 `ad_campaign` 仍是 `running`，必须强制绕过保护 |
| 兜底 09:00 | 覆盖「串联被跳过（有 errors）」「服务重启导致串联中断」两类情况 |

---

## 六、系统内使用位置（精确到文件:函数:行号）

### 6.1 主链路：新品四维评分 → 是否可触发采购

| 位置 | 用途 |
|---|---|
| [calc/common.py::_fetch_acos](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/common.py#L155-L166) | 读取口径封装：`product.acos_30d` 非空则 `float()` 返回，否则 `None`；docstring 明确「唯一来源＝广告活动报表 `ad_campaign_stats`」 |
| [calc/score.py::_ad_dim_score](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L121) | 广告维度得分：`acos is None → 100（缺数据放行）`；`<= acos_max(0.55) → 100`；`> 55% → 0` |
| [calc/score.py::calc_new_product_score_4d](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L182) | 四维权重 `FOUR_DIM_WEIGHTS`：**广告指标(ACOS) 30 分**、近 30 天毛利率 30 分、成本表单件利润 20 分、到货后剩余售卖天数 20 分；总分 ≥ `pass_score(85)` 才可触发采购 |
| [new_product_policy.py::check_acos](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/new_product_policy.py#L878-L894) | 新品加订门槛：`None → 放行（提示补充广告数据）`；`< 55% → 达标`；`≥ 55% → 不达标，终止加订` |

### 6.2 预测与系数

| 位置 | 用途 |
|---|---|
| [calc/forecast.py:487-488](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L487-L488) | `acos = product.acos_30d` → `compute_ad_coeff(ad_ratio, acos)`，把 ACOS 折算成广告系数参与销量预测 |
| [calc/inventory.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py) 新品段 | 首单/加订测算中调用 `check_acos()`、四维评分 |

### 6.3 展示与运维

| 位置 | 用途 |
|---|---|
| [sync_overview.py:176-182](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/sync_overview.py#L176-L182) | 同步总览卡片统计 `products.acos_30d` **非空条数** 与**今日更新条数** |
| [data_source_scan.py:67](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L67) | 数据源台账登记：`products.acos_30d` = `ad_campaign_stats`（近 30 天全部状态 Σ花费/Σ广告销售额）· 每日清洗回填（`scripts/sync_acos.py`） |
| [ai_eval.py:114](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L114) | AI 复评读取 `acos = product.acos_30d` |
| [ai_eval.py:914 / 953](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L914) | 报告输出项「整体ACOS_30d」 |

---

## 七、异常与兜底

| 场景 | 表现 | 兜底 |
|---|---|---|
| 报表同步进行中（60 分钟内 running） | `errors` 追加「广告活动报表同步进行中，跳过本次 ACOS 回填」 | 直接返回、不写库；终态由 `_finalize` 判 `failed`（`updated==0`），09:00 兜底或次日重算 |
| `ad_campaign_stats` 为空 | `errors` 追加「广告活动报表无数据…跳过回填」 | 不清空任何 ACOS（保护历史值） |
| 某 ASIN Σ销售额 ≤ 0（有花费无销售额） | `compute_acos` 返回 None → 不进入 `mapping` | 计入 `no_sales`；若该 ASIN 在 `missing` 中则被清空 |
| 产品有、报表无（`no_data`） | — | 默认清空 `acos_30d`；`--keep-missing` 保留原人工值 |
| `spends` / `sales` 非数值（字符串异常） | `float()` 抛 `TypeError/ValueError` | `compute_acos` 返回 None，该行按 0 参与求和或整体丢弃 |
| 单批 UPDATE 失败 | 异常冒泡 | 外层 `except` → `_record_result(log, "failed", error=e)`；已提交批次保留，下次全量重算纠正 |
| ACOS 为 `NULL` | 下游评分 | `_ad_dim_score` 给 100 分放行、`check_acos` 放行（**不因缺广告数据误杀新品**） |
| ACOS ≥ 55% | 下游判定 | 广告维度 0 分；`check_acos` 不达标 → 终止加订 |
| 串联入口被跳过 | `stats["acos_backfill"]` 缺失 | 09:00 兜底任务独立执行 |

---

## 八、关联接口 / 数据源 / 任务

| 类型 | 对象 | 关系 |
|---|---|---|
| 上游任务 | [ad_campaign](file:///e:/ZY2026/yy021-自动补货决策系统/docs/ad_campaign_广告活动报表_领星ad_report_profile_campaign_数据同步接口详细解析.md) | 唯一数据源；08:44 成功后串联调用本任务（`force=True`） |
| 上游接口 | `POST https://gw.lingxingerp.com/pb-newad-web/v2/ad_report/profile/campaign/index` | 广告活动报表原始数据（近 30 天含今天） |
| 上游表 | `ad_campaign_stats` | 147 个接口字段 1:1 落库 + 派生 `asin` / `period_start` / `period_end` / `is_summary` |
| 上游基础任务 | [base_analysis](file:///e:/ZY2026/yy021-自动补货决策系统/docs/base_analysis_基础数据分析_本地派生计算_数据同步接口详细解析.md) | 与本任务并列，08:45 执行；本任务只写 `acos_30d`，不参与派生字段 |
| 下游表字段 | `products.acos_30d` | 唯一写入目标 |
| 下游模块 | `calc/common._fetch_acos`、`calc/score`、`calc/forecast`、`calc/inventory`、`new_product_policy` | 评分、预测、加订门槛 |
| 下游展示 | `api/v1/sync_overview.py`、`services/data_source_scan.py`、`services/ai_eval.py` | 同步总览、数据源台账、AI 复评 |
| 手动入口 | `python -m scripts.sync_acos [--dry-run] [--keep-missing] [--force]` | 运维排查与人工重算 |
