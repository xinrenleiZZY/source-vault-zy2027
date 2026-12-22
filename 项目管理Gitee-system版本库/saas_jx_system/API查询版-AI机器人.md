# 自动补货决策系统 API 文档（查询版）

> 版本：2026-11-12  
> 适用对象：需要检索业务数据并回复运营人员的 AI 机器人  
> 接口范围：仅包含只读 GET 接口，不包含同步、计算、写入、修改、删除、推送和文件下载操作。

## 1. 使用说明

### 1.1 服务地址

推荐通过 Web 同源代理访问：

```text
http://192.168.40.34:9100
```

所有业务接口都在 `/api/v1` 下。完整机器可读定义：

```text
http://192.168.40.34:9100/openapi.json
```

后端直连地址为 `http://192.168.40.34:9101`。完整 Swagger 参考：

```text
http://192.168.40.34:9101/docs
```

### 1.2 鉴权

业务接口有两层鉴权，机器人必须同时满足：

1. **门户 JWT**：机器人作为门户用户，请求需携带

```http
Authorization: Bearer <PORTAL_JWT>
```

2. **API Token**：当服务端配置了 `API_AUTH_TOKEN` 时，请求还需要

```http
X-API-Token: <API_AUTH_TOKEN>
```

推荐机器人访问 `http://192.168.40.34:9100/api/v1/...`，由 Next.js 服务端代理自动注入
`X-API-Token`。此时机器人只需携带门户 JWT：

```http
Authorization: Bearer <PORTAL_JWT>
```

如果机器人绕过 9100 直连 `9101`，则必须同时携带门户 JWT 和 `X-API-Token`。
两类凭证均应从密钥配置中读取，不能出现在对话、日志或回复中。

门户 JWT 必须对应真实门户用户，并满足：

- 账号处于启用状态；
- 拥有本系统应用可见范围；
- 被分配了所需页面/功能权限。

### 1.3 请求示例

```bash
curl -G "http://192.168.40.34:9100/api/v1/products/B076CD95WM" \
  -H "Authorization: Bearer ${PORTAL_JWT}"
```

后端直连示例：

```bash
curl -G "http://192.168.40.34:9101/api/v1/products/B076CD95WM" \
  -H "Authorization: Bearer ${PORTAL_JWT}" \
  -H "X-API-Token: ${API_TOKEN}"
```

查询参数中的中文和特殊字符需要 URL 编码。

### 1.4 通用响应规则

- 成功响应直接返回 JSON，没有统一的 `code/data/message` 外层。
- 分页列表通常返回 `{ "total": 数量, "items": [...] }`。
- HTTP `200` 表示查询成功。
- HTTP `400` 表示参数格式或业务校验不通过。
- HTTP `401` 需根据 `detail` 区分：
  - `未登录或登录已过期`、`登录凭证无效`、`门户账号已失效`：门户 JWT 问题；
  - `缺少或错误的 X-API-Token`：服务间 API Token 问题。
- HTTP `403` 表示门户账号可登录，但没有本系统页面或功能权限。
- HTTP `404` 通常表示 ASIN、日期或任务不存在。
- HTTP `422` 表示查询参数类型或日期格式不符合 OpenAPI 定义。
- HTTP `502` 表示外部数据源暂时不可用。
- 错误响应通常为：

```json
{
  "detail": "错误原因"
}
```

### 1.5 时间、数值和状态口径

- 时区：`Asia/Shanghai`。
- 日期：`YYYY-MM-DD`，日期区间均为闭区间，包含开始日和结束日。
- 日期时间：ISO 8601，例如 `2026-10-29T09:30:00`。
- `gross_rate`、`profit_rate`、成本表 `margin` 均为小数：`0.2721` 表示 `27.21%`。
- 金额字段是数值，不使用千分位。利润报表币种跟随领星报表，当前主要站点通常为 USD。
- 采购结论统一为三档：`立即采购`、`观察`、`暂停`。
- 生命周期常见值：`启动期`、`增长期`、`热卖期`、`成熟期`、`下降期`、`未知`。
- 产品等级：`S`、`A`、`B`、`C`、`D`。
- 空值 `null` 表示没有数据或该指标不适用，不能自动解释为 `0`。

## 2. AI 机器人调用规则

AI 应遵守以下规则：

1. 只调用本文件列出的 GET 查询接口。
2. 不调用 POST、PUT、PATCH、DELETE 接口，即使用户要求“执行同步”“重算”“修改参数”或“推送报告”。应回复需要人工在系统中操作。
3. 用户询问具体 ASIN 时，必须保留完整 ASIN；ASIN 不区分大小写，但回复时使用数据返回的大写值。
4. 用户指定时间区间时，不能自行改成近 30 天或最新日期。
5. 用户没有指定计算日期时，可以使用“最新一次计算结果”，但回复必须说明 `calc_date`。
6. 涉及库存、采购建议和利润时，应同时说明数据日期；不能把历史快照说成当前实时值。
7. 回答金额、比例、销量时必须使用接口返回值，不能估算。
8. 回答“为什么采购/为什么不采购”时，以单 ASIN 详情的 `purchase_trigger`、`score_detail`、`steps`、`ai_evaluation` 为依据。
9. 回答“哪些产品需要采购”时，优先使用计算结果概览或日报，不要拉取全部产品后再逐条猜测。
10. 用户问题中的口径与接口字段不一致时，应明确说明使用的是哪个接口及其日期。
11. 对外回复只展示业务结果和必要依据，不展示 Token、内部 ID、原始 JSON、数据库字段名或大型步骤数据。
12. 接口返回 `404` 时，应直接说明无数据，不要编造。接口返回 `502` 时，应说明利润数据源暂不可用，并建议稍后重试。

### 2.1 口径选择

| 用户所问 | 应使用 |
|---|---|
| 当前产品信息、负责人、价格、近 7/14/30 天汇总销量 | 产品详情 |
| 某日期区间的毛利润、毛利率、销量 | 指定区间经营指标 |
| 每日销量明细和趋势 | 日销量 |
| 当前补货建议、建议数量、库存天数、评分、原因 | 单 ASIN 计算详情 |
| 哪些产品立即采购/观察/暂停 | 计算结果概览或今日日报 |
| 库存危险、偏低、健康、过量 | 库存健康 |
| 断货、积压、利润风险 | 采购风险 |
| 海运、空派、快递单件利润和毛利率 | 三渠道成本表 |
| 为什么没有分析某个产品 | 跳过记录、计算漏斗或同步状态 |
| 数据是否为最新 | 同步新鲜度和数据门禁 |

特别区分：

- 产品详情中的 `profit_rate` 是最新一次“近 30 天滚动毛利率”，不是任意区间毛利率。
- 任意区间毛利率必须调用 `/api/v1/analysis/period-profit`。
- 产品详情中的 `seven_volume`、`thirty_volume` 是产品当前快照；每日明细必须调用 `/api/v1/sales/{asin}`。

## 3. 业务问题到接口的映射

| 用户意图 | 首选接口 |
|---|---|
| 查一个 ASIN 的基本资料 | `GET /api/v1/products/{asin}` |
| 按名称、分类、负责人、等级、生命周期找产品 | `GET /api/v1/products` |
| 查指定日期区间毛利润、毛利率、销量 | `GET /api/v1/analysis/period-profit` |
| 查某 ASIN 每日销量 | `GET /api/v1/sales/{asin}` |
| 查某 ASIN 最新采购建议和完整原因 | `GET /api/v1/calculation/results/{asin}/detail` |
| 查所有产品的采购状态和筛选结果 | `GET /api/v1/calculation/results/overview` |
| 查今日采购日报摘要 | `GET /api/v1/calculation/daily-report` |
| 查库存健康分层 | `GET /api/v1/calculation/inventory-health` |
| 查断货、积压、负利润风险 | `GET /api/v1/calculation/risks` |
| 查单产品三渠道成本利润 | `GET /api/v1/calculation/cost-table/{asin}` |
| 查产品历史计算趋势 | `GET /api/v1/calculation/results/{asin}/history` |
| 查某次计算的分步依据 | `GET /api/v1/calculation/results/{asin}/latest/steps` |
| 查最近 AI 采购评估 | `GET /api/v1/ai/latest/{asin}` |
| 查分类标准工期 | `GET /api/v1/category-leadtimes` |
| 查节日、热卖期和生命周期时间点 | `GET /api/v1/festival-calendar` |
| 查负责人的产品 | `GET /api/v1/products?operator=姓名` |
| 查数据是否新鲜、是否可以出采购建议 | `GET /api/v1/ops/sync-freshness`、`GET /api/v1/ops/data-gate` |
| 查为什么当日只算了部分产品 | `GET /api/v1/calculation/run-summary` |

## 4. 核心查询接口

### 4.1 指定区间毛利润、毛利率和销量

```http
GET /api/v1/analysis/period-profit
```

用途：按运营指定日期区间实时查询领星经营利润报表中的 ASIN 汇总。

| 参数 | 必填 | 类型 | 说明 |
|---|---:|---|---|
| `asin` | 是 | string | ASIN |
| `start_date` | 是 | date | 开始日期，含当天 |
| `end_date` | 是 | date | 结束日期，含当天 |

示例：

```http
GET /api/v1/analysis/period-profit?asin=B076CD95WM&start_date=2026-01-01&end_date=2026-04-25
```

响应：

```json
{
  "ASIN": "B076CD95WM",
  "品名": "Moon Boat-EA枫叶1100片 20版-亚拼希",
  "时间段": "2026-01-01 至 2026-04-25",
  "毛利润": 271.74,
  "毛利率": 0.2721,
  "销量": 58
}
```

口径：

- 毛利润来自领星经营利润报表 `grossProfit`。
- 毛利率来自 `grossRate`，为 0~1 小数。
- 销量来自 `totalSalesQuantity`。
- 接口直接按指定日期区间查询，不使用本地 30 天滚动快照推算。
- 毛利率回复为 `27.21%`，不能写 `0.2721%`。

### 4.2 产品详情

```http
GET /api/v1/products/{asin}
```

用途：查产品档案、负责人、产品等级、生命周期、价格、近 7/14/30 天销量和销售额、广告花费、FBA 库存、排名、分类、节日和采购档案。

重点字段：

| 字段 | 含义 |
|---|---|
| `asin`、`product_name` | ASIN 和品名 |
| `operator`、`primary_operator` | 全部负责人和主负责人 |
| `product_level`、`life_cycle`、`product_stage` | 等级、生命周期、新老品 |
| `price` | 当前售价 |
| `profit_rate` | 最新近 30 天滚动毛利率，小数 |
| `seven_volume`、`fourteen_volume`、`thirty_volume` | 当前快照的 7/14/30 天销量 |
| `yesterday_volume` | 昨日销量 |
| `seven_amount`、`thirty_amount` | 7/30 天销售额 |
| `afn_fulfillable_quantity` | FBA 可售 |
| `afn_inbound_shipped_quantity`、`afn_inbound_receiving_quantity` | 计划入库、入库中 |
| `purchase_on_order` | 采购待到货量 |
| `fba_available_days`、`stockout_date` | 领星可售天数和预计售罄日 |
| `lead_time`、`box_quantity`、`min_order_qty` | 工期、箱规、最低采购量 |
| `festival`、`core_months` | 所属节日、核心销售月份 |
| `updated_at` | 产品快照更新时间 |

注意：产品详情是当前档案快照，不是历史计算结果。

### 4.3 每日销量

```http
GET /api/v1/sales/{asin}
```

用途：查询一个 ASIN 的逐日销量和销售额。

| 参数 | 必填 | 默认 | 说明 |
|---|---:|---:|---|
| `start_date` | 否 | 无 | 开始日期 |
| `end_date` | 否 | 无 | 结束日期 |
| `skip` | 否 | `0` | 跳过条数 |
| `limit` | 否 | `100` | 最大 1000 |

响应是数组：

```json
[
  {
    "id": 123,
    "asin": "B076CD95WM",
    "date": "2026-04-25",
    "sales_qty": 8,
    "sales_amount": 135.92,
    "data_source": "lx",
    "created_at": "2026-10-20T08:00:00"
  }
]
```

AI 汇总销量时应自行对返回的 `sales_qty` 求和，并明确实际覆盖的日期范围。若返回条数等于 `limit`，可能还有下一页，应继续使用 `skip` 查询。

### 4.4 单 ASIN 完整计算详情

```http
GET /api/v1/calculation/results/{asin}/detail
```

这是回答“现在要不要补货”“建议采购多少”“为什么这样判断”的首选接口。

| 参数 | 必填 | 说明 |
|---|---:|---|
| `calc_date` | 否 | 指定计算日；不传取最新一次 |

重点响应字段：

| 字段 | 含义 |
|---|---|
| `calc_date`、`is_latest` | 本次计算日期、是否为最新结果 |
| `purchase_level` | 立即采购/观察/暂停 |
| `purchase_score`、`base_score` | 最终评分、原始分 |
| `suggested_qty` | 建议采购数量 |
| `available_stock` | 可用库存 |
| `inventory_days` | 库存可售天数 |
| `replenishment_cycle` | 补货周期 |
| `forecast_total`、`forecast_months` | 预测销量和分月预测 |
| `purchase_trigger` | 采购触发或暂停原因 |
| `batch_plan` | 分批到货/采购计划 |
| `score_detail` | 各维度评分及依据 |
| `profit_rate` | 产品当前近 30 天毛利率 |
| `steps` | 全流程步骤，含输入、输出和原因 |
| `ai_evaluation` | 当日 AI 采购评估 |
| `history` | 该 ASIN 的历史计算摘要 |
| `available_dates` | 可查询的历史计算日期 |

AI 回复建议：

- 先报结论：`purchase_level`。
- 再报建议数量和库存天数。
- 再引用 `purchase_trigger` 或 `score_detail` 中的关键原因。
- 最后说明计算日期 `calc_date`。

没有计算结果时接口返回 `404`。此时应建议用户先执行分析，不能把 `404` 解释为“不需要采购”。

### 4.5 计算结果概览

```http
GET /api/v1/calculation/results/overview
```

用途：按负责人、等级、生命周期、采购结论、日期和 ASIN 批量筛选产品及最新计算结论。

常用参数：

| 参数 | 说明 |
|---|---|
| `keyword` | ASIN、品名或分类模糊搜索 |
| `asins` | ASIN 精确多选，重复参数或逗号分隔，最多 500 个 |
| `operator` | 负责人多选 |
| `product_level` | S/A/B/C/D/未定级 |
| `life_cycle` | 生命周期多选 |
| `purchase_level` | 立即采购/观察/暂停 |
| `calc_date` | 指定单日 |
| `calc_date_from`、`calc_date_to` | 日期区间 |
| `skip`、`limit` | 分页，`limit` 默认 200，最大 1000 |

示例：查询王五负责且当前建议立即采购的产品：

```http
GET /api/v1/calculation/results/overview?operator=王五&purchase_level=立即采购
```

响应：

```json
{
  "total": 1,
  "items": [
    {
      "asin": "B076CD95WM",
      "product_name": "Moon Boat-EA枫叶1100片 20版-亚拼希",
      "operator": "王五",
      "primary_operator": "王五",
      "product_level": "A",
      "life_cycle": "热卖期",
      "product_stage": "老品",
      "calc_date": "2026-10-29",
      "purchase_level": "立即采购",
      "purchase_score": 88.5,
      "base_score": 82.0,
      "suggested_qty": 120,
      "available_stock": 30,
      "inventory_days": 12,
      "replenishment_cycle": 30,
      "purchase_trigger": "库存覆盖不足且总分达到采购门槛",
      "adopted": null
    }
  ]
}
```

多选参数规则：同一参数内是 OR，不同参数之间是 AND。

### 4.6 库存健康

```http
GET /api/v1/calculation/inventory-health
```

用途：按最新计算结果查询库存天数、紧急程度和补货结论。

| 参数 | 说明 |
|---|---|
| `keyword` | ASIN、品名或分类 |
| `operator` | 负责人 |
| `urgency` | 危险/偏低/健康/过量 |
| `purchase_level` | 立即采购/观察/暂停 |
| `skip`、`limit` | 分页 |

响应：

```json
{
  "total": 1,
  "items": [
    {
      "asin": "B076CD95WM",
      "product_name": "Moon Boat-EA枫叶1100片 20版-亚拼希",
      "primary_operator": "王五",
      "product_level": "A",
      "life_cycle": "热卖期",
      "calc_date": "2026-10-29",
      "available_stock": 30,
      "inventory_days": 12,
      "replenishment_cycle": 30,
      "urgency_level": "危险",
      "purchase_level": "立即采购",
      "suggested_qty": 120,
      "purchase_trigger": "库存覆盖不足",
      "score_detail": {}
    }
  ],
  "thresholds": {
    "danger": 15,
    "low": 30,
    "healthy": 90
  }
}
```

分层口径可被系统参数调整，回复阈值时应使用响应中的 `thresholds`，不能写死为 15/30/90。

### 4.7 采购风险

```http
GET /api/v1/calculation/risks
```

用途：一次获取断货、库存积压和负利润风险清单。

响应结构：

```json
{
  "date": "2026-10-29",
  "stockout": [
    {
      "asin": "B076CD95WM",
      "product_level": "A",
      "purchase_level": "立即采购",
      "inventory_days": 12,
      "replenishment_cycle": 30,
      "reason": "库存仅覆盖12天，低于补货周期30天"
    }
  ],
  "overstock": [],
  "profit": []
}
```

每类最多返回 20 条，按风险严重程度排序。这里没有出现的产品，不代表一定健康；需要完整范围时使用库存健康或计算结果概览。

### 4.8 三渠道成本表

```http
GET /api/v1/calculation/cost-table/{asin}
```

用途：按当前成本和售价计算海运、空派、快递三种渠道的单件利润、毛利率和是否盈利。

| 参数 | 必填 | 说明 |
|---|---:|---|
| `price` | 否 | 模拟售价；不传使用产品当前售价 |

重点字段：

- `channels.sea`：海运渠道。
- `channels.air`：空派渠道。
- `channels.express`：快递渠道。
- 每个渠道包含 `freight_fee`、`mc`、`profit`、`margin`、`profitable`。
- `profitable_modes`：可盈利渠道。
- `all_profitable`：是否所有渠道均盈利。
- `conclusion_ok`、`conclusion`：成本表结论。

AI 回复时，应明确这是“成本表单件模拟利润”，不是实际经营利润。实际区间利润使用指定区间经营指标接口。

### 4.9 今日日报

```http
GET /api/v1/calculation/daily-report
```

用途：获取今日采购日报、重点提醒和可选的全部结果明细。

| 参数 | 默认 | 说明 |
|---|---:|---|
| `include_results` | `true` | 是否返回全部结果；只问总览时建议传 `false` |

重点字段：

| 字段 | 含义 |
|---|---|
| `data_date` | 本次日报实际使用的业务数据日期 |
| `data_scope` | `fresh_logic_v1` 或 `latest_fallback` |
| `total_asins` | 纳入日报的产品数 |
| `immediate_count`、`observe_count`、`pause_count` | 三档采购结论数量 |
| `stockout_count` | 断货风险数 |
| `pause_stockout_count` | 暂停但存在断货风险数 |
| `overstock_count` | 库存积压数 |
| `cost_summary` | 三渠道可盈利产品统计 |
| `top_alerts` | 重点提醒，含 ASIN、负责人、评分、建议量、原因 |
| `ai_summary` | 今日 AI 日报总结，可能不存在 |
| `results` | `include_results=true` 时返回的结果明细 |

当 `data_scope=latest_fallback` 时，说明今天没有最新逻辑的计算结果，系统使用了各 ASIN 最近一次结果。AI 必须提示数据并非全部为今日计算。

## 5. 单 ASIN 更多查询

### 5.1 最新计算结果

```http
GET /api/v1/calculation/results/{asin}/latest
```

返回最新一条 `CalculationResult`，适合快速读取评分、采购级别、建议数量和库存天数。若需要完整步骤和原因，应使用 `/detail`。

### 5.2 历史计算结果

```http
GET /api/v1/calculation/results/{asin}/history
```

返回数组，按 `calc_date` 升序。字段包括评分、建议数量、库存天数、采购级别和触发原因，适合回答趋势变化。

### 5.3 最新计算步骤

```http
GET /api/v1/calculation/results/{asin}/latest/steps
```

返回最新计算的 `steps`。每步含：

- `step_no`
- `step_name`
- `status`
- `input`
- `output`
- `reason`
- `computed_at`

适合解释具体计算依据。不要向业务人员直接倾倒所有输入输出，应提炼关键原因。

### 5.4 最近 AI 采购评估

```http
GET /api/v1/ai/latest/{asin}
```

返回最近一次 `purchase_advice`。没有评估时返回：

```json
{
  "status": "none",
  "asin": "B076CD95WM"
}
```

有评估时通常包含 `conclusion`、`reason`、`status`、`model` 等字段。字段结构可能随 AI 提示词版本变化，应以实际响应为准。

### 5.5 原始产品成本覆盖

```http
GET /api/v1/products/{asin}/cost
```

返回：

```json
{
  "asin": "B076CD95WM",
  "overrides": {},
  "table": {}
}
```

`table` 是完整成本计算表，`overrides` 是人工维护的成本覆盖值。AI 回答业务利润时优先使用 `/api/v1/calculation/cost-table/{asin}`，需要追溯原始覆盖参数时使用本接口。

### 5.6 计算结果直接列表

```http
GET /api/v1/calculation/results
```

| 参数 | 默认 | 说明 |
|---|---:|---|
| `asin` | 无 | 精确 ASIN |
| `purchase_level` | 无 | 立即采购/观察/暂停 |
| `skip`、`limit` | `0`、`100` | 分页，最大 1000 |

返回按 `calc_date` 倒序排列的结果数组。该接口适合按 ASIN 或采购级别查历史计算结果；需要组合筛选负责人、等级、生命周期和日期区间时，应使用 `/api/v1/calculation/results/overview`。

## 6. 产品与组合查询

### 6.1 产品列表

```http
GET /api/v1/products
```

常用参数：

| 参数 | 说明 |
|---|---|
| `keyword` | ASIN、品名、分类模糊搜索 |
| `asins` | ASIN 精确多选 |
| `status` | `true` 在售、`false` 停用；不传默认排除停用 |
| `life_cycle` | 生命周期 |
| `product_level` | S/A/B/C/D |
| `category` | 分类 |
| `product_type` | 节日产品/长期产品 |
| `operator` | 负责人 |
| `skip`、`limit` | 分页，默认 50，最大 500 |
| `filters` | 通用字段筛选 JSON |

`filters` 示例：

```json
[
  {
    "field": "thirty_volume",
    "op": "gte",
    "value": 100
  }
]
```

支持的操作符：`eq`、`like`、`range`、`gt`、`gte`、`lt`、`lte`。

### 6.2 ASIN 保留/排除列表

```http
GET /api/v1/products/asin-list
```

| 参数 | 默认 | 说明 |
|---|---:|---|
| `tab` | `available` | `available` 可用、`all` 全部、`keep` 保留、`exclude` 排除 |
| `keyword` | 无 | ASIN 或品名 |
| `skip`、`limit` | `0`、`50` | 分页 |

响应含 `total`、`items`、`list_updated_at`、`last_import_at`。保留或排除列表中可能存在 `in_db=false` 的 ASIN。

### 6.3 生命周期与等级统计

```http
GET /api/v1/products/stats/lifecycle
```

响应：

```json
{
  "total": 168,
  "by_life_cycle": [
    {
      "label": "热卖期",
      "count": 48
    }
  ],
  "by_product_level": [
    {
      "label": "S",
      "count": 30
    }
  ]
}
```

只统计启用产品。

### 6.4 产品成本管理列表

```http
GET /api/v1/products/cost/list
```

支持 `keyword`、`asins`、`operator`、`product_level`、`life_cycle`、`category`、`product_type`、`status`、`skip`、`limit`。

另支持 `filters` 通用字段筛选（JSON 字符串），格式与产品列表一致：

```json
[{"field":"sea_profit","op":"range","min":3,"max":10}]
```

筛选后在服务端分页计数，并同步用于导出中心的数据导出。

每项包含产品档案与三渠道实时成本结果，重点字段：

- `price`、`cost_cny`、`unit_cost_usd`
- `exchange_rate`、`freight_basis`、`weight_kg`
- `freight_sea_cny`、`freight_air_cny`、`freight_express_cny`
- 分拣/FBA费、佣金、P卡、入库配置费、仓储费及仓储体积/费率、广告费、退货/超阈值亏损、附加费
- `sea_freight_usd`、`sea_mc`、`air_freight_usd`、`air_mc`、`express_freight_usd`、`express_mc`
- `sea_profit`、`sea_margin`、`sea_profitable`
- `air_profit`、`air_margin`、`air_profitable`
- `express_profit`、`express_margin`、`express_profitable`
- `profitable_modes`、`all_profitable`
- `overrides`、`table`

### 6.5 商品等级分析

```http
GET /api/v1/analysis/summary
```

| 参数 | 默认 | 说明 |
|---|---:|---|
| `level` | `S` | S/A/B/C/D |

返回：

- `overview`：销量、平均分、断货风险、积压等汇总。
- `distributions`：生命周期、产品类型、节日、采购级别分布。
- `top_sales`：销量 TOP。
- `risks`：断货和积压风险。
- `items`：该等级产品明细。

## 7. 基础资料查询

### 7.1 分类标准工期

```http
GET /api/v1/category-leadtimes
```

分页参数 `skip`、`limit`。响应为数组，字段：

- `level1_category`
- `level2_category`
- `lead_time_min`
- `lead_time_max`
- `notes`

### 7.2 节日日历

```http
GET /api/v1/festival-calendar
```

分页参数 `skip`、`limit`，其中 `limit` 默认 500。

重点字段：

- `festival`：节日名称。
- `festival_date`、`festival_end`：节日日期和结束日期。
- `listing_start`：预计上架开售时间。
- `launch_stage`、`growth_stage`、`mature_stage`、`decline_stage`：生命周期阶段时间。
- `hot_period`、`hot_start_month`、`hot_end_month`：热卖期。
- `festival_kind`：节日类别。

### 7.3 节日生命周期分布

```http
GET /api/v1/festival-calendar/lifecycle-distribution
```

| 参数 | 默认 | 说明 |
|---|---:|---|
| `grades` | `S,A` | 产品等级，逗号分隔 |

响应：

```json
{
  "total": 80,
  "by_lifecycle": {
    "热卖期": 20,
    "成熟期": 15
  },
  "fallback": 45
}
```

这里按节日时间表实时计算，不写回产品档案。

### 7.4 运营人员

```http
GET /api/v1/operators
```

| 参数 | 说明 |
|---|---|
| `keyword` | 姓名、岗位、备注 |
| `status` | 是否启用 |
| `skip`、`limit` | 分页 |

字段：`id`、`name`、`role`、`status`、`feishu_user_id`、`notes`、`created_at`、`updated_at`。

只取姓名列表：

```http
GET /api/v1/operators/distinct-names
```

按运营人员 ID 查询：

```http
GET /api/v1/operators/{operator_id}
```

返回该人员的姓名、岗位、启用状态、飞书用户 ID 和备注。

### 7.5 二级分类语义

```http
GET /api/v1/category-semantics
```

| 参数 | 说明 |
|---|---|
| `only_lantern` | 只看判定为纸灯笼的产品 |
| `keyword` | ASIN、标题、品名 |
| `skip`、`limit` | 分页 |

重点字段：`semantic_level2`、`applied_sub_category`、`verdict_source`、`lead_time_days`。

### 7.6 缓存天数语义分类

```http
GET /api/v1/semantic-classifications
```

返回 `{total, items}`。每项含 `asin`、`listing_title`、`semantic_classification`、`updated_at`。

## 8. 计算运行状态与解释

### 8.1 到期统计

```http
GET /api/v1/calculation/due-stats
```

返回今日启用产品数、到期数及按等级分布。只统计，不执行计算。

### 8.2 下次计算

```http
GET /api/v1/calculation/next-calculation
```

返回 `next_date`、`next_levels`、`next_levels_text`、`due_count` 和 `today`。

### 8.3 当日计算漏斗

```http
GET /api/v1/calculation/run-summary
```

| 参数 | 默认 | 说明 |
|---|---:|---|
| `calc_date` | 今天 | YYYY-MM-DD |

重点字段：

- `enabled_products`：启用产品数。
- `due`、`due_by_level`：到期数及等级分布。
- `allowed_lifecycles`：允许进入计算的生命周期。
- `computed`：实际写入计算结果的数量。
- `skipped_by_gate`：各闸门跳过数量。
- `notes`：口径解释。

### 8.4 静默跳过记录

```http
GET /api/v1/calculation/skip-logs
```

| 参数 | 默认 | 说明 |
|---|---:|---|
| `calc_date` | 今天 | YYYY-MM-DD |
| `gate` | 无 | 如 `节日门禁` |
| `limit` | `200` | 最大 1000 |

重点字段：`asin`、`gate`、`festival`、`festival_name`、`next_festival_date`、`days_until`、`reason`。

### 8.5 排程覆盖

```http
GET /api/v1/calculation/timeline/resets
```

返回当前有效的排程重置列表，每项含 `asin`、`override_last_date`、`target_date`。

### 8.6 任务大厅

```http
GET /api/v1/calculation/task-hall/jobs?limit=200
```

返回任务大厅的多 ASIN、单 ASIN 私发和成本导入任务状态。

重点字段：

- `job_id`
- `kind`、`type_label`
- `status`、`status_label`
- `operator`
- `created_at`、`started_at`、`completed_at`
- `params`
- `progress`
- `result`
- `error`

单任务状态：

```http
GET /api/v1/calculation/jobs/{job_id}
```

其他任务列表：

```http
GET /api/v1/calculation/task-hall/multi/latest
GET /api/v1/calculation/task-hall/single
```

## 9. 数据同步与质量状态

### 9.1 今日同步概览

```http
GET /api/v1/sync-overview
```

返回今日各同步任务最新状态及各数据源内容概览。重点字段：

- `date`
- `tasks[]`：`sync_type`、`label`、`status`、`total_count`、`success_count`、`error_message`、时间。
- `sources[]`：`key`、`label`、`count`、`status`、`detail`。

### 9.2 同步新鲜度

```http
GET /api/v1/ops/sync-freshness?recent=200
```

用于回答“数据更新到哪天”“某类数据是否过期”“最近同步是否失败”。

重点字段：

- `freshness[]`：每张关键表的最新日期、滞后天数、允许滞后天数、是否正常。
- `stale_tables`：过期表清单。
- `latest_sync`：每个同步类型最近一次状态。
- `abnormal_sync`：最近异常同步。
- `healthy`：整体是否健康。

### 9.3 数据门禁

```http
GET /api/v1/ops/data-gate
```

用于回答“当前能不能生成可靠的采购建议”。`ok=false` 时，定时采购计算可能会被阻断。

### 9.4 运维告警

```http
GET /api/v1/ops/alerts?stale_running_hours=2&recent=300
```

返回需要人工处理的过期表、失败同步、长期 running 和成功但 0 条等告警。

### 9.5 单次同步详情

```http
GET /api/v1/ops/sync-run/{run_id}
```

返回一次同步的父任务和步骤级子记录。

### 9.6 同步日志

```http
GET /api/v1/sync-logs
```

| 参数 | 说明 |
|---|---|
| `sync_type` | 同步类型 |
| `status` | running/success/failed/partial |
| `skip`、`limit` | 分页 |

同步类型字典：

```http
GET /api/v1/sync-logs/types
```

## 10. 配置、来源和导出状态

以下接口属于只读后台查询，通常只在业务人员主动询问参数、字段来源或导出任务时使用。

| 接口 | 用途 | 参数 |
|---|---|---|
| `GET /api/v1/config` | 当前业务参数、默认值和说明 | 无 |
| `GET /api/v1/config/audits` | 参数修改历史 | `key`、`limit` |
| `GET /api/v1/data-source` | 数据表字段来源字典 | `category`、`q`、`skip`、`limit` |
| `GET /api/v1/data-source/categories` | 来源字典分组 | 无 |
| `GET /api/v1/export-center/jobs` | 导出工单列表 | `limit` |
| `GET /api/v1/export-center/jobs/{job_id}` | 导出工单状态 | 路径参数 |
| `GET /api/v1/export-center/sources` | 可导出数据源 | 无 |
| `GET /api/v1/app-info` | 应用名称、版本、环境 | 无，免 Token |

## 11. 接口调用策略

### 11.1 单产品问题

推荐调用顺序：

1. `GET /api/v1/products/{asin}`：确认品名、负责人、产品属性。
2. `GET /api/v1/calculation/results/{asin}/detail`：读取最新采购结论。
3. 用户追问成本时：`GET /api/v1/calculation/cost-table/{asin}`。
4. 用户追问历史时：`GET /api/v1/calculation/results/{asin}/history`。
5. 用户追问指定区间利润时：`GET /api/v1/analysis/period-profit`。
6. 用户追问每日销量时：`GET /api/v1/sales/{asin}`。

不要仅凭产品详情给出“应该采购/不应采购”的新结论。采购结论以计算结果接口为准。

### 11.2 批量产品问题

推荐调用顺序：

1. 筛选明确时调用 `GET /api/v1/calculation/results/overview`。
2. 只问今日总体情况时调用 `GET /api/v1/calculation/daily-report?include_results=false`。
3. 只问风险时调用 `GET /api/v1/calculation/risks`。
4. 只问库存分层时调用 `GET /api/v1/calculation/inventory-health`。

分页时必须使用 `total` 判断是否还有数据，不能把第一页当成全部产品。

### 11.3 用户问到“数据是否准确/最新”

推荐调用：

1. `GET /api/v1/ops/sync-freshness`
2. `GET /api/v1/ops/data-gate`
3. 必要时 `GET /api/v1/ops/alerts`

回复应明确：

- 关键数据最新日期。
- 哪些表已过期。
- 当前数据门禁是否允许生成采购建议。

## 12. AI 回复示例

### 12.1 指定区间利润

用户：

> B076CD95WM 在 2026 年 1 月 1 日到 4 月 25 日的毛利润、毛利率和销量怎么样？

调用：

```http
GET /api/v1/analysis/period-profit?asin=B076CD95WM&start_date=2026-01-01&end_date=2026-04-25
```

参考回复：

> B076CD95WM 在 2026-01-01 至 2026-04-25 的毛利润为 271.74，毛利率为 27.21%，销量为 58。数据来自领星经营利润报表。

### 12.2 当前采购建议

用户：

> B076CD95WM 现在要不要补货？补多少？

调用：

```http
GET /api/v1/calculation/results/B076CD95WM/detail
```

参考回复：

> 根据 2026-10-29 的计算结果，B076CD95WM 当前建议数量为 120，库存可用 12 天，低于 30 天补货周期，因此判定为“立即采购”。主要依据是库存覆盖不足且评分达到采购门槛。

具体数值必须来自实际响应，不能照抄示例。

### 12.3 数据异常

用户：

> 为什么今天的数据看起来不对？

调用：

```http
GET /api/v1/ops/sync-freshness
GET /api/v1/ops/alerts
```

参考回复：

> 系统检查发现销量数据最新日期为 2026-10-26，已超过允许滞后时间；同时最近一次销量同步状态为 partial。因此今天部分销量相关结论可能偏低。建议先由管理员处理同步异常后再确认采购结果。

## 13. 明确不允许 AI 调用的操作

以下类型均不在查询版范围内：

- 产品新增、修改、上传、保留、排除。
- 成本新增、修改、导入。
- 计算触发、全量分析、刷新基础数据。
- 反馈、采纳、排程重置、任务创建和取消。
- 同步触发、全量同步、采购单同步。
- 运营人员新增、修改、删除、同步。
- 节日新增、修改、删除、导入、应用生命周期。
- 参数修改。
- 数据来源新增、修改、删除、扫描。
- 日报推送、单 ASIN 报告私发。
- AI 重新评估。
- 导出工单创建、删除和文件下载。
- `POST /api/v1/analysis/period-profit` 等其他只读 POST 变体。

AI 遇到这些需求时，应回复业务人员到系统页面操作，或联系系统管理员，而不是直接调用写接口。
