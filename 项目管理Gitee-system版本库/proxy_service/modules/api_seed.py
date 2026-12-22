# -*- coding: utf-8 -*-
"""
接口库预置种子 — 来自《自动补货系统需求接口及其参数.md》《采购品名同步系统需求接口及其参数.md》

每条结构与 api_library 一致：
  web 接口: {name, url, method, params, description, kind="web"}
  MCP 接口: {name, url(mcp服务器), method="POST", params(工具参数默认值),
             description, kind="mcp", meta={tool, auth_header, auth_value, server_kind}}

说明：
  - req_time_sequence 为领星防重放序列，需按调用动态生成，故网页接口默认参数不预置
    （其中“品名高级搜索”“Amazon刊登队列列表”按已验证过的真实抓包原样保留固定值）。
  - 占位符 <品名>/<msku>/<asin>/<日期> 调用前替换为实际值。
"""

# 领星网页 API 公共头（服务端自动注入，无需写入接口定义）
_HEADERS_NOTE = "请求头由代理服务自动注入（auth-token/x-ak-company-id/x-ak-uid 等），无需填写。"

# 领星 MCP 服务器（.mcp.json）
LX_MCP_SERVER = "https://openmcp.lingxing.com/mcp-servers/lingxing-mcp"
LX_MCP_AUTH_HEADER = "X-Mcp-Key"
LX_MCP_AUTH_VALUE = "0c5f55f5a740639d129c72684dea5441"

# SIF MCP 服务器（.mcp.json）
SIF_MCP_SERVER = "https://mcp.sif.com/mcp"
SIF_MCP_AUTH_HEADER = "secret-key"
SIF_MCP_AUTH_VALUE = "sifmcp260520jx8mh8dudredjr9m"


DEFAULT_APIS = [
    # ════════════════════ 一、领星网页 API（HTTP 直连） ════════════════════
    {
        "name": "在线商品列表-产品全量（showOnline）",
        "url": "https://gw.lingxingerp.com/listing-api/api/product/showOnline",
        "method": "POST",
        "params": {
            "offset": 0,
            "length": 200,
            "search_field": "msku",
            "pvi_ids": "",
            "exact_search": 1,
            "sids": "",
            "status": "",
            "is_pair": "",
            "fulfillment_channel_type": "",
            "global_tag_ids": "",
        },
        "description": "自动补货-产品全量：产品基础档案 + 昨日/7/14/30 天销量、销售额、广告花费、"
                       "FBA 库存、排名、状态等全量字段。可选 begin_date/end_date(YYYY-MM-DD) 按创建时间区间过滤；"
                       "req_time_sequence 为防重放序列（/listing-api/api/product/showOnline$时间戳），可省略或动态生成。"
                       f"{_HEADERS_NOTE}",
        "kind": "web",
    },
    {
        "name": "产品列表-箱规同步（product/lists）",
        "url": "https://huizhixin.lingxing.com/api/product/lists",
        "method": "POST",
        "params": {"offset": 0, "length": 500},
        "description": "自动补货-产品管理（箱规）：用于同步 products.box_quantity。"
                       "注意：payload 不能带多余空字段，否则服务端返回 total=0；"
                       "分页参数为 offset/length，page/page_size 无效。" + _HEADERS_NOTE,
        "kind": "web",
    },
    {
        "name": "销售统计报表（sales-statistics/report/list）",
        "url": "https://gw.lingxingerp.com/sales-statistics/report/list",
        "method": "POST",
        "params": {
            "queryType": "volume",
            "groupType": "asin",
            "filterDateType": "year",
            "startDate": "2026-01-01",
            "endDate": "2026-08-23",
            "sortField": "total",
            "sortOrder": "desc",
            "page": 1,
            "pageSize": 1000,
        },
        "description": "自动补货-按 ASIN 年度销售统计（queryType=volume/amount；当前按今年 1/1~今日，"
                       "startDate/endDate 需随调用日期更新）。req_time_sequence 防重放序列可省略或动态生成。"
                       + _HEADERS_NOTE,
        "kind": "web",
    },
    {
        "name": "待到货采购订单（orderListsV2）",
        "url": "https://huizhixin.lingxing.com/api/purchase/orderListsV2",
        "method": "POST",
        "params": {
            "offset": 0,
            "length": 50,
            "status": 2,
            "sort_field": "create_time",
            "sort_type": "desc",
            "expect_arrive_time_status": "",
            "status_shipped": [],
            "pay_status": [],
            "search_field_time": "create_time",
            "search_field": "order_sn",
            "search_value": "",
            "wid": "",
            "sid": "",
            "gtag_ids": "",
            "permission_uid_list": [],
            "senior_search_list": "",
            "is_urgent": "",
            "change_order_status": "",
            "is_bad": 0,
            "is_tax": 0,
            "is_logistics": 0,
            "is_associate_return": 0,
            "is_associate_exchange": 0,
            "supplier_ids": "",
            "bids": "",
            "cids": "",
            "is_transparency": "",
            "record_tag_ids": "",
            "record_tag_condition": "equal",
            "search_options": "",
            "max_item_number": 10,
        },
        "description": "自动补货-待到货采购订单：待到货量 → inventory_snapshots.purchase_on_order / "
                       "products.purchase_on_order。req_time_sequence 防重放序列可省略或动态生成。" + _HEADERS_NOTE,
        "kind": "web",
    },
    {
        "name": "产品标签关系（getRelationTagList）",
        "url": "https://gw.lingxingerp.com/global-tag/global/tag/relation/getRelationTagList",
        "method": "POST",
        "params": {"bindDetail": []},
        "description": "自动补货-产品标签关系（长期/节日等）：bindDetail 为产品绑定明细，批量 50/次。"
                       + _HEADERS_NOTE,
        "kind": "web",
    },
    {
        "name": "刊登结果查询（listing/publish）",
        "url": "https://huizhixin.lingxing.com/listing/publish/openapi/amazon/product/list",
        "method": "POST",
        "params": {"sku": ""},
        "description": "按 SKU 查询刊登结果状态（手动工具，非定时）。" + _HEADERS_NOTE,
        "kind": "web",
    },
    {
        "name": "Amazon刊登队列列表（AmazonPublishQueue/list）",
        "url": "https://gw.lingxingerp.com/listing-publish-api/api/AmazonPublishQueue/list",
        "method": "POST",
        "params": {
            "offset": 0,
            "length": 20,
            "queue_type": [],
            "status": [],
            "country_id": [1],
            "store_id": [],
            "user_id": [],
            "start_time": "2026-08-03 00:00:00",
            "end_time": "2026-09-16 23:59:59",
            "is_archive": 0,
            "req_time_sequence": "/listing-publish-api/api/AmazonPublishQueue/list$$2",
        },
        "description": "Amazon 刊登队列列表：按刊登时间区间查询刊登队列任务，返回 msku/asin/父体、"
                       "站点、店铺、刊登状态(status_name)、队列类型(queue_type_name)、失败原因、"
                       "调整内容(adjust_content) 等。offset/length 分页；queue_type/status/store_id/user_id "
                       "为多选数组（空数组=不限）；country_id 为站点 ID 列表（1=美国）；is_archive=0 查未归档。"
                       "start_time/end_time 需随调用日期更新；req_time_sequence 为防重放序列，"
                       "异常时可更换序号（/listing-publish-api/api/AmazonPublishQueue/list$$N）。" + _HEADERS_NOTE,
        "kind": "web",
    },
    {
        "name": "产品列表-品名高级搜索（product/lists）",
        "url": "https://huizhixin.lingxing.com/api/product/lists",
        "method": "POST",
        "params": {
            "offset": 0,
            "length": 50,
            "search_field": "product_name",
            "search_field_time": "create_time",
            "sort_field": "create_time",
            "sort_type": "desc",
            "product_type": [1, 2],
            "is_combo": "",
            "status": [],
            "open_status": "",
            "is_aux": 0,
            "is_have_pic": "",
            "is_matched_alibaba": "",
            "is_matched_listing": "",
            "cg_opt_uid": [],
            "product_creator_uid": [],
            "product_developer_uid": [],
            "permission_uid": [],
            "supplier_id": [],
            "attribute": [],
            "cg_package": "",
            "cg_price": {"left": "", "right": "", "symbol": "gt"},
            "cg_product_gross_weight": {"left": "", "right": "", "symbol": "gt"},
            "cg_transport_costs": {"left": "", "right": "", "symbol": "gt", "country_code": "US"},
            "gtag_ids": "",
            "selected_product_ids": "",
            "single_product_id": [],
            "relation_aux": "",
            "senior_search_list": "[{\"name\":\"品名\",\"search_field\":\"product_name\",\"search_value\":[\"<品名>\"]}]",
            "req_time_sequence": "/api/product/lists$$4",
        },
        "description": "采购品名同步-按品名高级搜索：返回 SKU、品名、是否组合产品（is_combo）。"
                       "senior_search_list 中的 <品名> 需替换为实际品名；req_time_sequence 按文档保留原值，"
                       "若调用异常可更换序号（/api/product/lists$$N）。" + _HEADERS_NOTE,
        "kind": "web",
    },

    # ════════════════════ 二、领星 MCP 工具（JSON-RPC / streamable-http） ════════════════════
    {
        "name": "订单利润报表（query_order_profit_list）",
        "url": LX_MCP_SERVER,
        "method": "POST",
        "params": {
            "search_field": "asin",
            "search_value": ["<msku>"],
            "start_date": "",
            "end_date": "",
            "summary_field": "msku",
            "turn_on_summary": 1,
            "sort_type": "desc",
            "length": 20,
            "offset": 0,
            "source_service": "mcp",
            "external_service_mark": 1,
        },
        "description": "领星 MCP-订单利润报表（销量/销售额/广告花费/ACOS=spend÷ad_sales_amount）。"
                       "search_value 为 [msku] 列表；start_date/end_date 需填写。",
        "kind": "mcp",
        "meta": {"tool": "query_order_profit_list", "auth_header": LX_MCP_AUTH_HEADER,
                 "auth_value": LX_MCP_AUTH_VALUE, "server_kind": "lingxing"},
    },
    {
        "name": "毛利报表（query_order_profit_list_gross_profit）",
        "url": LX_MCP_SERVER,
        "method": "POST",
        "params": {
            "search_field": "asin",
            "search_value": ["<asin>"],
            "start_date": "",
            "end_date": "",
            "summary_field": "msku",
            "turn_on_summary": 1,
            "length": 20,
            "offset": 0,
        },
        "description": "领星 MCP-毛利报表（毛利率/ROI/退款，优先 total_sum.gross_margin）。"
                       "search_value 为 [asin] 列表；start_date/end_date 需填写。",
        "kind": "mcp",
        "meta": {"tool": "query_order_profit_list_gross_profit", "auth_header": LX_MCP_AUTH_HEADER,
                 "auth_value": LX_MCP_AUTH_VALUE, "server_kind": "lingxing"},
    },
    {
        "name": "FBA库存列表（get_fba_stock_list）",
        "url": LX_MCP_SERVER,
        "method": "POST",
        "params": {
            "search_field": "seller_sku",
            "search_value": "<msku>",
            "offset": 0,
            "length": 20,
            "sort_field": "asc",
            "sort_type": "asc",
            "is_cost_page": 0,
        },
        "description": "领星 MCP-FBA 库存列表（可售/预留/在途/库存天数）。search_value 填 msku。",
        "kind": "mcp",
        "meta": {"tool": "get_fba_stock_list", "auth_header": LX_MCP_AUTH_HEADER,
                 "auth_value": LX_MCP_AUTH_VALUE, "server_kind": "lingxing"},
    },
    {
        "name": "FBA补货建议全量（query_fba_valid_list）",
        "url": LX_MCP_SERVER,
        "method": "POST",
        "params": {"length": 200, "offset": 0},
        "description": "领星 MCP-FBA 补货建议全量（海外仓可用/可售天数/断货日/预估日销/建议补货量），"
                       "offset 分页。",
        "kind": "mcp",
        "meta": {"tool": "query_fba_valid_list", "auth_header": LX_MCP_AUTH_HEADER,
                 "auth_value": LX_MCP_AUTH_VALUE, "server_kind": "lingxing"},
    },
    {
        "name": "产品表现（query_product_performance_asin_lists）",
        "url": LX_MCP_SERVER,
        "method": "POST",
        "params": {},
        "description": "领星 MCP-产品表现（广告投入/转化/评论增长），参数透传 kwargs。",
        "kind": "mcp",
        "meta": {"tool": "query_product_performance_asin_lists", "auth_header": LX_MCP_AUTH_HEADER,
                 "auth_value": LX_MCP_AUTH_VALUE, "server_kind": "lingxing"},
    },
    {
        "name": "广告活动报告（ad_campaign_report）",
        "url": LX_MCP_SERVER,
        "method": "POST",
        "params": {},
        "description": "领星 MCP-广告活动报告，参数透传 kwargs。",
        "kind": "mcp",
        "meta": {"tool": "ad_campaign_report", "auth_header": LX_MCP_AUTH_HEADER,
                 "auth_value": LX_MCP_AUTH_VALUE, "server_kind": "lingxing"},
    },
    {
        "name": "广告商品报告（ad_campaign_product_report）",
        "url": LX_MCP_SERVER,
        "method": "POST",
        "params": {},
        "description": "领星 MCP-广告商品报告，参数透传 kwargs。",
        "kind": "mcp",
        "meta": {"tool": "ad_campaign_product_report", "auth_header": LX_MCP_AUTH_HEADER,
                 "auth_value": LX_MCP_AUTH_VALUE, "server_kind": "lingxing"},
    },
    {
        "name": "关键词排名（query_erp_keyword_ranking_asin）",
        "url": LX_MCP_SERVER,
        "method": "POST",
        "params": {},
        "description": "领星 MCP-关键词排名，参数透传 kwargs。",
        "kind": "mcp",
        "meta": {"tool": "query_erp_keyword_ranking_asin", "auth_header": LX_MCP_AUTH_HEADER,
                 "auth_value": LX_MCP_AUTH_VALUE, "server_kind": "lingxing"},
    },
    {
        "name": "店铺列表（get_my_sids）",
        "url": LX_MCP_SERVER,
        "method": "POST",
        "params": {},
        "description": "领星 MCP-店铺列表，无参数。",
        "kind": "mcp",
        "meta": {"tool": "get_my_sids", "auth_header": LX_MCP_AUTH_HEADER,
                 "auth_value": LX_MCP_AUTH_VALUE, "server_kind": "lingxing"},
    },

    # ════════════════════ 三、SIF MCP 工具（市场/广告数据） ════════════════════
    {
        "name": "SIF-月度销量趋势（ops_get_asin_sales_trend）",
        "url": SIF_MCP_SERVER,
        "method": "POST",
        "params": {"asin": ""},
        "description": "SIF MCP-月度销量趋势（核心销售月/生命周期）。",
        "kind": "mcp",
        "meta": {"tool": "ops_get_asin_sales_trend", "auth_header": SIF_MCP_AUTH_HEADER,
                 "auth_value": SIF_MCP_AUTH_VALUE, "server_kind": "sif"},
    },
    {
        "name": "SIF-销量列表（ops_get_asin_sales_list）",
        "url": SIF_MCP_SERVER,
        "method": "POST",
        "params": {"asin": ""},
        "description": "SIF MCP-销量列表。",
        "kind": "mcp",
        "meta": {"tool": "ops_get_asin_sales_list", "auth_header": SIF_MCP_AUTH_HEADER,
                 "auth_value": SIF_MCP_AUTH_VALUE, "server_kind": "sif"},
    },
    {
        "name": "SIF-市场画像（market_get_asin_profile）",
        "url": SIF_MCP_SERVER,
        "method": "POST",
        "params": {"asins": ["<asin>"]},
        "description": "SIF MCP-市场画像（评分/评论/BSR/近30天购买量）。asins 为列表。",
        "kind": "mcp",
        "meta": {"tool": "market_get_asin_profile", "auth_header": SIF_MCP_AUTH_HEADER,
                 "auth_value": SIF_MCP_AUTH_VALUE, "server_kind": "sif"},
    },
    {
        "name": "SIF-广告结构（ads_get_asin_ad_structure）",
        "url": SIF_MCP_SERVER,
        "method": "POST",
        "params": {"asin": ""},
        "description": "SIF MCP-广告结构（ACOS）。",
        "kind": "mcp",
        "meta": {"tool": "ads_get_asin_ad_structure", "auth_header": SIF_MCP_AUTH_HEADER,
                 "auth_value": SIF_MCP_AUTH_VALUE, "server_kind": "sif"},
    },
    {
        "name": "SIF-关键词信号（market_get_asin_keyword_signals）",
        "url": SIF_MCP_SERVER,
        "method": "POST",
        "params": {"asin": ""},
        "description": "SIF MCP-关键词信号（排名变化）。",
        "kind": "mcp",
        "meta": {"tool": "market_get_asin_keyword_signals", "auth_header": SIF_MCP_AUTH_HEADER,
                 "auth_value": SIF_MCP_AUTH_VALUE, "server_kind": "sif"},
    },
]
