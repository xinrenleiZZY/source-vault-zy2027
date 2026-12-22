# purchase_order_items 采购单产品明细（领星 `purchase/orderListsV2`）数据同步接口详细解析

> 任务 key：`purchase_order_items`　｜　调度标签：🧾 采购单产品明细　｜　job_id：`sync_purchase_order_items`
> 权威定义：[sync_sequence.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L165-L171)
> 任务入口：[sync_tasks.py::sync_purchase_order_items](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_tasks.py#L405-L445)
> 抓取实现：[sync_purchase_order_items.py](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py)
> 落库位置：`purchase_order`（采购单主表）+ `purchase_order_item`（采购单明细子表）
> 模型定义：[purchase_order.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/purchase_order.py#L24-L124)、[purchase_order_item.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/purchase_order_item.py#L24-L98)
> 服务站路由：[station_registry.py::ROUTE_PURCHASE_ORDER_ITEMS](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/station_registry.py#L92-L93)

---

## 一、任务概览

| 项目 | 取值 |
|---|---|
| key | `purchase_order_items` |
| label | 🧾 采购单产品明细 |
| name（调度任务名） | 采购单产品明细(每日近60天) |
| job_id | `sync_purchase_order_items` |
| runner | `functools.partial(sync_tasks.sync_purchase_order_items, mode="recent60")` → 内部 `from scripts.sync_purchase_order_items import main` |
| 调度 | 固定时刻 `("fixed", 8, 43)` → **每日 08:43**（排在 `purchase_sources` 08:40 之后） |
| 依赖（depends_on） | 无（脚本自包含，不依赖产品档案落库） |
| 资源锁（resources） | `("purchase_order_items",)` —— 只与自身互斥，不与 `purchase_orders`（main 48）互斥（两者写不同表） |
| 服务站路由 | `ROUTE_PURCHASE_ORDER_ITEMS`（= `purchase_order_items`，映射路径 `api/purchase/orderListsV2`） |
| 环境变量 | `LX_SYNC_STATION_PURCHASE_ORDER_ITEMS`；档案本体为 `LX_STATION_<PROFILE>_BASE_URL / _USER_ID / _PASSWORD / _ACCOUNT / _TIMEOUT / _MAX_CONCURRENCY` |
| 日志 sync_type | `purchase_order_items`（`SyncLog(sync_type="purchase_order_items", status="running")`，level 默认 `task`） |
| 落库表 | ① `purchase_order`（主表）② `purchase_order_item`（子表，`purchase_order_id` 关联主表 `id`） |
| 原始响应归档 | `api_raw_responses`，`source="orderListsV2"` |
| 是否进「一键全量同步」 | 是 |
| 手动入口 | `POST /api/v1/purchase_orders/sync?mode=full`（仅支持 `full` / `recent30`）；「任务大厅-多ASIN 计算」链路内部走 `recent30` |

任务体执行顺序（[sync_tasks.py:405-445](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_tasks.py#L405-L445)）：

```
1. 写 SyncLog(sync_type="purchase_order_items", status="running")
2. from scripts.sync_purchase_order_items import main as sync_items
3. stats = await sync_items(mode="recent60")          # 调度口径=近60天窗口替换
     脚本内部：
       ① build_payload(offset=0, length=200, start_date, end_date)
       ② station_proxy(auto_pagination=True) 抓全量（含每单 item_list 明细）
       ③ collect_raw("orderListsV2", resp, ...) 归档原始响应
       ④ 主表按 id 去重、子表按明细 id 去重
       ⑤ 窗口内替换 / 整表替换 → add_all → flush → add_all → commit
       ⑥ flush_raw() 落原始响应
4. await flush_raw()（任务层再兜一次）
5. _finalize(log, session, stats, source="orderListsV2",
             error_keys=("errors",), zero_keys=("written",))
6. _write_step_rows(session, log.id, "purchase_order_items", stats, ...)
7. 任意未捕获异常 → _finalize({"errors":[e]}, total=0, success=0)
```

终态判定遵循 [scheduler.py::_classify_sync_result](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L66-L100)：

- `stats["errors"]` 非空 且 `stats["written"] > 0` → `partial`
- `stats["errors"]` 非空 且 `written == 0`（如抓取阶段直接抛错）→ `failed`
- 无错误但 `stats["written"] == 0`（抓回 0 张单）→ `partial`（"关键产物为 0"）
- 正常抓取且写入 → `success`

本任务 `stats` **不含 `steps` 键**，因此 [_write_step_rows](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/scheduler.py#L135-L151) 在 `steps` 校验处直接 `return 0`，**不会产生 `level="step"` 子日志**（对比 `purchase_sources` 有三条子行）。

`stats` 结构（[sync_purchase_order_items.py:360](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L360-L360)）：

```python
{"mode": "recent60", "orders": 0, "items": 0, "written": 0,
 "total": 0, "errors": [], "window": "2026-09-04~2026-11-03"}
```

- `orders`：去重后的采购单张数
- `items`：去重后的明细行数
- `total` = `orders + items`
- `written` = `total`（写库成功后赋值，[L434](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L434-L434)）
- `window`：仅 `recent30 / recent60` 模式存在
- `_finalize` 会把 `total` 记为 `total_count`、把 `written` 记为 `success_count`

---

## 二、请求接口

### 2.1 基本信息

| 项目 | 内容 |
|---|---|
| URL | `https://huizhixin.lingxing.com/api/purchase/orderListsV2` |
| 代码常量 | `API_URL`（[L48](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L48-L48)） |
| method | `POST`（`station_proxy(url=..., body=..., ...)` 默认 POST，见 [L333-L338](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L333-L338)） |
| 鉴权 | 由领星 API 服务站注入登录态（Cookie / auth-token），业务侧不传账号密码 |
| 服务站路由 | `station_route=ROUTE_PURCHASE_ORDER_ITEMS`（默认参数，[L325](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L325-L325)） |
| 服务站档案 | `.env` 中 `LX_SYNC_STATION_PURCHASE_ORDER_ITEMS=LX_STATION_<PROFILE>`，再解析 `LX_STATION_<PROFILE>_BASE_URL / _USER_ID / _PASSWORD` |
| 超时 | 服务站默认 `LX_STATION_TIMEOUT`；本地直连兜底同用该值 |
| 分页 | `offset + length` 模式，`auto_pagination=True` 由服务站/直连层自动翻页（[lx_station.py::_paginate](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/lx_station.py#L365-L380)） |
| 原始归档 | `collect_raw("orderListsV2", resp, url=API_URL, method="POST", params=body)`（[L339](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L339-L339)）→ `api_raw_responses.source = "orderListsV2"` |
| 成功判定 | `resp["success"]` 为真；否则 `RuntimeError("服务站[采购单产品信息orderListsV2]调用失败: ...")` |
| 请求追踪号 | `req_id = resp.get("require_id") or resp.get("req_id")`（[L342](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L342-L342)），写入主表 `purchase_order.req_id` |

### 2.2 分页与容量上限

| 项目 | 取值 | 说明 |
|---|---|---|
| `PAGE_SIZE` | `200` | 接口硬限制 `length<=200`（[L49-L51](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L49-L51)） |
| 自动翻页上限 | 100 页（服务站侧，代码注释口径） | `200 × 100 = 20000` 条，覆盖当前全量约 17840 条 |
| 直连兜底翻页上限 | `_MAX_PAGES = 2000` | [lx_station.py:53](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/lx_station.py#L53-L53)，防死循环 |
| 翻页终止条件 | 本页无数据 / 已取满 `total` / 本页条数 < `length` | [lx_station.py:415-420](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/lx_station.py#L415-L420) |
| 序号递增 | 每翻一页 `req_time_sequence` 末位 `+1`（`_bump_seq`） | 防止防重放字段写死导致后续页失败 |

> 若未来全量采购单超过 20000 条，会被服务站 100 页上限截断；需要同步调整 `PAGE_SIZE` 或服务站翻页上限。

### 2.3 请求体

`build_payload(offset, seq, start_date=None, end_date=None)`（[L279-L320](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L279-L320)）：

```python
{
  "offset": 0,
  "length": 200,
  "expect_arrive_time_status": "",
  "sort_field": "create_time",
  "sort_type": "desc",
  "status_shipped": [],
  "status": "",
  "pay_status": [],
  "search_field_time": "create_time",
  "search_field": "plan_sn",
  "search_value": "",
  "wid": [],
  "sid": [],
  "gtag_ids": "",
  "permission_uid_list": [],
  "senior_search_list": [],
  "is_urgent": "",
  "change_order_status": "",
  "is_bad": "",
  "is_tax": "",
  "is_logistics": "",
  "is_associate_return": 0,
  "is_associate_exchange": 0,
  "supplier_ids": [],
  "bids": [],
  "cids": [],
  "is_transparency": "",
  "record_tag_ids": [],
  "record_tag_condition": "equal",
  "search_options": [],
  "max_item_number": 5,
  "req_time_sequence": "/api/purchase/orderListsV2$$1",
  # 仅 recent30 / recent60 追加：
  "start_date": "2026-09-04",
  "end_date": "2026-11-03",
}
```

### 2.4 响应结构

```json
{
  "success": true,
  "require_id": "…",
  "data": [
    {
      "id": 123456,
      "order_sn": "PO260924014",
      "status_text": "已完成",
      "create_time": "2026-09-24",
      "item_list": [
        {"id": 987654, "plan_sn": "PP260923024", "product_name": "…",
         "price": "12.5000", "quantity_receive": 300, "…": "…"}
      ],
      "…": "…"
    }
  ]
}
```

- 外层 `data` = 采购单数组，每张单一行 → 主表 `purchase_order`
- 每张单的 `data[].item_list` = 明细数组，每行 → 子表 `purchase_order_item`
- `data[].item_list[].id` 作为子表主键（非自增）
- 顶层 `require_id` / `req_id` 写入主表 `req_id` 便于追踪
- `item_list` 的展开条数受请求参数 `max_item_number=5` 约束（接口侧生效），脚本按接口实际返回原样落库，不做二次展开

---

## 三、请求参数表

### 3.1 固定过滤 / 排序参数

| 参数 | 取值 | 含义 / 影响 |
|---|---|---|
| `offset` | 起始 0，翻页 `+200` | 分页偏移 |
| `length` | `200` | 每页条数（接口硬上限 200） |
| `sort_field` | `create_time` | 按创建时间排序 |
| `sort_type` | `desc` | 倒序（新单优先） |
| `search_field_time` | `create_time` | 时间筛选维度 = 创建时间 |
| `search_field` | `plan_sn` | 关键字搜索字段 = 计划单号（本任务 `search_value` 为空，等于不过滤） |
| `search_value` | `""` | 空 → 不做关键字过滤 |
| `status` | `""` | **不过滤订单状态**：待采购/部分采购/已完成/已作废一并入库 |
| `expect_arrive_time_status` | `""` | 不过滤"预计到货时间状态" |
| `status_shipped` / `pay_status` / `wid` / `sid` / `supplier_ids` / `bids` / `cids` / `permission_uid_list` | `[]` | 各类多选过滤，空 = 不限 |
| `is_urgent` / `change_order_status` / `is_bad` / `is_tax` / `is_logistics` / `is_transparency` | `""` | 各类单选过滤，空 = 不限 |
| `is_associate_return` / `is_associate_exchange` | `0` | 不限定关联退货/换货 |
| `gtag_ids` | `""` | 标签过滤，空 = 不限 |
| `senior_search_list` / `search_options` / `record_tag_ids` | `[]` | 高级搜索 / 搜索项 / 记录标签，空 = 不限 |
| `record_tag_condition` | `equal` | 记录标签匹配方式 |
| `max_item_number` | `5` | 明细展开条数上限（接口侧生效） |
| `req_time_sequence` | `/api/purchase/orderListsV2$${seq}` | 请求防重放序号，翻页时末位递增 |
| `start_date` / `end_date` | 仅 `recent30 / recent60` 追加 | 按 `create_time` 过滤的日期窗口，格式 `YYYY-MM-DD` |

### 3.2 日期窗口口径

`_recent_window(days)`（[L347-L351](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L347-L351)）：

```python
end   = date.today()
start = end - timedelta(days=days)
return start.isoformat(), end.isoformat()
```

| 模式 | 窗口 | 触发来源 |
|---|---|---|
| `full` | 无日期条件（接口默认全量口径） | CLI 默认 / `POST /api/v1/purchase_orders/sync?mode=full` |
| `recent30` | `today-30 ~ today` | 手动接口 / 「任务大厅-多ASIN 计算」内部调用 |
| `recent60` | `today-60 ~ today` | **每日 08:43 定时调度** |

> 窗口是按 `create_time`（下单创建日期）过滤，不是按预计到货时间。

---

## 四、返回与落库字段表

### 4.1 主表 `purchase_order`（一张采购单一行）

字段名沿用接口原字段；`id` 取接口 `list[].id`（非自增）；金额统一 `Numeric(18,4)`；`tinyint` 用 `SmallInteger`；`json` 用 `JSONB`；空字符串统一存 `NULL`。

| 字段 | 类型 | 含义 |
|---|---|---|
| `id` | BigInteger PK | 订单 id（`list[].id`） |
| `order_id` | String(64) | 订单 `order_id`，形如 `1_PO260924014` |
| `order_sn` | String(64) | 采购单号，形如 `PO260924014` |
| `custom_order_sn` | String(64) | 自定义单号 |
| `supplier_id` | BigInteger | 供应商 ID |
| `supplier_name` | String(255) | 供应商名称 |
| `is_supplier_auth` | SmallInteger | 是否供应商认证 1/0 |
| `is_tax` | SmallInteger | 是否含税 1/0 |
| `purchase_type` / `purchase_type_text` | SmallInteger / String(64) | 采购类型编码 / 文字 |
| `qc_type` / `qc_type_text` | SmallInteger / String(64) | 质检类型编码 / 文字 |
| `wid` | BigInteger | 仓库 ID |
| `ware_house_name` | String(255) | 仓库名称 |
| `status` / `status_text` | Integer / String(64) | 订单状态编码 / 文本（`已作废` 用于下游剔除） |
| `purchase_sign_status` / `purchase_sign_status_text` | SmallInteger / String(64) | 签收状态编码 / 文本（可空） |
| `purchase_sign_time` | DateTime | 签收时间 |
| `shipping_price` / `shipping_currency` | Numeric(18,4) / String(16) | 运费金额 / 币种 |
| `amount_total` | Numeric(18,4) | 订单总金额 |
| `standard_amount_total` | Numeric(18,4) | 标准金额（可空） |
| `source` | Integer | 来源 |
| `process_mode` / `process_mode_text` | SmallInteger / String(64) | 加工方式编码 / 文字 |
| `pay_status` / `pay_status_text` | Integer / String(64) | 付款状态编码 / 文字 |
| `create_uid` / `create_realname` | BigInteger / String(128) | 创建人 uid / 姓名 |
| `create_time` | **Date** | 创建日期（**窗口替换的判定字段**，有索引） |
| `finish_time` | DateTime | 完成时间 |
| `total_product_gross_weight` | Numeric(18,4) | 总毛重 |
| `order_time` | DateTime | 下单时间 |
| `remark` | Text | 备注 |
| `sub_status` / `sub_status_text` | Integer / String(64) | 子状态编码 / 文本 |
| `other_currency` / `other_fee` | String(16) / Numeric(18,4) | 其他费用币种 / 金额 |
| `purchase_currency` / `purchase_rate` | String(16) / Numeric(18,4) | 采购币种 / 汇率 |
| `fee_part_type` / `fee_part_type_text` | SmallInteger / String(64) | 费用分摊类型编码 / 文字 |
| `settlement_method` / `settlement_method_text` / `settlement_description` | Integer / String(64) / Text | 结算方式编码 / 文字 / 说明 |
| `payment_method` / `payment_method_text` | String(64) | 付款方式编码 / 文字 |
| `purchaser_id` / `purchaser_name` | BigInteger / String(128) | 采购人 id / 名称 |
| `alibaba_order_sn` / `alibaba_account_name` / `alibaba_order_id` / `alibaba_order_url` | String | 阿里订单号 / 账号 / 订单 id / 链接 |
| `alibaba_related_type` | Integer | 阿里关联类型 |
| `seller_message` | Text | 卖家消息 |
| `trade_method` / `trade_method_text` | String(64) / String(128) | 交易方式编码 / 文本 |
| `post_fee` | Numeric(18,4) | 邮费 |
| `refund_payment` | Numeric(18,4) | 退款金额 |
| `total_success_amount` | Numeric(18,4) | 成功金额 |
| `is_amount_equal` / `is_goods_value_equal` | SmallInteger | 金额是否一致 / 货值是否一致 |
| `has_alibaba_amount_diff` | SmallInteger | 阿里金额差异（bool 转 1/0） |
| `opt_uid` / `opt_realname` | BigInteger / String(128) | 操作人 uid / 姓名 |
| `total_price` | Numeric(18,4) | 总价 |
| `other_currency_icon` / `shipping_currency_icon` / `purchase_currency_icon` | String(16) | 币种符号 |
| `quantity_total` | Integer | 订单总数量 |
| `quantity_receive` | Integer | 已收货数量 |
| `quantity_entry` | Integer | 入库数量 |
| `quantity_real` | Integer | 实际数量 |
| `quantity_return` / `quantity_exchange` | Integer | 退货 / 换货数量 |
| `op_types` | JSONB | 操作权限对象 `{audit, cancel, …}` |
| `can_quick_storage` / `is_changing` / `is_urgent` | SmallInteger | 可快速入库 / 变更中 / 紧急 |
| `item_num` | Integer | 明细行数 |
| `is_overdue` / `overdue_days` | SmallInteger / Integer | 是否逾期 / 逾期天数 |
| `inbound_qc_num` | Integer | 入库质检数量 |
| `return_status` | Integer | 退货状态 |
| `in_stock_amounts` / `return_amounts` / `discount_amount` / `pay_amount` / `receive_amounts` | Numeric(18,4) | 入库金额 / 退货金额 / 折扣金额 / 已付金额 / 收货金额 |
| `quantity_noticed` / `quantity_unnotice` | Integer | 已通知 / 未通知数量 |
| `logistics_info` / `logistics_list` | JSONB | 物流信息 / 物流列表数组 |
| `custom_fields` | JSONB | 自定义字段（**预计发货时间在这里**） |
| `audit_info` | Text | 审批人信息文本 |
| `req_id` | String(128) | 接口顶层 `require_id`（追踪请求） |
| `create_at` | DateTime | 数据落库时间（业务外新增，`datetime.now()`） |

### 4.2 明细子表 `purchase_order_item`（一条 item_list 一行）

`purchase_order_id` 为脚本新增的关联字段（指向主表 `id`），其余字段名沿用接口原字段。

| 字段 | 类型 | 含义 |
|---|---|---|
| `id` | BigInteger PK | 明细 id（`item_list[].id`，非自增；为空的明细被跳过） |
| `purchase_order_id` | BigInteger FK→`purchase_order.id` | 所属采购单主表 ID（有索引） |
| `status` | Integer | 明细状态编码 |
| `plan_sn` | String(64) | **计划单号**，形如 `PP260923024`（下游待到货量按此归集） |
| `product_id` | BigInteger | 产品 ID |
| `product_name` | Text | 产品名称（**品名级汇总口径的匹配键**） |
| `wid` / `ware_house_name` | BigInteger / String(255) | 仓库 ID / 名称 |
| `is_gift` | SmallInteger | 是否赠品 |
| `pic_url` | String(512) | 图片链接 |
| `sku` | String(128) | SKU 编码 |
| `is_first_purchase` / `first_purchase_text` | SmallInteger / String(64) | 是否首采 / 首采文本 |
| `fnsku` | String(128) | FNSKU |
| `sid` | String(64) | 店铺 sid |
| `tax_rate` / `tax_amount` | Numeric(18,4) | 税率 / 税额 |
| `price` | Numeric(18,4) | **采购单价**（下游同 plan_sn 取最大 price 行的依据） |
| `cg_price` / `standard_price` | Numeric(18,4) | 采购成本价 / 标准价（常为 null） |
| `price_without_tax` | Numeric(18,4) | 不含税单价 |
| `amount` / `amount_without_tax` | Numeric(18,4) | 本行含税 / 不含税金额 |
| `quantity_plan` | Integer | 计划数量 |
| `quantity_real` | Integer | 实际数量 |
| `quantity_entry` | Integer | 入库数量 |
| `quantity_return` / `quantity_exchange` | Integer | 退货 / 换货数量 |
| `expect_arrive_time` | DateTime | 预计到货时间 |
| `remark` / `item_purchase_remark` | Text | 明细备注 / 采购明细备注 |
| `cases_num` / `quantity_per_case` | Integer | 箱数 / 每箱数量 |
| `is_aux` | SmallInteger | 是否辅料 |
| `spu` / `sku_identifier` / `spu_name` | String | SPU / SKU 标识 / SPU 名称 |
| `is_combo` / `is_delete` / `is_related_process_plan` | SmallInteger | 组合商品 / 已删除 / 关联加工计划 |
| `seller_name` / `country_name` | String | 卖家名称 / 国家名称 |
| `quantity_qc` / `quantity_qc_prepare` / `quantity_qc_none` | Integer | 质检 / 待质检 / 无需质检数量 |
| `product_good_num` / `product_bad_num` | Integer | 良品数 / 不良品数 |
| `available_status` / `available_status_text` | Integer / String(64) | 可用状态编码 / 文字 |
| `product_shelf_num` | String(64) | 库位号 |
| `quantity_receive` | Integer | **收货数量**（下游"已完成"计划取值来源） |
| `quantity_diff` | Integer | 数量差异 |
| `finish_reason` | Text | 完成原因 |
| `quantity_unnoticed` / `quantity_noticed` | Integer | 未通知 / 已通知数量 |
| `msku` | JSONB | MSKU 数组 |
| `change_status` / `return_status` / `exchange_status` | Integer | 变更 / 退货 / 换货状态 |
| `supplier_product_url` / `attribute` / `global_tags` | JSONB | 供应商产品链接 / 属性 / 全局标签数组 |
| `custom_fields` | JSONB | 明细自定义字段 |
| `product_unit` | String(64) | 产品单位 |
| `arrival_time_type` | Integer | 到货时间类型 |
| `spec_info` | JSONB | 箱规对象 |
| `product_gross_weight` | Numeric(18,4) | 单品毛重 |
| `combo_product_list` / `combo_product_text` | JSONB / Text | 组合商品列表 / 文本 |
| `plan_creator_list` / `plan_creator_text` | JSONB / String(255) | 计划创建人列表 / 文本 |

关系：`purchase_order_item.purchase_order_id → purchase_order.id`（[purchase_order_item.py:28-29](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/purchase_order_item.py#L28-L29)）。

---

## 五、数据加工与幂等策略

### 5.1 类型转换（空值统一 None）

脚本内置一组转换函数（[L139-L217](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L139-L217)），按字段分类集合命中：

| 分类 | 函数 | 规则 |
|---|---|---|
| `str` | `_s` | `str(v)`，空串 → `None` |
| `tiny` | `_tiny` | bool → 1/0；其余转 int；空 → `None` |
| `int` / `bigint` | `_to_int` | 去千分位逗号后 `int(float(...))`；失败 → `None` |
| `num` | `_dec` | 去逗号后 `Decimal(...)`；`InvalidOperation/ValueError` → `None` |
| `dt` | `_dt` | 依次尝试 `%Y-%m-%d %H:%M:%S`、`%Y-%m-%d %H:%M`、`%Y-%m-%d`、`%Y/%m/%d`、`%Y/%m/%d %H:%M:%S`；失败 → `None` |
| `date` | `_date` | 先 `_dt` 再取 `.date()`（`create_time` 用此分类） |
| `json` | `_json` | dict/list 原样；字符串 `json.loads`；失败 → `None` |

主表分类集合：[MAIN_TINY/INT/BIGINT/NUM/DT/DATE/JSON/TEXT L77-L97](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L77-L97)
子表分类集合：[ITEM_BIGINT/INT/TINY/NUM/DT/JSON/TEXT L117-L135](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L117-L135)

### 5.2 去重与组装

```python
order_rows: dict[int, dict] = {}
item_rows:  dict[int, dict] = {}
for o in orders:
    pk = _to_int(o.get("id"))
    if pk is not None:
        order_rows[pk] = _build_order(o, req_id)      # 主表按采购单 id 去重
    for it in (o.get("item_list") or []):
        iid = _to_int(it.get("id"))
        if iid is None:
            continue
        item_rows[iid] = _build_item(it, pk)          # 子表按明细 id 去重
```

（[L380-L397](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L380-L397)）

- 主表 `id` 为空 → 整张单丢弃
- 子表明细 `id` 为空 → 该行丢弃
- 同一 `id` 多次出现 → 后者覆盖前者（dict 键覆盖）
- 子表统一挂到当前采购单主键 `pk` 上

### 5.3 三种模式的幂等策略

| 模式 | 删除范围 | 插入 | 适用 |
|---|---|---|---|
| `full` | `DELETE FROM purchase_order_item`（全表）→ `DELETE FROM purchase_order`（全表） | 全量快照重写 | 首次建库 / 手工全量校准 |
| `recent30` | 先删窗口内主表对应的子表（`purchase_order_id IN (窗口内主表 id)`）→ 再删 `create_time BETWEEN start AND end` 的主表 | 插入本次抓取结果 | 手动接口 / 多 ASIN 计算 |
| `recent60` | 同上，窗口 60 天 | 插入本次抓取结果 | **每日定时（08:43）** |

关键代码（[L405-L432](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L405-L432)）：

```python
if mode in ("recent30", "recent60"):
    win_ids = select(PurchaseOrder.id).where(
        PurchaseOrder.create_time.between(start_d, end_d))
    await s.execute(delete(PurchaseOrderItem).where(
        PurchaseOrderItem.purchase_order_id.in_(win_ids)))
    await s.execute(delete(PurchaseOrder).where(
        PurchaseOrder.create_time.between(start_d, end_d)))
else:
    await s.execute(delete(PurchaseOrderItem))
    await s.execute(delete(PurchaseOrder))
s.add_all([PurchaseOrder(**r) for r in order_rows.values()])
await s.flush()                                     # 先落主表拿到 id
s.add_all([PurchaseOrderItem(**r) for r in item_rows.values()])
await s.commit()
```

要点：

- **先删子表再删主表**，避免外键悬空
- 窗口替换只清理窗口内数据，**保留窗口外的历史基线**（避免每日任务把历史清空）
- 主表 `add_all → flush()` 之后才插入子表（保证 `purchase_order_id` 指向已存在行）
- 整个删除 + 插入在**同一事务**内 `commit`，失败整体回滚
- `full` 模式是全表清空重写，属于高风险操作，仅用于手工校准

### 5.4 写库统计与原始归档

- `stats["orders"] = len(order_rows)`、`stats["items"] = len(item_rows)`、`stats["total"] = orders + items`
- 写库成功后才把 `stats["written"] = stats["total"]`（[L434](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_order_items.py#L434-L434)）
- `dry_run=True` 时打印 `[dry-run] 未写库` 并直接返回（`written` 保持 0）
- 抓取阶段成功即调用 `collect_raw`，任务结束前后各 `flush_raw()` 一次，确保原始响应落到 `api_raw_responses`

---

## 六、系统内使用位置

| 位置 | 具体用途 |
|---|---|
| [sync_purchase_sources.py::_item_wait_by_plan](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L360-L424) | **核心消费点**。采购计划状态为`已完成`时，按 `plan_sn` 关联本表，取 `price` 最大那一行的 `quantity_receive` 作为待到货量；先剔除 `purchase_order.status_text='已作废'` 的明细、命中「采购明细品名舍弃匹配词」或低于「采购明细价格舍弃阈值」的行；同一 plan_sn 全无价格时回退求和 |
| [sync_purchase_sources.py::sync_asin_wait_quantity](file:///e:/ZY2026/yy021-自动补货决策系统/scripts/sync_purchase_sources.py#L427-L451) | 步骤2 调用 `_item_wait_by_plan`，把明细收货数量并入品名级待到货量，最终写回 `products.purchase_on_order` |
| [purchase_sources 文档](file:///e:/ZY2026/yy021-自动补货决策系统/docs/purchase_sources_采购计划采购单_领星listNew+purchaseOrderBoard_数据同步接口详细解析.md) | 与本任务构成上下游：`purchase_sources`（08:40）读取本任务（08:43）前一日的明细结果 |
| [api/v1/purchase_orders.py::sync_purchase_order_items_api](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/purchase_orders.py#L16-L24) | 手动触发接口 `POST /api/v1/purchase_orders/sync?mode=full|recent30`，`asyncio.create_task` 后台执行 |
| [calculation.py:1505-1516](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/calculation.py#L1505-L1516) | 「一键全量同步」步骤4：`sync_purchase_order_items(mode="recent30")`，作为多 ASIN 重算前置数据准备 |
| [calculation.py:1863-1868](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/calculation.py#L1863-L1868) | 「任务大厅-多ASIN 计算」在 `run_level_calculation` 之前先同步近 30 天明细，异常只记日志不阻断计算 |
| [sync_overview.py:38](file:///e:/ZY2026/yy021-自动补货决策系统/app/api/v1/sync_overview.py#L38-L38) | 同步总览页展示名映射：`purchase_order_items → 采购单产品明细` |
| [account_notifications.py:50](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/account_notifications.py#L50-L50) | 账号异常/同步失败通知中的任务中文名映射 |
| [models/__init__.py:28](file:///e:/ZY2026/yy021-自动补货决策系统/app/models/__init__.py#L28-L28) | 模型注册，保证建表与 ORM 映射可用 |

> **不在数据可用性门禁里**：`data_gate.py::CRITICAL_SYNC_TYPES` 只含 `product / product_tags / sales / inventory / purchase_sources / logistics_arrival`（[data_gate.py](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/data_gate.py#L30-L53)），本任务缺失不会阻断计算，只会让「已完成」计划的待到货量在 `purchase_sources` 中取不到明细而少算。

---

## 七、异常与兜底

| 场景 | 行为 |
|---|---|
| 服务站鉴权失败 / 网络异常 / `success=false` | `fetch_all_orders` 抛 `RuntimeError`；`main()` 捕获后写入 `stats["errors"]`，**直接返回**（`orders/items/written` 均为 0）→ `_finalize` 判 `failed` |
| 接口返回 `data` 为空 | 不报错，`orders=0 / items=0`；若此时执行了删除逻辑，会清空窗口内数据/全表 → `zero_keys=("written",)` 命中 → `partial`（提示"关键产物为 0"） |
| 单张单 `id` 为空 | 整张单跳过，不计入 `orders` |
| 明细 `id` 为空 | 该明细行跳过，不计入 `items` |
| `item_list` 为空 | 只落主表，不落子表 |
| 类型转换失败 | 该字段落 `NULL`，不影响整行写入 |
| 服务平台 100 页上限截断 | 不报错但数据不全；`orders/items` 会明显小于预期，需要人工核对 |
| 写库事务失败 | 整个删除+插入回滚；异常冒泡到 `sync_tasks` 外层 → `_finalize({"errors":[e]}, total=0, success=0)` → `failed` |
| 步骤级日志 | 本任务 `stats` 无 `steps`，`_write_step_rows` 返回 0，**不产生子行** |
| `flush_raw` 失败 | 任务层与脚本层各兜一次；不影响主表/子表写入结果 |

**重要风险提示**：`full` 模式先 `DELETE` 全表再插入，若抓取到 0 条仍会执行删除。当前只有手工接口（`mode=full`）与 CLI 默认走该模式，定时任务固定 `recent60`，不会误清历史。

---

## 八、关联接口 / 数据源

| 关联项 | 说明 |
|---|---|
| `purchase_orders`（🚚 采购待到货，main 48） | **同一 URL `orderListsV2`，但走不同服务站路由** `ROUTE_PURCHASE_ORDERS`（env `LX_SYNC_STATION_PURCHASE_ORDERS`）；只写 `products.purchase_on_order`，不写 `purchase_order / purchase_order_item`。两任务互不覆盖 |
| `purchase_sources`（🚚 采购计划/采购单，fixed 08:40） | 下游读取本表 `plan_sn / price / quantity_receive / product_name` 计算"已完成"计划的待到货量 |
| `purchase_order_board` | 采购单看板（`purchase_report/purchaseOrderBoard`），由 `purchase_sources` 写入，与本任务主表口径不同（看板是报表维度，本表是采购单原始明细） |
| `logistics_arrival`（🚚 物流到货，fixed 08:42） | 提供 ASIN 最早到货日，与本任务的 `expect_arrive_time`（明细级预计到货）分属不同来源，计算时优先用物流实时库 |
| `api_raw_responses` | 原始响应归档表，`source="orderListsV2"`，可回溯每次请求体与响应 |
| `sync_logs` | 任务级日志：`sync_type="purchase_order_items"`，含 `stats_json / total_count / success_count / duration_ms` |
| `SyncStep` 注册表 | [sync_sequence.py:165-171](file:///e:/ZY2026/yy021-自动补货决策系统/app/tasks/sync_sequence.py#L165-L171) 是调度、依赖、资源锁、服务站路由的单一事实来源 |
| 服务站档案 | `LX_SYNC_STATION_PURCHASE_ORDER_ITEMS` → `LX_STATION_<PROFILE>_BASE_URL/_USER_ID/_PASSWORD`（[station_registry.py:92-93](file:///e:/ZY2026/yy021-自动补货决策系统/app/services/station_registry.py#L92-L93)） |
