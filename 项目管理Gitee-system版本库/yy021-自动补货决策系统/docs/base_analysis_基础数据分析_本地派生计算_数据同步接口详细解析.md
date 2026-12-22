# base_analysis 基础数据分析（本地派生计算，无外部接口）数据同步任务详细解析

> 任务 key：`base_analysis`　｜　调度标签：🧪 基础数据分析　｜　job_id：`sync_base_analysis`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L177-L185)
> 执行入口：[scheduler.py::sync_base_analysis](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L345-L369)
> 核心实现：[foundation.py::refresh_foundation](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/foundation.py#L18-L71)

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `base_analysis` |
| label | 🧪 基础数据分析 |
| name（调度器 job name） | `基础数据分析(每日)` |
| job_id | `sync_base_analysis` |
| runner | `app.tasks.scheduler.sync_base_analysis` |
| 调度 | 每日固定时刻 `("fixed", 8, 45)`，即 **08:45** |
| 依赖（depends_on） | `product`、`product_tags`、`sales`、`inventory`、`purchase_orders`、`box_quantity`、`sales_statistics`、`monthly_lingxing`、`profit_report`、`daily_sales`、`purchase_sources`、`ad_campaign`（共 12 项，全部成功后才启动） |
| 资源锁（resources） | `products.derived`（与其它写派生字段的任务互斥） |
| 服务站路由 | **无**（本步骤不抓任何外部数据，`station_routes=()`） |
| 日志 sync_type | `base_analysis` |
| 终态判定 | `_finalize(..., total=stats["total"], success=total, zero_keys=("total",))`：`total==0`（无启用产品）判 `partial`，异常判 `failed` |
| 步骤级子日志 | **无**。`stats` 里没有 `steps` 键，`_write_step_rows` 不产生 `level="step"` 子行（对比 product / inventory 等抓取任务） |
| 核心产物 | `products.product_stage` / `product_level` / `calc_frequency` / `product_type` / `festival` / `life_cycle` / `sub_category`；表 `semantic_classifications`、`category_semantic_classifications` |

> 本任务是整条同步链的「**收口步骤**」：前面 12 个抓取任务只负责把原始数据落地，本步骤才把原始数据加工成补货计算真正依赖的 6 个判定字段。

任务内部链路（`refresh_foundation` 五步，顺序固定）：

```
1. run_assign_levels()          新老品判定 + SABCD 等级 + 计算频率
2. run_assign_festival()        节日归属 + 产品类型（节日产品/长期产品）
3. 生命周期循环                  生命周期的节日阶段 → products.life_cycle
4. refresh_semantic_classifications()   AI 语义分类（装饰品/非装饰品）→ semantic_classifications
5. refresh_category_semantics()         纸质印刷类二级分类（纸灯笼判定）→ products.sub_category
```

---

## 二、数据来源（本任务无 HTTP 请求）

本任务**不发起任何接口调用**，全部输入来自前序同步任务已落库的表，以及本地人工维护的基础表：

| 数据源 | 来源任务 / 维护方式 | 本任务读取的字段 | 用途 |
|---|---|---|---|
| `products` | `product`（领星 showOnline） | `asin`、`msku`、`tags`、`listing_title`、`product_name`、`list_date`、`category`、`status`、`life_cycle`、`product_stage`、`acos_30d` | 全部派生计算的主表 |
| `product_tags` | `product_tags`（领星 getRelationTagList） | 标签名集合 | `product_type_*_tags` 标签匹配、节日标签映射 |
| `sales_data` | `sales`（领星 showOnline 销量快照） | `sales_qty`、`date` | 去年总销量回退源（`last_year_sales`） |
| `sales_statistics_reports` | `sales_statistics`（领星 sales-statistics 报表） | `trend_data_json`、`total_value` | 去年总销量首选源（`stat_last_year_sales`） |
| `historical_monthly_stats` | `monthly_lingxing`（领星月度回填，source='lingxing'） | 去年各月销量 | 去年总销量第二回退源（`lx_last_year_sales`） |
| `daily_sales_snapshots` | `daily_sales`（逐日销量） | 最新 `snapshot_date` 的 `thirty_volume` | 近 30 天销量 → 年化（annualize 口径）、新品基准日销 |
| `profit_report` 相关表 | `profit_report` | 利润率等 | 供后续评分使用（本任务不直接写） |
| `ad_campaign_stats` | `ad_campaign` | — | 本任务不读 ACOS；ACOS 由 `acos` 任务单独回填 |
| `festival_calendar` | 人工维护 · 手动 | `festival_name`、`festival_start`、`festival_end`、`core_months` | 节日名称识别、生命周期结束日、启动期锚点 |
| `festival_timing` | 人工维护 · 手动 | 节日时间点 | 生命周期阶段换算 |
| `tag_festival_map` | 人工维护 · 手动 | 标签 → 节日 映射 | 标签映射节日 |
| `festival_lifecycle_days` | 人工维护 · 手动 | 各阶段天数（启动期/增长期/热卖期/成熟期/下降期） | 新品年预测的阶段天数 |
| `category_leadtimes` | 人工维护 · 手动 | `level1_category`、`level2_category`、`lead_time_days` | 二级分类（纸灯笼）决定大货工期 |
| DeepSeek（AI） | `semantic_classify` / `category_semantic` | 标题语义 | 装饰品/非装饰品、纸灯笼判定 |

> 数据源口径在同步总览页有登记：[data_source_scan.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L33-L57)（`products.life_cycle` / `product_level` / `calc_frequency` / `product_stage` / `festival` 均标注为「本地计算·每日」）。

---

## 三、参数（配置项）

全部通过 `get_param(session, key)` 读取（来源：系统参数配置表），未配置时使用代码默认值：

| 参数名 | 默认值 | 生效位置 | 作用 |
|---|---|---|---|
| `product_level_mode` | `mixed` | [assign_product_levels.py::run_assign_levels](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/assign_product_levels.py#L108) | 等级口径：`mixed`=老品用去年总销量、新品用年预测；`annualize`=全部用近 30 天销量 ×12 |
| `new_product_base_days` | `3` | `_new_product_forecast` | 新品基准日销的取样天数（`today-3 ~ today-1`） |
| `lifecycle_coeff` | `DEFAULT_LIFECYCLE_COEFF` JSON | `_parse_lifecycle_coeff` | 各生命周期阶段的（预测系数, 安全系数） |
| `long_term_level_safety_factor` | `0.5` | `_new_product_forecast` | 长期产品年预测的保守折扣 |
| `new_product_name_keywords` | 空 | [product_stage.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/product_stage.py#L58) | 品名关键词直接判新品 |
| `product_type_new_tags` | `26年,27年` | `product_stage.py` | 命中即新品（标签精确匹配） |
| `product_type_old_tags` | `19年前,18年前` | `product_stage.py` | 命中即老品 |
| `product_type_long_tags` | `长期,西部牛仔` | [assign_festival_from_tags.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/assign_festival_from_tags.py#L22) | 命中即「长期产品」 |
| `product_type_festival_tags` | 空 | `assign_festival_from_tags.py` | 命中即「节日产品」，并映射节日名 |

生命周期默认系数（[lifecycle.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/lifecycle.py#L23-L40)）：

```python
DEFAULT_LIFECYCLE_COEFF = {
    "启动期": (1.03, 1.0), "增长期": (1.15, 1.15), "热卖期": (1.30, 1.30),
    "成熟期": (1.00, 1.20), "下降期": (0.70, 1.0),
}
```

等级阈值与频率映射（同一文件）：

```python
LEVEL_S_THRESHOLD = 5000   # >= 5000 → S
LEVEL_A_THRESHOLD = 2000   # >= 2000 → A
LEVEL_B_THRESHOLD = 1000   # >= 1000 → B
LEVEL_C_THRESHOLD = 300    # >=  300 → C
LEVEL_D_THRESHOLD = 1      # >=    1 → D，其余 D
LEVEL_FREQUENCY = {"S": "P0", "A": "P1", "B": "P2", "C": "P3", "D": "P4"}
```

---

## 四、写入字段与表

### 4.1 `products`（派生字段）

| 字段 | 类型 | 写入者 | 计算逻辑 |
|---|---|---|---|
| `product_stage` | String(10) | 步骤 1 `run_assign_levels` | 新品/老品，判定顺序见 §5.1 |
| `product_level` | String(5) | 步骤 1 `run_assign_levels` | S/A/B/C/D；无基准销量时 **保持 None**（不清空为 D） |
| `calc_frequency` | String(5) | 步骤 1 `run_assign_levels` | P0~P4，由 `LEVEL_FREQUENCY` 映射；`product_level=None` 时也置 None |
| `product_type` | String(20) | 步骤 2 `run_assign_festival` | 节日产品 / 长期产品 / 未分类 |
| `festival` | String(50) | 步骤 2 `run_assign_festival` | 节日名（长期产品为 None） |
| `life_cycle` | String(20) | 步骤 3 | 启动期/增长期/热卖期/成熟期/下降期；长期产品强制「热卖期」 |
| `sub_category` | String | 步骤 5 `refresh_category_semantics` | 只写自己判定出的 `纸灯笼`，其它二级分类不覆盖 |

字段定义位置：[product.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/product.py#L128-L136)。

### 4.2 `semantic_classifications`（AI 语义分类表）

| 列 | 说明 |
|---|---|
| `asin`（PK） | 产品 ASIN |
| `listing_title` | 参与判定的标题（标题未变则复用缓存，不再调 AI） |
| `semantic_classification` | `装饰品` / `非装饰品` |
| `updated_at` | 更新时间 |

下游消费：`buffer_days()` → 装饰品 **14 天**、非装饰品 **3 天**（[semantic_classify.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/semantic_classify.py#L37)）。

### 4.3 `category_semantic_classifications`（纸质印刷类二级分类表）

| 列 | 说明 |
|---|---|
| `asin`（PK） | 产品 ASIN |
| `listing_title` | 参与判定的标题 |
| `level1_category` | 固定 `纸质印刷类` |
| `semantic_level2` | `纸灯笼` / `非纸灯笼` |
| `applied_sub_category` | 实际写入 `products.sub_category` 的值 |
| `lead_time_days` | 对应大货工期（来自 `category_leadtimes`） |
| `prompt_version` | 当前为 `2`，版本变更会强制重算 |
| `verdict_source` | 判定来源：`product_name` / `product_name_exclude` / `ai` |
| `updated_at` | 更新时间 |

---

## 五、数据加工与幂等策略

### 5.1 步骤 1：新老品 → 等级 → 计算频率

**新老品判定**（[product_stage.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/product_stage.py#L58-L93)，短路顺序）：

1. 品名命中 `new_product_name_keywords` → 新品；
2. `tags` 精确命中 `product_type_new_tags`（默认 `26年,27年`）→ 新品；
3. `tags` 精确命中 `product_type_old_tags`（默认 `19年前,18年前`）→ 老品；
4. `list_date` 距今 ≤ 365 天 → 新品；
5. 以上都不命中 → 沿用 `product.product_stage` 兜底。

**等级口径**（[assign_product_levels.py::run_assign_levels](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/assign_product_levels.py#L108-L247)）：

- `mixed`（默认）：
  - **老品**：去年总销量，三级回退
    1. `stat_last_year_sales`：`sales_statistics_reports` 去年 1/1–12/31，优先 `trend_data_json.main[year].value`，回退 `total_value`；
    2. `lx_last_year_sales`：`historical_monthly_stats`（source='lingxing'）去年各月求和；
    3. `last_year_sales`：`sales_data` 按 `date` 取去年 `sum(sales_qty)`。
  - **新品**：`_new_product_forecast`
    - 基准日销 = `get_base_daily_sales(asin, days=new_product_base_days)`（默认近 3 天，`today-3 ~ today-1`，双源 `sum_daily_sales_dual`）；
    - 长期产品：`base_daily_sales * 365 * long_term_level_safety_factor(0.5)`；
    - 节日产品：`resolve_festival` → `match_festival_name` → `stage_days_by_festival(节日, 年份)` → `new_product_annual_forecast`；
    - 非节日新品 / 拿不到基准日销 / 拿不到阶段天数 → **跳过**，`skipped++`，等级保持 None。
- `annualize`：全部产品用近 30 天快照 `thirty_volume × 12`（`ANNUALIZE = 12.0`）。

**年预测算法**（[lifecycle.py::new_product_annual_forecast](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/lifecycle.py#L60-L95)）：

- 启动期：逐日累加 `predict ** (d/10)`（d=1..n），再乘安全系数；
- 其它阶段：`predict * n`，再乘安全系数。

**写回**：`product_stage`、`product_level`、`calc_frequency`；统计 `stats = {"S":0,"A":0,"B":0,"C":0,"D":0, "skipped":...}`。

### 5.2 步骤 2：节日 + 产品类型

[assign_festival_from_tags.py::run_assign_festival](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/assign_festival_from_tags.py#L22-L65) 对全部启用产品逐条调用 [tag_festival.py::classify_product](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/tag_festival.py#L144-L189)，优先级：

| 优先级 | 条件 | 结果 `(festival, product_type)` |
|---|---|---|
| 0 | 无标签 | `(None, "未分类")` |
| 1 | 命中 `product_type_long_tags`（长期,西部牛仔） | `(None, "长期产品")` |
| 2 | 命中 `product_type_festival_tags` | `(映射节日或标签本身, "节日产品")` |
| 3 | 标准节日/季节标签 | `(节日名/季节类, "节日产品")` |
| 4 | 与 `festival_calendar` 内节日名一致 | `(节日名, "节日产品")` |
| 5 | 其余 | `(None, "长期产品")` |

返回 `{total, festival, festival_changed, type_changed}`。**幂等**：只对「计算结果 != 库中值」的字段赋值，重复执行不产生写放大。

### 5.3 步骤 3：生命周期

遍历全部启用产品（[foundation.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/foundation.py#L36-L52)）：

1. `product_type == "长期产品"` → 强制 `life_cycle = "热卖期"`；
2. `resolve_festival(product, session)` 解析不到节日 → **保持原值不动**；
3. 命中阶段 → `lifecycle_by_festival` 返回阶段名；
4. 在节日区间内但取不到阶段 → 兜底 `下降期`；
5. 只在值变化时写库，`lifecycle_updated` 计数。

阶段定义、阶段天数换算、结束日/启动期锚点全部在 [festival_lifecycle.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/festival_lifecycle.py)：

- `LIFECYCLE_STAGES = ["启动期","增长期","热卖期","成熟期","下降期"]`
- `STAGE_FIELDS` → `launch_stage/growth_stage/hot_period/mature_stage/decline_stage`
- [lifecycle_stage_days](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/festival_lifecycle.py#L119)：支持 `7月`、`8月-9月上旬`、`9月中旬-10月上旬`、`11-12月`、`12月21-25日`、`12月中旬-1月上旬`（跨年），闰年 2 月按 29 天
- [stage_days_by_festival](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/festival_lifecycle.py#L141)：读缓存表 `festival_lifecycle_days`，无记录返回 `None`（**不做推算**）
- [resolve_festival](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/festival_lifecycle.py#L247)：长期产品返回 None；`product.festival` 为空时用 `core_months` 反推季节类
- [lifecycle_by_festival](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/festival_lifecycle.py#L261)：不在任何阶段区间返回 None

### 5.4 步骤 4：AI 语义分类（装饰品/非装饰品）

`refresh_semantic_classifications(session, write=True)`（[semantic_classify.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/semantic_classify.py#L71)）：

- AI 未启用 → 直接返回 `{"skipped": "ai_disabled"}`，不阻断整任务；
- `listing_title` 未变且已有合法分类 → `unchanged`，不重复调模型；
- 并发 8 路调用 DeepSeek；
- 返回 `{total, classified, unchanged, failed}`；
- **幂等**：`asin` 为主键 upsert，仅覆盖本条记录。

### 5.5 步骤 5：纸质印刷类二级分类（纸灯笼）

`refresh_category_semantics(...)`（[category_semantic.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/category_semantic.py#L138)）只处理一级分类 `纸质印刷类` 的产品：

| 优先级 | 条件 | 结论 | `verdict_source` |
|---|---|---|---|
| 1 | 品名含排除词（`灯笼捕光器`） | 非纸灯笼 | `product_name_exclude` |
| 2 | 品名含「灯笼」 | 纸灯笼（**不调 AI**） | `product_name` |
| 3 | 标题 + `prompt_version` 未变 | 复用缓存 | 原来源 |
| 4 | 其余 | AI 判定 | `ai` |

写库约束：**只覆盖自己写入的 `products.sub_category='纸灯笼'`**，人工维护的其它二级分类一律不动。
返回 `{total, classified, unchanged, failed, lantern, sub_category_updated, name_rule_applied, name_exclude_applied, scope_level2}`。

### 5.6 事务与幂等总览

- `refresh_foundation(session, write=True)` 内各步使用 `dry_run=not write`，全部计算完成后 `await session.commit()`（生命周期在步骤 3 末尾提交，语义两步各自提交）；
- 每步都是「**全量重算 + 仅写变化值**」，天然幂等，重复执行结果一致；
- 只处理 `products.status == True` 的产品，下架产品不会被改写。

---

## 六、系统内使用位置（精确到文件:函数:行号）

### 6.1 等级 / 频率 → 补货计算排期

| 位置 | 用途 |
|---|---|
| [calc/schedule.py::get_product_level](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/schedule.py#L54) | 优先读 `calc_frequency` 反推 P0→S … P4→D，再回退 `product_level`，都无 → `"未知"` |
| [calc/schedule.py::get_calculation_frequency_days](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/schedule.py#L61) | ① `calc_frequency` 为纯数字则直接作为天数；② 按等级查 `CALC_FREQUENCIES`；③ 兜底 `CALC_FREQUENCY_DEFAULT` |
| [calc/schedule.py::is_calculation_due](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/schedule.py#L230) | 用上次计算日期 + 频率判断今日是否到期 |
| [calc/flow.py::run_due_calculation](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1949-L2060) | 定时批量补货计算的入口：`level = get_product_level()` → `freq = get_calculation_frequency_days()` → `due = is_calculation_due()`；按 `report_lifecycles` 过滤；5 路并发 `run_single_calculation`；`stats.by_level` 输出每级 total/due/success/failed/frequency_days |

频率口径：**S 每天、A 每 3 天、B 每 5 天、C 每 7 天、D 每 14 天**（可在参数中自定义）。

### 6.2 生命周期 → 补货计算各步骤

| 位置 | 用途 |
|---|---|
| [calc/flow.py:769-789](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L769-L789) | 补货计算 **Step 2「生命周期识别」**：`_identify_lifecycle()` 后若与库中不同则**计算即落库**；同时取 `lifecycle_stage_end()` 作为需求截止参考 |
| [calc/inventory.py::_identify_lifecycle](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L78-L100) | 长期产品→热卖期；无节日→空；命中阶段→阶段名；不在区间→下降期 |
| [calc/inventory.py:577](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L577) | `daily *= LIFECYCLE_FACTORS[life_cycle][0]` —— 生命周期系数直接作用于日均销量 |
| [new_product_policy.py:88-95](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/new_product_policy.py#L88-L95) | `LIFECYCLE_FACTORS`（含「清库存期」(0.50, 1.0)），在 L598 / L983 / L1013 处用于新品首单/加订测算 |
| [calc/forecast.py:543-556](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L543-L556) | `calc_demand_deadline()` 以生命周期截止日约束预测窗口（结合 `is_decoration`） |
| [calc/inventory.py:785-812](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L785-L812) | 新品段：`get_festival_info`、`launch_stage_start`、`is_decoration`、`new_product_decision(...)`（步骤 101 起） |

### 6.3 节日 / 产品类型

| 位置 | 用途 |
|---|---|
| `calc/flow.py::run_single_calculation` | Step 2 之后按 `product_type` / `festival` 决定是否走新品逻辑、是否受节日时间轴约束 |
| [time_axis.py::resolve_lead_time](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/time_axis.py#L515-L571) | 工期匹配顺序：`products.lead_time` → `sub_category` 匹配 `category_leadtimes.level2_category`（优先一级+二级联合）→ `category` 匹配二级 → `category` 匹配一级（有二级明细取最长）→ 兜底 30 天 |
| `festival_lifecycle.lifecycle_end_date / lifecycle_stage_end / launch_stage_start / next_festival_date` | 均以 `festival_calendar.festival_end` 为优先口径，年份需与锚点相差 1 年内；`FORECAST_EXEMPT_FESTIVALS = {长期产品, 感恩节, 圣诞节, 秋季类, 冬季类, 农历新年, 跨年, 情人节}` |

### 6.4 语义分类（装饰品 / 纸灯笼）

| 位置 | 用途 |
|---|---|
| [semantic_classify.py::buffer_days](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/semantic_classify.py#L37) | 装饰品 14 天、非装饰品 3 天的安全缓冲，进入安全库存测算 |
| `calc/inventory.py::is_decoration` | 通过 `get_semantic_classification(asin)` 读取，影响缓冲天数与新品决策分支 |
| `calc/forecast.py:543-556` | 装饰品/非装饰品的需求截止日算法不同 |
| `category_semantic` → `products.sub_category='纸灯笼'` | 经 `resolve_lead_time` 影响大货工期（纸灯笼通常工期更长） |

### 6.5 其它消费方

| 位置 | 用途 |
|---|---|
| [api/v1/calculation.py::trigger_refresh_foundation](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/calculation.py#L1764-L1775) | 页面「刷新基础数据」手动按钮，`_start_job(ops_pipeline.refresh_foundation_only, kind="foundation-refresh")` |
| [ops_pipeline.py::refresh_foundation_only](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ops_pipeline.py#L70-L82) | 手动入口的异步包装，与定时任务调用同一个 `refresh_foundation` |
| [data_source_scan.py:33-57](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L33-L57) | 同步总览页展示这些字段的「来源 / 维护方式 / 更新频率」 |
| [ai_eval.py:442-443](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L442-L443) | AI 复评把 `生命周期`、`产品阶段` 作为判定上下文 |

---

## 七、异常与兜底

| 场景 | 表现 | 兜底行为 |
|---|---|---|
| 去年销量三个来源全为空 | 老品无基准 | `product_level` 保持 None、`calc_frequency` 置 None，`stats["skipped"]++`；下游 `get_product_level()` 返回「未知」，`get_calculation_frequency_days()` 走 `CALC_FREQUENCY_DEFAULT` |
| 新品拿不到近 3 天基准日销（`total<=0` 或无数据） | `get_base_daily_sales` 返回 None | 跳过等级判定，不写 D 级 |
| 新品是节日产品但 `festival_lifecycle_days` 无缓存 | `stage_days_by_festival` 返回 None | 跳过等级判定（**不推算**阶段天数），需人工补 `festival_lifecycle_days` |
| `festival_calendar` 无该节日记录 | 生命周期/时间轴无锚点 | 生命周期保持原值；时间轴按「无时间限制」处理 |
| `resolve_festival` 解析不到节日 | — | 步骤 3 `continue`，不修改 `life_cycle` |
| 在节日区间内但阶段计算失败 | `lifecycle_by_festival` 返回 None | 兜底 `下降期` |
| AI 未配置 / 未启用 | `semantic_classify` 返回 `skipped=ai_disabled` | 该步骤空跑，其余四步照常完成，任务不判失败 |
| AI 单条调用失败 | `failed++` | 保留原有分类/缓存，下轮重试 |
| 无启用产品（`total==0`） | `_finalize` 命中 `zero_keys=("total",)` | 日志判 `partial`，便于发现「产品表异常为空」 |
| 任一步抛异常 | 外层 `try/except` | `_record_result(log, "failed", error=e)`，同步任务标红；已提交的步骤结果保留（步骤级非整体事务） |

---

## 八、关联任务与数据源

**上游（必须全部成功，`depends_on` 12 项）**

| 任务 | 提供的输入 |
|---|---|
| [product](file:///e:/ZY2026/yy021-自动补货决策系统/docs/product_产品同步_领星showOnline_数据同步接口详细解析.md) | ASIN、品名、标题、tags、list_date、category |
| [product_tags](file:///e:/ZY2026/yy021-自动补货决策系统/docs/product_tags_标签同步_领星getRelationTagList_数据同步接口详细解析.md) | 标签体系 |
| [sales](file:///e:/ZY2026/yy021-自动补货决策系统/docs/sales_销量同步_领星showOnline销量快照_数据同步接口详细解析.md) | 历史销量（去年总销量回退源） |
| [inventory](file:///e:/ZY2026/yy021-自动补货决策系统/docs/inventory_库存同步_领星showOnline+FBA库存_数据同步接口详细解析.md) | 库存（后续计算用，本任务不直接读） |
| [purchase_orders](file:///e:/ZY2026/yy021-自动补货决策系统/docs/purchase_orders_采购待到货_领星orderListsV2+storage_lists_数据同步接口详细解析.md) | 在途/待到货 |
| [box_quantity](file:///e:/ZY2026/yy021-自动补货决策系统/docs/box_quantity_箱规同步_领星product_lists_数据同步接口详细解析.md) | 箱规与尺寸重量（计算用） |
| [sales_statistics](file:///e:/ZY2026/yy021-自动补货决策系统/docs/sales_statistics_销售统计_领星sales-statistics_report_list_数据同步接口详细解析.md) | 去年总销量首选源 |
| [monthly_lingxing](file:///e:/ZY2026/yy021-自动补货决策系统/docs/monthly_lingxing_领星月度回填_领星利润报表MCP_数据同步接口详细解析.md) | 去年月度销量第二回退源 |
| [profit_report](file:///e:/ZY2026/yy021-自动补货决策系统/docs/profit_report_经营利润报表_领星bd_profit_report_数据同步接口详细解析.md) | 利润率（评分用） |
| [daily_sales](file:///e:/ZY2026/yy021-自动补货决策系统/docs/daily_sales_逐日销量_领星sales-statistics_report_list_day_数据同步接口详细解析.md) | 近 30 天快照、近 3 天基准日销 |
| [purchase_sources](file:///e:/ZY2026/yy021-自动补货决策系统/docs/purchase_sources_采购计划采购单_领星listNew+purchaseOrderBoard_数据同步接口详细解析.md) | 采购计划/采购单 |
| [ad_campaign](file:///e:/ZY2026/yy021-自动补货决策系统/docs/ad_campaign_广告活动报表_领星ad_report_profile_campaign_数据同步接口详细解析.md) | 广告数据（ACOS 由后续任务回填） |

**下游**

| 消费方 | 消费内容 |
|---|---|
| [acos 任务](file:///e:/ZY2026/yy021-自动补货决策系统/docs/acos_ACOS回填_广告活动报表ad_campaign_stats_数据同步接口详细解析.md) | 与本任务并列，08:44 串联 / 09:00 兜底 |
| 定时补货计算 `run_due_calculation` | 等级→频率、生命周期、节日、产品类型、二级分类工期 |
| 手工单品补货计算 / AI 复评 | 同上，外加 `ai_eval` 的上下文展示 |
| `category_leadtimes` | 由 `sub_category` 联合匹配得到大货工期 |

**人工维护的配套基础表**：`festival_calendar`、`festival_timing`、`tag_festival_map`、`festival_lifecycle_days`、`category_leadtimes` —— 这五张表不在本任务中写入，但本任务的结果强依赖它们，缺失时按 §7 降级。
