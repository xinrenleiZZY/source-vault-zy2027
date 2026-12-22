# ad_campaign 广告活动报表（领星新版广告 `ad_report/profile/campaign/index`）数据同步接口详细解析

> 任务 key：`ad_campaign`　｜　调度标签：🎯 广告活动报表　｜　job_id：`sync_ad_campaign`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L172-L176)
> 任务入口：[scheduler.py::sync_ad_campaign_report](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L509-L546)
> 抓取实现：[sync_ad_campaign_report.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py)
> 落库位置：`ad_campaign_stats`
> 模型定义：[ad_campaign_stat.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/ad_campaign_stat.py#L35-L220)
> 服务站路由：[station_registry.py::ROUTE_AD_CAMPAIGN](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/station_registry.py#L94-L95)

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `ad_campaign` |
| label | 🎯 广告活动报表 |
| name（调度任务名） | 广告活动报表(每日,含ACOS串联回填) |
| job_id | `sync_ad_campaign` |
| runner | `app.tasks.scheduler.sync_ad_campaign_report` → 内部 `from scripts.sync_ad_campaign_report import sync_ad_campaign_report` |
| 调度 | 固定时刻 `("fixed", 8, 44)` → **每日 08:44** |
| 依赖（depends_on） | 无（自包含；ACOS 回填在同步成功后串联） |
| 资源锁（resources） | `("ad_campaign", "products.acos")` —— 与 09:00 兜底任务 `acos` 互斥写 `products.acos_30d` |
| 服务站路由 | `ROUTE_AD_CAMPAIGN`（= `ad_campaign`，映射路径 `pb-newad-web/v2/ad_report/profile/campaign/index`） |
| 环境变量 | `LX_SYNC_STATION_AD_CAMPAIGN`；档案本体为 `LX_STATION_<PROFILE>_BASE_URL / _USER_ID / _PASSWORD / _ACCOUNT / _TIMEOUT / _MAX_CONCURRENCY`；统计天数可用 `LX_AD_CAMPAIGN_DAYS`（默认 30）；广告档案可用 `LX_AD_PROFILE_IDS`（逗号分隔） |
| 日志 sync_type | `ad_campaign`（`SyncLog(sync_type="ad_campaign", status="running")`） |
| 落库表 | ① `ad_campaign_stats`（按统计区间先删后写）② 串联回填 `products.acos_30d` |
| 原始响应归档 | `api_raw_responses`，`source="ad_campaign_report"`（注意不是 `ad_campaign`） |
| 是否进「一键全量同步」 | 是 |
| 兜底任务 | `acos`（`fixed 09:00`，用 `ad_campaign_stats` 近 30 天全部状态广告活动复算 `products.acos_30d`） |

任务体执行顺序（[scheduler.py:509-546](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L509-L546)）：

```
1. 写 SyncLog(sync_type="ad_campaign", status="running")
2. from scripts.sync_ad_campaign_report import sync_ad_campaign_report as _sync
3. stats = await _sync(days=30)
     · 默认 end=今天，start=end-(30-1)，即近 30 天（含今天）
     · 按广告档案 profile_ids 逐页抓取（page/length 手动翻页）
     · 首页有数据行 → 先删同 (period_start, period_end) 旧数据 → 分批写入
4. if not stats["errors"] → await backfill_acos(force=True)   # 串联 ACOS 回填
5. _finalize(log, session, stats, error_keys=("errors",), zero_keys=("written",))
6. 任意未捕获异常 → _record_result(log, session, "failed", error=e)
```

终态判定遵循 [scheduler.py::_classify_sync_result](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L66-L100)：

- 某页抓取失败 → `errors` 非空，但前几页已写入（`written > 0`）→ `partial`
- 首页就失败且未写入 → `failed`
- 无错误但 `written == 0`（首页无数据行，主动跳过）→ `partial`
- 正常翻完全部页 → `success`

> 本任务 `stats` **不含 `steps` 键**，不会产生 `level="step"` 子日志；ACOS 串联结果以 `stats["acos_backfill"]` 嵌套在 `stats_json` 里。

`stats` 结构（[sync_ad_campaign_report.py:316-321](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L316-L321)）：

```python
{
  "period_start": "2026-10-05", "period_end": "2026-11-03",
  "profiles": 17, "pages": 265, "total": 26718, "written": 26454,
  "with_asin": 26437,
  "summary_spends": 12345.67, "summary_sales": 45678.9, "summary_acos": 27.03,
  "errors": [], "elapsed_sec": 421.3
}
```

- `total`：接口返回的**原始行数**（含每页首条汇总行，逐页累加）
- `written`：实际入库行数（汇总行只落首屏 1 条 + 数据行去重后）
- `with_asin`：成功从 `name` 提取到 ASIN 的记录数
- `summary_*`：首屏汇总行的花费 / 销售额 / ACOS（仅用于日志与排查）
- `elapsed_sec`：总耗时（实测约 7 分钟，265 页 / 2.6 万行）

---

## 二、请求接口

### 2.1 基本信息

| 项目 | 内容 |
|---|---|
| URL | `https://gw.lingxingerp.com/pb-newad-web/v2/ad_report/profile/campaign/index` |
| 代码常量 | `API_URL`（[L55](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L55-L55)） |
| method | `POST`（[fetch_page L230-L234](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L230-L234)） |
| 鉴权 | 由领星 API 服务站注入登录态；本地 `LX_AUTH_TOKEN` 直连兜底 |
| 服务站路由 | `station_route=ROUTE_AD_CAMPAIGN`（[L233](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L233-L233)） |
| 分页 | **`page + length`**（`offset` 无效），脚本手动逐页请求，不用 `auto_pagination` |
| 每页条数 | `PAGE_SIZE = 100` |
| 翻页上限 | `MAX_PAGES = 1000`（防死循环） |
| 单页重试 | `FETCH_RETRIES = 3`，间隔 `RETRY_SLEEP = 5.0` 秒（[fetch_page_with_retry L247-L260](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L247-L260)） |
| 原始归档 | `collect_raw("ad_campaign_report", resp, url=API_URL, method="POST", params=payload)`（[L235](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L235-L235)）→ `api_raw_responses.source = "ad_campaign_report"`（**每页一条**） |
| 成功判定 | `resp["success"]` 为真；否则 `RuntimeError("服务站[广告活动报表]调用失败: ...")` |

### 2.2 接口实测特性（影响实现，重要）

1. **分页是 `page/length`**：`offset` 无效；100 条/页时全量有两百多页，必须翻到「某页数据行不足一页」为止。
2. **`data[0]` 是本页汇总行**（`campaign_id` / `name` 为空），`data[1:]` 每行一个 ASIN；ASIN 编码写在 `name` 文本里（如 `11.7suggest-...-B07K81R16X-juan`）。
3. **返回体 `total` == 本页返回条数**（含汇总行），不是全量总数，**不能用于判断翻页结束**。
4. **`report_date` 必须是 `"YYYY-MM-DD - YYYY-MM-DD"` 字符串**（空格 + 连字符 + 空格），随调用日期动态生成（写死会查不到数据）。
5. **`acos` 是百分数原值**（`28.83` 表示 28.83%），按原值落库，不做 `/100` 换算。

### 2.3 请求体

`_build_payload(profile_ids, start, end, page, length)`（[L209-L223](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L209-L223)）：

```python
{
  "ads_strategy": [],
  "length": 100,
  "only_over_budget": 0,
  "page": 1,
  "profile_id": "3083715427139638",        # 单值，取 profile_ids[0]
  "profile_ids": ["3083715427139638", "4062935486087199", "…"],  # 全部广告档案
  "report_date": "2026-10-05 - 2026-11-03",
  "search_type": "campaign_name",
  "sort_field": "spends",                  # 按花费排序
  "sort_type": "desc",                     # 倒序
}
```

### 2.4 响应结构

```json
{
  "success": true,
  "data": [
    {"campaign_id": "", "name": "", "spends": 12345.67, "sales": 45678.9,
     "acos": 27.03, "…": "…"},                     // data[0]：本页汇总行
    {"campaign_id": "123456789012345", "name": "…-B07K81R16X-juan",
     "spends": 88.5, "sales": 300.2, "acos": 29.48, "…": "…"}   // data[1:]：数据行
  ]
}
```

- 汇总行：`campaign_id` 为空 → `is_summary=true`，`profile_id/campaign_id` 落空串占位
- 数据行：按 `campaign_id` 去重；`asin` 从 `name` 正则 `B0[A-Z0-9]{8}` 提取
- 每页都返回汇总行，但**只落首屏那一条**（否则唯一键冲突）
- 整行原始 JSON 另存 `raw_data`

---

## 三、请求参数表

| 参数 | 取值 | 含义 / 影响 |
|---|---|---|
| `ads_strategy` | `[]` | 广告策略过滤，空 = 不限 |
| `length` | `100` | 每页条数 |
| `only_over_budget` | `0` | 只看超预算，0 = 不限 |
| `page` | 从 `1` 递增 | 页码（**唯一有效分页参数**） |
| `profile_id` | `profile_ids[0]` | 主广告档案 ID（接口兼容字段） |
| `profile_ids` | 广告档案 ID 列表 | 决定抓取哪些广告账号/店铺 |
| `report_date` | `"YYYY-MM-DD - YYYY-MM-DD"` | 统计区间，动态生成 |
| `search_type` | `campaign_name` | 搜索维度 = 广告活动名称 |
| `sort_field` | `spends` | 按花费排序 |
| `sort_type` | `desc` | 倒序 |

### 3.1 广告档案 ID 解析优先级

`resolve_profile_ids(raw)`（[L194-L201](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L194-L201)）：

```
调用入参（--profile-ids / profile_ids） > 环境变量 LX_AD_PROFILE_IDS > 内置 DEFAULT_PROFILE_IDS（17 个）
```

内置默认档案（[L65-L71](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L65-L71)）：

```text
3083715427139638, 4062935486087199, 3744542569334897, 119957633932180,
1791016073349081, 3909782149300402, 4064449411593938, 1731193833201505,
225395658378431, 1210031584511001, 3111436977130149, 2507915815863480,
4117111188217132, 3055977822208588, 1929413590040105, 362667417913119,
77099981005881
```

### 3.2 统计区间口径

`s y n c_ad_campaign_report(start=None, end=None, days=30)`（[L310-L314](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L310-L314)）：

```python
end_d   = _d(end) or date.today()
start_d = _d(start) or (end_d - timedelta(days=max(days, 1) - 1))
if start_d > end_d:
    start_d, end_d = end_d, start_d
```

- 定时任务固定 `days=30` → `start = today - 29`，即**近 30 天（含今天）**
- CLI 可用 `--days 7` / `--start ... --end ...` 覆盖
- 区间同时写入每条记录的 `period_start / period_end`，并作为幂等删除条件

---

## 四、返回与落库字段表

`ad_campaign_stats` 共 **154 列 = 147 个接口字段（1:1 建列，列名与接口字段名完全一致）+ 7 个派生列**（[模型 L9-L22](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/ad_campaign_stat.py#L9-L22)）。

### 4.1 派生列（接口没有，系统补充）

| 字段 | 类型 | 含义 |
|---|---|---|
| `id` | BigInteger PK 自增 | 系统主键 |
| `asin` | String(16) index | 从 `name` 文本提取的 ASIN（正则 `B0[A-Z0-9]{8}`）；汇总行为 `NULL` |
| `period_start` | Date index | 统计区间起（= 调用 `start`） |
| `period_end` | Date index | 统计区间止（= 调用 `end`） |
| `is_summary` | Boolean index | 是否汇总行（`data[0]`） |
| `raw_data` | Text | 整行原始响应 JSON |
| `synced_at` | DateTime | 本系统写入时间 |

唯一键：`uq_ad_campaign_profile_campaign_period (profile_id, campaign_id, period_start, period_end)`（[L37-L42](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/ad_campaign_stat.py#L37-L42)）；汇总行 `profile_id/campaign_id` 用空串占位。

### 4.2 维度 / 文本标识（15 字段）

`profile_id`（广告档案，String32）、`campaign_id`（广告活动 ID，String32）、`key`（String32）、`name`（活动名称，含 ASIN 文本）、`portfolio_id`、`portfolio_name`、`store_id`、`store_name`、`store_country`、`store_type`、`department_id`、`entity_level_hash`、`meta_uuid`、`step_budget_object_uuid`、`step_budget_template_uuid`

### 4.3 状态 / 配置类文本（22 字段）

`state`、`service_status`、`serving_status`、`ads_type`、`sponsored_type`、`cost_type`、`targeting_type`、`creative_type`、`goal`、`tactic`、`timing_base_value`、`budget_type`、`budget_type_sc`、`bid_optimization`、`bidding_type`、`optimization_entity_type`、`optimization_rule_id`、`optimization_rule_criteria_value`、`optimization_rule_desc`、`site_restrictions_desc`、`recommends`、`oaOrders_percent`、`oaSales_percent`

> `state` 是 ACOS 口径相关字段（历史文档口径曾按 `enabled` 过滤；当前 `scripts/sync_acos.py` 已改为**全部状态**汇总，见 6.1）。

### 4.4 数组 / 对象字段（12 字段，存 JSON 原文）

`tags`、`rule_group_uuids`、`creative_asins`、`applied_templates`、`ad_group_creative_type`、`bidding`、`serving`、`surplus_budget`、`off_amazon_settings`、`site_restrictions`、`optimization_conditions`、`over_budget_data`

### 4.5 布尔字段（3 字段）

`is_apply_rule`、`is_apply_time`、`is_can_forecast`

### 4.6 日期 / 时间字段（8 字段）

| 字段 | 类型 | 含义 |
|---|---|---|
| `start_date` / `end_date` | Date | 活动开始 / 结束日期 |
| `campaign_budget_suggestion_start_date` / `_end_date` | Date | 预算建议区间 |
| `creation_date` | DateTime | 活动创建时间 |
| `last_over_budget_at` | DateTime | 最近超预算时间 |
| `update_ex_at` | DateTime | 接口侧扩展更新时间 |
| `updated_at` | DateTime | 接口侧更新时间 |

### 4.7 核心数值指标（25 字段）

| 字段 | 含义 |
|---|---|
| `spends` | 广告花费（$）—— **ACOS 分子** |
| `sales` | 广告销售额（$）—— **ACOS 分母** |
| `acos` | 广告 ACOS%，接口原值（`28.83` = 28.83%） |
| `roas` | 广告 ROAS 倍数 |
| `orders` / `ad_units` | 广告订单数 / 广告销量 |
| `impressions` / `clicks` | 曝光 / 点击 |
| `ctr` / `cvr` | 点击率% / 转化率% |
| `cpc` / `cpa` | 单次点击成本 / 单次转化成本 |
| `unit_price` | 客单价 |
| `budget` / `daily_budget` | 总预算 / 日预算 |
| `default_bid` / `bid` | 默认竞价 / 竞价 |
| `suggestion_budget` | 建议预算 |
| `target_type` | 定向类型 |
| `is_multi_ad_groups_enabled` | 是否启用多广告组 |
| `ad_group_creative_type_count` | 广告组创意类型数 |
| `avg_impressions_frequency` | 平均曝光频次 |
| `avg_over_budget_time` | 平均超预算时长 |
| `campaign_budget_suggestion_percent_time_in_budget` | 预算建议在预算内时间占比 |
| `top_of_search_impression_share` | 搜索顶部曝光份额 |

### 4.8 归因数值（12 字段）

`direct_sales`、`direct_orders`、`direct_units`、`direct_acos`（直接 ACOS%）、`direct_roas`、`direct_unit_price`、`indirect_sales`、`indirect_orders`、`indirect_units`、`indirect_acos`（间接 ACOS%）、`indirect_roas`、`indirect_unit_price`

### 4.9 品牌 / 站内搜索数值（9 字段）

`branded_search`、`bn_cvr`、`bn_orders`、`bn_sales`、`bn_units`、`bn_total_ad_clicks`、`bn_total_ad_orders`、`bn_total_ad_sales`、`bn_total_ad_units`

### 4.10 视频 / 展示数值（18 字段）

`complete_views`、`video_5second_views`、`video_5second_views_rate`、`view_impressions`、`cumulative_reach`、`dpv`、`dpv_clicks`、`fist_quartile_views`（接口原拼写）、`midpoint_views`、`third_quartile_views`、`unmutes`、`vcpm`、`vcpm_clicks`、`vcpm_impressions`、`vcpm_spends`、`vctr`、`vtr`

### 4.11 投放位数值（6 字段）

`placement_home`、`placement_product_page`、`placement_rest_of_search`、`placement_top`、`timing_tactic_ads_type`、`timing_tactic_entity_type`

### 4.12 百分比数值（17 字段，保留百分数原值）

`spends_percent`、`sales_percent`、`orders_percent`、`clicks_percent`、`impressions_percent`、`ad_units_percent`、`view_impressions_percent`、`direct_sales_percent`、`direct_orders_percent`、`direct_units_percent`、`indirect_sales_percent`、`indirect_orders_percent`、`indirect_units_percent`、`indirect_orders_of_orders_percent`、`bn_orders_percentage`、`bn_sales_percentage`、`bn_units_percentage`

### 4.13 列类型自动映射

`_column_converters()`（[L154-L174](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L154-L174)）遍历 `AdCampaignStat.__table__.columns`，排除 7 个派生列后按列类型绑定转换函数，**接口字段名 == 列名**，新增接口字段只要加列即可自动生效：

| 列类型 | 转换函数 | 规则 |
|---|---|---|
| `Boolean` | `_bool` | bool / 0-1 / `true/false` 字符串 |
| `Float` | `_f` | 去千分位逗号、去 `%`；`"--" / "-" / "null" / "None"` → `None` |
| `DateTime` | `_dt` | `fromisoformat` 或 `%Y-%m-%d %H:%M:%S` |
| `Date` | `_d` | 取前 10 位 `date.fromisoformat` |
| `Text` / `String` | `_text` | 数组/对象 → JSON 原文；bool → `"true"/"false"`；其余 `str()` |

`API_FIELDS = tuple(CONVERTERS)`，即 147 个接口字段。

---

## 五、数据加工与幂等策略

### 5.1 单页拆分与去重

```python
def split_page(items):
    summary = next((it for it in items if not it.get("campaign_id")), None)
    rows = [it for it in items if it.get("campaign_id")]
    return summary, rows
```

（[L263-L267](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L263-L267)）

`page_records(...)`（[L270-L288](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L270-L288)）：

- 汇总行：仅首屏落 1 条（`summary_saved` 标记），后续页丢弃
- 数据行：以 `campaign_id` 为键放入 `seen` 集合去重（翻页期间数据变动可能重复）
- 每条记录经 `_extract` 补派生列：`asin / period_start / period_end / is_summary / raw_data`

### 5.2 幂等：按统计区间先删后写

```python
if not wiped:
    await session.execute(delete(AdCampaignStat).where(
        AdCampaignStat.period_start == start_d,
        AdCampaignStat.period_end == end_d,
    ))
    await session.commit()
    wiped = True
```

（[L359-L368](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L359-L368)）

- **只有首页确认存在数据行后才删除**（`page == 1 and not rows` 时直接 `break`，保留既有数据）
- 删除范围严格限定为同一 `(period_start, period_end)`，不会误删其他区间
- `wiped` 标志保证整个多页流程只删一次

### 5.3 分批写入

`_write_batch`（[L291-L299](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L291-L299)）：

```python
BATCH_SIZE = 150   # 147 列 × 150 ≈ 2.2 万参数，避开驱动参数上限
for i in range(0, len(records), BATCH_SIZE):
    await session.execute(insert(AdCampaignStat), records[i:i + BATCH_SIZE])
    await session.commit()
```

- 两万+ 行不会长时间占用单个大事务
- 中途失败 → 已提交批次保留，`errors` 记录失败页 → 终态 `partial`

### 5.4 翻页终止与进度

| 条件 | 行为 |
|---|---|
| `len(rows) < page_size` | 说明已到最后一页 → `break` |
| `page > max_pages`（默认 1000） | 强制退出（防死循环） |
| 首页 `rows` 为空 | 打印 `[WARN] 首页无数据行，跳过落库` → `break`，不删旧数据 |
| 某页重试 3 次仍失败 | `errors.append("第 N 页抓取失败: ...")` → `break` |
| 进度打印 | 第 1 页及每 `LOG_EVERY=20` 页打印一次（返回条数 / 数据行 / 累计 / 耗时） |

### 5.5 串联 ACOS 回填

```python
if isinstance(stats, dict) and not stats.get("errors"):
    acos_stats = await backfill_acos(force=True)
    stats["acos_backfill"] = acos_stats
else:
    logger.warning("广告活动报表同步有错误，跳过串联 ACOS 回填")
```

（[scheduler.py:527-535](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L527-L535)）

- 只有报表同步**无 errors** 才串联，避免用半截数据清洗 ACOS
- `force=True` 跳过「报表同步中」保护（此时本任务日志仍为 `running`）
- 串联失败不影响报表任务终态，只影响 `products.acos_30d`；09:00 的 `acos` 兜底任务会再算一次

---

## 六、系统内使用位置

| 位置 | 具体用途 |
|---|---|
| [sync_acos.py::latest_period](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_acos.py#L77-L84) | 取 `ad_campaign_stats` 最大的 `period_end / period_start`，作为 ACOS 复算区间 |
| [sync_acos.py::fetch_asin_totals](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_acos.py#L104-L120) | 按该区间 `is_summary=false`、`asin is not null` 分组，`SUM(spends) / SUM(sales)` 得到每个 ASIN 的广告花费与销售额 |
| [sync_acos.py::backfill](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_acos.py#L141-L198) | `acos_30d = Σspends / Σsales`（小数，`0.2883`=28.83%），批量回填 `products.acos_30d`；无数据 ASIN 默认清空 |
| [scheduler.py::sync_ad_campaign_report](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L509-L546) | 每日 08:44 抓取 + 成功后串联 ACOS 回填 |
| [scheduler.py::sync_acos](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L286-L316) | 每日 09:00 兜底：`backfill_acos(limit=100000, offset=0, all_=True)`，串联失败时补算 |
| [calc/common.py:156](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/common.py#L156-L156) | `get_acos_30d()` 读取 `products.acos_30d`（间接消费本表），用于新品 ACOS 门禁与评分-广告维度 |
| [sync_overview.py:190-200](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/sync_overview.py#L190-L200) | 同步总览页展示最新统计区间与行数 |
| [data_source_scan.py:43,67,96-100](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L43-L100) | 数据来源扫描清单：表级来源、`acos_30d` 派生来源、关键字段来源标注 |
| [ad_campaign_stat.py:35-42](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/ad_campaign_stat.py#L35-L42) | 表结构、唯一键、索引定义 |
| [tests/test_ad_campaign_report.py](file:///e:/ZY2026/yy021-自动补货决策系统/tests/test_ad_campaign_report.py) | 校验 147 个接口字段全部建列（`列数 == 接口字段数 + 派生列数`） |

> **不在数据可用性门禁里**：`data_gate.py::CRITICAL_SYNC_TYPES` 只含 `product / product_tags / sales / inventory / purchase_sources / logistics_arrival`，本任务缺失不会阻断计算，只会让 `products.acos_30d` 停留在旧值或被清空。

---

## 七、异常与兜底

| 场景 | 行为 |
|---|---|
| 服务站鉴权失败 / 网络异常 | `fetch_page` 抛错 → `fetch_page_with_retry` 重试 3 次（间隔 5s）→ 仍失败则记 `errors` 并 `break` |
| 首页无数据行 | 打印警告，**跳过落库**，保留既有数据；`written=0` → `partial` |
| 首页有数据、后续页失败 | 已写入批次保留；`errors` 非空 → `partial` |
| 接口返回 `data` 为 dict | 依次尝试 `list / data / items / rows / records` 取列表（[L238-L244](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_ad_campaign_report.py#L238-L244)） |
| 汇总行重复 | 只落首屏 1 条，避免唯一键冲突 |
| 翻页数据重复 | 按 `campaign_id` 去重 |
| ASIN 提取失败 | `asin = NULL`，整行仍落库（计入 `total/written`，不计入 `with_asin`） |
| 数值含千分位/百分号 | `_f` 自动清洗（`"1,234.56"`→`1234.56`，`"28.83%"`→`28.83`） |
| 报表同步失败 | **不串联** ACOS 回填，等 09:00 `acos` 兜底任务 |
| ACOS 复算时报表仍在写 | `ad_campaign_sync_running()` 检测 `sync_logs(sync_type=ad_campaign, status=running, started_at 近 60 分钟)` → 默认跳过（串联时 `force=True` 例外） |
| `ad_campaign_stats` 为空 | ACOS 回填直接 `errors.append("广告活动报表无数据")` 返回，不清空产品值 |
| 写库失败 | 异常冒泡到任务层 → `_record_result("failed")` |

---

## 八、关联接口 / 数据源

| 关联项 | 说明 |
|---|---|
| `acos`（🎯 ACOS回填(兜底)，fixed 09:00） | 下游任务，`depends_on=("ad_campaign",)`，读取 `ad_campaign_stats` 最新区间复算 `products.acos_30d` |
| `products.acos_30d` | 唯一来源 = 本表 `Σspends / Σsales`（近 30 天、全部状态广告活动），小数落库 |
| `sync_acos.py` | ACOS 清洗实现，串联与兜底共用同一 `backfill()` |
| `base_analysis`（🧪 基础数据分析，fixed 08:45） | 依赖 `ad_campaign`，用回填后的 `products.acos_30d` 参与等级 / 生命周期计算 |
| `api_raw_responses` | 每页一条原始响应，`source="ad_campaign_report"`，可回溯请求体与响应 |
| `sync_logs` | 任务级日志 `sync_type="ad_campaign"`；同时被 `sync_acos` 用于检测"报表同步中" |
| `station_registry.py` | `ROUTE_AD_CAMPAIGN` → `LX_SYNC_STATION_AD_CAMPAIGN` → `LX_STATION_<PROFILE>_*` |
| `alembic/versions/0006_ad_campaign_stats.py` | 建表与索引（`asin / is_summary / profile_id / campaign_id / period_start / period_end / (asin, period_start, period_end)`） |
| 领星利润报表 | **不再作为 ACOS 来源**（唯一来源要求），历史回填仅保留销量/毛利/退货口径 |
