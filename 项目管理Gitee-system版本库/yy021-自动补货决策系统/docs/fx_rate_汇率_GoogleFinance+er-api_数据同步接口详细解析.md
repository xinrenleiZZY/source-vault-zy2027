# fx_rate 汇率（Google Finance USD/CNY + open.er-api 兜底）数据同步接口详细解析

> 任务 key：`fx_rate`　｜　调度标签：💱 汇率　｜　job_id：`sync_fx_rate`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L136-L138)（`SyncStep("fx_rate", "💱 汇率", ...)`）
> 执行入口：[scheduler.py::sync_fx_rate](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L372-L400)
> 抓取实现：[sync_fx_rate.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_fx_rate.py)
> 落库位置：`config_params` 参数表（`usd_cny_rate` / `cost_exchange_rate` / `fx_updated_at`）
> 参数定义：[config_service.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/config_service.py#L62-L68)

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `fx_rate` |
| label | 💱 汇率 |
| name（调度任务名） | 实时汇率同步(每日) |
| job_id | `sync_fx_rate` |
| runner | `app.tasks.scheduler.sync_fx_rate` |
| 调度 | 固定时刻 `("fixed", 8, 22)` → **每日 08:22**（在主数据批次 `sales_statistics` 08:20 之后，`monthly_lingxing` 08:25 之前） |
| 依赖（depends_on） | 无 |
| 资源锁（resources） | 无（只写参数表，与业务表不冲突） |
| 服务站路由 | 无——**不访问领星**，不走 `station_proxy` |
| 日志 sync_type | `fx_rate`（`SyncLog(sync_type="fx_rate", status="running")`，level 默认 `task`） |
| 落库表 | `config_params`（键值参数表，非业务快照表） |
| 是否进「一键全量同步」 | 是（`schedule` 非空即进 `full_sync_steps()`） |

任务体逻辑（[scheduler.py:372-400](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L372-L400)）：

```
1. 写 SyncLog(sync_type="fx_rate", status="running")
2. from scripts.sync_fx_rate import main as sync_fx
3. result = await sync_fx()          # 返回 {updated, skipped, reason?} 或 {updated, rate}
4. 记录日志：
     skipped=True  → _record_result(status="success", total=0, success=0)
     skipped=False → _record_result(status="success", total=1, success=1)
   result 非空 → stats_json = json.dumps(result)
5. 任意异常 → _record_result(status="failed", error=e)
```

> 口径提示：**汇率抓取失败或开关关闭都记为 `success`（total=0）**，不会把日志标红。
> 需通过 `stats_json.reason`（`fx_realtime_disabled` / `rate_unavailable`）判断是"跳过了"还是"没抓到"。

---

## 二、请求接口

### 2.1 主源：Google Finance USD/CNY 报价页

| 项目 | 内容 |
|---|---|
| URL | `https://www.google.com/finance/quote/USD-CNY` |
| 配置项 | `settings.FX_GOOGLE_URL`（[config.py:197](file:///e:/ZY2026/yy021-自动补货决策系统/app/config.py#L197)），可用环境变量 `FX_GOOGLE_URL` 覆盖 |
| Method | `GET` |
| 鉴权 | 无（公开网页，不需要 Key / Cookie） |
| 请求头 | `User-Agent: Mozilla/5.0`（规避无 UA 被拒） |
| 超时 / 跳转 | `timeout=20` 秒，`follow_redirects=True` |
| 响应类型 | HTML |
| 解析方式 | 正则① `data-last-price="([0-9.]+)"`；正则②兜底 `<span[^>]*>([0-9]+\.[0-9]{4})</span>` |
| 精度 | `round(float(值), 4)`，保留 4 位小数 |

### 2.2 兜底源：open.er-api 汇率 JSON

| 项目 | 内容 |
|---|---|
| URL | `https://open.er-api.com/v6/latest/USD` |
| 配置项 | `settings.FX_ERAPI_URL`（[config.py:198](file:///e:/ZY2026/yy021-自动补货决策系统/app/config.py#L198)），可用环境变量 `FX_ERAPI_URL` 覆盖 |
| Method | `GET` |
| 鉴权 | 无（免费开放接口） |
| 超时 | `timeout=20` 秒 |
| 响应类型 | JSON |
| 取值路径 | `rates.CNY`（以 USD 为基准，1 美元可兑人民币数） |
| 精度 | `round(float(rate), 4)` |

> 触发顺序：先 Google Finance；返回 `None`/抛异常/正则不命中 → 再走 open.er-api；两者都失败 → `fetch_rate()` 返回 `None`。
> 两个源的异常都被 `except Exception` 吞掉并 `print`，不影响主流程。

---

## 三、请求参数

两个接口均为无参 `GET`，没有 query / body。仅固定请求头：

| 参数位置 | 名称 | 取值 | 说明 |
|---|---|---|---|
| Header | `User-Agent` | `Mozilla/5.0` | 仅主源 Google Finance 需要 |
| Path | `USD-CNY` | 固定 | Google Finance 货币对路径（USD 兑 CNY） |
| Path | `v6/latest/USD` | 固定 | er-api 基准币种 USD |

相关环境变量与默认值：

| 环境变量 / 配置项 | 默认值 | 位置 | 作用 |
|---|---|---|---|
| `FX_GOOGLE_URL` | `https://www.google.com/finance/quote/USD-CNY` | [config.py:197](file:///e:/ZY2026/yy021-自动补货决策系统/app/config.py#L197) | 主源地址 |
| `FX_ERAPI_URL` | `https://open.er-api.com/v6/latest/USD` | [config.py:198](file:///e:/ZY2026/yy021-自动补货决策系统/app/config.py#L198) | 兜底源地址 |
| `FX_REALTIME_ENABLED` | `True` | [config.py:196](file:///e:/ZY2026/yy021-自动补货决策系统/app/config.py#L196) | 实时汇率总开关种子值（真正运行时读参数表 `fx_realtime_enabled`） |
| `USD_CNY_RATE` | `7.2` | [config.py:194](file:///e:/ZY2026/yy021-自动补货决策系统/app/config.py#L194) | 运费换算汇率默认值（首次建参数用） |
| `COST_EXCHANGE_RATE` | `6.5` | [config.py:159](file:///e:/ZY2026/yy021-自动补货决策系统/app/config.py#L159) | 成本表汇率默认值（模板口径） |

---

## 四、返回与落库字段

### 4.1 函数返回（`scripts/sync_fx_rate.py::main`）

| 场景 | 返回值 | 日志表现 |
|---|---|---|
| 开关关闭（抓取前校验） | `{"updated": False, "skipped": True, "reason": "fx_realtime_disabled"}` | success，total=0，success=0 |
| 抓取失败 | `{"updated": False, "skipped": True, "reason": "rate_unavailable"}` | success，total=0，success=0 |
| 抓取成功但写前发现开关被关 | `{"updated": False, "skipped": True, "reason": "fx_realtime_disabled"}` | success，total=0，success=0 |
| 正常写入 | `{"updated": True, "skipped": False, "rate": 7.1234}` | success，total=1，success=1 |

### 4.2 落库字段（`config_params`）

| 参数 key | 类型 | 写入值 | 业务含义 | 定义位置 |
|---|---|---|---|---|
| `usd_cny_rate` | str（`set_param` 存字符串，读取时转 float） | `str(rate)`，如 `"7.1234"` | 人民币兑美元汇率，**运费 / 采购单价换算用** | [config_service.py:62](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/config_service.py#L62) |
| `cost_exchange_rate` | str | `str(rate)`，与上一项同值 | **成本表汇率**（三渠道利润模板） | [config_service.py:63](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/config_service.py#L63) |
| `fx_updated_at` | str | `datetime.now().strftime("%Y-%m-%d %H:%M")` | 实时汇率最近更新时间（设置页展示） | [config_service.py:68](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/config_service.py#L68) |

开关参数（不由本任务写入，由设置页维护）：

| 参数 key | 默认 | 说明 |
|---|---|---|
| `fx_realtime_enabled` | `1` | `1/true/yes/on` 视为开启（不区分大小写、自动 strip）；其余视为关闭 |

---

## 五、数据加工与幂等策略

1. **开关双重校验**（[sync_fx_rate.py:51-68](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_fx_rate.py#L51-L68)）：
   - 第一次：抓取前读 `fx_realtime_enabled`，关闭则直接返回，连请求都不发；
   - 第二次：拿到 `rate` 后、写入前再读一次，防止「抓取期间用户关掉开关」仍被覆盖，此时**丢弃本次结果**。
2. **取值归一**：主源优先，兜底源次之；两者结果都 `round(..., 4)`。
3. **幂等**：参数表按 key 覆盖写（`set_param`），同日重复执行结果一致；不存在追加/去重问题。
4. **事务**：三个参数在同一 `async with async_session_factory() as session` 内写入后 `commit()`，要么三个都更新，要么都不更新。
5. **不打原始归档**：本任务不是领星接口，不写 `api_raw_responses`（`collect_raw/flush_raw` 只在领星抓取链路使用）。

---

## 六、系统内使用位置（哪里用到这个汇率）

### 6.1 参数读取：装配新品策略配置

| 位置 | 说明 |
|---|---|
| [_get_new_product_cfg](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/common.py#L70-L90) | 从 `config_params` 读 `usd_cny_rate`（默认 7.2）与 `cost_exchange_rate`（默认 `settings.COST_EXCHANGE_RATE=6.5`）放入 cfg，供各计算模块使用 |
| [apply_config](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/new_product_policy.py#L167-L203) | 用 cfg 覆盖 `new_product_policy._CFG` 模块级默认值 |

### 6.2 采购单价换算（`usd_cny_rate`）

| 位置 | 用途 |
|---|---|
| [unit_cost](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/new_product_policy.py#L216-L228) | `cost_price`（领星 `cg_price`，人民币元/件）÷ `usd_cny_rate` → 美元/件采购单价 |
| [flow.py:244-247](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L244-L247) | 补货决策详情中的采购单价、资金占用展示统一走 `unit_cost` |
| [ai_eval.py:454](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L454) | AI 评估提示词里的「采购单价」字段 |

### 6.3 成本表汇率（`cost_exchange_rate`，缺失回退 `usd_cny_rate`）

| 位置 | 用途 |
|---|---|
| [calc_cost_table](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/new_product_policy.py#L240-L269) | `rate = override.exchange_rate or cost_exchange_rate or usd_cny_rate or 6.5`；`MC = 采购总成本(¥)/rate + 运费(USD)`，据此算三渠道（海运/空派/快递）利润与毛利率 |
| [inventory.py:628-629](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L628-L629) | 库存/补货页成本表 |
| [flow.py:261](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L261)、[423](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L423)、[1176](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1176)、[1884-1885](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1884-L1885) | 决策详情、清货门禁、利益计算 |
| [suggest.py:370](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/suggest.py#L370)、[483](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/suggest.py#L483) | 建议量/建议采购金额计算 |
| [score.py:520](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L520)、[563](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/score.py#L563) | 四维评分中的利润维度 |
| [forecast.py:530](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/forecast.py#L530) | 预测阶段成本表 |
| [special_order_rules.py:231](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/special_order_rules.py#L231) | 特殊订单规则校验 |
| [time_axis.py:426](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/time_axis.py#L426) | 时间轴（采购节点）成本表 |
| [ai_eval.py:336](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L336) | AI 评估输入的成本表 |

### 6.4 设置页与权限

| 位置 | 说明 |
|---|---|
| [config_service.py:62-68](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/config_service.py#L62-L68) | 三个参数 + 开关的展示名/说明/类型定义 |
| [permission_service.py:311-312](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/permission_service.py#L311-L312) | `PUT /api/v1/config/fx_realtime_enabled` 需权限 `func.settings.toggle` |
| [test_fx_realtime_toggle.py](file:///e:/ZY2026/yy021-自动补货决策系统/tests/test_fx_realtime_toggle.py) | 开关取值兼容性单测（1/true/yes/on 与 0/false） |

---

## 七、异常与兜底

| 场景 | 处理 | 结果 |
|---|---|---|
| Google Finance 超时 / 非 200 / 结构变化 | `except` 打印后继续 | 自动切 open.er-api |
| 正则都不命中（页面改版） | `fetch_rate` 视为主源失败 | 切 open.er-api |
| open.er-api 失败 | `except` 打印后返回 `None` | 不写库，保留旧汇率，日志 `reason=rate_unavailable` |
| `fx_realtime_enabled` 关闭 | 抓取前直接返回 | 保留 `usd_cny_rate` / `cost_exchange_rate` 当前值 |
| 抓取途中被关闭 | 写前二次校验，丢弃结果 | 保留旧值，日志 `reason=fx_realtime_disabled` |
| 写参数异常 | 外层 `except` → 日志 `failed` + `error_message` | 事务未提交，旧值不变 |
| 汇率异常值（如 0 / 非数字） | 正则只匹配数字；er-api 取到 0 时 `if rate:` 为假 | 视为抓取失败，不写库 |

> 注意：**抓取失败不会让日志变红**（`skipped=True` → `success, total=0`）。日常巡检应同时看 `stats_json.reason` 与 `fx_updated_at` 是否停滞。

---

## 八、关联接口 / 数据源

| 类型 | 名称 | 关系 |
|---|---|---|
| 上游数据源 | Google Finance `USD-CNY` 报价页 | 主源 |
| 上游数据源 | open.er-api `v6/latest/USD` | 兜底源 |
| 落库 | `config_params`（`usd_cny_rate` / `cost_exchange_rate` / `fx_updated_at`） | 本任务唯一写入目标 |
| 下游消费 | `calc/common.py::_get_new_product_cfg` → `new_product_policy` | 所有成本/利润/建议量计算 |
| 下游消费 | `calc_cost_table` / `unit_cost` | 三渠道利润、采购单价 |
| 同批次任务 | `sales_statistics`（08:20）→ **`fx_rate`（08:22）** → `monthly_lingxing`（08:25） | 定时先后关系（无 depends_on 硬依赖） |
| 前端入口 | 设置页「实时汇率」开关 / 参数页汇率展示 | 手动开关与值查看 |
