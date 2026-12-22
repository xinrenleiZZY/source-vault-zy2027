# purchase_sources 采购计划 / 采购单（领星 `purchase/plan/listNew` + `purchase_report/purchaseOrderBoard`）数据同步接口详细解析

> 任务 key：`purchase_sources`　｜　调度标签：🚚 采购计划/采购单　｜　job_id：`sync_purchase_sources`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L155-L160)
> 执行入口：[scheduler.py::sync_purchase_sources](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L549-L587)
> 抓取实现：[sync_purchase_sources.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py)
> 落库位置：`purchase_plan_items`（计划明细）+ `purchase_order_board`（采购单看板）+ `products.purchase_on_order` / `inventory_snapshots.purchase_on_order`（ASIN 待到货量）
> 模型定义：[purchase_plan_items.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/purchase_plan_items.py#L27-L74)、[purchase_order_board.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/purchase_order_board.py#L22-L48)
> 服务站路由：[station_registry.py::ROUTE_PURCHASE_PLAN / ROUTE_PURCHASE_BOARD](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/station_registry.py#L88-L91)

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `purchase_sources` |
| label | 🚚 采购计划/采购单 |
| name（调度任务名） | 采购计划+listNew+采购单看板(每日) |
| job_id | `sync_purchase_sources` |
| runner | `app.tasks.scheduler.sync_purchase_sources` → 内部 `from scripts.sync_purchase_sources import main` |
| 调度 | 固定时刻 `("fixed", 8, 40)` → **每日 08:40** |
| 依赖（depends_on） | `("product",)` —— 需要产品档案的 `asin / product_name` 才能做品名匹配回写 |
| 资源锁（resources） | `("products.purchase_on_order", "purchase_sources")` —— 与 `purchase_orders`（main 48）互斥写 `products.purchase_on_order` |
| 服务站路由 | `ROUTE_PURCHASE_PLAN`（= `purchase_plan`）+ `ROUTE_PURCHASE_BOARD`（= `purchase_board`） |
| 环境变量 | `LX_SYNC_STATION_PURCHASE_PLAN`、`LX_SYNC_STATION_PURCHASE_BOARD`；档案本体为 `LX_STATION_<PROFILE>_BASE_URL / _USER_ID / _PASSWORD / _ACCOUNT / _TIMEOUT / _MAX_CONCURRENCY` |
| 日志 sync_type | `purchase_sources`（`SyncLog(sync_type="purchase_sources", status="running")`，level 默认 `task`） |
| 落库表 | ① `purchase_plan_items`（整表替换）② `purchase_order_board`（整表替换）③ `products.purchase_on_order`（原子替换）④ `inventory_snapshots.purchase_on_order`（当日快照同步写） |
| 原始响应归档 | `api_raw_responses`，计划 `source="purchase_plan_new"`、看板 `source="purchase_order_board"` |
| 是否进「一键全量同步」 | 是 |
| 手动入口 | 同步中心「🚚 采购计划/采购单」按钮；`sync_logs.sync_type = purchase_sources` |

任务体执行顺序（[scheduler.py:549-587](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L549-L587)）：

```
1. 写 SyncLog(sync_type="purchase_sources", status="running")
2. from scripts.sync_purchase_sources import main as _sync
3. stats = await _sync(dry_run=False)
     脚本内部三步（详见第五节）：
       ① 采购计划 listNew 全量 → purchase_plan_items
       ② 采购单看板 purchaseOrderBoard 全量 → purchase_order_board
       ③ 品名级汇总 ASIN 待到货量 → products.purchase_on_order + inventory_snapshots.purchase_on_order
4. total = stats["plan_items_written"] + stats["board_written"]
5. _finalize(log, session, stats, total=total, success=total,
            source=stats["source"],
            error_keys=("plan_items_error", "board_error", "wait_error", "errors"),
            zero_keys=("plan_items_written", "board_written"))
6. _write_step_rows(...) → 为 plan_items / board / wait_quantity 各写一条 level="step" 子日志
7. 任意未捕获异常 → _record_result(log, session, "failed", error=e)
```

终态判定遵循 [scheduler.py::_classify_sync_result](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L66-L100)：

- 任一步骤报错（`plan_items_error` / `board_error` / `wait_error`）但表已写入（`plan_items_written` 或 `board_written` > 0）→ `partial`
- 任一步骤报错且两张表都 0 行 → `failed`
- 无错误但两张表都 0 行 → `partial`（提示"关键产物为 0"）
- 三步全成功且有数据 → `success`

> 三步是"逐步骤容错"：单步异常只记录到对应 `*_error`，其余步骤继续执行（[main() 注释 L530-535](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L529-L535)）。

---

## 二、请求接口

### 2.1 采购计划明细 listNew

| 项目 | 内容 |
|---|---|
| URL | `https://huizhixin.lingxing.com/api/module/purchase/plan/listNew` |
| 代码常量 | `PLAN_NEW_URL`（[sync_purchase_sources.py:76](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L76-L76)） |
| method | `POST`（由 `station_proxy` 代理） |
| 请求方式 | `station_proxy(url=PLAN_NEW_URL, body=payload, auto_pagination=True, station_route=ROUTE_PURCHASE_PLAN)`（[fetch_plan_new L172-208](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L172-L208)） |
| 鉴权 | 领星登录态由 API 服务站服务端注入（本地直连兜底时由 `lx_station` 登录拿 Cookie） |
| 分页 | `auto_pagination=True`：服务站按 `PAGE_SIZE=500` 逐页拉全量后合并返回 |
| 原始归档 | `collect_raw("purchase_plan_new", resp, url=PLAN_NEW_URL, method="POST", params=body)` |
| 失败判定 | `resp["success"]` 为假 → `RuntimeError("服务站[采购计划listNew]调用失败: ...")` |

### 2.2 采购单看板 purchaseOrderBoard

| 项目 | 内容 |
|---|---|
| URL | `https://huizhixin.lingxing.com/api/purchase_report/purchaseOrderBoard` |
| 代码常量 | `BOARD_URL`（[sync_purchase_sources.py:77](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L77-L77)） |
| method | `POST`（由 `station_proxy` 代理） |
| 请求方式 | `station_proxy(url=BOARD_URL, body=payload, auto_pagination=True, station_route=ROUTE_PURCHASE_BOARD)`（[fetch_board L149-168](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L149-L168)） |
| 时间窗口 | `time_type="1"`，默认 `start_date = 今天-3个月`、`end_date = 今天`；`--board-all` 时起始 `2000-01-01`（[BOARD_LOOKBACK_MONTHS=3 / BOARD_ALL_START L80-85](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L80-L85)） |
| 分页 | `auto_pagination=True`，`offset/length = 0/500` 起翻 |
| 原始归档 | `collect_raw("purchase_order_board", resp, url=BOARD_URL, method="POST", params=body)` |
| 失败判定 | `resp["success"]` 为假 → `RuntimeError("服务站[采购单看板]调用失败: ...")` |

### 2.3 服务站与兜底

- 路由注册：[station_registry.py L88-91](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/station_registry.py#L88-L91)
  - `ROUTE_PURCHASE_PLAN = "purchase_plan"` → `LX_SYNC_STATION_PURCHASE_PLAN`，后端路径 `api/module/purchase/plan/listNew`
  - `ROUTE_PURCHASE_BOARD = "purchase_board"` → `LX_SYNC_STATION_PURCHASE_BOARD`，后端路径 `api/purchase_report/purchaseOrderBoard`
- `stats["source"]`：两条路由都启用服务站时为 `"station"`，否则 `"mixed"`（[L536-541](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L536-L541)）。
- 服务站不可用时由 [lx_station.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/lx_station.py#L1-L120) 走本地直连兜底（`POST /api/user/login` + `POST /api/proxy`）。

---

## 三、请求参数表

### 3.1 采购计划 listNew —— `_plan_new_payload(offset, length, seq)`（[L136-145](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L136-L145)）

| 参数 | 取值 | 含义 |
|---|---|---|
| `offset` | 首页 `0`，服务站自动递增 | 分页偏移 |
| `length` | `PAGE_SIZE=500` | 每页条数 |
| `sort_field` | `"creator_time"` | 按创建时间排序 |
| `sort_type` | `"desc"` | 倒序（新计划在前） |
| `status` | `""` | 不限状态 |
| `country_code` | `[]` | 不限国家 |
| `sids` | `[]` | 不限店铺 |
| `wids` | `[]` | 不限仓库 |
| `search_field_time` | `"creator_time"` | 时间筛选字段 |
| `search_field` | `"product_name"` | 默认搜索字段=品名 |
| `search_value` | `""` | 不搜索（全量） |
| `senior_search_list` | `"[]"` | 高级搜索为空 |
| `audit_uid` | `[]` | 不限审核人 |
| `gtag_ids` | `""` | 不限标签 |
| `is_related_process_plan` | `""` | 不限"关联加工计划" |
| `is_relate_shipment_plan` | `""` | 不限"关联发货计划" |
| `is_combo` | `""` | 不限组合品 |
| `creator_uids` | `[]` | 不限创建人 |
| `purchaser_id` | `[]` | 不限采购员 |
| `cg_uids` | `[]` | 不限采购组 |
| `cids` | `[]` | 不限类目 |
| `bids` | `[]` | 不限品牌 |
| `purchase_status` | `""` | 不限采购状态 |
| `is_urgent` | `""` | 不限加急 |
| `supplier_ids` | `[]` | 不限供应商 |
| `req_time_sequence` | `"/api/module/purchase/plan/listNew$${seq}"` | 领星防重放序号，首页 `seq=1` |

> 说明：该 payload 不带日期区间 —— **采购计划是全历史全量拉取**；"最近 3 个月"的窗口是在第五节的待到货量计算阶段、用外层分组 `create_time` 做的本地过滤（`PLAN_LOOKBACK_MONTHS=3`，[L84-85](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L84-L85)）。

### 3.2 采购单看板 purchaseOrderBoard —— `_board_payload(offset, length, seq, start_date, end_date)`（[L114-121](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L114-L121)）

| 参数 | 取值 | 含义 |
|---|---|---|
| `receive_status` | `""` | 不限收货状态 |
| `time_type` | `"1"` | 时间维度=创建时间 |
| `start_date` | 默认 `今天-3个月`（月份对齐，跨月不足取月末，见 `_months_ago`） | 起始日期 |
| `end_date` | 默认今天 | 结束日期 |
| `sid` | `""` | 不限店铺 |
| `cg_uid` | `""` | 不限采购组 |
| `product_id` | `[]` | 不限商品 |
| `offset` / `length` | `0` / `500` | 分页 |
| `search_field` | `"sku"` | 搜索字段=SKU |
| `search_value` | `""` | 不搜索（全量） |
| `senior_search_list` | `[]` | 高级搜索为空 |
| `sort_field` / `sort_type` | `""` / `""` | 默认排序 |
| `range_select` | `"[]"` | 区间选择为空 |
| `display_dimension` | `"detail"` | **明细行维度**（每个采购单商品一行） |
| `req_time_sequence` | `"/api/purchase_report/purchaseOrderBoard$${seq}"` | 防重放序号，首页 `seq=1` |

---

## 四、返回与落库字段表

### 4.1 采购计划 listNew 响应结构 → `purchase_plan_items`

响应顶层为 `{success, data: [分组], ...}`，`data` 是**采购计划单（分组）数组**，每组含 `items` 明细数组。
解析时逐组平铺：给每条 item 追加外层字段 `_group_id / _ppg_sn / _ppg_sn_id / _group_status / _create_time`（[fetch_plan_new L188-208](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L188-L208)）。

| 表字段 | 来源（响应字段） | 类型 | 用途 |
|---|---|---|---|
| `plan_sn` | `items[].plan_sn` | String(50) | 明细计划编号（待到货量按此关联采购单明细） |
| `plan_id` | `items[].plan_id` | String(50) | 明细业务 ID（如 `1_PP260904002`） |
| `ppg_sn` | 外层 `group.ppg_sn` | String(50) | 采购计划单号 |
| `ppg_sn_id` | 外层 `group.ppg_sn_id` | String(50) | 采购计划单业务 ID |
| `group_id` | 外层 `group.id` | BigInteger | 外层分组元素 ID |
| `create_time` | 外层 `group.create_time` | String(50) | 计划单创建时间（**3 个月窗口按此过滤**） |
| `product_id` | `items[].product_id` | BigInteger | 领星商品 ID |
| `product_name` | `items[].product_name` | Text | **品名（待到货量匹配主键）** |
| `product_model` | `items[].product_model` | String(100) | 产品型号 |
| `sku` / `fnsku` | `items[].sku` / `fnsku` | String | 本地 SKU / FNSKU |
| `brand_name` / `category_name` | `items[].brand_name` / `category_name` | String | 品牌 / 类目 |
| `supplier_id` / `supplier_name` | `items[].supplier_id` / `supplier_name` | BigInt / String | 供应商 |
| `purchaser_id` / `purchaser_name` | `items[].purchaser_id` / `purchaser_name` | BigInt / String | 采购员 |
| `cg_uid` | `items[].cg_uid` | BigInteger | 采购组 UID |
| `sid` / `wid` / `wid_name` / `warehouse_name` | 同名 | BigInt / String | 站点 / 仓库 |
| `quantity_plan` | `items[].quantity_plan` | Integer | **计划采购量（待采购/部分采购直接取此值）** |
| `quantity_purchased` | `items[].quantity_purchased` | Integer | 已采购数量 |
| `cases_num` / `quantity_per_case` | 同名 | Integer | 箱数 / 每箱数量 |
| `pp_id` | `items[].pp_id` | BigInteger | 采购计划 ID |
| `is_urgent` / `is_combo` / `is_aux` / `has_relation_order` | 同名 | Integer | 加急 / 组合 / 辅料 / 是否有关联采购单 |
| `expect_arrive_time` | `items[].expect_arrive_time` | String(50) | 预计到货时间 |
| `status` / `status_text` / `group_status` | `items[].status` / `status_text` / 外层 `group_status` | Int / String | 状态编码 / 状态文本（待采购/已完成/部分采购/已作废） |
| `row_index` | `items[].row_index` | Integer | 行序号 |
| `raw_data` | 整条 item JSON | Text | 原始兜底（不丢任何字段） |
| `fetch_date` | 抓取当天 | Date | 抓取日期（新鲜度门禁用） |
| `created_at` | `datetime.now` | DateTime | 落库时间 |

> 模型注释见 [purchase_plan_items.py L31-L74](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/purchase_plan_items.py#L31-L74)；数值经 `_to_int` 统一清洗（去千分位、空值→None，[L274-280](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L274-L280)）。

### 4.2 采购单看板 purchaseOrderBoard 响应 → `purchase_order_board`

响应 `data` 是**扁平行列表**（`display_dimension="detail"` 下一行=一个采购单商品），`total` 为总数（[fetch_board L166-168](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L166-L168)）。

| 表字段 | 来源（响应字段） | 类型 | 用途 |
|---|---|---|---|
| `purchase_order_sn` | `purchase_order_sn` | String(50) | 采购单号 |
| `relation_plan` | `relation_plan` | String(50) | 关联采购计划编号 |
| `product_id` | `product_id` | BigInteger | 领星商品 ID |
| `asin` | `model`（**仅当 10 位字母数字**才落库，否则置 NULL） | String(20) | ASIN；`model` 被填备注文字时不污染 asin 列 |
| `product_name` | `product_name` | Text | 品名 |
| `sku` / `msku` / `fnsku` | 同名 | String | SKU / MSKU / FNSKU |
| `purchase_quantity` | `purchase_quantity` | Integer | 采购数量 |
| `receive_quantity` | `receive_quantity` | Integer | 已收数量 |
| `quantity_diff` | `quantity_diff` | Integer | 待到货量（采购数-已收数） |
| `wait_quantity` | `wait_quantity` | Integer | 待发货数量 |
| `status` | `status` | Integer | 状态编码 |
| `expect_arrive_time` | `expect_arrive_time` | String(50) | 预计到货时间 |
| `create_time` / `finish_time` | 同名 | String(50) | 创建时间 / 完结时间 |
| `country` | `country` | String(50) | 国家 / 站点 |
| `raw_data` | 整行 JSON | Text | 原始兜底（备注信息的原始值在此） |
| `fetch_date` | 抓取当天 | Date | 抓取日期 |
| `created_at` | `datetime.now` | DateTime | 落库时间 |

> ASIN 清洗规则见 [L300-304](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L300-L304)：`re.fullmatch(r"[A-Za-z0-9]{10}", model)` 不匹配则 `asin=None`。

### 4.3 ASIN 待到货量 → `products.purchase_on_order` / `inventory_snapshots.purchase_on_order`

| 目标字段 | 写入规则 |
|---|---|
| `products.purchase_on_order`（[product.py:85](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/product.py#L85-L85)） | 按 `product_name` 精确匹配（`strip()`）后整表**原子替换**：先清零全部非 0 行，再写 {asin: qty} |
| `inventory_snapshots.purchase_on_order`（[inventory.py:25](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/inventory.py#L25-L25)） | 当天 `snapshot_date` 行先统一清 0，再按 asin 回写；当天行不存在则新建（FBA 各列填 0） |

---

## 五、数据加工与幂等策略

### 5.1 三步编排（[main L529-617](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L529-L617)）

```
① _run_plan()  ┐
② _run_board() ┘ asyncio.gather 并发（写不同表，互不冲突）
③ sync_asin_wait_quantity()  等 ①② 完成后串行执行（依赖两者落库结果）
```

每步独立 `try/except`，把 `{ok,total,written,start_ms,end_ms,ms}` 或 `{ok:false,error}` 写入 `stats["steps"]`，最终由 `_write_step_rows` 生成 `level="step"` 子日志（[scheduler.py:135-175](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L135-L175)）。

并发子步骤携带相对父任务的 `start_ms/end_ms` 偏移，`_write_step_rows` 据此还原真实起止时间，而不是按顺序累加。

### 5.2 整表替换幂等（两张明细表）

```python
# 采购计划（L265-271）
async with async_session_factory() as s:
    await s.execute(delete(PurchasePlanItem))     # 全表删
    for rec in records: s.add(PurchasePlanItem(**rec))
    await s.commit()

# 采购单看板（L327-333）
async with async_session_factory() as s:
    await s.execute(delete(PurchaseOrderBoard))   # 全表删
    for rec in records: s.add(PurchaseOrderBoard(**rec))
    await s.commit()
```

- **先删后写、同一事务**：要么全量新数据，要么保留旧数据；`fetch_date` 统一记为当天。
- 失败保护：抓取异常发生在删除之前（`fetch_*` 先抛错），因此"抓取失败 → 旧数据原样保留、`fetch_date` 停在旧日期"，`data_gate` 据此判定过期。
- `--dry-run` 只在抓取后打印条数，不进入写库分支（[L218-219](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L218-L219)、[L294-295](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L294-L295)）。

### 5.3 ASIN 待到货量：品名级三步汇总（[L427-526](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L427-L526)）

**步骤 1 —— 计划明细按品名归集**（[`_plan_3m_by_name` L337-359](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L337-L359)）：

- 只取 `status_text ∈ ("已完成", "待采购", "部分采购")`（`PLAN_STATUSES`）且 `plan_sn` 非空的明细。
- 时间窗口：外层 `create_time >= 今天-3个月`（`_months_ago(3)`；`_within_lookback` 只比较前 10 位日期）。
- 产出：`{品名: [(plan_sn, status_text, quantity_plan), ...]}` —— 一个品名可对应 n 个计划编号。

**步骤 2 —— 按计划编号状态分支取值**：

| 计划状态 | 取值规则 |
|---|---|
| `待采购` / `部分采购`（`PLAN_DIRECT_STATUSES`） | 直接取计划采购量 `quantity_plan` |
| `已完成` | 用 `plan_sn` 去 `purchase_order_item` 子表取 `quantity_receive`；取不到则计 0 |

采购单明细子表的取值细节（[`_item_wait_by_plan` L362-424](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L362-L424)）：

1. 关联 `purchase_orders`，**订单主表 `status_text = "已作废"` 的明细整体剔除**（`CANCELLED_ORDER_STATUS`）——即使计划仍停留在"已完成"。
2. 命中「采购明细品名舍弃匹配词」或价格低于「采购明细价格舍弃阈值」的明细剔除（[purchase_item_match.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/purchase_item_match.py#L1-L75)）：
   - 参数名：`purchase_detail_name_exclude_keywords`、`purchase_detail_price_discard_threshold`（参数页配置）
   - 舍弃词支持中英文逗号 / 分号 / 换行分隔，大小写不敏感
   - 价格阈值严格 `<` 才剔除；价格缺失或无法解析时**保留**该明细
3. 同一 `plan_sn` 下多行（主产品 + 说明书/背卡/松紧绳等子件）**不求和**：
   - 取 `price` **最大**那一行的 `quantity_receive`
   - 若该 `plan_sn` 下所有行 `price` 均为空 → 才回退为原始求和
   - 单行时直接取其 `quantity_receive`

**步骤 3 —— 按品名合计并写回**：

```
for 品名, plans in name_plans:
    total = Σ(按状态分支取到的值)
    wait_by_name[品名] = total

for asin, product_name in products:
    qty = wait_by_name.get(product_name.strip(), 0)
    if qty > 0: wait_by_asin[asin] = qty      # 取不到即 0，不写
```

- **匹配侧只按品名取最终数值，没有降级兜底**（[L461-468](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L461-L468)）。
- 只写 `qty > 0` 的 ASIN；其余靠"清零"保证归零。

**写库（两段事务）**：

1. `replace_purchase_on_order(async_session_factory, wait_by_asin)` —— **原子替换**（[db_bulk.py:141-169](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/db_bulk.py#L141-L169)）
   - 清零 + 写入放在**同一事务**，避免"清零了但没写回去"的中间态（2026-10-08 曾实际发生）
   - 按 `asin` 升序写入（统一加锁顺序）、每 500 行一块、`SET LOCAL lock_timeout=5000ms`、死锁自动重试 3 次
2. 当日 `inventory_snapshots` 清零 + 回写（独立事务，[L501-523](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L501-L523)）
   - `UPDATE inventory_snapshots SET purchase_on_order=0 WHERE snapshot_date=today`
   - 按 asin 存在则更新、不存在则新建（`fba_available/reserved/inbound/... = 0`）
   - 与 `products` 分开事务，避免长事务与库存同步互相死锁

### 5.4 统计字段（`stats`）

| 字段 | 含义 |
|---|---|
| `source` | `station` / `mixed` |
| `plan_items_total` / `plan_items_written` | 计划明细抓取条数 / 写入条数 |
| `board_window` / `board_total` / `board_records` / `board_written` | 看板窗口 / 接口 total / 抓取条数 / 写入条数 |
| `wait.*`（`cutoff`、`plan_names`、`plan_links`、`item_plans`、`excluded_items`、`cancelled_order_items`、`direct_plans`、`item_hit_plans`、`matched_asins`、`wait_total`、`sample`） | 待到货量计算明细（`sync_asin_wait_quantity` 返回值，`steps["wait_quantity"]` 只保留 `matched_asins / wait_total`） |
| `steps` | 三步子记录（供 `_write_step_rows`） |
| `ok` | 三个 `*_error` 全为空 → True |
| `duration_ms` | 总耗时 |

---

## 六、系统内使用位置

### 6.1 `purchase_plan_items`（采购计划明细）

| 位置 | 用途 |
|---|---|
| [sync_purchase_sources.py::sync_asin_wait_quantity](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L427-L526) | 计算 `products.purchase_on_order` 的唯一来源表（步骤 1 读品名/plan_sn/status/quantity_plan/create_time） |
| [data_gate.py:51](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_gate.py#L51-L51) | 新鲜度门禁：`fetch_date` 滞后 > 0 天即告警；且属于 `CRITICAL_TABLES = {"领星销售快照","库存快照","采购计划明细"}`（[L34](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_gate.py#L34-L34)），过期直接阻断计算 |
| [data_source_scan.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py) | 数据源扫描清单 |
| [ops.py:22](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/ops.py#L22-L22) | 模型导入（运维排查用） |

### 6.2 `purchase_order_board`（采购单看板）

| 位置 | 用途 |
|---|---|
| [data_gate.py:52](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_gate.py#L52-L52) | 新鲜度检查（滞后 > 0 天告警，非阻断） |
| [ops.py:21](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/ops.py#L21-L21) | 模型导入（运维排查用） |

> 注意：本表当前**不参与**待到货量计算（待到货量走"采购计划 + 采购单明细"口径），主要价值是明细留存、ASIN/品名/数量对照与人工核查。

### 6.3 `products.purchase_on_order` / `inventory_snapshots.purchase_on_order`（待到货量）

| 位置 | 用途 |
|---|---|
| [calc/inventory.py:171-179](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L171-L179) | `purchase_on_order = _pick(prod.purchase_on_order, snap.purchase_on_order)`；**可用库存 = FBA可售 + FBA预留 + FBA在途 + 待调仓 + 本地库存 + 采购待到货** |
| [calc/inventory.py:288 / 297 / 330 / 347 / 352 / 400](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L288-L288) | 库存明细展示与可售天数、补货触发判定（`_inbound_for_arrival = fba_inbound_for_calc + purchase_on_order`） |
| [calc/inventory.py:588](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/inventory.py#L588-L588) | 建议补货量计算时把待到货计入在途 |
| [calc/flow.py:1026](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1026-L1026) | 计算结果明细里的"采购待到货"展示字段 |
| [calc/flow.py:1528](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1528-L1528) | 某口径下 `… - purchase_on_order` 抵扣已下单未到量 |
| [calc/flow.py:1589](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/calc/flow.py#L1589-L1589) | 计算结果快照落库字段 |
| [ai_eval.py:477](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/ai_eval.py#L477-L477) | AI 采购评估 prompt 中的"采购待到货" |
| [schemas/product.py:111](file:///e:/ZY2026/yy021-自动补货决策系统/app/schemas/product.py#L111-L111) | 产品接口返回字段 |
| [data_source_scan.py:71](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_source_scan.py#L71-L71) | 字段来源说明："领星(采购待到货) / 网页API每日抓取 / 每日 / 产品" |
| [sync_overview.py:35](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/sync_overview.py#L35-L35) | 同步概览里的中文名映射："采购计划/采购单" |

### 6.4 与 `purchase_orders`（main 48）的关系

两个任务都会写 `products.purchase_on_order`：

| 任务 | 调度 | 口径 |
|---|---|---|
| `purchase_orders` | `("main", 48)`（约 07:48） | 采购订单 `orderListsV2` 全量；未匹配则回退 `storage/lists.pending_num` |
| `purchase_sources` | `("fixed", 8, 40)` | 采购计划 + 采购单明细的品名级汇总（**当日最终口径**） |

`purchase_sources` 在 `purchase_orders` 之后执行并整体覆盖，因此日终生效的是 `purchase_sources` 的结果；两者通过 `resources=("products.purchase_on_order", ...)` 串行，避免并发写同一批行。

---

## 七、异常与兜底

| 场景 | 行为 |
|---|---|
| 计划 listNew 抓取失败 | `plan_items_error` 记录；`purchase_plan_items` 旧数据保留（删除在抓取成功之后）→ 终态 `partial`（看板仍成功时） |
| 采购单看板抓取失败 | `board_error` 记录；`purchase_order_board` 旧数据保留 → `partial` |
| 待到货量计算/写库失败 | `wait_error` 记录；`products.purchase_on_order` 因原子替换整体回滚，**不会出现被清 0 的中间态** |
| 三步全失败 | 两个 `*_written` 均 0 → `failed` |
| 服务站不可用 | `lx_station` 本地直连兜底；`stats["source"]="mixed"` |
| `purchase_on_order` 并发死锁 | `replace_purchase_on_order` 内置 `lock_timeout=5000ms` + 最多 3 次重试（`DeadlockDetected / SerializationFailure / LockNotAvailable / LockTimeout`） |
| 价格阈值参数非法 | `parse_price_discard_threshold` 直接 `ValueError`（负数/非数字），该步失败 → `wait_error` |
| 品名匹配不到 | 该 ASIN 不写值，靠清零归 0（**无降级兜底**） |
| 待采购/部分采购的量 | 直接取 `quantity_plan`，不受采购单明细影响 |
| 已作废订单 | 明细整体剔除，即使计划状态仍是"已完成" |
| 子件重复计数 | 同一 `plan_sn` 取 `price` 最大行，不求和；全无价格才回退求和 |
| `model` 不是 10 位字母数字 | 看板 `asin` 写 NULL，原文保留在 `raw_data` |

---

## 八、关联接口 / 数据源

| 关联对象 | 说明 |
|---|---|
| `api/module/purchase/plan/listNew` | 采购计划明细（含 `product_name / status_text / plan_sn`，无需回填品名） |
| `api/purchase_report/purchaseOrderBoard` | 采购单看板（`display_dimension=detail` 明细行，`model` 字段含 ASIN/备注） |
| `api/purchase/orderListsV2` | 采购单主表 + 明细，`purchase_orders`（main 48）与 `purchase_order_items`（08:43）使用；本任务的"已完成"分支读其明细表 `purchase_order_item.quantity_receive / price / product_name / plan_sn` |
| `api/storage/lists` | `purchase_orders` 的 `pending_num` 兜底源 |
| `purchase_orders` 同步 | 同为 `products.purchase_on_order` 的写入方，调度早于本任务 |
| 参数页 `purchase_detail_name_exclude_keywords` | 采购明细品名舍弃匹配词 |
| 参数页 `purchase_detail_price_discard_threshold` | 采购明细价格舍弃阈值（严格小于才剔除） |
| `api_raw_responses` | 原始响应归档，`source` 分别为 `purchase_plan_new` / `purchase_order_board` |
| `sync_logs` | 父行 `sync_type=purchase_sources`，子行 `level="step"` 分别为 `plan_items / board / wait_quantity` |

### CLI 用法（[L620-630](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L620-L630)）

```bash
python scripts/sync_purchase_sources.py              # 全量抓取 + 写库
python scripts/sync_purchase_sources.py --dry-run    # 只抓取统计、不写库
python scripts/sync_purchase_sources.py --board-all  # 看板抓全历史（起始 2000-01-01）
python scripts/sync_purchase_sources.py --board-start 2026-01-01 --board-end 2026-11-03
```

> `--board-all` 优先级高于 `--board-start`（[`_board_window` L124-133](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L124-L133)）。
