/** API 请求辅助函数与类型定义 */

import { redirectToPortalLogin } from "./auth-client";

function csrfHeaders(method?: string): Record<string, string> {
  const normalized = (method || "GET").toUpperCase();
  if (!["POST", "PUT", "PATCH", "DELETE"].includes(normalized) || typeof document === "undefined") {
    return {};
  }
  const token = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith("app_csrf="))
    ?.slice("app_csrf=".length);
  return token ? { "X-CSRF-Token": decodeURIComponent(token) } : {};
}

export interface Product {
  asin: string;
  lx_id: number | null;
  store_id: number | null;
  product_name: string;
  listing_title: string | null;
  msku: string | null;
  local_sku: string | null;
  fnsku: string | null;
  mid: string | null;
  amz_product_id: string | null;
  amz_product_id_type_text: string | null;
  parent_asin: string | null;
  product_id: string | null;
  product_relation_id: string | null;
  id_hash: string | null;
  local_name: string | null;
  model: string | null;
  variant: string | null;
  variant_text: string | null;
  remark: string | null;
  amz_product_type: string | null;
  price: string | null;
  listing_price: string | null;
  landed_price: string | null;
  regular_price: string | null;
  list_price: string | null;
  b2b_price: string | null;
  b2b_price_discount: string | null;
  fba_fee: string | null;
  report_fba_fee: string | null;
  referral_fee: string | null;
  shipping: string | null;
  points: string | null;
  history_price: string | null;
  history_price_source: string | null;
  currency_symbol: string | null;
  total_volume: number | null;
  yesterday_volume: number | null;
  seven_volume: number | null;
  fourteen_volume: number | null;
  thirty_volume: number | null;
  average_seven_volume: number | null;
  average_fourteen_volume: number | null;
  average_thirty_volume: number | null;
  yesterday_amount: number | null;
  seven_amount: number | null;
  fourteen_amount: number | null;
  thirty_amount: number | null;
  yesterday_spend: number | null;
  seven_spend: number | null;
  fourteen_spend: number | null;
  thirty_spend: number | null;
  afn_fulfillable_quantity: number | null;
  afn_reserved_quantity: number | null;
  reserved_fc_transfers: number | null;
  reserved_fc_processing: number | null;
  reserved_customerorders: number | null;
  afn_inbound_shipped_quantity: number | null;
  afn_unsellable_quantity: number | null;
  afn_inbound_working_quantity: number | null;
  afn_inbound_receiving_quantity: number | null;
  quantity: number | null;
  rank: number | null;
  seller_rank: number | null;
  category_rank: string | null;
  small_rank: string | null;
  seller_category: string | null;
  category_url: string | null;
  stars: number | null;
  reviews_num: number | null;
  open_date_time: string | null;
  first_order_time: string | null;
  first_order_type: string | null;
  first_order_update: string | null;
  on_sale_time: string | null;
  create_time: string | null;
  update_time: string | null;
  category_id: number | null;
  brand_id: number | null;
  brand_name: string | null;
  category: string | null;
  sub_category: string | null;
  brand: string | null;
  shop: string | null;
  marketplace: string | null;
  seller_name: string | null;
  store_type: string | null;
  fulfillment_channel_type: string | null;
  status_text: string | null;
  is_delete: string | null;
  principal_list: string | null;
  principal_uids: string | null;
  permission_user_info: string | null;
  product_creator_realname: string | null;
  product_developer: string | null;
  icon: string | null;
  tags: string | null;
  supplier_name: string | null;
  cost_price: string | null;
  acos_30d: number | null;
  life_cycle: string | null;
  product_level: string | null;
  calc_frequency: string | null;
  product_type: string | null;
  product_stage: string | null;
  festival: string | null;
  analysis_mode: string | null;
  active_festival: string | null;
  cycle_resolution_status: string | null;
  cycle_resolved_at: string | null;
  classification_error: string | null;
  cycle_resolution_error: string | null;
  core_months: string | null;
  lead_time: number | null;
  box_quantity: number | null;
  min_order_qty: number | null;
  list_date: string | null;
  status: boolean;
  operator: string | null;
  primary_operator: string | null;
  profit_rate: number | null;
  created_at: string;
  updated_at: string;
  cost_sea_profit?: number | null;
  cost_sea_margin?: number | null;
  cost_basis?: "weight" | "missing_weight" | null;
  // ASIN 维度补充字段（最新计算结果 + 库存快照）
  calc_date?: string | null;
  calc_score?: number | null;
  calc_base_score?: number | null;
  calc_level?: string | null;
  /** 计算结果的原始等级（建议采购/未触发/终止），决策等级为其三档归一值 */
  calc_raw_level?: string | null;
  calc_qty?: number | null;
  calc_inventory_days?: number | null;
  calc_cycle?: number | null;
  calc_trigger?: string | null;
  inv_snapshot_date?: string | null;
  inv_fba_available?: number | null;
  inv_inbound?: number | null;
  inv_available_days?: number | null;
  inv_estimated_daily_sales?: number | null;
}

export interface ProductFestivalCandidate {
  festival: string;
  source_tags: string[];
  priority: number;
}

export interface ProductPage {
  total: number;
  items: Product[];
}

export interface AsinCompareResult {
  total: number;
  asins: string[];
  matched: number;
  missing: number;
  missing_asins: string[];
  sync_triggered: boolean;
}

export interface ExcludeAsinsResult {
  total: number;
  excluded_count: number;
  kept_count: number;
  exclude_list_count: number;
  marked_stopped: number;
  sync_triggered: boolean;
}

export interface KeepAsinsResult {
  total: number;
  removed_from_exclude: number;
  keep_list_count: number;
  exclude_list_count: number;
  restored: number;
  sync_triggered: boolean;
}

/** ASIN 列表页条目（保留/排除列表中库内不存在的 ASIN：in_db=false） */
export interface AsinListItem {
  asin: string;
  product_name: string | null;
  category: string | null;
  operator: string | null;
  life_cycle: string | null;
  product_level: string | null;
  status: boolean | null;
  status_text: string | null;
  in_db: boolean;
}

export type AsinListTab = "available" | "all" | "keep" | "exclude";

export interface AsinListPage {
  total: number;
  items: AsinListItem[];
  /** ASIN 列表最近一次手动操作时间 */
  list_updated_at: string;
  /** 最近一次产品导入完成时间（sync_logs） */
  last_import_at: string;
}

export interface AsinListActionResult {
  action: string;
  asins: string[];
  status_changed: number;
  exclude_list_count: number;
  keep_list_count: number;
}

export interface ProductCostOverride {
  price?: number | null;
  cost_cny?: number | null;
  exchange_rate?: number | null;
  length_cm?: number | null;
  width_cm?: number | null;
  height_cm?: number | null;
  weight_kg?: number | null;
  freight_sea_cny?: number | null;
  freight_air_cny?: number | null;
  freight_express_cny?: number | null;
  sorting_fee?: number | null;
  referral_fee?: number | null;
  packing_fee?: number | null;
  inbound_fee?: number | null;
  storage_fee?: number | null;
  ad_fee?: number | null;
  return_loss?: number | null;
  over_threshold_loss?: number | null;
  misc_fee?: number | null;
  notes?: string | null;
}

export interface CostImportResult {
  message: string;
  matched: number;
  updated: number;
  skipped: number;
  errors: string[];
}

export interface CostImportTaskResult {
  message: string;
  task_id: string;
  status: "pending";
  file_name: string;
}

export interface CostManagementItem {
  asin: string;
  product_name: string | null;
  msku: string | null;
  primary_operator: string | null;
  operator: string | null;
  product_level: string | null;
  life_cycle: string | null;
  product_type: string | null;
  category: string | null;
  shop: string | null;
  status: boolean;
  status_text: string | null;
  price: number | null;
  cost_cny: number | null;
  unit_cost_usd: number | null;
  exchange_rate: number | null;
  length_cm: number | null;
  width_cm: number | null;
  height_cm: number | null;
  lingxing_gross_weight_kg: number | null;
  cost_table_weight_kg: number | null;
  lingxing_box_weight_kg: number | null;
  actual_weight_kg: number | null;
  volume_weight_kg: number | null;
  display_weight_source: string | null;
  weight_kg: number | null;
  chargeable_weight_source: string | null;
  freight_basis: "weight" | "missing_weight" | null;
  is_peak: boolean;
  sorting_fee: number | null;
  referral_fee: number | null;
  packing_fee: number | null;
  inbound_fee: number | null;
  storage_fee: number | null;
  storage_volume_cf: number | null;
  storage_rate_usd_per_cf: number | null;
  storage_fee_basis: "override" | "volume" | "fallback";
  is_storage_peak: boolean;
  ad_fee: number | null;
  return_loss: number | null;
  over_threshold_loss: number | null;
  misc_fee: number | null;
  freight_sea_cny: number | null;
  freight_air_cny: number | null;
  freight_express_cny: number | null;
  sea_freight_usd: number | null;
  sea_mc: number | null;
  sea_profit: number | null;
  sea_margin: number | null;
  sea_profitable: boolean;
  air_freight_usd: number | null;
  air_mc: number | null;
  air_profit: number | null;
  air_margin: number | null;
  air_profitable: boolean;
  express_freight_usd: number | null;
  express_mc: number | null;
  express_profit: number | null;
  express_margin: number | null;
  express_profitable: boolean;
  profitable_modes: string;
  all_profitable: boolean;
  overridden: string;
  notes: string | null;
  table: CostTable;
  overrides: ProductCostOverride;
}

export interface CostManagementPage {
  total: number;
  items: CostManagementItem[];
}

export interface CalculationResult {
  id: number;
  asin: string;
  operator?: string | null;
  primary_operator?: string | null;
  product_name?: string | null;
  product_stage?: string | null;
  product_level?: string | null;
  life_cycle?: string | null;
  calc_date: string;
  data_version?: number | null;
  input_captured_at?: string | null;
  inventory_snapshot_at?: string | null;
  current_data_version?: number | null;
  is_stale?: boolean;
  stale_reason?: string | null;
  forecast_total: number | null;
  forecast_months?: { month: string; forecast_qty: number; seasonal_factor?: number }[] | null;
  available_stock: number | null;
  inventory_days: number | null;
  replenishment_cycle: number | null;
  urgency_score: number | null;
  purchase_trigger: string | null;
  suggested_qty: number | null;
  // 方案报告使用后台解析后的对象，明细接口仍返回 JSON 字符串。
  batch_plan: string | Record<string, unknown> | unknown[] | null;
  batch_plan_text?: string | null;
  purchase_score: number | null;
  base_score?: number | null;
  purchase_level: string | null;
  score_detail: string | Record<string, unknown> | unknown[] | null;
  score_detail_text?: string | null;
  sales_trend?: {
    last7: number;
    prev7: number;
    change_percent: number | null;
    direction: string;
    text: string;
  } | null;
  ai_analysis?: string | null;
  price?: number | null;
  cost_price?: number | null;
  cost_price_cny?: number | null;
  seven_spend?: number | null;
  thirty_spend?: number | null;
  thirty_amount?: number | null;
  ad_spend_ratio?: number | null;
  acos_30d?: number | null;
  profit_rate?: number | null;
  est_profit_rate?: number | null;
  cost_table?: CostTable | null;
  // 结果采纳（运营确认该日/该ASIN 分析正确，用于准确率统计）
  adopted?: boolean | null;
  adopted_at?: string | null;
  adopted_by?: string | null;
  adopted_confidence?: number | null;
}

export interface DailyAlert {
  asin: string;
  product_name: string | null;
  operator: string | null;
  primary_operator: string | null;
  operators: string[];
  feishu_user_ids: (string | null)[];
  alert_type?: string | null;
  alert_reason?: string | null;
  purchase_level: string | null;
  purchase_score: number | null;
  base_score?: number | null;
  suggested_qty: number;
  inventory_days: number | null;
  available_stock: number | null;
  purchase_trigger?: string | null;
  profit_rate?: number | null;
  ai_analysis?: string | null;
}

export interface DailyReport {
  calc_date: string;
  data_date?: string;
  total_asins: number;
  immediate_count: number;
  observe_count: number;
  pause_count: number;
  stockout_count?: number;
  pause_stockout_count?: number;
  advance_add_summary?: {
    total: number;
    purchase: number;
    observe: number;
    data_missing: number;
    blocked: number;
  };
  ai_summary?: string;
  top_alerts: DailyAlert[];
  advance_add_items?: OldProductAdvanceAddResult[];
  results?: CalculationResult[];
  result_total?: number;
  page?: number;
  page_size?: number;
  total_pages?: number;
}

export interface DailyReportResultsPage {
  calc_date: string;
  data_date?: string;
  data_scope?: string;
  items: CalculationResult[];
  result_total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export type PlanSelectionMode = "all" | "single" | "multiple";

export interface PlanDimension {
  key: string;
  mode: PlanSelectionMode;
  mode_label: string;
  values: string[];
}

export interface AnalysisPlan {
  id: number;
  name: string;
  dimensions: Record<"product_level" | "life_cycle" | "operator" | "category" | "asin", PlanDimension>;
  asin_count: number;
  with_daily_report: boolean;
  with_board_image: boolean;
  created_by: string | null;
  updated_by: string | null;
  last_analyzed_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface AnalysisPlanPayload {
  name: string;
  product_level_mode: PlanSelectionMode;
  product_levels: string[];
  life_cycle_mode: PlanSelectionMode;
  life_cycles: string[];
  operator_mode: PlanSelectionMode;
  operators: string[];
  category_mode: PlanSelectionMode;
  categories: string[];
  asin_mode: PlanSelectionMode;
  asins: string[];
  with_daily_report: boolean;
  with_board_image: boolean;
  operator?: string;
}

export interface PlanOptions {
  product_levels: string[];
  life_cycles: string[];
  operators: string[];
  categories: string[];
}

export interface PlanAsinFilterPayload {
  product_level_mode: PlanSelectionMode;
  product_levels: string[];
  life_cycle_mode: PlanSelectionMode;
  life_cycles: string[];
  operator_mode: PlanSelectionMode;
  operators: string[];
  category_mode: PlanSelectionMode;
  categories: string[];
}

export interface PlanAsinCandidatePayload extends PlanAsinFilterPayload {
  keyword?: string;
  exclude_asins?: string[];
  skip?: number;
  limit?: number;
}

export interface PlanAsinCandidate {
  asin: string;
  product_name: string;
  product_level: string | null;
  life_cycle: string | null;
  primary_operator: string | null;
  category: string | null;
}

export interface PlanReportSummary extends DailyReport {
  result_count: number;
  overstock_count?: number;
}

export interface AnalysisPlanReport {
  id: number;
  plan_id: number;
  analysis_date: string;
  data_date: string | null;
  total_asins: number;
  result_count: number;
  immediate_count: number;
  observe_count: number;
  pause_count: number;
  stockout_count: number;
  overstock_count: number;
  success_count: number;
  failed_count: number;
  ai_summary: string | null;
  adopted: boolean;
  adopted_at: string | null;
  adopted_by: string | null;
  adoption_note: string | null;
  source_job_id: string | null;
  created_at: string | null;
  updated_at: string | null;
  summary?: PlanReportSummary;
}

export interface SalesData {
  id: number;
  asin: string;
  date: string;
  sales_qty: number;
  sales_amount: number | null;
  data_source: string | null;
}

export interface FestivalCalendar {
  id: number;
  series_key: string;
  festival_year: number;
  is_manual: boolean;
  festival: string;
  festival_en: string | null;
  listing_start: string | null;
  festival_date: string | null;
  festival_end: string | null;
  festival_periods: string | null;
  festival_kind: string | null;
  hot_period: string | null;
  hot_start_month: number | null;
  hot_end_month: number | null;
  launch_stage: string | null;
  growth_stage: string | null;
  mature_stage: string | null;
  decline_stage: string | null;
  notes: string | null;
}

export interface FestivalCalendarPayload {
  festival_year?: number;
  festival: string;
  festival_en?: string | null;
  listing_start?: string | null;
  festival_date?: string | null;
  festival_end?: string | null;
  festival_periods?: string | null;
  festival_kind?: string | null;
  hot_period?: string | null;
  hot_start_month?: number | null;
  hot_end_month?: number | null;
  launch_stage?: string | null;
  growth_stage?: string | null;
  mature_stage?: string | null;
  decline_stage?: string | null;
  notes?: string | null;
}

export interface FestivalCalendarYear {
  year: number;
  label: string;
  rows: FestivalCalendar[];
}

export interface FestivalCalendarYears {
  center_year: number;
  years: FestivalCalendarYear[];
}

export interface FestivalCalendarImportResult {
  imported: number;
  updated: number;
  added: number;
  removed: number;
  renamed: number;
  ai_used: number;
  festivals: string[];
}

export interface FestivalCalendarImportValidation {
  ok: boolean;
  can_import: boolean;
  requires_confirmation: boolean;
  festival_year: number;
  rows: number;
  empty_series_keys: { row: number; festival: string }[];
  duplicate_series_keys: { series_key: string; rows: number[] }[];
  name_conflicts: {
    series_key: string;
    existing_festivals: string[];
    imported_festival: string;
  }[];
  warnings: string[];
  errors: string[];
}

export interface LifecycleApplyResult {
  total: number;
  matched: number;
  updated: number;
  fallback: number;
  fallback_asins: string[];
  by_lifecycle: Record<string, number>;
}

export interface LifecycleDistribution {
  total: number;
  by_lifecycle: Record<string, number>;
  fallback: number;
}

export interface CategoryLeadtime {
  id: number;
  level1_category: string;
  level2_category: string | null;
  lead_time_min: number | null;
  lead_time_max: number | null;
  notes: string | null;
}

export interface SemanticClassification {
  asin: string;
  listing_title: string | null;
  semantic_classification: string | null;
  updated_at: string | null;
}

export interface SemanticClassificationPage {
  total: number;
  items: SemanticClassification[];
}

/** 纸质印刷类二级分类语义分析（AI 判定是否纸灯笼类 → 影响大货工期） */
export interface CategorySemanticItem {
  asin: string;
  listing_title: string | null;
  product_name: string | null;
  level1_category: string | null;
  /** products.category（领星二级分类名，如 纸质套装类） */
  product_category: string | null;
  /** products.sub_category（实际生效的二级分类，如 纸灯笼） */
  sub_category: string | null;
  semantic_level2: string | null;
  applied_sub_category: string | null;
  /** 判定来源：product_name=品名含灯笼的确定性规则 / ai=标题语义分析 */
  verdict_source: string | null;
  lead_time_days: number | null;
  updated_at: string | null;
}

export interface CategorySemanticPage {
  total: number;
  lantern_count: number;
  items: CategorySemanticItem[];
}

export interface DataSourceDict {
  id: number;
  table_name: string;
  field_name: string;
  field_comment: string | null;
  data_source: string | null;
  collect_method: string | null;
  update_freq: string | null;
  notes: string | null;
  category: string | null;
  sort_order: number | null;
  used_count: number | null;
  is_used: boolean | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface DataSourceScanResult {
  total_scan: number;
  added: number;
  updated: number;
  skipped: number;
}

export interface SyncLog {
  id: number;
  sync_type: string;
  status: string;
  total_count: number | null;
  success_count: number | null;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
  /** Phase 1 / G-16：task=任务级 / step=步骤级 */
  level?: string | null;
  /** 步骤名或一键全量同步的进度文案（如 "已完成 7/17；运行中：📊 销售统计"） */
  step?: string | null;
  run_id?: string | null;
  stats_json?: string | null;
}

/** 同步项清单（后端 sync_sequence 单一事实来源下发，页面按钮据此渲染） */
export interface SyncStationRoute {
  route: string;
  env_key: string;
  label: string;
  endpoint: string;
  profile: string;
  profiles?: string[];
  base_url: string;
  base_urls?: string[];
  account?: string;
  max_concurrency: number;
}

export interface SyncTypeOption {
  key: string;
  label: string;
  name: string;
  /** 每日定时时刻，如 "每日 07:00"；"仅手动" 表示不参与定时 */
  schedule: string;
  /** 是否属于「一键全量同步」= 每日定时清单 */
  in_daily_full: boolean;
  /** 抓取口径说明 */
  note: string;
  /** 并发编排依赖 */
  depends_on?: string[];
  /** 同一写入资源的步骤互斥 */
  resources?: string[];
  /** 本站步骤使用的服务站路由（不含账号密码） */
  stations?: SyncStationRoute[];
  interval_minutes?: number | null;
  auto_enabled?: boolean;
}

export interface SyncScheduleState {
  sync_key: string;
  interval_minutes: number;
  enabled: boolean;
  timeout_seconds: number;
  next_run_at: string | null;
  last_started_at: string | null;
  last_success_at: string | null;
  last_status: string | null;
  last_error: string | null;
  consecutive_failures: number;
}

export interface SyncAutomationState {
  enabled: boolean;
  timed_window_enabled: boolean;
  window_start: string;
  window_end: string;
  effective_active: boolean;
  inside_window: boolean;
  reason: string;
  server_time: string;
}

export interface StationRiskControl {
  profile_key: string;
  account?: string | null;
  configured: boolean;
  status: "cooling" | "ready";
  triggered_at: string | null;
  cooldown_until: string | null;
  seconds_remaining: number;
  retry_after_seconds: number | null;
  http_status: number | null;
  route: string | null;
  endpoint: string | null;
  message: string | null;
  trigger_count: number;
  affected_sync_keys: string[];
}

export interface StationConcurrencyResult {
  route: string;
  ok: boolean;
  total: number | null;
  duration_ms: number;
  station: { profile?: string; account?: string; base_url?: string } | null;
  error: string | null;
}

export interface StationConcurrencyCheck {
  ok: boolean;
  success_count: number;
  total: number;
  elapsed_ms: number;
  results: StationConcurrencyResult[];
}

export interface SyncTypesResponse {
  types: SyncTypeOption[];
  full_sync_keys: string[];
  full_sync_type: string;
  parallel?: boolean;
  station_routes?: SyncStationRoute[];
  station_config_errors?: string[];
  schedules?: SyncScheduleState[];
  automation?: SyncAutomationState;
  risk_controls?: StationRiskControl[];
  risk_cooldown_seconds?: number;
}

export interface SyncTaskStat {
  sync_type: string;
  label: string;
  status: string | null;
  total_count: number | null;
  success_count: number | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface SyncSourceStat {
  key: string;
  label: string;
  count: number;
  status: "ok" | "warn" | "none";
  detail: string | null;
}

export interface SyncOverview {
  date: string;
  tasks: SyncTaskStat[];
  sources: SyncSourceStat[];
}

/** Phase 0 / G-06：当日计算漏斗（到期 → 过滤 → 实际计算 → 跳过原因） */
export interface CalculationRunSummary {
  date: string;
  enabled_products: number;
  due: number;
  due_by_level: Record<string, { total: number; due: number; frequency_days: number }>;
  allowed_lifecycles: string[];
  computed: number;
  skipped_by_gate: Record<string, number>;
  notes?: string[];
}

export interface CalculationSkipLog {
  asin: string;
  gate: string | null;
  festival: string | null;
  festival_name: string | null;
  next_festival_date: string | null;
  days_until: number | null;
  reason: string | null;
}

/** Phase 1 / G-18：需要人工处理的同步告警 */
export interface OpsAlert {
  level: string;
  kind: string;
  target: string;
  detail: string;
  error_message?: string | null;
  at?: string | null;
}

export interface OpsAlertsResponse {
  checked_at: string;
  count: number;
  errors: number;
  alerts: OpsAlert[];
  healthy?: boolean;
}

export interface InventorySyncStatus {
  inventory_synced_at: string | null;
  last_success_at: string | null;
  snapshot_created_at: string | null;
  last_status: string | null;
  last_error: string | null;
  is_running: boolean;
  next_run_at: string | null;
  age_minutes: number | null;
  stale_after_minutes: number;
  is_stale: boolean;
  state: "fresh" | "stale" | "unavailable";
  server_time: string;
}

export interface HealthStatus {
  status: string;
  env?: string;
  database?: string;
}

export interface AppInfo {
  name: string;
  version: string;
  env: string;
}

export type NotificationType = "info" | "success" | "warning" | "error";

export interface AppNotification {
  id: string;
  type: NotificationType;
  title: string;
  description: string | null;
  href: string | null;
  createdAt: number;
  read: boolean;
  acknowledged: boolean;
}

export interface NotificationPage {
  items: AppNotification[];
  total: number;
  unread: number;
}

export interface PermissionDefinition {
  key: string;
  label: string;
  group: string;
  kind: "page" | "function";
  description: string;
}

export interface PermissionCatalog {
  pages: PermissionDefinition[];
  functions: PermissionDefinition[];
  levels: { key: string; label: string }[];
  defaults: Record<string, string[]>;
  permission_source: "local" | "portal_iam";
}

export type PermissionLevel =
  | "admin"
  | "viewer"
  | "data_ops"
  | "operator"
  | "guest"
  | "denied";

export interface PermissionTemplate {
  level: PermissionLevel;
  label: string;
  permissions: string[];
  locked: boolean;
  updated_by: string | null;
  updated_at: string | null;
}

export interface PortalAccountSyncResult {
  matched: number;
  changed: number;
  skipped: boolean;
  message: string;
}

export interface ManagedAccount {
  id: number;
  portal_user_id: number;
  username: string;
  display_name: string | null;
  avatar_url: string | null;
  portal_roles: string[];
  portal_is_admin: boolean;
  system_level: PermissionLevel;
  system_level_label: string;
  base_permissions: string[];
  allowed_permissions: string[];
  denied_permissions: string[];
  permissions: string[];
  first_seen_at: string | null;
  last_login_at: string | null;
  last_seen_at: string | null;
}

export interface BatchStats {
  total: number;
  due?: number;
  skipped?: number;
  success: number;
  failed: number;
  immediate: number;
  observe: number;
  pause: number;
  by_level?: Record<string, { total: number; due: number; success: number; failed: number; frequency_days: number }>;
}

/** 导出中心：导出工单 */
/** 导出中心支持的来源（与后端 services/export_center.SOURCE_META 一致） */
export type ExportSource =
  | "products"
  | "product_costs"
  | "calculation"
  | "semantic_classifications"
  | "category_semantics"
  | "asin_list"
  | "category_leadtimes"
  | "inventory_health";

export interface ExportJob {
  job_id: string;
  source: string;
  source_label: string;
  source_path: string | null;
  params_summary: string | null;
  params: Record<string, unknown>;
  fields: string[];
  field_count: number;
  status: "pending" | "running" | "done" | "failed";
  status_label: string;
  progress: number;
  stage: string | null;
  total_rows: number | null;
  file_name: string | null;
  file_size: number;
  error_message: string | null;
  downloadable: boolean;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface CalcJob {
  job_id: string;
  status: "running" | "done" | "failed";
  started_at: number | null;
  finished_at: number | null;
  stats: BatchStats | null;
  error: string | null;
  progress?: {
    total: number;
    done: number;
    percent: number;
    current_asin: string | null;
    stage?: string | null;
  };
}

export interface TaskHallMultiResult {
  levels: string;
  lifecycles: string | null;
  calc: {
    total: number | null;
    success: number | null;
    failed: number | null;
    immediate: number | null;
    observe: number | null;
    pause: number | null;
  };
  report?: {
    sent: boolean;
    reason?: string;
    image_sent?: boolean;
    total_asins?: number;
    immediate_count?: number;
    observe_count?: number;
    pause_count?: number;
  };
}

export interface TaskHallMultiJob {
  job_id: string;
  status: "running" | "done" | "failed";
  created_by: string | null;
  started_at: number | null;
  finished_at: number | null;
  stats: TaskHallMultiResult | null;
  error: string | null;
  progress?: {
    total: number;
    done: number;
    percent: number;
    current_asin: string | null;
    stage?: string | null;
  };
}

export interface TaskHallSingleTask {
  id: string;
  asin: string;
  created_by: string | null;
  operator: string | null;
  product_operator: string | null;
  run_at: string | null;
  status: "pending" | "running" | "done" | "failed";
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  stats: Record<string, unknown> | null;
  error: string | null;
}

export interface TaskHallJob {
  job_id: string;
  kind: "task-hall-multi" | "task-hall-single" | "cost-import" | string;
  type_label: string;
  status: "pending" | "scheduled" | "running" | "done" | "failed" | "cancelled" | "interrupted";
  status_label: string;
  operator: string | null;
  created_by: string | null;
  created_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  params: Record<string, unknown> | null;
  progress: {
    total?: number;
    done?: number;
    percent?: number;
    current_asin?: string | null;
    stage?: string | null;
  } | null;
  result: Record<string, unknown> | null;
  error: string | null;
}

export interface AuditVisitorItem {
  id: number;
  occurred_at: string | null;
  request_id: string | null;
  username: string | null;
  display_name: string | null;
  actor_type: string;
  event_type: string;
  channel: string;
  app_code: string | null;
  app_name: string | null;
  method: string | null;
  path: string;
  client_ip: string | null;
  user_agent: string | null;
  status_code: number | null;
  duration_ms: number | null;
  result: string | null;
  session_ref: string | null;
  detail: Record<string, unknown> | null;
}

export interface AuditVisitorIpItem {
  client_ip: string;
  visit_count: number;
  first_visit_at: string | null;
  last_visit_at: string | null;
  users: Array<{
    username: string | null;
    display_name: string | null;
    visit_count: number;
    last_at: string | null;
  }>;
  apps: Array<{
    app_code: string | null;
    app_name: string | null;
    count: number;
  }>;
}

export interface AuditVisitorIpResponse {
  total: number;
  total_visits: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: AuditVisitorIpItem[];
}

export interface AuditOperationItem {
  id: number;
  occurred_at: string | null;
  request_id: string | null;
  username: string | null;
  display_name: string | null;
  channel: string;
  module_code: string | null;
  module_name: string | null;
  action_code: string | null;
  action_name: string | null;
  description: string | null;
  resource_type: string | null;
  resource_id: string | null;
  resource_name: string | null;
  job_id: string | null;
  result: string;
  error: string | null;
  client_ip: string | null;
  user_agent: string | null;
}

export interface AuditListResponse<T> {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: T[];
}

export interface XiaohuiUsageItem {
  id: number;
  created_at: string;
  source: string;
  actor: {
    name?: string | null;
    ref?: string | null;
    account_matched?: boolean;
    portal_user_id?: number | null;
    portal_username?: string | null;
    portal_display_name?: string | null;
  };
  session?: { chat_id?: string | null; message_id?: string | null };
  tools?: Array<{ category?: string | null; tool?: string | null; detail?: unknown }>;
  replenishment_used?: boolean;
  replenishment_asins?: string[];
  status?: string | null;
  duration_ms?: number | null;
}

export interface AuditSummaryUser {
  username: string;
  display_name: string | null;
  count: number;
  last_at: string | null;
}

export interface AuditRobotUser {
  key: string;
  display_name: string;
  portal_username: string | null;
  account_matched: boolean;
  calls: number;
  success: number;
  failed: number;
  avg_duration_ms: number;
  last_at: string | null;
}

export interface AuditPersonnelSummary {
  key: string;
  username: string | null;
  display_name: string | null;
  visitor_count: number;
  operation_count: number;
  robot_count: number;
  total_count: number;
  last_at: string | null;
}

export interface AuditSummary {
  range: { start_date: string; end_date: string };
  visitors: {
    total: number;
    unique_users: number;
    unique_ips: number;
    events: Record<string, number>;
    results: Record<string, number>;
    channels: Record<string, number>;
    top_apps: Array<{ app_code: string; app_name: string; count: number }>;
    top_users: AuditSummaryUser[];
  };
  operations: {
    total: number;
    unique_users: number;
    results: Record<string, number>;
    channels: Record<string, number>;
    top_modules: Array<{ module_code: string; module_name: string; count: number }>;
    top_users: AuditSummaryUser[];
  };
  robot: {
    available: boolean;
    error: string | null;
    total: number;
    unique_users: number;
    success: number;
    failed: number;
    cancelled: number;
    avg_duration_ms: number;
    sources: Array<{ source: string; count: number }>;
    top_tools: Array<{ tool: string; count: number }>;
    users: AuditRobotUser[];
  };
  personnel: AuditPersonnelSummary[];
}

export interface LifecycleStats {
  total: number;
  by_life_cycle: { label: string; count: number }[];
  by_product_level: { label: string; count: number }[];
}

export interface LevelDueInfo {
  total: number;
  due: number;
  frequency_days: number;
}

export interface DueStats {
  date: string;
  total: number;
  due: number;
  by_level: Record<string, LevelDueInfo>;
}

export interface NextCalculation {
  next_date: string | null;
  next_levels: string[];
  next_levels_text: string;
  due_count: number;
  today: string;
}

export interface HistoryItem {
  calc_date: string;
  purchase_score: number | null;
  base_score?: number | null;
  suggested_qty: number | null;
  inventory_days: number | null;
  replenishment_cycle: number | null;
  purchase_level: string | null;
  purchase_trigger: string | null;
}

export interface CalculationStep {
  step_no: number;
  step_name: string;
  status: string;
  input?: unknown;
  output?: unknown;
  reason?: string | null;
  computed_at?: string | null;
}

export interface OldProductAdvanceAddResult {
  id: number;
  asin: string;
  product_name: string | null;
  product_stage: string | null;
  festival_name: string | null;
  calc_date: string | null;
  analysis_year: number;
  listing_date: string | null;
  days_until_listing: number;
  decision: {
    key: "purchase" | "observe" | "data_missing" | "blocked";
    title: string | null;
    label: string;
    visible: boolean;
  };
  history: {
    period_start: string | null;
    period_end: string | null;
    months: number | null;
    month_keys: string[] | null;
    sales: number | null;
    sales_amount: number | null;
    gross_profit: number | null;
    profit_rate: number | null;
    ad_spend: number | null;
    ad_sales: number | null;
    acos: number | null;
  };
  listing_rating: number | null;
  inventory: {
    fba_available: number | null;
    fba_reserved: number | null;
    fba_fc_transfers: number | null;
    local_stock: number | null;
    current_inventory: number | null;
    fba_inbound: number | null;
    purchase_on_order: number | null;
    in_transit_total: number | null;
  };
  quantity: {
    box_quantity: number | null;
    base_add_qty: number | null;
    first_add_qty: number | null;
    final_add_qty: number | null;
    first_batch_completed_by_in_transit: boolean;
  };
  data_issues: string[];
  source_details: Record<string, unknown>;
  ai: {
    status: string;
    analysis: string | null;
    risks: string[];
    confidence: string | null;
    model: string | null;
    evaluation_id: number | null;
    generated_at: string | null;
  };
}

export interface AdvanceAddManagementItem {
  asin: string;
  product_name: string | null;
  festival_name: string | null;
  listing_date: string | null;
  days_until_listing: number | null;
  decision: OldProductAdvanceAddResult["decision"];
  primary_operator: string | null;
  product_level: string | null;
  is_excluded: boolean;
}

export interface AdvanceAddExclusionItem {
  id: number;
  asin: string;
  product_name: string | null;
  festival_name: string | null;
  primary_operator: string | null;
  created_at: string | null;
}

export interface AdvanceAddManagement {
  analysis_date: string;
  current_count: number;
  exclusion_count: number;
  current_items: AdvanceAddManagementItem[];
  exclusion_items: AdvanceAddExclusionItem[];
}

export interface CalculationDetail extends CalculationResult {
  user_feedback?: string | null;
  feedback_at?: string | null;
  lx_available_days?: number | null;
  lx_stockout_date?: string | null;
  lx_estimated_daily_sales?: number | null;
  logic_version?: number | null;
  input_snapshot?: Record<string, any> | null;
  steps: CalculationStep[];
  /** 当日 AI 评估；无记录时 status=none */
  ai_evaluation: Record<string, any>;
  /** 独立的老品季节性提前加订栏目；未触发时为空 */
  old_product_advance_add: OldProductAdvanceAddResult | null;
  history: HistoryItem[];
  available_dates: string[];
  latest_calc_date: string;
  is_latest: boolean;
}

export interface CostChannel {
  label: string;
  freight_fee: number;
  freight_fee_usd: number | null;
  mc?: number | null;
  packing_card?: number | null;
  sorting_fee?: number | null;
  referral_fee?: number | null;
  inbound_fee?: number | null;
  storage_fee?: number | null;
  ad_fee?: number | null;
  return_loss?: number | null;
  over_threshold_loss?: number | null;
  misc_fee?: number | null;
  profit: number | null;
  margin: number | null;
  profitable: boolean;
}

export interface CostTable {
  asin?: string;
  product_name?: string;
  price: number;
  is_peak: boolean;
  unit_cost: number;
  exchange_rate?: number;
  dims_cm?: number[];
  freight_basis?: "weight" | "missing_weight";
  actual_weight_kg?: number;
  display_weight_kg?: number;
  display_weight_source?: string | null;
  display_weight_label?: string | null;
  volume_weight_kg?: number;
  weight_kg?: number;
  chargeable_weight_kg?: number;
  chargeable_weight_source?: string | null;
  chargeable_weight_label?: string | null;
  data_complete?: boolean;
  missing_reason?: string | null;
  storage_volume_cf?: number;
  storage_rate_usd_per_cf?: number;
  storage_fee?: number;
  storage_fee_basis?: "override" | "volume" | "fallback";
  is_storage_peak?: boolean;
  cost_price_cny?: number | null;
  fba_fee: number;
  referral_fee: number;
  channels: Record<string, CostChannel>;
  profitable_modes: string[];
  all_profitable: boolean;
  conclusion_ok: boolean;
  conclusion: string;
}

export interface RiskItem {
  asin: string;
  product_level: string | null;
  purchase_level: string | null;
  inventory_days?: number;
  replenishment_cycle?: number;
  profit_rate?: number;
  reason: string;
}

export interface RiskReport {
  date: string;
  stockout: RiskItem[];
  overstock: RiskItem[];
  profit: RiskItem[];
}

export interface OverviewItem {
  asin: string;
  product_name: string;
  operator: string | null;
  primary_operator: string | null;
  product_level: string | null;
  life_cycle: string | null;
  product_stage: string | null;
  product_type: string | null;
  calc_date: string | null;
  purchase_score: number | null;
  base_score?: number | null;
  purchase_level: string | null;
  suggested_qty: number | null;
  inventory_days: number | null;
  replenishment_cycle: number | null;
  available_stock: number | null;
  urgency_score: number | null;
  purchase_trigger: string | null;
  user_feedback: string | null;
  feedback_at: string | null;
  // 结果采纳（运营确认该日/该ASIN 分析正确，用于准确率统计）
  adopted?: boolean | null;
  adopted_at?: string | null;
  adopted_by?: string | null;
  adopted_confidence?: number | null;
  advance_add_decision?: "purchase" | "observe" | "data_missing" | "blocked" | null;
  advance_add_label?: string | null;
  advance_add_listing_date?: string | null;
  advance_add_days_until_listing?: number | null;
  advance_add_final_qty?: number | null;
}

export interface OverviewResponse {
  total: number;
  items: OverviewItem[];
}

export interface InventoryHealthItem {
  asin: string;
  product_name: string;
  operator: string | null;
  primary_operator: string | null;
  product_level: string | null;
  life_cycle: string | null;
  product_type: string | null;
  calc_date: string | null;
  forecast_total: number | null;
  available_stock: number | null;
  inventory_days: number | null;
  replenishment_cycle: number | null;
  urgency_score: number | null;
  urgency_level: string | null;
  purchase_trigger: string | null;
  suggested_qty: number | null;
  batch_plan: string | null;
  purchase_score: number | null;
  base_score?: number | null;
  purchase_level: string | null;
  score_detail: string | null;
}

export interface InventoryHealthResponse {
  total: number;
  items: InventoryHealthItem[];
  thresholds: { danger: number; low: number; healthy: number };
}

export interface Operator {
  id: number;
  name: string;
  role: string | null;
  status: boolean;
  feishu_user_id: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface AiEvaluationResult {
  status: string;
  asin: string;
  conclusion?: string | null;
  suggested_qty?: number | null;
  reason?: string | null;
  risks?: string[];
  confidence?: string | null;
  error?: string | null;
  model?: string | null;
}

export interface ConfigParamItem {
  key: string;
  value: string | number;
  default: string | number;
  description: string;
  type: string;
  is_override: boolean;
}

const CONFIG_OPERATOR_KEY = "auto_replenishment.config_operator";

/** 参数修改人保存在本机，后续所有参数保存请求都写入审计。 */
export function getConfigOperator(): string {
  if (typeof window === "undefined") return "";
  return (window.localStorage.getItem(CONFIG_OPERATOR_KEY) || "").trim();
}

export function setConfigOperator(name: string): void {
  if (typeof window === "undefined") return;
  const value = name.trim();
  if (value) window.localStorage.setItem(CONFIG_OPERATOR_KEY, value);
  else window.localStorage.removeItem(CONFIG_OPERATOR_KEY);
}

function requireConfigOperator(): string {
  let operator = getConfigOperator();
  if (!operator && typeof window !== "undefined") {
    operator = (window.prompt("首次修改参数，请填写本次操作人姓名：") || "").trim();
    if (operator) setConfigOperator(operator);
  }
  if (!operator) throw new Error("必须填写参数修改人");
  return operator;
}

export interface AnalysisItem {
  asin: string;
  name: string;
  life_cycle: string | null;
  product_type: string | null;
  festival: string | null;
  price: string | number | null;
  cost_price?: number | null;
  cost_price_cny?: number | null;
  seven_spend?: number | null;
  thirty_spend?: number | null;
  ad_spend_ratio?: number | null;
  acos_30d?: number | null;
  profit_rate?: number | null;
  est_profit_rate?: number | null;
  cost_table?: CostTable | null;
  box_qty: number | null;
  calc_date: string | null;
  score: number | null;
  calc_level: string | null;
  suggested_qty: number | null;
  inv_days: number | null;
  replenish_cycle: number | null;
  trigger: string | null;
  vol30: number | null;
  yesterday_vol: number | null;
  avail: number | null;
}

export interface AnalysisSummary {
  level: string;
  snapshot_date: string | null;
  inventory_date: string | null;
  total: number;
  overview: {
    vol30_total: number;
    vol30_avg: number;
    scored_count: number;
    avg_score: number | null;
    stockout_risk: number;
    days0: number;
    overstock: number;
  };
  distributions: {
    life_cycle: Record<string, number>;
    product_type: Record<string, number>;
    festival: Record<string, number>;
    calc_level: Record<string, number>;
  };
  top_sales: AnalysisItem[];
  risks: { stockout: AnalysisItem[]; overstock: AnalysisItem[] };
  items: AnalysisItem[];
}

function toQuery(params?: Record<string, string | number | boolean | string[] | undefined | null>): string {
  if (!params) return "";
  const qs = Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== null && v !== "" && !(Array.isArray(v) && v.length === 0))
    // 多值筛选（级别/负责人/等级/生命周期/精确 ASIN 列表）用逗号连接，后端按同一口径切分
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(Array.isArray(v) ? v.join(",") : String(v))}`)
    .join("&");
  return qs ? `?${qs}` : "";
}

async function fetchJSON<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  const res = await fetch(path, {
    ...init,
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      ...csrfHeaders(method),
      ...init?.headers,
    },
  });
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/api/auth/")) {
      redirectToPortalLogin();
    }
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      message = body.detail || message;
    } catch {
      /* 忽略非 JSON 错误体 */
    }
    throw new Error(message);
  }
  return res.json();
}

async function fetchForm<T>(path: string, file: File): Promise<T> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch(path, {
    method: "POST",
    body: fd,
    credentials: "same-origin",
    headers: csrfHeaders("POST"),
  });
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/api/auth/")) {
      redirectToPortalLogin();
    }
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      message = body.detail || message;
    } catch {
      /* ignore */
    }
    throw new Error(message);
  }
  return res.json();
}

/** 下载后端生成的文件（CSV/TXT），触发浏览器保存 */
async function downloadFile(
  path: string,
  filename: string,
  params?: Record<string, string | number | boolean | string[] | undefined | null>
): Promise<void> {
  const res = await fetch(`${path}${toQuery(params)}`, { credentials: "same-origin" });
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/api/auth/")) {
      redirectToPortalLogin();
    }
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      message = body.detail || message;
    } catch {
      /* ignore */
    }
    throw new Error(message);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export const api = {
  health: () => fetchJSON<HealthStatus>("/health"),
  appInfo: () => fetchJSON<AppInfo>("/api/v1/app-info"),
  notifications: {
    list: (limit = 100) =>
      fetchJSON<NotificationPage>(`/api/v1/notifications${toQuery({ limit })}`),
    upsert: (payload: {
      id: string;
      title: string;
      description?: string;
      type?: NotificationType;
      createdAt?: number;
      href?: string;
    }) => fetchJSON<{ item: AppNotification }>("/api/v1/notifications/upsert", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
    setRead: (id: string, read: boolean) =>
      fetchJSON<{ ok: boolean }>(`/api/v1/notifications/${encodeURIComponent(id)}/read`, {
        method: "POST",
        body: JSON.stringify({ read }),
      }),
    acknowledge: (id: string) =>
      fetchJSON<{ ok: boolean }>(`/api/v1/notifications/${encodeURIComponent(id)}/acknowledge`, {
        method: "POST",
        body: "{}",
      }),
    readAll: () =>
      fetchJSON<{ ok: boolean; updated: number }>("/api/v1/notifications/read-all", {
        method: "POST",
        body: "{}",
      }),
    clearRead: () =>
      fetchJSON<{ ok: boolean; deleted: number }>("/api/v1/notifications/read", {
        method: "DELETE",
      }),
  },
  permissions: {
    catalog: () => fetchJSON<PermissionCatalog>("/api/v1/permissions/catalog"),
    syncFromPortal: () =>
      fetchJSON<PortalAccountSyncResult>("/api/v1/permissions/sync-portal", {
        method: "POST",
      }),
    templates: () => fetchJSON<{ items: PermissionTemplate[] }>("/api/v1/permissions/templates"),
    saveTemplate: (level: string, permissions: string[]) =>
      fetchJSON<PermissionTemplate>(`/api/v1/permissions/templates/${level}`, {
        method: "PUT",
        body: JSON.stringify({ permissions }),
      }),
    accounts: () => fetchJSON<{ items: ManagedAccount[] }>("/api/v1/permissions/accounts"),
    visitors: () => fetchJSON<{ items: ManagedAccount[] }>("/api/v1/permissions/visitors"),
    denied: () => fetchJSON<{ items: ManagedAccount[] }>("/api/v1/permissions/denied"),
    saveAccount: (portalUserId: number, payload: { permissions: string[] }) =>
      fetchJSON<ManagedAccount>(`/api/v1/permissions/accounts/${portalUserId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      }),
  },
  products: {
    list: (params?: { skip?: number; limit?: number; keyword?: string; asins?: string[] | string; status?: boolean; life_cycle?: string; product_level?: string; category?: string; product_type?: string; operator?: string; filters?: string; plan_id?: number }) =>
      fetchJSON<ProductPage>(`/api/v1/products${toQuery({ limit: 50, ...params })}`),
    get: (asin: string) => fetchJSON<Product>(`/api/v1/products/${asin}`),
    festivalCandidates: (asin: string) =>
      fetchJSON<ProductFestivalCandidate[]>(`/api/v1/products/${asin}/festival-candidates`),
    update: (asin: string, data: Partial<Pick<Product, "operator" | "acos_30d">>) =>
      fetchJSON<Product>(`/api/v1/products/${asin}`, { method: "PUT", body: JSON.stringify(data) }),
    uploadAsins: (file: File) => fetchForm<AsinCompareResult>("/api/v1/products/upload-asins", file),
    compareAsins: (asins: string[]) =>
      fetchJSON<AsinCompareResult>("/api/v1/products/compare-asins", { method: "POST", body: JSON.stringify({ asins }) }),
    lifecycleStats: (planId?: number | null) =>
      fetchJSON<LifecycleStats>(`/api/v1/products/stats/lifecycle${toQuery({ plan_id: planId ?? undefined })}`),
    asinList: (params?: { tab?: AsinListTab; keyword?: string; skip?: number; limit?: number }) =>
      fetchJSON<AsinListPage>(`/api/v1/products/asin-list${toQuery({ limit: 50, ...params })}`),
    asinListAction: (action: "exclude" | "keep" | "remove_exclude" | "remove_keep", asins: string[]) =>
      fetchJSON<AsinListActionResult>("/api/v1/products/asin-lists/action", {
        method: "POST",
        body: JSON.stringify({ action, asins }),
      }),
    /** 直连下载（旧路径，后端仍保留；页面已改为「导出中心」工单，见 api.exportCenter） */
    exportAsins: (params?: {
      keyword?: string;
      asins?: string[] | string;
      status?: boolean;
      life_cycle?: string;
      product_level?: string;
      category?: string;
      product_type?: string;
      operator?: string;
      filters?: string;
      plan_id?: number;
      fields?: string[];
    }) => {
      const { fields, ...rest } = params ?? {};
      return downloadFile("/api/v1/products/export-asins", `asins_${new Date().toISOString().slice(0, 10)}.csv`, {
        ...rest,
        fields: fields && fields.length ? fields.join(",") : undefined,
      });
    },
    exportExcludeAsins: () =>
      downloadFile("/api/v1/products/export-exclude-asins", `exclude_asins_${new Date().toISOString().slice(0, 10)}.txt`),
    excludeAsins: (file: File, triggerSync = true) =>
      fetchForm<ExcludeAsinsResult>(`/api/v1/products/exclude-asins${triggerSync ? "?trigger_sync=true" : "?trigger_sync=false"}`, file),
    keepAsins: (file: File, triggerSync = true) =>
      fetchForm<KeepAsinsResult>(`/api/v1/products/keep-asins${triggerSync ? "?trigger_sync=true" : "?trigger_sync=false"}`, file),
    cost: {
      list: (params?: {
        skip?: number;
        limit?: number;
        keyword?: string;
        asins?: string[] | string;
        status?: boolean;
        life_cycle?: string;
        product_level?: string;
        category?: string;
        product_type?: string;
        operator?: string;
        filters?: string;
      }) => fetchJSON<CostManagementPage>(`/api/v1/products/cost/list${toQuery({ limit: 50, ...params })}`),
      get: (asin: string) => fetchJSON<{ asin: string; overrides: ProductCostOverride; table: CostTable }>(`/api/v1/products/${asin}/cost`),
      update: (asin: string, data: ProductCostOverride) =>
        fetchJSON<{ asin: string; message: string; overrides: ProductCostOverride }>(`/api/v1/products/${asin}/cost`, {
          method: "PUT",
          body: JSON.stringify(data),
        }),
      import: (file: File) => fetchForm<CostImportResult>("/api/v1/products/cost/import", file),
      importTask: (file: File) =>
        fetchForm<CostImportTaskResult>("/api/v1/products/cost/import-task", file),
    },
  },
  plans: {
    options: () => fetchJSON<PlanOptions>("/api/v1/plans/options"),
    asinCandidates: (payload: PlanAsinCandidatePayload) =>
      fetchJSON<{ total: number; skip: number; limit: number; items: PlanAsinCandidate[] }>(
        "/api/v1/plans/asin-candidates",
        { method: "POST", body: JSON.stringify(payload) },
      ),
    list: () => fetchJSON<{ items: AnalysisPlan[]; total: number }>("/api/v1/plans"),
    get: (id: number) => fetchJSON<AnalysisPlan>(`/api/v1/plans/${id}`),
    create: (payload: AnalysisPlanPayload) =>
      fetchJSON<AnalysisPlan>("/api/v1/plans", { method: "POST", body: JSON.stringify(payload) }),
    update: (id: number, payload: AnalysisPlanPayload) =>
      fetchJSON<AnalysisPlan>(`/api/v1/plans/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
    remove: (id: number) =>
      fetchJSON<{ message: string }>(`/api/v1/plans/${id}`, { method: "DELETE" }),
    estimate: (id: number) =>
      fetchJSON<{ plan_id: number; plan_name: string; asin_count: number; estimated_seconds: number; estimated_minutes: number; asins: string[] }>(
        `/api/v1/plans/${id}/estimate`,
      ),
    createTask: (id: number, payload: {
      mode: "immediate" | "scheduled";
      run_at?: string;
      operator?: string;
      with_daily_report?: boolean;
      with_board_image?: boolean;
    }) => fetchJSON<{ message: string; job_id: string; status: string; asin_count: number }>(
      `/api/v1/plans/${id}/tasks`,
      { method: "POST", body: JSON.stringify(payload) },
    ),
    reports: (id: number) =>
      fetchJSON<{ items: AnalysisPlanReport[] }>(`/api/v1/plans/${id}/reports`),
    latestReport: (id: number) =>
      fetchJSON<{ report: AnalysisPlanReport | null }>(`/api/v1/plans/${id}/reports/latest`),
    report: (id: number, reportDate: string) =>
      fetchJSON<AnalysisPlanReport>(`/api/v1/plans/${id}/reports/${reportDate}`),
    adoptReport: (id: number, reportDate: string, payload: { adopted: boolean; operator?: string; note?: string }) =>
      fetchJSON<AnalysisPlanReport>(`/api/v1/plans/${id}/reports/${reportDate}/adopt`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  },
  exportCenter: {
    /** 提交导出工单：立即返回工单号，文件后台生成，完成后在导出中心下载 */
    create: (payload: {
      source: ExportSource;
      params?: Record<string, unknown>;
      fields?: string[];
      summary?: string;
      source_path?: string;
    }) => fetchJSON<ExportJob>("/api/v1/export-center/jobs", { method: "POST", body: JSON.stringify(payload) }),
    list: (limit = 100) => fetchJSON<{ items: ExportJob[] }>(`/api/v1/export-center/jobs${toQuery({ limit })}`),
    get: (jobId: string) => fetchJSON<ExportJob>(`/api/v1/export-center/jobs/${jobId}`),
    remove: (jobId: string) =>
      fetchJSON<{ message: string; job_id: string }>(`/api/v1/export-center/jobs/${jobId}`, { method: "DELETE" }),
    download: (jobId: string, filename: string) =>
      downloadFile(`/api/v1/export-center/jobs/${jobId}/download`, filename),
  },
  operators: {
    list: (params?: { keyword?: string; status?: boolean; skip?: number; limit?: number }) =>
      fetchJSON<Operator[]>(`/api/v1/operators${toQuery({ limit: 200, ...params })}`),
    distinctNames: () => fetchJSON<{ names: string[] }>("/api/v1/operators/distinct-names"),
    sync: () => fetchJSON<{ message: string; total: number; created: number; enabled: number }>("/api/v1/operators/sync", { method: "POST" }),
    create: (data: { name: string; role?: string; feishu_user_id?: string; status?: boolean; notes?: string }) =>
      fetchJSON<Operator>("/api/v1/operators/", { method: "POST", body: JSON.stringify(data) }),
    update: (id: number, data: Partial<{ name: string; role: string; feishu_user_id: string; status: boolean; notes: string }>) =>
      fetchJSON<Operator>(`/api/v1/operators/${id}`, { method: "PUT", body: JSON.stringify(data) }),
    remove: (id: number) => fetchJSON<{ message: string }>(`/api/v1/operators/${id}`, { method: "DELETE" }),
  },
  sales: {
    list: (asin: string, start?: string, end?: string) =>
      fetchJSON<SalesData[]>(`/api/v1/sales/${asin}${toQuery({ start_date: start, end_date: end })}`),
  },
  calculation: {
    results: (params?: { asin?: string; purchase_level?: string; skip?: number; limit?: number }) =>
      fetchJSON<CalculationResult[]>(`/api/v1/calculation/results${toQuery(params)}`),
    latest: (asin: string) => fetchJSON<CalculationResult>(`/api/v1/calculation/results/${asin}/latest`),
    detail: (asin: string, calcDate?: string) =>
      fetchJSON<CalculationDetail>(
        `/api/v1/calculation/results/${asin}/detail${toQuery({ calc_date: calcDate })}`
      ),
    latestSteps: (asin: string) =>
      fetchJSON<{ calculation_id: number; asin: string; steps: unknown[] }>(
        `/api/v1/calculation/results/${asin}/latest/steps`
      ),
    advanceAdd: (asin: string) =>
      fetchJSON<{ asin: string; data: OldProductAdvanceAddResult | null }>(
        `/api/v1/calculation/results/${asin}/advance-add`
      ),
    refreshAdvanceAdd: (asin: string) =>
      fetchJSON<{ asin: string; status: string; data: OldProductAdvanceAddResult | null }>(
        `/api/v1/calculation/results/${asin}/advance-add/refresh`,
        { method: "POST" }
      ),
    /** 立即分析：不拉取外部数据，直接基于当前数据库数据计算 */
    analyze: (asin: string) =>
      fetchJSON<{ message: string; job_id: string; status: string }>(
        `/api/v1/calculation/analyze/${asin}`,
        { method: "POST" }
      ),
    advanceAddResults: (params?: {
      analysis_date?: string;
      decision?: string[];
      keyword?: string;
      festival?: string;
      product_level?: string;
      operator?: string;
      skip?: number;
      limit?: number;
    }) =>
      fetchJSON<{
        analysis_date: string;
        summary: { total: number; purchase: number; observe: number; data_missing: number; blocked: number };
        total: number;
        items: Array<OldProductAdvanceAddResult & {
          product_level: string | null;
          primary_operator: string | null;
          operator: string | null;
          category: string | null;
          is_excluded: boolean;
        }>;
      }>(`/api/v1/calculation/advance-add/results${toQuery(params ?? {})}`),
    advanceAddManagement: (analysisDate?: string) =>
      fetchJSON<AdvanceAddManagement>(
        `/api/v1/calculation/advance-add/management${toQuery({ analysis_date: analysisDate })}`
      ),
    addAdvanceAddExclusions: (asins: string[]) =>
      fetchJSON<{
        message: string;
        added: string[];
        skipped: string[];
        total_submitted: number;
      }>("/api/v1/calculation/advance-add/exclusions", {
        method: "POST",
        body: JSON.stringify({ asins }),
      }),
    removeAdvanceAddExclusion: (asin: string) =>
      fetchJSON<{ message: string; asin: string }>(
        `/api/v1/calculation/advance-add/exclusions/${encodeURIComponent(asin)}`,
        { method: "DELETE" },
      ),
    /** 同步并分析：先重拉销量、库存、待到货和采购明细，再计算 */
    trigger: (asin: string) =>
      fetchJSON<{ message: string; job_id: string; status: string }>(
        `/api/v1/calculation/trigger/${asin}`,
        { method: "POST" }
      ),
    notify: (asin: string) =>
      fetchJSON<{ message: string; notify: { sent: boolean; reason?: string; operator?: string }; calc_date?: string }>(
        `/api/v1/calculation/trigger/${asin}/notify`,
        { method: "POST" }
      ),
    triggerBatch: () =>
      fetchJSON<{ message: string; job_id: string; status: string }>("/api/v1/calculation/trigger/batch", { method: "POST" }),
    dueStats: () => fetchJSON<DueStats>("/api/v1/calculation/due-stats"),
    triggerDue: () =>
      fetchJSON<{ message: string; job_id: string; status: string }>("/api/v1/calculation/trigger/due", { method: "POST" }),
    /** 一键刷新数据：基础数据刷新（新老品/等级/节日/生命周期），不抓外部数据 */
    refreshFoundation: (force = false) =>
      fetchJSON<{ message: string; job_id: string; status: string }>(
        `/api/v1/calculation/refresh-foundation${force ? "?force=true" : ""}`, { method: "POST" }),
    /** 一键全量分析并发送日报：全量计算（忽略等级频率）→ 生成并推送日报 */
    fullAnalysisReport: (opts?: { withReport?: boolean; withImage?: boolean; force?: boolean }) =>
      fetchJSON<{ message: string; job_id: string; status: string }>(
        `/api/v1/calculation/full-analysis-report${toQuery({
          with_report: opts?.withReport ?? true,
          with_image: opts?.withImage ?? true,
          ...(opts?.force ? { force: true } : {}),
        })}`,
        { method: "POST" },
      ),
    nextCalculation: () => fetchJSON<NextCalculation>("/api/v1/calculation/next-calculation"),
    triggerLevel: (level: string) =>
      fetchJSON<{ message: string; job_id: string; status: string }>(`/api/v1/calculation/trigger/level/${level}`, { method: "POST" }),
    getJob: (jobId: string) => fetchJSON<CalcJob>(`/api/v1/calculation/jobs/${jobId}`),
    /** 结果总表：多值筛选（级别/负责人/等级/生命周期/精确 ASIN 列表）项内 OR、项间 AND */
    overview: (params?: {
      keyword?: string;
      asins?: string[] | string;
      operator?: string[] | string;
      product_level?: string[] | string;
      life_cycle?: string[] | string;
      purchase_level?: string[] | string;
      calc_date?: string;
      calc_date_from?: string;
      calc_date_to?: string;
      plan_id?: number;
      skip?: number;
      limit?: number;
    }) =>
      fetchJSON<OverviewResponse>(`/api/v1/calculation/results/overview${toQuery({ limit: 200, ...params })}`),
    /** 直连下载（旧路径，后端仍保留；页面已改为「导出中心」工单，见 api.exportCenter） */
    exportResults: (params?: {
      keyword?: string;
      asins?: string[] | string;
      operator?: string[] | string;
      product_level?: string[] | string;
      life_cycle?: string[] | string;
      purchase_level?: string[] | string;
      calc_date?: string;
      calc_date_from?: string;
      calc_date_to?: string;
      plan_id?: number;
      fields?: string[];
    }) => {
      const { fields, ...rest } = params ?? {};
      return downloadFile("/api/v1/calculation/results/export", `calc_results_${new Date().toISOString().slice(0, 10)}.csv`, {
        ...rest,
        fields: fields && fields.length ? fields.join(",") : undefined,
      });
    },
    inventoryHealth: (params?: {
      keyword?: string;
      operator?: string;
      urgency?: string;
      purchase_level?: string;
      skip?: number;
      limit?: number;
    }) => fetchJSON<InventoryHealthResponse>(`/api/v1/calculation/inventory-health${toQuery({ limit: 200, ...params })}`),
    history: (asin: string) => fetchJSON<HistoryItem[]>(`/api/v1/calculation/results/${asin}/history`),
    feedback: (payload: { asin: string; calc_date?: string; feedback: string; operator?: string }) =>
      fetchJSON<{ asin: string; calc_date: string; user_feedback: string; feedback_at: string }>(
        "/api/v1/calculation/results/feedback",
        { method: "POST", body: JSON.stringify(payload) }
      ),
    adopt: (payload: { asin: string; calc_date?: string; operator?: string; adopted?: boolean; confidence?: number }) =>
      fetchJSON<{ asin: string; calc_date: string; adopted: boolean; adopted_at: string | null; adopted_by: string | null; adopted_confidence: number | null }>(
        "/api/v1/calculation/results/adopt",
        { method: "POST", body: JSON.stringify(payload) }
      ),
    risks: (planId?: number | null) =>
      fetchJSON<RiskReport>(`/api/v1/calculation/risks${toQuery({ plan_id: planId ?? undefined })}`),
    // Phase 0 / G-06：运行事实可解释（"今天为什么只算了 N 个"）
    runSummary: (calcDate?: string) =>
      fetchJSON<CalculationRunSummary>(`/api/v1/calculation/run-summary${calcDate ? `?calc_date=${calcDate}` : ""}`),
    skipLogs: (calcDate?: string) =>
      fetchJSON<{ calc_date: string; count: number; items: CalculationSkipLog[] }>(
        `/api/v1/calculation/skip-logs${calcDate ? `?calc_date=${calcDate}` : ""}`
      ),
    costTable: (asin: string, price?: number) =>
      fetchJSON<CostTable>(`/api/v1/calculation/cost-table/${asin}${price != null ? `?price=${price}` : ""}`),
    dailyReport: (includeResults = true, planId?: number | null) =>
      fetchJSON<DailyReport>(`/api/v1/calculation/daily-report${toQuery({
        include_results: includeResults,
        plan_id: planId ?? undefined,
      })}`),
      dailyReportSummary: (planId?: number | null) =>
        fetchJSON<DailyReport>(`/api/v1/calculation/daily-report/summary${toQuery({
          plan_id: planId ?? undefined,
        })}`),
      dailyReportResults: (params?: {
        page?: number;
        page_size?: number;
        plan_id?: number | null;
        levels?: string;
        lifecycles?: string;
      }) =>
        fetchJSON<DailyReportResultsPage>(
          `/api/v1/calculation/daily-report/results${toQuery({
            page: params?.page ?? 1,
            page_size: params?.page_size ?? 50,
            plan_id: params?.plan_id ?? undefined,
            levels: params?.levels,
            lifecycles: params?.lifecycles,
          })}`
        ),
    pushReport: () =>
      fetchJSON<{ message: string; summary: { total_asins: number; immediate_count: number; observe_count: number; pause_count: number } }>(
        "/api/v1/calculation/daily-report/push",
        { method: "POST" }
      ),
    taskHallMulti: (params: { levels: string; lifecycles?: string; with_report?: boolean; with_image?: boolean }) =>
      fetchJSON<{ message: string; job_id: string; status: string }>(
        `/api/v1/calculation/task-hall/multi${toQuery(params)}`,
        { method: "POST" }
      ),
    taskHallMultiLatest: () =>
      fetchJSON<{ job: TaskHallMultiJob | null }>("/api/v1/calculation/task-hall/multi/latest"),
    taskHallJobs: (limit = 200) =>
      fetchJSON<{ items: TaskHallJob[] }>(`/api/v1/calculation/task-hall/jobs${toQuery({ limit })}`),
    taskHallSingleList: () =>
      fetchJSON<{ tasks: TaskHallSingleTask[] }>("/api/v1/calculation/task-hall/single"),
    taskHallSingleCreate: (params: { asin: string; operator?: string; run_at?: string }) =>
      fetchJSON<{ message: string; task: TaskHallSingleTask }>(
        `/api/v1/calculation/task-hall/single${toQuery(params)}`,
        { method: "POST" }
      ),
    taskHallSingleCancel: (id: string) =>
      fetchJSON<{ message: string }>(`/api/v1/calculation/task-hall/single/${id}`, { method: "DELETE" }),
  },
  audit: {
    visitors: (params: Record<string, string | number | boolean | undefined>) =>
      fetchJSON<AuditListResponse<AuditVisitorItem>>(`/api/v1/audit/visitors${toQuery(params)}`),
    visitorIps: (params: Record<string, string | number | undefined>) =>
      fetchJSON<AuditVisitorIpResponse>(`/api/v1/audit/visitor-ips${toQuery(params)}`),
    operations: (params: Record<string, string | number | undefined>) =>
      fetchJSON<AuditListResponse<AuditOperationItem>>(`/api/v1/audit/operations${toQuery(params)}`),
    xiaohuiUsage: (params: Record<string, string | number | boolean | undefined>) =>
      fetchJSON<AuditListResponse<XiaohuiUsageItem>>(
        `/api/v1/audit/xiaohui-usage/events${toQuery(params)}`
      ),
    summary: (params: Record<string, string | number | undefined>) =>
      fetchJSON<AuditSummary>(`/api/v1/audit/summary${toQuery(params)}`),
    pageView: (path: string) =>
      fetchJSON<{ ok: boolean }>("/api/v1/audit/page-view", {
        method: "POST", body: JSON.stringify({ path }),
      }),
  },
  festivalCalendar: {
    list: (year?: number) =>
      fetchJSON<FestivalCalendar[]>(`/api/v1/festival-calendar${toQuery({ limit: 200, year })}`),
    years: (centerYear?: number) =>
      fetchJSON<FestivalCalendarYears>(
        `/api/v1/festival-calendar/years${toQuery({ center_year: centerYear })}`
      ),
    create: (data: FestivalCalendarPayload) =>
      fetchJSON<FestivalCalendar>("/api/v1/festival-calendar", { method: "POST", body: JSON.stringify(data) }),
    update: (id: number, data: Partial<FestivalCalendarPayload>) =>
      fetchJSON<FestivalCalendar>(`/api/v1/festival-calendar/${id}`, { method: "PUT", body: JSON.stringify(data) }),
    remove: (id: number) => fetchJSON<{ deleted: number; deleted_rows: number }>(`/api/v1/festival-calendar/${id}`, { method: "DELETE" }),
    validateImportFile: (file: File, year?: number) =>
      fetchForm<FestivalCalendarImportValidation>(
        `/api/v1/festival-calendar/import/validate${toQuery({ year })}`,
        file
      ),
    importFile: (
      file: File,
      year?: number,
      confirmSeriesRename = false,
      confirmEmptySeriesKey = false
    ) =>
      fetchForm<FestivalCalendarImportResult>(
        `/api/v1/festival-calendar/import${toQuery({
          year,
          confirm_series_rename: confirmSeriesRename || undefined,
          confirm_empty_series_key: confirmEmptySeriesKey || undefined,
        })}`,
        file
      ),
    downloadTemplate: () => downloadFile("/api/v1/festival-calendar/template", "festival_lifecycle_template.xlsx"),
    exportYear: (year: number) =>
      downloadFile(
        `/api/v1/festival-calendar/export${toQuery({ year })}`,
        `festival_lifecycle_${year}.xlsx`
      ),
    applyLifecycle: (grades = "S,A") =>
      fetchJSON<LifecycleApplyResult>(`/api/v1/festival-calendar/apply-lifecycle?grades=${grades}`, { method: "POST" }),
    lifecycleDistribution: (grades = "S,A") =>
      fetchJSON<LifecycleDistribution>(`/api/v1/festival-calendar/lifecycle-distribution?grades=${grades}`),
  },
  categoryLeadtimes: {
    list: () => fetchJSON<CategoryLeadtime[]>("/api/v1/category-leadtimes?limit=200"),
    create: (data: Partial<Pick<CategoryLeadtime, "level1_category" | "level2_category" | "lead_time_min" | "lead_time_max" | "notes">>) =>
      fetchJSON<CategoryLeadtime>("/api/v1/category-leadtimes", { method: "POST", body: JSON.stringify(data) }),
    update: (id: number, data: Partial<Pick<CategoryLeadtime, "level1_category" | "level2_category" | "lead_time_min" | "lead_time_max" | "notes">>) =>
      fetchJSON<CategoryLeadtime>(`/api/v1/category-leadtimes/${id}`, { method: "PUT", body: JSON.stringify(data) }),
    remove: (id: number) => fetchJSON<{ message: string }>(`/api/v1/category-leadtimes/${id}`, { method: "DELETE" }),
  },
  semanticClassifications: {
    list: (params?: { skip?: number; limit?: number }) =>
      fetchJSON<SemanticClassificationPage>(`/api/v1/semantic-classifications${toQuery({ limit: 50, ...params })}`),
  },
  categorySemantics: {
    list: (params?: { skip?: number; limit?: number; only_lantern?: boolean; keyword?: string }) =>
      fetchJSON<CategorySemanticPage>(`/api/v1/category-semantics${toQuery({ limit: 100, ...params })}`),
  },
  dataSource: {
    list: (params?: { category?: string; q?: string; skip?: number; limit?: number }) =>
      fetchJSON<DataSourceDict[]>(`/api/v1/data-source${toQuery({ limit: 2000, ...params })}`),
    categories: () => fetchJSON<string[]>("/api/v1/data-source/categories"),
    scan: () => fetchJSON<DataSourceScanResult>("/api/v1/data-source/scan", { method: "POST" }),
    batchUpdate: (items: Array<Partial<DataSourceDict> & { id: number }>) =>
      fetchJSON<DataSourceDict[]>("/api/v1/data-source/batch", { method: "PUT", body: JSON.stringify(items) }),
    create: (data: Partial<DataSourceDict>) =>
      fetchJSON<DataSourceDict>("/api/v1/data-source", { method: "POST", body: JSON.stringify(data) }),
    remove: (id: number) => fetchJSON<{ message: string }>(`/api/v1/data-source/${id}`, { method: "DELETE" }),
  },
  syncLogs: {
    list: () => fetchJSON<SyncLog[]>("/api/v1/sync-logs?limit=50"),
    types: () => fetchJSON<SyncTypesResponse>("/api/v1/sync-logs/types"),
    updateSchedule: (syncKey: string, data: { interval_minutes?: number; enabled?: boolean; timeout_seconds?: number }) =>
      fetchJSON<SyncScheduleState>(`/api/v1/sync-logs/schedules/${syncKey}`, {
        method: "PUT",
        body: JSON.stringify(data),
      }),
    automation: () => fetchJSON<SyncAutomationState>("/api/v1/sync-logs/automation"),
    updateAutomation: (data: Partial<Pick<SyncAutomationState, "enabled" | "timed_window_enabled" | "window_start" | "window_end">>) =>
      fetchJSON<SyncAutomationState>("/api/v1/sync-logs/automation", {
        method: "PUT",
        body: JSON.stringify(data),
      }),
    startAutomation: (data?: { timed_window_enabled?: boolean; window_start?: string; window_end?: string }) =>
      fetchJSON<SyncAutomationState>("/api/v1/sync-logs/automation/start", {
        method: "POST",
        body: JSON.stringify(data || {}),
      }),
    stopAutomation: () =>
      fetchJSON<SyncAutomationState>("/api/v1/sync-logs/automation/stop", { method: "POST" }),
    refreshStatus: () =>
      fetchJSON<{ revision: number; last_refresh_at: string | null; last_status: string | null; pending_events: number }>(
        "/api/v1/sync-logs/refresh-status",
      ),
    concurrencyCheck: () =>
      fetchJSON<StationConcurrencyCheck>("/api/v1/sync-logs/concurrency-check", { method: "POST" }),
    resumeRiskControl: (profileKey: string) =>
      fetchJSON<{ profile_key: string; status: string; resumed_at: string }>(
        `/api/v1/sync-logs/risk-controls/${profileKey}/resume`,
        { method: "POST" },
      ),
    run: (syncType: string) =>
      fetchJSON<{ message: string; sync_type: string }>(`/api/v1/sync-logs/run?sync_type=${syncType}`, { method: "POST" }),
    // 一键全量同步：全部步骤进入并发调度（依赖/写入资源由后端约束）
    runAll: (force = false) =>
      fetchJSON<{ message: string; total: number }>(
        `/api/v1/sync-logs/run-all${force ? "?force=true" : ""}`, { method: "POST" }),
  },
  syncOverview: () => fetchJSON<SyncOverview>("/api/v1/sync-overview"),
  // Phase 1 / G-18：同步失败 / 产物为 0 / 新鲜度超阈值的告警清单
  ops: {
    alerts: () => fetchJSON<OpsAlertsResponse>("/api/v1/ops/alerts"),
    syncFreshness: () => fetchJSON<Record<string, unknown>>("/api/v1/ops/sync-freshness"),
    inventoryStatus: () => fetchJSON<InventorySyncStatus>("/api/v1/ops/inventory-status"),
  },
  ai: {
    evaluate: (asin: string) =>
      fetchJSON<AiEvaluationResult>(`/api/v1/ai/evaluate/${asin}`, { method: "POST" }),
    dailyReport: () =>
      fetchJSON<DailyReport>("/api/v1/ai/daily-report", { method: "POST" }),
    latest: (asin: string) =>
      fetchJSON<AiEvaluationResult & { status: string }>(`/api/v1/ai/latest/${asin}`),
  },
  config: {
    list: () => fetchJSON<ConfigParamItem[]>("/api/v1/config"),
    update: (key: string, value: string, expectedValue: string) =>
      fetchJSON<{ key: string; value: string | number }>(`/api/v1/config/${key}`, {
        method: "PUT",
        body: JSON.stringify({
          key,
          value,
          expected_value: expectedValue,
          operator: requireConfigOperator(),
        }),
      }),
  },
  analysis: {
    summary: (level: string) => fetchJSON<AnalysisSummary>(`/api/v1/analysis/summary?level=${level}`),
  },
};

/** 轮询后台计算任务直到完成 */
export async function pollJob(jobId: string, intervalMs = 2000, timeoutMs = 900000): Promise<CalcJob> {
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    const job = await api.calculation.getJob(jobId);
    if (job.status !== "running") return job;
    if (Date.now() > deadline) throw new Error("任务超时");
    await new Promise(r => setTimeout(r, intervalMs));
  }
}
