/**
 * 开发者文档（功能维度）：
 * 以「一个功能 = 一节」的方式说明能力边界、接入 API、数据表与实现要点。
 */

import type { DocSection } from "./doc-types";

export const DEV_GROUPS = [
  "完整接口目录",
  "架构与接入",
  "数据同步能力",
  "计算引擎",
  "结果分发与输出",
  "运维与治理",
  "前端接入",
];

export const DEV_SECTIONS: DocSection[] = [
  // ────────────────────────────── 架构与接入 ──────────────────────────────
  {
    id: "dev-arch-overview",
    group: "架构与接入",
    icon: "🏗️",
    title: "系统架构与代码结构",
    subtitle: "arch",
    summary:
      "FastAPI（api/main.py 包装 app/main.py）+ Next.js 15（web/）+ PostgreSQL + APScheduler；数据侧通过领星 API 服务站、本地直连与 CDP 浏览器兜底三通道取数。",
    keywords: ["架构", "目录", "技术栈", "FastAPI", "Next.js"],
    blocks: [
      {
        kind: "table",
        title: "关键目录",
        head: ["路径", "职责"],
        rows: [
          ["app/main.py", "FastAPI 应用入口：CORS、写操作鉴权中间件、生命周期（启动巡检/调度器）、路由注册"],
          ["app/api/v1/*.py", "各领域 REST 路由（products / calculation / ai / config / ops / export_center …）"],
          ["app/services/", "业务服务：同步任务、基础数据刷新、AI 评估、飞书、导出、数据门禁等"],
          ["app/services/calc/", "计算引擎拆分模块：flow（主流程）/ score（评分）/ forecast（预测）/ inventory（库存）/ schedule（排程）/ suggest（建议量）"],
          ["app/models/", "SQLAlchemy 模型（products / calculation_results / sync_logs / config_params …）"],
          ["app/tasks/scheduler.py", "APScheduler 任务定义（同步窗口、日报、基础分析、列表刷新、AI 复评、节日跨年）"],
          ["scraper/ · browser_api/", "领星抓取与 CDP 浏览器通道（登录态维护、原始响应落库 api_raw_responses）"],
          ["web/src/app/", "Next.js App Router 页面（每目录一个页面）"],
          ["web/src/lib/api.ts", "前端统一 API 客户端（fetchJSON / fetchForm / downloadFile + 类型定义）"],
        ],
      },
      {
        kind: "table",
        title: "核心端口",
        head: ["服务", "端口"],
        rows: [
          ["Web 前端（Next.js）", "9100"],
          ["API 后端（FastAPI/uvicorn）", "9101"],
          ["PostgreSQL", "5433"],
          ["物流追踪实时库（在途到货时间）", "7650"],
          ["领星 API 服务站", "7788（环境变量 LX_STATION_BASE_URL）"],
        ],
      },
      {
        kind: "code",
        title: "前端请求路径约定",
        text: [
          "浏览器请求同源 /api/** → Next.js rewrite → API_BASE_URL（默认 http://127.0.0.1:9101）",
          "// web/next.config.ts",
          "rewrites: [{ source: \"/api/:path*\", destination: `${API_BASE_URL}/api/:path*` }]",
        ].join("\n"),
      },
    ],
  },
  {
    id: "dev-api-conventions",
    group: "架构与接入",
    icon: "🔐",
    title: "接口约定：前缀、鉴权与错误处理",
    subtitle: "api-conventions",
    summary:
      "所有业务接口统一挂在 /api/v1 下；业务请求同时经过门户 JWT 和 API_AUTH_TOKEN 两层鉴权。推荐通过 9100 同源代理访问，由 Next.js 自动注入 API Token。",
    keywords: ["鉴权", "JWT", "token", "401", "403", "CORS", "错误", "分页", "AI机器人"],
    blocks: [
      {
        kind: "table",
        title: "通用约定",
        head: ["项目", "约定"],
        rows: [
          ["接口前缀", "全部业务接口为 /api/v1/…；探活为 /health 与 /api/health（不带 v1，无需 token）"],
          ["门户 JWT", "所有 /api/v1 业务接口（app-info 除外）都要求 Authorization: Bearer <JWT>；JWT 必须对应有效门户用户，并检查应用可见范围和本系统权限"],
          ["API Token", "API_AUTH_TOKEN 非空时启用；直连 9101 必须同时携带 X-API-Token。通过 9100 /api/* 代理时由 Next.js 服务端自动注入"],
          ["401 / 403", "401：JWT 失效或 API Token 错误；403：账号可登录但没有本系统页面/功能权限"],
          ["CORS", "allow_origins 由 CORS_ORIGINS（逗号分隔）决定，默认 *；非 * 时启用 allow_credentials"],
          ["错误返回", "FastAPI 默认 {detail: string}；前端 fetchJSON 会把 detail 抛成 Error.message"],
          ["分页", "列表接口普遍使用 skip/limit（产品、ASIN 列表、计算结果、库存健康等），默认 limit 通常为 200/50"],
          ["筛选", "产品列表额外支持 filters 参数（JSON 字符串，服务端按字段类型解析）"],
          ["应用信息", "GET /api/v1/app-info → {name, version, env}，前端侧边栏/个人中心动态展示版本号"],
        ],
      },
      {
        kind: "code",
        title: "调用示例（带鉴权）",
        text: [
          "# 推荐：经 9100 同源代理，仅传门户 JWT",
          "curl -H \"Authorization: Bearer $PORTAL_JWT\" \\",
          "     \"http://127.0.0.1:9100/api/v1/calculation/results/overview?limit=5\"",
          "",
          "# 直连 9101：JWT + API Token",
          "curl -H \"Authorization: Bearer $PORTAL_JWT\" \\",
          "     -H \"X-API-Token: $API_AUTH_TOKEN\" \\",
          "     \"http://127.0.0.1:9101/api/v1/calculation/results/overview?limit=5\"",
        ].join("\n"),
      },
      {
        kind: "note",
        level: "warn",
        text:
          "AI 机器人也是门户用户，不能只靠 API_AUTH_TOKEN。推荐经 9100 代理并携带门户 JWT；直接调用 9101 时必须同时携带 JWT 和 X-API-Token。",
      },
    ],
  },
  {
    id: "dev-deploy",
    group: "架构与接入",
    icon: "🚀",
    title: "部署形态与调度归属",
    subtitle: "deploy / scheduler",
    summary:
      "docker-compose 定义 web/api/db（可选独立 scheduler 服务）；RUN_SCHEDULER_IN_API=false 时由独立 scheduler 进程托管定时任务，避免多副本重复触发。",
    keywords: ["部署", "docker", "scheduler", "RUN_SCHEDULER_IN_API", "版本"],
    blocks: [
      {
        kind: "table",
        title: "关键环境变量",
        head: ["变量", "作用"],
        rows: [
          ["DATABASE_URL", "PostgreSQL 异步连接串（postgresql+asyncpg://）"],
          ["RUN_SCHEDULER_IN_API", "true=API 进程内启动 APScheduler；false=由独立 scheduler 服务执行定时任务（多副本部署时必须 false）"],
          ["SYNC_TIME / DAILY_REPORT_TIME", "主数据同步窗口起点（默认 07:00）与「按频率计算 + 日报推送」时间（默认 09:00）"],
          ["CALC_FREQUENCIES / CALC_FREQUENCY_DEFAULT", "各等级计算频率（默认 S:1,A:3,B:5,C:7,D:14）与默认频率（14 天）"],
          ["API_AUTH_TOKEN", "写操作鉴权令牌（空=不启用）"],
          ["EXPORT_DIR / EXPORT_JOB_RETENTION_DAYS", "导出文件落盘目录与工单保留天数（默认 7 天）"],
          ["APP_BUILD_SHA / APP_VERSION", "镜像烧入的构建 SHA 与版本号（发布冒烟核对用）"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "app/main.py 的 lifespan 中会执行启动巡检：把超时/孤儿 running 记录标记为 interrupted（同步日志与后台任务各有独立巡检）。",
          "启动时还会同步三件事：自定义参数写回 settings 单例、从产品负责人补建运营人员、节日日历年校验（漏跑跨年任务时补齐）。",
          "调度器在 RUN_SCHEDULER_IN_API=false 时不启动，任务大厅的单 ASIN 定时任务由调度侧执行并在 job_store 落库，重启后按未到期记录恢复。",
        ],
      },
    ],
  },
  {
    id: "dev-schedule",
    group: "架构与接入",
    icon: "⏰",
    title: "定时任务时间表",
    subtitle: "schedule",
    summary:
      "每日 07:00 起 7 个主数据同步任务按间隔执行；08:22–08:46 跑基础数据；08:45 基础分析；09:00 计算+日报；另有每 10 分钟与每年一次的任务。",
    keywords: ["cron", "定时", "调度", "时间表", "apscheduler"],
    blocks: [
      {
        kind: "table",
        title: "任务清单（app/tasks/scheduler.py）",
        head: ["时间", "任务", "说明"],
        rows: [
          ["07:00", "sync_products", "产品档案全量同步"],
          ["07:12", "sync_product_tags", "产品标签关系全量同步 → tags/festival/product_type"],
          ["07:16", "sync_sales", "销量数据（showOnline 快照转日明细）"],
          ["07:32", "sync_inventory", "库存（FBA 字段 + 库存快照）"],
          ["07:48", "sync_purchase_orders", "采购待到货量"],
          ["08:04", "sync_box_quantity", "领星箱规 + 物流成本表（采购成本、包装长宽高、单件毛重、单箱数量）；MSKU 优先、品名兜底"],
          ["08:20", "sync_sales_statistics", "销售统计报表（老品等级评定）"],
          ["08:22", "sync_fx_rate", "实时汇率 → usd_cny_rate / cost_exchange_rate / fx_updated_at"],
          ["08:25", "sync_monthly_lingxing", "领星月度历史回填"],
          ["08:28", "sync_profit_report", "经营利润报表 → products.profit_rate（唯一来源）"],
          ["08:34", "sync_daily_sales", "逐日销量（首跑回填去年 1/1 起）"],
          ["08:40", "sync_purchase_sources", "采购计划 + 采购单看板"],
          ["08:42", "sync_logistics_arrival", "物流实时库：保存全部 (ASIN,shipment_id,time) 货件，并派生 ASIN 最早未来到货时间"],
          ["08:43", "sync_purchase_order_items", "采购单产品明细（近 60 天）"],
          ["08:44", "sync_ad_campaign_report", "广告活动报表（ACOS 数据源）"],
          ["08:45", "sync_base_analysis", "基础数据分析：等级 → 节日 → 生命周期 → 语义分类"],
          ["08:46 / 09:00", "sync_acos", "ACOS 回填（09:00 为兜底复算，报表同步中会自动跳过）"],
          ["09:00（可配）", "run_daily_flow", "按等级频率计算到期产品 + 推送飞书日报"],
          ["每 10 分钟", "refresh_asin_list_if_pending", "ASIN 排除/保留列表脏数据清洗"],
          ["每 10 分钟", "ai_reeval_after_persist", "结果落库后的 AI 复评（条数与是否覆盖可配）"],
          ["12-31 23:59", "roll_festival_years", "节日日历三日期字段年份 +1"],
        ],
      },
      {
        kind: "note",
        level: "info",
        text:
          "同步任务依赖 API/调度进程在线；容器停机时段的定时任务不会补跑（除节日跨年与单 ASIN 定时有专门兜底），需要人工点「立即同步」。",
      },
    ],
  },

  // ────────────────────────────── 数据同步能力 ──────────────────────────────
  {
    id: "dev-sync-products",
    group: "数据同步能力",
    icon: "📦",
    title: "产品档案同步（sync_products）",
    subtitle: "sync / products",
    summary:
      "从 showOnline 全量拉取产品档案（服务站 → 本地直连 → CDP 三通道兜底），落库 products 后按排除/保留列表清洗状态，是全部下游计算的数据基座。",
    keywords: ["产品同步", "showOnline", "listing", "排除列表", "清洗"],
    blocks: [
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "说明"],
        rows: [
          ["POST", "/api/v1/sync-logs/run?sync_type=product", "立即触发产品同步（页面按钮等同此调用）"],
          ["POST", "/api/v1/products/compare-asins", "body {asins:[…]} 与库中比对，返回 matched/missing/missing_asins，必要时自动触发同步"],
          ["POST", "/api/v1/products/upload-asins", "multipart 文件（txt/csv/xlsx）→ 解析 ASIN 并比对"],
          ["POST", "/api/v1/products/exclude-asins?trigger_sync=true", "上传文件合并进排除列表并停用，可选自动重新获取"],
          ["POST", "/api/v1/products/keep-asins?trigger_sync=true", "上传文件加回保留列表并恢复在售"],
          ["GET", "/api/v1/sync-overview", "今日各数据源同步概要与任务状态（「今日同步数据」页）"],
        ],
      },
      {
        kind: "table",
        title: "数据表与参数",
        head: ["对象", "说明"],
        rows: [
          ["products", "产品主表（档案字段 + 业务字段：life_cycle/product_level/calc_frequency/festival/lead_time/box_quantity/profit_rate/acos_30d 等）"],
          ["products.tags / festival / product_type", "由 07:12 的 product_tags 调用 getRelationTagList 后写回"],
          ["config_params.listing_exclude_asins", "排除列表（同步/清洗时强制停用并标记「已排除」，仍会落库）"],
          ["config_params.listing_keep_asins", "保留列表（优先级高于排除，清洗不覆盖状态、不标记已删除）"],
          ["config_params.listing_sync_mode / listing_create_start / listing_create_end", "同步范围控制：full=全量，by_create_time=按创建时间区间"],
          ["api_raw_responses", "原始接口响应留痕（collect_raw/flush_raw），用于问题追溯"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "同步后立即执行清洗：排除列表中的 ASIN 置为停用并写「已排除」状态文本，保留列表中的 ASIN 恢复在售。",
          "手动增删列表只写参数 + 置 pending 标记，真正的状态落地由每 10 分钟的 refresh_asin_list_if_pending 完成，所以页面会提示「10 分钟内自动刷新」。",
          "取数通道按优先级降级：领星 API 服务站 → 本地直连（auth-token + x-ak-* 头）→ 本机 CDP 浏览器登录态刷新，任一通道成功即继续。",
        ],
      },
    ],
  },
  {
    id: "dev-sync-sales",
    group: "数据同步能力",
    icon: "📈",
    title: "销量数据同步（快照 / 逐日 / 统计）",
    subtitle: "sync / sales",
    summary:
      "三条销量链路：showOnline 快照转日明细（sales_data）、逐日销量（daily_sales_stats，计算首选源）、销售统计报表（sales_statistics_reports，老品等级评定）。",
    keywords: ["销量", "snapshot", "daily_sales_stats", "sales_statistics", "兜底"],
    blocks: [
      {
        kind: "table",
        title: "同步任务与产物",
        head: ["任务", "产物表", "用途"],
        rows: [
          ["sync_sales_data（07:16）", "daily_sales_snapshots、sales_data", "快照转日明细；作为销量兜底源"],
          ["sync_daily_sales（08:34）", "daily_sales_stats", "计算侧「销量首选源」，首跑回填去年 1/1 起，之后每天补近 3 天"],
          ["sync_sales_statistics（08:20）", "sales_statistics_reports", "老品等级评定所需的销售统计报表"],
        ],
      },
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "说明"],
        rows: [
          ["GET", "/api/v1/sales/{asin}?start_date=&end_date=", "查询单 ASIN 日销量明细"],
          ["POST", "/api/v1/sync-logs/run?sync_type=sales|daily_sales|sales_statistics", "立即触发对应同步"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "销量取值有优先级与兜底（daily_sales_stats → sales_data → 快照），计算侧统一走 app/services/sales_fallback.py 的取数口径，避免各节点读到不同源。",
          "产品列表里的 7/14/30 天销量来自产品档案快照字段，与逐日销量表口径不同，对账时注意区分。",
        ],
      },
    ],
  },
  {
    id: "dev-sync-inventory",
    group: "数据同步能力",
    icon: "🏬",
    title: "库存同步与在途到货时间",
    subtitle: "sync / inventory",
    summary:
      "sync_inventory 写入 products 的 FBA 字段与 inventory_snapshots；在途上架日由物流追踪实时库（HTTP，不落库）在计算时实时获取。",
    keywords: ["库存", "inventory_snapshots", "在途", "物流", "logistics"],
    blocks: [
      {
        kind: "table",
        title: "相关接口与数据",
        head: ["项目", "说明"],
        rows: [
          ["POST /api/v1/sync-logs/run?sync_type=inventory", "立即触发库存同步（showOnline → 领星 MCP → showOnline 重试 ×3）"],
          ["products 的 FBA 字段", "可售、预留（总）、待调仓、预留（买家订单占用）、预留（仓内处理中预留）、计划入库、不可售、标发在途、入库中、FNSKU"],
          ["inventory_snapshots", "库存快照（计算侧库存健康、可用库存天数来源）"],
          ["GET /api/v1/calculation/inventory-health", "库存健康列表（可用库存、库存天数、紧急程度、补货周期、触发、阈值）"],
          ["LOGISTICS_API_URL / LOGISTICS_API_TOKEN", "物流追踪实时库地址与开放令牌；缺失会 401 并回退为估算上架时间"],
        ],
      },
      {
        kind: "note",
        level: "info",
        text:
          "物流追踪接口只在计算时实时调用、不落库；因此历史结果里的到货时间无法事后重算，需要重跑计算。",
      },
    ],
  },
  {
    id: "dev-sync-purchase",
    group: "数据同步能力",
    icon: "🚚",
    title: "采购在途与采购来源同步",
    subtitle: "sync / purchase",
    summary:
      "sync_purchase_orders 汇总采购在途写入 products.purchase_on_order（参与可用库存计算）；sync_purchase_sources 拉采购计划与采购单看板；sync_purchase_order_items 落采购单产品明细。",
    keywords: ["采购在途", "待到货量", "采购计划", "采购单"],
    blocks: [
      {
        kind: "table",
        title: "相关接口与数据",
        head: ["项目", "说明"],
        rows: [
          ["POST /api/v1/sync-logs/run?sync_type=purchase_orders", "同步待到货量（orderListsV2 → storage/lists.pending_num）"],
          ["POST /api/v1/sync-logs/run?sync_type=purchase_sources", "采购计划 + 采购单看板"],
          ["products.purchase_on_order", "采购在途合计；可用库存 = FBA 可售 + 在途 − 预留等的口径组成部分"],
          ["purchase_plans / purchase_plan_items / purchase_order_board", "采购来源数据表"],
          ["purchase_order_items", "采购单产品明细（近 60 天，每日 08:43）"],
          ["GET /api/v1/purchase-orders/…", "采购单产品明细查询接口"],
        ],
      },
    ],
  },
  {
    id: "dev-sync-misc",
    group: "数据同步能力",
    icon: "💱",
    title: "箱规 / 汇率 / 月度历史 / 利润 / ACOS 同步",
    subtitle: "sync / foundation-data",
    summary:
      "箱规与包装尺寸（影响取整与运费）、实时汇率（成本表换算）、领星月度历史（节日窗口兜底）、经营利润报表（profit_rate 唯一来源）、广告活动报表（acos_30d 唯一来源）。",
    keywords: ["箱规", "汇率", "利润报表", "ACOS", "广告报表"],
    blocks: [
      {
        kind: "table",
        title: "同步任务与产物",
        head: ["任务", "产物", "说明"],
        rows: [
          ["sync_box_quantity + merge_product_sources", "products.box_quantity、包装尺寸/毛重", "物流成本表主来源 + product/lists 缺失补齐；影响建议量取整与体积重运费"],
          ["sync_fx_rate", "config_params.usd_cny_rate / cost_exchange_rate / fx_updated_at", "每日 08:22；成本表与运费换算使用"],
          ["sync_monthly_lingxing", "historical_monthly_stats", "领星利润报表 → 月度历史，节日窗口兜底与等级参考"],
          ["sync_profit_report → backfill_products_profit_rate", "profit_report_stats、products.profit_rate", "经营利润报表；利润率唯一来源（原 MCP 毛利报表链路已于 2026-10-12 移除）"],
          ["sync_ad_campaign_report", "ad_campaign_stats", "广告活动报表，近 30 天全部状态，Σ花费/Σ广告销售额"],
          ["sync_acos（08:46 / 09:00）", "products.acos_30d", "ACOS 回填：读广告活动报表表清洗写入；报表同步中或失败会自动跳过"],
          ["sync_logistics_arrival（08:42）", "logistics_arrival_items", "物流全量货件；按 (ASIN, shipment_id, time) 去重并整表替换，另派生 ASIN 最早未来到货日"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "顺序约束不可颠倒：广告活动报表（08:44）必须先于 ACOS 回填（08:46），否则 acos_30d 会被半截数据污染（已有保护：报表同步中跳过）。",
          "利润率为空时会回退到成本表估算毛利率（页面上标注「估」），因此新品门禁与评分不会因缺利润直接崩掉，但精度下降。",
          "acos_30d 支持人工修订（产品详情页保存），下一次自动回填会用报表值覆盖。",
          "物流全量导出：GET /api/v1/logistics-arrival/export 返回货件明细五字段；GET /api/v1/logistics-arrival/summary 按 (ASIN,time) 汇总发货量与货件数；两者均可用 ?format=csv 返回 CSV。",
        ],
      },
    ],
  },
  {
    id: "dev-sync-foundation",
    group: "数据同步能力",
    icon: "🧪",
    title: "基础数据刷新（等级 / 节日 / 生命周期 / 语义分类）",
    subtitle: "sync / base-analysis",
    summary:
      "refresh_foundation 按固定顺序执行：等级评定 → 节日归属 → 生命周期 → 语义分类；由 08:45 的 sync_base_analysis 每日触发，也可手动触发。",
    keywords: ["基础数据", "等级", "节日", "生命周期", "语义分类", "refresh_foundation"],
    blocks: [
      {
        kind: "table",
        title: "执行顺序与产物",
        head: ["顺序", "动作", "写入字段"],
        rows: [
          ["1", "run_assign_levels", "product_stage（新老品）、product_level（S/A/B/C/D）、calc_frequency（计算频率）"],
          ["2", "run_assign_festival", "festival、product_type（节日产品/长期产品/普通等）"],
          ["3", "生命周期循环", "life_cycle（启动期/增长期/热卖期/成熟期/下降期）"],
          ["4", "refresh_semantic_classifications", "semantic_classifications（装饰品/非装饰品）"],
        ],
      },
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "说明"],
        rows: [
          ["POST", "/api/v1/sync-logs/run?sync_type=base_analysis", "立即触发基础数据刷新"],
          ["GET", "/api/v1/products/stats/lifecycle", "生命周期与等级分布统计"],
          ["POST", "/api/v1/festival-calendar/apply-lifecycle?grades=S,A", "按节日时间点表重算 S/A 生命周期（返回 matched/updated/fallback）"],
          ["GET", "/api/v1/festival-calendar/lifecycle-distribution?grades=S,A", "生命周期分布（含未匹配数）"],
          ["GET", "/api/v1/semantic-classifications", "语义分类列表"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "顺序不可颠倒：等级依赖销量/利润，节日依赖标签映射，生命周期依赖节日时间点表，语义分类独立。",
          "等级口径由参数 product_level_mode 控制：mixed（老品按去年总销量 + 新品近 30 天年化）/ annualize（全部近 30 天年化）。",
          "新品/老品判定顺序：① 品名命中 new_product_name_keywords → 新品（老品 ASIN 复用场景）；② listing 标签命中 product_type_new_tags（默认 26年,27年）→ 新品；③ 标签命中 product_type_old_tags → 老品；④ 上架日期 ≤365 天=新品；⑤ list_date 缺失时用 product_stage 兜底。三个特例参数留空＝该规则不生效（不会回退代码里的历史默认词）。",
        ],
      },
    ],
  },
  {
    id: "dev-sync-manual",
    group: "数据同步能力",
    icon: "🖱️",
    title: "手动触发同步与同步可观测",
    subtitle: "sync / manual + observability",
    summary:
      "统一入口 POST /api/v1/sync-logs/run?sync_type=…；日志与概览接口提供状态、计数、耗时与错误信息，运维侧另有新鲜度与告警接口。",
    keywords: ["立即同步", "sync_type", "日志", "概览", "告警"],
    blocks: [
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "说明"],
        rows: [
          ["POST", "/api/v1/sync-logs/run?sync_type={type}", "触发同步；type ∈ product / product_tags / sales / inventory / box_quantity / purchase_orders / sales_statistics / fx_rate / acos / monthly_lingxing / daily_sales / profit_report / purchase_sources / logistics_arrival / base_analysis / ad_campaign"],
          ["GET", "/api/v1/sync-logs?limit=50", "同步记录：类型、状态、总记录/成功数、开始/完成时间、错误信息"],
          ["GET", "/api/v1/sync-overview", "今日数据源概览 + 今日任务清单（「今日同步数据」页）"],
          ["GET", "/api/v1/ops/sync-freshness", "各同步产物新鲜度 + 最近同步终态"],
          ["GET", "/api/v1/ops/alerts", "需要人工处理的告警清单（同步失败/产物为 0/新鲜度超阈值）"],
          ["GET", "/api/v1/ops/data-gate", "上游数据门禁与熔断状态"],
          ["GET", "/api/v1/ops/sync-run/{run_id}", "按 run_id 查看一次同步的父/子记录"],
        ],
      },
      {
        kind: "bullets",
        title: "状态枚举",
        items: [
          "同步状态：running（运行中）/ success（成功）/ partial（部分成功）/ failed（失败）/ interrupted（已中断，进程被杀无终态）/ skipped（已跳过）。",
          "手动同步在页面上做了互斥（同一时刻只允许一个），服务端另有数据门禁与限流保护（B-05/B-06）。",
        ],
      },
    ],
  },

  // ────────────────────────────── 计算引擎 ──────────────────────────────
  {
    id: "dev-calc-trigger",
    group: "计算引擎",
    icon: "⚡",
    title: "计算触发与任务状态",
    subtitle: "calculation / trigger",
    summary:
      "五种触发方式：单 ASIN、批量全量、按频率到期、按等级、任务大厅多 ASIN；全部为后台任务，通过 job_id 轮询状态与进度。",
    keywords: ["触发", "job_id", "进度", "批量", "到期"],
    blocks: [
      {
        kind: "table",
        title: "触发接口",
        head: ["方法", "路径", "场景"],
        rows: [
          ["POST", "/api/v1/calculation/analyze/{asin}", "单 ASIN 立即分析：不拉外部数据，直接基于当前库计算"],
          ["POST", "/api/v1/calculation/trigger/{asin}", "单 ASIN 同步并分析：先同步四类数据再计算；07:00–09:00 默认受限"],
          ["POST", "/api/v1/calculation/trigger/batch", "全量重算（忽略频率）"],
          ["POST", "/api/v1/calculation/trigger/due", "按等级频率计算今日到期产品（仪表盘「立即分析」）"],
          ["POST", "/api/v1/calculation/trigger/level/{level}", "按等级计算（分析报告页）"],
          ["POST", "/api/v1/calculation/task-hall/multi?levels=&lifecycles=&with_report=&with_image=", "任务大厅多 ASIN：计算 + 日报 + 可选大屏图"],
          ["POST", "/api/v1/calculation/task-hall/single?asin=&operator=&run_at=", "任务大厅单 ASIN：直接计算 + 私发，可定时"],
          ["POST", "/api/v1/calculation/trigger/{asin}/notify", "不重算，直接把最新结果私发给负责人"],
          ["GET", "/api/v1/calculation/advance-add/results", "老品提前加订独立页面：按分析日期、分类、产品、节日、负责人查询明细"],
        ],
      },
      {
        kind: "table",
        title: "任务查询与统计",
        head: ["方法", "路径", "返回"],
        rows: [
          ["GET", "/api/v1/calculation/jobs/{job_id}", "status(running/done/failed)、stats（total/due/skipped/success/failed/immediate/observe/pause、by_level）、progress（total/done/percent/current_asin/stage）、error"],
          ["GET", "/api/v1/calculation/due-stats", "今日到期统计：total/due/by_level（含各等级频率天数）"],
          ["GET", "/api/v1/calculation/next-calculation", "下次到期日期、等级列表与文案"],
          ["GET", "/api/v1/calculation/run-summary?calc_date=", "当日计算漏斗：启用产品/到期/过滤后/实际计算/按闸门跳过分布/说明"],
          ["GET", "/api/v1/calculation/skip-logs?calc_date=", "静默跳过明细（ASIN、闸门、节日、距节日天数、原因）"],
          ["GET", "/api/v1/calculation/task-hall/single · POST · DELETE /{task_id}", "单 ASIN 任务列表 / 创建 / 取消"],
          ["GET", "/api/v1/calculation/task-hall/multi/latest", "最近一次多 ASIN 任务结果"],
        ],
      },
      {
        kind: "code",
        title: "前端轮询范式（web/src/lib/api.ts）",
        text: [
          "export async function pollJob(jobId, intervalMs = 2000, timeoutMs = 900000) {",
          "  // 循环 GET /api/v1/calculation/jobs/{jobId}，status !== 'running' 时返回",
          "}",
        ].join("\n"),
      },
      {
        kind: "note",
        level: "info",
        text:
          "任务大厅的单 ASIN 定时任务由调度服务执行，并在 job_store 落库；API 重启时不会误标为中断（启动巡检已排除 task-hall-single）。",
      },
    ],
  },
  {
    id: "dev-calc-flow",
    group: "计算引擎",
    icon: "🔗",
    title: "计算主流程与决策口径",
    subtitle: "calc / flow",
    summary:
      "单 ASIN 计算分六段：入口筛选 → 前置闸门 → 通用步骤 Step1–6 → 新品 N1–N10 或老品 O1–O10 分支 → 后处理 12 步 → 落库与分发；口径清单见《全流程口径与分支逻辑清单（细化版）》。",
    keywords: ["流程", "闸门", "节日门禁", "分支", "口径", "步骤"],
    blocks: [
      {
        kind: "table",
        title: "阶段与实现位置",
        head: ["阶段", "内容", "主要实现"],
        rows: [
          ["S1 入口与筛选", "到期（按等级频率）→ 生命周期过滤 → 排程覆盖", "app/services/calc/schedule.py"],
          ["S2 前置闸门", "当日重算覆盖 → 基础数据校验 → 节日门禁 → 成本表覆盖", "app/services/data_gate.py、calc/flow.py"],
          ["S3 通用步骤", "产品信息 / 生命周期 / 时间轴 / 历史销量 / 预测 / 库存健康 / 工期", "calc/flow.py、forecast.py、inventory.py"],
          ["S4 分支", "新品 N1–N10（门禁 + 四维评分）；老品 O1–O10（六维评分）", "new_product_policy.py、calc/score.py"],
          ["S5 后处理", "特例 → AI → 拦截 → 硬规则 → 长期库存 → 三裁判 → 归零 → 到货校验 → AI 分批", "calc/flow.py"],
          ["S6 输出", "落库 calculation_results / calculation_steps → 汇总 → 页面/飞书/大屏/私发", "calculation.py API"],
        ],
      },
      {
        kind: "table",
        title: "结果查询接口",
        head: ["方法", "路径", "说明"],
        rows: [
          ["GET", "/api/v1/calculation/results?asin=&purchase_level=&skip=&limit=", "结果列表（原始响应）"],
          ["GET", "/api/v1/calculation/results/overview?keyword=&asins=&operator=&product_level=&life_cycle=&purchase_level=&calc_date=&calc_date_from=&calc_date_to=&skip=&limit=", "结果总表（页面主用，含产品/运营/评分/数量/库存字段；多值参数用逗号分隔或重复传参）"],
          ["GET", "/api/v1/calculation/results/{asin}/latest", "最新一次结果（含 score_detail、batch_plan、purchase_trigger）"],
          ["GET", "/api/v1/calculation/results/{asin}/detail?calc_date=YYYY-MM-DD", "指定日期的完整详情：结果 + 全部步骤 + 当日 AI 评估 + 历史摘要；不传日期取最新"],
          ["GET", "/api/v1/calculation/results/{asin}/latest/steps", "最新一次的分步溯源（step_no/name/status/reason/input/output/computed_at）"],
          ["GET", "/api/v1/calculation/results/{asin}/history", "历史评分与建议量（趋势图数据）"],
          ["POST", "/api/v1/calculation/results/feedback", "body {asin, calc_date?, feedback, operator?} 写入运营反馈"],
          ["POST", "/api/v1/calculation/results/adopt", "body {asin, calc_date?, operator?, adopted, confidence?} 标记采纳（准确率统计）"],
          ["GET", "/api/v1/calculation/risks", "断货/积压/利润三类风险清单"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "跳过有「静默」与「显式」两种：被节日门禁等拦下的只写 skip-logs（不进结果表），需要在 run-summary / skip-logs 里看。",
          "AI 评估通过 ai_evaluations.calculation_id 精确绑定计算结果；存量数据按同 ASIN + 同评估日期回填，无法精确匹配的保持 NULL，详情查询优先按 id、再按日期兜底。",
          "主流程按域拆分为 calc/ 下多个模块（flow/score/forecast/inventory/schedule/suggest），calculation_tasks 只做薄壳编排。",
          "任何一步异常都会写 steps 里的 status=error，并保留 reason 与 input，便于定位。",
        ],
      },
    ],
  },
  {
    id: "dev-calc-score",
    group: "计算引擎",
    icon: "🧮",
    title: "评分、等级与建议量",
    subtitle: "calc / score & suggest",
    summary:
      "老品走六维评分（含权重），新品走门禁 + 四维评分；最终采购等级分立即采购/观察/暂停，建议量受单箱数量、最低采购量与特例规则约束。",
    keywords: ["评分", "六维", "四维", "建议量", "批次", "特例"],
    blocks: [
      {
        kind: "table",
        title: "口径落点",
        head: ["内容", "说明"],
        rows: [
          ["采购评分 purchase_score", "最终分（含特例加订/不加订调整）"],
          ["原始分 base_score", "公式计算分（未做特例调整）；与最终分不同时计算详情页会单独标注"],
          ["采购等级 purchase_level", "立即采购 / 观察 / 暂停；库内原始值另有 建议采购（归入立即采购）与 未触发、终止（归入暂停），筛选按三档取并集"],
          ["score_detail", "JSON：四维/六维评分明细、门禁 steps、成本表、特例判定、建议量来源（qty/source/ai_qty/detail）"],
          ["suggested_qty", "建议采购数量（受取整、单箱数量 box_quantity、最低采购 min_order_qty 约束）"],
          ["batch_plan", "分批到货计划（AI 分批后的批次文本）"],
          ["purchase_trigger", "触发原因文本（频率到期、趋势、节日窗口、硬规则等）"],
          ["多值筛选", "operator / product_level / life_cycle / purchase_level / asins 支持逗号分隔或重复传参；同一参数多值 = OR（IN），不同参数之间 = AND"],
          ["asins 精确搜索", "按 ASIN 精确匹配（大小写与分隔符自动归一，解析口径见 app/services/asin_text.py）；单次上限 ASIN_FILTER_LIMIT=500，超限返回 400，因为列表查询走 GET（请求头长度限制），更大批量请用导出"],
          ["计算日期区间", "calc_date（单日）与 calc_date_from / calc_date_to（区间，含端点）等价于「窗口内取最新一条」：只返回窗口内有计算结果的 ASIN，展示窗口内最新那次结果"],
        ],
      },
      {
        kind: "table",
        title: "评分相关参数（参数设置页可改）",
        head: ["参数", "作用"],
        rows: [
          ["new_product_pass_score", "新品四维评分采购门槛（默认 85）"],
          ["new_product_trigger_days / new_product_trigger_min_order", "新品触发：连续天数与日均单量阈值"],
          ["new_product_acos_max / new_product_min_selling_days", "新品 ACOS 上限与剩余售卖天数门槛"],
          ["lifecycle_coeff / long_term_safety_factor / long_term_level_safety_factor", "生命周期系数与安全系数（影响预测与等级）"],
          ["decline_profit_threshold / no_replenish_stock_cap", "下降期利润阈值与库存充足不加订阈值"],
          ["safe_stock_days / purchase_buffer_days", "安全库存天数与最晚采购缓冲"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "六维/四维评分权重与门槛写在 calc/score.py 与 new_product_policy.py，改口径需同步更新本页与《全流程口径与分支逻辑清单》。",
          "新品与老品的判定以 product_stage 为准（计算详情页按它选择渲染四维或六维面板）。",
        ],
      },
    ],
  },
  {
    id: "dev-calc-cost",
    group: "计算引擎",
    icon: "💰",
    title: "成本表与三渠道 Profit",
    subtitle: "calc / cost-table",
    summary:
      "成本表把售价、采购成本、包装尺寸/毛重、三渠道运费、FBA 与佣金折算成海运/空派/快递单件利润与毛利率，是利润判定与新品门禁的核心输入。附加费仅展示，已包含在FBA/分拣费中，不参与Profit扣减。",
    keywords: ["成本表", "Profit", "海运", "空派", "快递", "毛利率"],
    blocks: [
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "说明"],
        rows: [
          ["GET", "/api/v1/calculation/cost-table/{asin}?price=", "计算成本表；传 price 可模拟不同售价（计算详情页「模拟售价重算」）"],
          ["GET", "/api/v1/products/{asin}/cost", "读取成本表 + 该 ASIN 的自定义覆盖值（overrides）"],
          ["PUT", "/api/v1/products/{asin}/cost", "写入自定义覆盖值（只写改动项，空值回退默认）"],
          ["POST", "/api/v1/products/cost/import", "multipart 上传 Excel 批量导入成本参数（需含 ASIN 列）"],
        ],
      },
      {
        kind: "table",
        title: "数据来源优先级",
        head: ["优先级", "来源"],
        rows: [
          ["1", "product_costs 覆盖值（产品详情页手工维护 / Excel 导入）"],
          ["2", "products 档案字段（售价、采购报价 cost_price、包装尺寸/毛重、FBA 费用、佣金）"],
          ["3", "系统参数（各渠道运费单价¥/kg、汇率 cost_exchange_rate；cost_extra_fees_usd 为历史兼容参数，不参与当前Profit公式）"],
        ],
      },
      {
        kind: "code",
        title: "返回结构（CostTable）",
        text: [
          "{",
          "  price, is_peak, unit_cost, exchange_rate, dims_cm, weight_candidates, display_weight_kg,",
          "  volume_weight_kg, chargeable_weight_kg, weight_kg, cost_price_cny,",
          "  fba_fee, referral_fee, profitable_modes, all_profitable, conclusion_ok, conclusion,",
          "  channels: {",
          "    sea:     { label, freight_fee, freight_fee_usd, mc, packing_card, sorting_fee, referral_fee,",
          "               inbound_fee, storage_fee, ad_fee, return_loss, over_threshold_loss, misc_fee, profit, margin, profitable },",
          "    air:     { … }, express: { … }",
          "  }",
          "}",
        ].join("\n"),
      },
    ],
  },
  {
    id: "dev-calc-ai",
    group: "计算引擎",
    icon: "🤖",
    title: "AI 评估与落库后复评",
    subtitle: "calc / ai",
    summary:
      "DeepSeek 对单个 ASIN 做综合评估（结论、建议量、信心、风险），并有「结果落库后异步复评」机制修正 AI 读到旧结果的问题。",
    keywords: ["AI", "DeepSeek", "复评", "ai_evaluation"],
    blocks: [
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "说明"],
        rows: [
          ["POST", "/api/v1/ai/evaluate/{asin}", "触发一次 AI 综合评估（计算详情页「AI 评估 / 重新评估」）"],
          ["GET", "/api/v1/ai/latest/{asin}", "读取最近一次 AI 评估结果（status=none 表示尚未评估）"],
          ["POST", "/api/v1/ai/daily-report", "生成 AI 日报总结（采购日报页「AI 生成日报」）"],
        ],
      },
      {
        kind: "table",
        title: "复评参数",
        head: ["参数", "作用"],
        rows: [
          ["ai_reeval_after_persist", "1=结果落库后触发异步复评（默认 1）"],
          ["ai_reeval_max_per_run", "每轮最多复评条数（默认 20，控制成本）"],
          ["ai_reeval_apply", "复评结论是否覆盖等级/数量（默认 0，只记录）"],
          ["ai_auto_evaluate", "自动 AI 综合评估开关（仅对需要决策的产品，当天已评估则跳过）"],
        ],
      },
      {
        kind: "bullets",
        title: "返回字段",
        items: [
          "status / conclusion（建议采购、观察等）/ suggested_qty / reason / risks[] / confidence / factors（多维评估）/ forecast（未来销量评估与建议预测总量）/ model。",
          "AI 调用失败时返回 status=fallback，前端会提示「已回退到规则原因」，此时结论仍可用但解释来自规则。",
        ],
      },
    ],
  },

  // ────────────────────────────── 结果分发与输出 ──────────────────────────────
  {
    id: "dev-report",
    group: "结果分发与输出",
    icon: "📤",
    title: "采购日报与飞书推送",
    subtitle: "report / feishu",
    summary:
      "日报把当日结果聚合成汇总、重点提醒 TOP 与全量结果明细，支持推送到飞书群并 @ 负责人（应用机器人优先，Webhook 兜底），可附带大屏大图。",
    keywords: ["日报", "飞书", "推送", "大屏图", "@负责人"],
    blocks: [
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "说明"],
        rows: [
          ["GET", "/api/v1/calculation/daily-report/summary", "轻量日报摘要（KPI、提醒和汇总；不计算明细趋势；30 秒短缓存）"],
          ["GET", "/api/v1/calculation/daily-report/results", "日报明细分页（page/page_size，当前页批量装配）"],
          ["GET", "/api/v1/calculation/daily-report?include_results=false", "日报兼容入口（摘要请求走轻量路径）"],
          ["POST", "/api/v1/calculation/daily-report/push", "推送日报到飞书，返回推送汇总"],
          ["GET", "/api/v1/calculation/risks", "风险清单（断货/积压/利润）"],
          ["POST", "/api/v1/calculation/task-hall/multi?with_report=true&with_image=true", "计算 + 推送日报 + 大屏图"],
        ],
      },
      {
        kind: "table",
        title: "配置与白名单",
        head: ["配置", "说明"],
        rows: [
          ["FEISHU_APP_ID / FEISHU_APP_SECRET / FEISHU_CHAT_ID", "应用机器人方式（优先），可发送富文本日报"],
          ["FEISHU_WEBHOOK_URL", "自定义机器人 Webhook（备用通道）"],
          ["feishu_group_whitelist", "推送群白名单（多个群 ID 逗号分隔）"],
          ["operator_whitelist", "日报 @ 的负责人白名单（空=全部）"],
          ["report_lifecycles", "日报纳入分析的生命周期（留空=全部不过滤）"],
          ["app/services/report_image.py", "大屏大图渲染（matplotlib），供飞书图片推送使用"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "私发走「负责人 → 飞书 UID」映射（operators.feishu_user_id），缺失 UID 时只发群不 @ 人。",
          "日报推送发生在每日 run_daily_flow（默认 09:00）；人工补推在采购日报页，成功与否可在返回体与页面提示中确认。",
        ],
      },
    ],
  },
  {
    id: "dev-task-hall",
    group: "结果分发与输出",
    icon: "🎯",
    title: "任务大厅能力",
    subtitle: "task-hall",
    summary:
      "多 ASIN 任务（按等级/生命周期直接计算，可选日报与大屏图）与单 ASIN 私发任务（使用现有数据直接计算 → 私发），单 ASIN 支持定时与取消。",
    keywords: ["任务大厅", "多ASIN", "单ASIN", "定时", "私发"],
    blocks: [
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "参数"],
        rows: [
          ["POST", "/api/v1/calculation/task-hall/multi", "levels（必填，逗号分隔）/ lifecycles / with_report / with_image"],
          ["GET", "/api/v1/calculation/task-hall/multi/latest", "最近一次多 ASIN 任务的 job 与结果"],
          ["POST", "/api/v1/calculation/task-hall/single", "asin（必填）/ operator（发送对象校验）/ run_at（ISO 时间，可选）"],
          ["GET", "/api/v1/calculation/task-hall/single", "单 ASIN 任务列表（含产品负责人、状态、结果）"],
          ["DELETE", "/api/v1/calculation/task-hall/single/{task_id}", "取消等待中的任务"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "任务大厅的单 ASIN 私发和多 ASIN 批量任务都直接使用数据库现有数据计算，不执行前置数据同步。",
          "operator 参数只做「发送对象是否与该 ASIN 产品负责人一致」的校验，不会改变产品负责人。",
          "多 ASIN 任务进度通过 jobs/{job_id} 的 progress（total/done/percent/current_asin/stage）实时读取。",
        ],
      },
    ],
  },
  {
    id: "dev-export",
    group: "结果分发与输出",
    icon: "📁",
    title: "导出中心（异步导出工单）",
    subtitle: "export-center",
    summary:
      "页面点「导出」→ 提交工单 → 后台生成 CSV → 导出中心下载；数据范围是提交时的筛选结果（全量不分页），文件与工单默认保留 7 天。",
    keywords: ["导出", "工单", "CSV", "异步"],
    blocks: [
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "说明"],
        rows: [
          ["POST", "/api/v1/export-center/jobs", "body {source: 'products'|'calculation', params, fields, summary, source_path} 创建工单"],
          ["GET", "/api/v1/export-center/jobs?limit=", "工单列表"],
          ["GET", "/api/v1/export-center/jobs/{job_id}", "单工单状态与进度（status/progress/stage/total_rows/file_name/file_size）"],
          ["GET", "/api/v1/export-center/jobs/{job_id}/download", "下载生成的 CSV"],
          ["DELETE", "/api/v1/export-center/jobs/{job_id}", "删除工单及文件"],
          ["GET", "/api/v1/export-center/sources", "可导出数据源清单"],
        ],
      },
      {
        kind: "table",
        title: "旧直连下载接口（仍保留，页面已改用工单）",
        head: ["方法", "路径"],
        rows: [
          ["GET", "/api/v1/products/export-asins?fields=", "产品列表同步下载 CSV"],
          ["GET", "/api/v1/products/export-exclude-asins", "排除列表 TXT"],
          ["GET", "/api/v1/calculation/results/export", "计算结果同步下载 CSV"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "工单状态：pending / running / done / failed；进程重启会把未完成工单标记为中断。",
          "前端用 watchExportJob（web/src/lib/export-jobs.ts）轮询工单直到完成，再提示去导出中心下载。",
          "文件落盘目录由 EXPORT_DIR 控制，容器内挂载 ./exports；保留期由 EXPORT_JOB_RETENTION_DAYS 控制，清理在新建工单时顺带执行。",
        ],
      },
    ],
  },
  {
    id: "dev-products-api",
    group: "结果分发与输出",
    icon: "🗂️",
    title: "产品与 ASIN 治理接口",
    subtitle: "products / asin-list",
    summary: "产品查询、ASIN 比对、排除/保留列表维护与列表分页接口，是产品列表、ASIN 列表两个页面的后端。",
    keywords: ["产品接口", "asin-list", "排除", "保留", "比对"],
    blocks: [
      {
        kind: "table",
        title: "接口清单",
        head: ["方法", "路径", "说明"],
        rows: [
          ["GET", "/api/v1/products?skip=&limit=&keyword=&status=&life_cycle=&product_level=&category=&product_type=&operator=&filters=", "产品分页查询（filters 为 JSON 字符串，支持多字段条件）"],
          ["GET", "/api/v1/products/{asin}", "产品详情"],
          ["PUT", "/api/v1/products/{asin}", "更新运营/ACOS 等可编辑字段（body 取 operator、acos_30d）"],
          ["POST", "/api/v1/products/", "新增产品档案"],
          ["GET", "/api/v1/products/asin-list?tab=available|all|keep|exclude&keyword=&skip=&limit=", "ASIN 列表（返回 items/total/list_updated_at/last_import_at）"],
          ["POST", "/api/v1/products/asin-lists/action", "body {action: exclude|keep|remove_exclude|remove_keep, asins: []}；返回状态变更条数与列表规模"],
          ["GET", "/api/v1/products/stats/lifecycle", "生命周期与等级分布统计（total、by_life_cycle、by_product_level）"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "filters 由前端列配置生成：{字段: {op: 'eq'|'like'|'range', value|min|max}}，服务端按字段类型解析为 SQL 条件。",
          "字符串列存数值的字段（售价、各渠道费用等 varchar）区间筛选按数值比较（仅纯数字文本参与，脏值视为无值），避免 \"9.99\" > \"10\" 的字典序漏筛。",
          "类目排名 / 小类排名存的是领星 JSON 文本，区间筛选先解析 {rank} 再比较（小类取数组内最优排名），这两个字段走 Python 后置过滤。",
          "空值哨兵 __empty__（未定级 / 未分配 / 未知）等价于 IS NULL OR = ''；生命周期的字面量「未知」同样按空值处理。",
          "asin-lists/action 只写参数与 pending 标记，状态落地在 10 分钟清洗任务，接口返回的 status_changed 是本次操作影响的行数。",
        ],
      },
    ],
  },

  // ────────────────────────────── 运维与治理 ──────────────────────────────
  {
    id: "dev-config",
    group: "运维与治理",
    icon: "🎛️",
    title: "参数中心与变更审计",
    subtitle: "config",
    summary:
      "PARAM_DEFS 定义全部可调参数（默认值来自 settings），数据库值覆盖默认值并回写 settings 单例；每次修改都写审计日志。",
    keywords: ["参数", "config_params", "审计", "覆盖"],
    blocks: [
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "说明"],
        rows: [
          ["GET", "/api/v1/config", "参数列表（key、value 生效值、default 默认值、description、type、is_override）"],
          ["PUT", "/api/v1/config/{key}", "body {value: string} 写入参数；返回新值"],
          ["GET", "/api/v1/config/audits", "参数变更历史（谁/何时/旧值/新值）"],
        ],
      },
      {
        kind: "table",
        title: "典型分组",
        head: ["分组", "代表参数"],
        rows: [
          ["计算与排程", "calc_frequencies、calc_frequency_default、sync_time、daily_report_time"],
          ["预测与库存", "forecast_months、safe_stock_days、inventory_danger_max_days、inventory_low_max_days、inventory_healthy_max_days"],
          ["运费与成本", "sea_slow_fee/sea_peak_fee…、usd_cny_rate、cost_exchange_rate、cost_extra_fees_usd"],
          ["新品门禁", "new_product_acos_max、new_product_pass_score、new_product_trigger_days、new_product_min_selling_days"],
          ["产品口径", "product_level_mode、product_type_long_tags、product_type_festival_tags、new_product_name_keywords"],
          ["分发与白名单", "operator_whitelist、feishu_group_whitelist、report_lifecycles"],
          ["列表治理", "listing_exclude_asins、listing_keep_asins、listing_sync_mode、asin_list_refresh_pending"],
          ["数据治理", "raw_retention_days、p_id_retention_days"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "参数写入后立即回写 settings 单例（SETTINGS_ATTR_MAP），因此大量直读 settings.XXX 的计算代码无需重启即生效。",
          "启动时 sync_settings_overrides 会把数据库覆盖值重新灌入 settings，保证重启后一致。",
          "参数修改不回溯历史结果，如需重算请触发对应等级的批量计算。",
        ],
      },
    ],
  },
  {
    id: "dev-data-source",
    group: "运维与治理",
    icon: "🔍",
    title: "数据来源字典（字段级溯源）",
    subtitle: "data-source",
    summary:
      "data_source_dict 表登记每个字段的来源、采集方式、更新频率与使用情况；扫描服务会比对代码引用自动标记「已使用/未使用」。",
    keywords: ["数据来源", "字典", "扫描", "字段"],
    blocks: [
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "说明"],
        rows: [
          ["GET", "/api/v1/data-source?category=&q=&skip=&limit=", "字段来源记录查询"],
          ["GET", "/api/v1/data-source/categories", "分组枚举"],
          ["POST", "/api/v1/data-source/scan", "重扫生成/刷新字典（返回扫描统计）"],
          ["PUT", "/api/v1/data-source/batch", "批量更新（body 为记录数组，页面「保存修改」调用）"],
          ["PUT", "/api/v1/data-source/{id}", "单条更新"],
          ["POST", "/api/v1/data-source", "新增字段记录"],
          ["DELETE", "/api/v1/data-source/{id}", "删除字段记录"],
        ],
      },
      {
        kind: "bullets",
        title: "实现要点",
        items: [
          "「已使用」判定来自 app/services/field_usage.py 的代码引用扫描；新增代码引用字段后需重扫才会更新。",
          "该字典同时是数据交接文档的数据源，建议在新增字段时同步补登。",
        ],
      },
    ],
  },
  {
    id: "dev-ops",
    group: "运维与治理",
    icon: "🩺",
    title: "运维观测与数据门禁",
    subtitle: "ops",
    summary:
      "提供同步新鲜度、告警清单、上游数据门禁与熔断状态、按 run_id 追溯单次同步等只读接口，供值守与排障使用。",
    keywords: ["运维", "告警", "新鲜度", "门禁", "熔断", "排障"],
    blocks: [
      {
        kind: "table",
        title: "相关接口",
        head: ["方法", "路径", "返回"],
        rows: [
          ["GET", "/api/v1/ops/alerts", "{checked_at, count, errors, alerts:[{level, kind, target, detail, error_message, at}], healthy}"],
          ["GET", "/api/v1/ops/sync-freshness", "各同步产物的最新时间与是否超阈值，以及最近同步终态"],
          ["GET", "/api/v1/ops/data-gate", "上游数据门禁与熔断状态（是否放行、触发条件）"],
          ["GET", "/api/v1/ops/sync-run/{run_id}", "一次同步的父/子记录详情"],
          ["GET", "/health · /api/health", "健康检查（含数据库连通性，异常返回 503）"],
        ],
      },
      {
        kind: "bullets",
        title: "常见排障路径",
        items: [
          "页面没数据 → /ops/sync-freshness 看产物是否更新 → /sync-overview 看今日任务状态 → /sync-logs 看错误详情。",
          "计算结果偏少 → /calculation/run-summary 看漏斗与跳过分布 → /calculation/skip-logs 看被哪个闸门拦下。",
          "上游异常（限流/登录态失效）→ /ops/data-gate 看门禁状态；同步任务侧有数据门禁与熔断保护，会自动跳过而不是写脏数据。",
        ],
      },
    ],
  },

  // ────────────────────────────── 前端接入 ──────────────────────────────
  {
    id: "dev-web-integration",
    group: "前端接入",
    icon: "🧩",
    title: "前端接入约定（api.ts / 页面结构）",
    subtitle: "web",
    summary:
      "新增页面或接入新接口的规范：接口统一走 web/src/lib/api.ts 的 api 对象，页面放 web/src/app/<route>/page.tsx，交互与样式复用现有卡片/表格体系。",
    keywords: ["前端", "api.ts", "页面", "规范", "帮助按钮"],
    blocks: [
      {
        kind: "table",
        title: "接入步骤",
        head: ["步骤", "做法"],
        rows: [
          ["1. 定义类型", "在 web/src/lib/api.ts 补齐响应接口（interface）与 api.<域>.<方法> 封装"],
          ["2. 复用请求函数", "GET/POST 用 fetchJSON，表单上传用 fetchForm，文件下载用 downloadFile；长任务用 pollJob / watchExportJob"],
          ["3. 新建页面", "web/src/app/<route>/page.tsx，客户端组件首行加 \"use client\"；标题统一 <h1 className=\"text-2xl font-bold\">"],
          ["4. 导航入口", "在 web/src/components/NavSidebar.tsx 的 navStructure 增加 link 或 group 子项"],
          ["5. 帮助入口", "列表类页面的右上角按钮组加 HelpLink（web/src/components/HelpLink.tsx），指向 /docs?tab=guide&page=<本页教程 id>"],
          ["6. 教程同步", "在 web/src/lib/guide-docs.ts 增加该页面章节；若是新能力，同时在 dev-docs.ts 增补功能与接口说明"],
        ],
      },
      {
        kind: "code",
        title: "样式与状态约定",
        text: [
          "· 卡片：className=\"card\"（背景/描边/圆角由 globals.css 提供），统计卡用 \"stat-card\"",
          "· 表格：\"data-table data-table-striped\"，需要滚动用 \"data-table-wrap\" + maxHeight",
          "· 颜色：统一用 CSS 变量（var(--accent-blue)/--text-tertiary/--border-color…），勿写死色值（图表除外）",
          "· 持久化：列显隐等本机偏好用 localStorage，列表筛选/分页用 sessionStorage",
        ].join("\n"),
      },
      {
        kind: "bullets",
        title: "帮助按钮与文档的联动",
        items: [
          "帮助按钮（? 图标）统一跳转开发指南：/docs?tab=guide&page=<教程章节 id>，页面会自动切到「使用教程」并滚动到对应章节。",
          "教程章节 id 规范：page-<页面名>（如 page-products、page-calculation）；开发者文档章节 id 规范：dev-<能力名>（如 dev-calc-trigger）。",
          "文档内容全部集中在 web/src/lib/guide-docs.ts 与 web/src/lib/dev-docs.ts，改文档不需要动页面代码。",
        ],
      },
    ],
  },
];
