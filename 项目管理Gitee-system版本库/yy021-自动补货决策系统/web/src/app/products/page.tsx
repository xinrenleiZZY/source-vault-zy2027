"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type AnalysisPlan, type AsinCompareResult, type Product, type ProductPage } from "@/lib/api";
import DateRangeFilter from "@/components/DateRangeFilter";
import InventoryFreshnessBadge from "@/components/InventoryFreshnessBadge";
import CalcSearchBar from "@/components/CalcSearchBar";
import MultiSelectFilter from "@/components/MultiSelectFilter";
import ColumnFilterPopover from "@/components/ColumnFilterPopover";
import { ToastStack, useToasts } from "@/components/Toast";
import { watchExportJob } from "@/lib/export-jobs";
import HelpLink from "@/components/HelpLink";
import { EMPTY_FILTER_VALUE } from "@/lib/filters";
import { parseAsins } from "@/lib/asins";
import { IconColumns, IconDownload, IconRefresh } from "@/components/TableIcons";

// 等级徽标样式（S爆款→A→B→C→D）
const LEVEL_STYLE: Record<string, { bg: string; color: string }> = {
  S: { bg: "#fef3c7", color: "#92400e" },
  A: { bg: "#dbeafe", color: "#1e40af" },
  B: { bg: "#dcfce7", color: "#166534" },
  C: { bg: "#f1f5f9", color: "#334155" },
  D: { bg: "#f1f5f9", color: "#64748b" },
};

interface ColumnDef {
  key: keyof Product;
  label: string;
  defaultVisible: boolean;
  align?: "left" | "right" | "center";
}

const COLUMNS: ColumnDef[] = [
  { key: "asin", label: "ASIN", defaultVisible: true },
  { key: "product_name", label: "品名", defaultVisible: true },
  { key: "msku", label: "MSKU", defaultVisible: true },
  { key: "category", label: "分类", defaultVisible: true },
  { key: "brand", label: "品牌", defaultVisible: true },
  { key: "price", label: "售价", defaultVisible: true, align: "right" },
  { key: "thirty_volume", label: "30天销量", defaultVisible: true, align: "right" },
  { key: "average_thirty_volume", label: "30天日均", defaultVisible: true, align: "right" },
  { key: "afn_fulfillable_quantity", label: "FBA可售", defaultVisible: true, align: "right" },
  { key: "afn_inbound_shipped_quantity", label: "计划入库", defaultVisible: true, align: "right" },
  { key: "rank", label: "大类排名", defaultVisible: true, align: "right" },
  { key: "stars", label: "评分", defaultVisible: true, align: "right" },
  { key: "reviews_num", label: "评论数", defaultVisible: true, align: "right" },
  { key: "list_date", label: "上架日期", defaultVisible: true },
  { key: "primary_operator", label: "负责人", defaultVisible: true },
  { key: "operator", label: "全部负责人", defaultVisible: false },
  { key: "product_level", label: "等级", defaultVisible: true },
  { key: "life_cycle", label: "生命周期", defaultVisible: true },
  { key: "status", label: "状态", defaultVisible: true },
  // ── 身份标识 ──
  { key: "local_sku", label: "本地SKU", defaultVisible: false },
  { key: "fnsku", label: "FNSKU", defaultVisible: false },
  { key: "parent_asin", label: "父体ASIN", defaultVisible: false },
  { key: "product_relation_id", label: "款名/SPU", defaultVisible: false },
  { key: "amz_product_id", label: "亚马逊商品ID", defaultVisible: false },
  { key: "lx_id", label: "领星ID", defaultVisible: false, align: "right" },
  { key: "store_id", label: "店铺ID", defaultVisible: false, align: "right" },
  // ── 名称与描述 ──
  { key: "listing_title", label: "亚马逊标题", defaultVisible: false },
  { key: "local_name", label: "内部品名", defaultVisible: false },
  { key: "amz_product_type", label: "亚马逊产品类型", defaultVisible: false },
  { key: "model", label: "型号", defaultVisible: false },
  { key: "remark", label: "备注", defaultVisible: false },
  // ── 价格与费用 ──
  { key: "listing_price", label: "Listing价", defaultVisible: false, align: "right" },
  { key: "landed_price", label: "落地价", defaultVisible: false, align: "right" },
  { key: "regular_price", label: "日常价", defaultVisible: false, align: "right" },
  { key: "list_price", label: "目录价", defaultVisible: false, align: "right" },
  { key: "b2b_price", label: "B2B价", defaultVisible: false, align: "right" },
  { key: "fba_fee", label: "FBA费用", defaultVisible: false, align: "right" },
  { key: "referral_fee", label: "佣金", defaultVisible: false, align: "right" },
  { key: "shipping", label: "运费", defaultVisible: false, align: "right" },
  { key: "cost_price", label: "采购报价", defaultVisible: false, align: "right" },
  { key: "history_price", label: "历史价格", defaultVisible: false, align: "right" },
  // ── 销量与销售额 ──
  { key: "total_volume", label: "历史总销量", defaultVisible: false, align: "right" },
  { key: "yesterday_volume", label: "昨日销量", defaultVisible: false, align: "right" },
  { key: "seven_volume", label: "7天销量", defaultVisible: false, align: "right" },
  { key: "fourteen_volume", label: "14天销量", defaultVisible: false, align: "right" },
  { key: "average_seven_volume", label: "7天日均", defaultVisible: false, align: "right" },
  { key: "average_fourteen_volume", label: "14天日均", defaultVisible: false, align: "right" },
  { key: "yesterday_amount", label: "昨日销售额", defaultVisible: false, align: "right" },
  { key: "seven_amount", label: "7天销售额", defaultVisible: false, align: "right" },
  { key: "fourteen_amount", label: "14天销售额", defaultVisible: false, align: "right" },
  { key: "thirty_amount", label: "30天销售额", defaultVisible: false, align: "right" },
  // ── 广告花费 ──
  { key: "yesterday_spend", label: "昨日广告", defaultVisible: false, align: "right" },
  { key: "seven_spend", label: "7天广告", defaultVisible: false, align: "right" },
  { key: "fourteen_spend", label: "14天广告", defaultVisible: false, align: "right" },
  { key: "thirty_spend", label: "30天广告", defaultVisible: false, align: "right" },
  // ── 库存（FBA） ──
  { key: "afn_reserved_quantity", label: "FBA预留（总）", defaultVisible: false, align: "right" },
  { key: "reserved_fc_transfers", label: "待调仓", defaultVisible: false, align: "right" },
  { key: "reserved_fc_processing", label: "预留（买家订单占用）", defaultVisible: false, align: "right" },
  { key: "reserved_customerorders", label: "预留（仓内处理中预留）", defaultVisible: false, align: "right" },
  { key: "afn_unsellable_quantity", label: "不可售", defaultVisible: false, align: "right" },
  { key: "afn_inbound_working_quantity", label: "标发在途", defaultVisible: false, align: "right" },
  { key: "afn_inbound_receiving_quantity", label: "入库中", defaultVisible: false, align: "right" },
  // ── 排名与表现 ──
  { key: "seller_rank", label: "卖家排名", defaultVisible: false, align: "right" },
  { key: "category_rank", label: "类目排名", defaultVisible: false },
  { key: "small_rank", label: "小类排名", defaultVisible: false },
  { key: "seller_category", label: "卖家类目", defaultVisible: false },
  // ── 时间字段 ──
  { key: "open_date_time", label: "上架时间", defaultVisible: false },
  { key: "first_order_time", label: "首单时间", defaultVisible: false },
  { key: "on_sale_time", label: "开售时间", defaultVisible: false },
  { key: "create_time", label: "创建时间", defaultVisible: false },
  { key: "update_time", label: "更新时间", defaultVisible: false },
  // ── 分类与品牌 ──
  { key: "brand_name", label: "品牌名", defaultVisible: false },
  { key: "category_id", label: "分类ID", defaultVisible: false, align: "right" },
  // ── 店铺与运营 ──
  { key: "shop", label: "店铺", defaultVisible: false },
  { key: "marketplace", label: "站点", defaultVisible: false },
  { key: "seller_name", label: "卖家名称", defaultVisible: false },
  { key: "fulfillment_channel_type", label: "配送渠道", defaultVisible: false },
  { key: "status_text", label: "状态文本", defaultVisible: false },
  { key: "product_creator_realname", label: "创建人", defaultVisible: false },
  { key: "product_developer", label: "开发人", defaultVisible: false },
  // ── 标签与采购档案 ──
  { key: "tags", label: "标签", defaultVisible: true },
  { key: "supplier_name", label: "供应商", defaultVisible: false },
  { key: "lead_time", label: "工期(天)", defaultVisible: false, align: "right" },
  { key: "box_quantity", label: "单箱数量", defaultVisible: false, align: "right" },
  { key: "min_order_qty", label: "最低采购", defaultVisible: false, align: "right" },
  // ── 业务字段 ──
  { key: "product_type", label: "产品类型", defaultVisible: true },
  { key: "calc_frequency", label: "计算频率", defaultVisible: false },
  { key: "product_stage", label: "阶段", defaultVisible: false },
  { key: "festival", label: "节日", defaultVisible: true },
  { key: "analysis_mode", label: "分析模式", defaultVisible: false },
  { key: "active_festival", label: "当前节日", defaultVisible: true },
  { key: "cycle_resolution_status", label: "周期状态", defaultVisible: false },
  { key: "cycle_resolved_at", label: "周期解析时间", defaultVisible: false },
  { key: "classification_error", label: "分类异常", defaultVisible: false },
  { key: "cycle_resolution_error", label: "周期异常", defaultVisible: false },
  { key: "core_months", label: "核心月份", defaultVisible: false },
  { key: "profit_rate", label: "利润率", defaultVisible: false, align: "right" },
  { key: "cost_sea_profit", label: "海运利润$", defaultVisible: true, align: "right" },
  { key: "cost_sea_margin", label: "海运毛利率", defaultVisible: true, align: "right" },
  // ── ASIN 维度补充（最新计算 + 库存快照） ──
  { key: "calc_score", label: "最新评分", defaultVisible: false, align: "right" },
  { key: "calc_base_score", label: "原始分", defaultVisible: false, align: "right" },
  { key: "calc_level", label: "决策等级", defaultVisible: false },
  { key: "calc_qty", label: "建议量", defaultVisible: false, align: "right" },
  { key: "calc_inventory_days", label: "库存天数", defaultVisible: false, align: "right" },
  { key: "calc_cycle", label: "补货周期", defaultVisible: false, align: "right" },
  { key: "calc_trigger", label: "采购触发", defaultVisible: false },
  { key: "calc_date", label: "计算日期", defaultVisible: false },
  { key: "inv_snapshot_date", label: "库存快照日期", defaultVisible: false },
  { key: "inv_fba_available", label: "快照FBA可售", defaultVisible: false, align: "right" },
  { key: "inv_inbound", label: "快照在途", defaultVisible: false, align: "right" },
  { key: "inv_available_days", label: "领星可售天数", defaultVisible: false, align: "right" },
  { key: "inv_estimated_daily_sales", label: "预估日销", defaultVisible: false, align: "right" },
  { key: "created_at", label: "创建时间", defaultVisible: false },
  { key: "updated_at", label: "更新时间", defaultVisible: false },
];

const STORAGE_KEY = "products-column-visibility";
const PAGE_SIZES = [20, 30, 50, 100, 200];
const LEVELS = ["S", "A", "B", "C", "D"];
const LIFECYCLES = ["启动期", "增长期", "热卖期", "成熟期", "下降期"];
const TYPES = [
  "节日产品",
  "长期产品",
  "单节日+长期产品",
  "多节日+长期产品",
  "多节日分类异常",
  "未分类",
];

// ── 列筛选（筛选显隐） ──────────────────────────────
type FilterVal =
  | { op: "like"; value: string }
  | { op: "eq"; value: string }
  | { op: "in"; values: string[] }
  | { op: "range"; min?: string; max?: string };

const FILTER_STORAGE_KEY = "products-filter-visibility";
// ASIN 由顶部统一搜索处理，不再提供重复的列筛选。
const FILTERABLE_COLUMNS = COLUMNS.filter(c => c.key !== "asin");
// 下拉筛选的列（固定选项）
const FILTER_SELECT_FIELDS = ["product_level", "life_cycle", "product_type", "product_stage", "calc_level"];
const FILTER_OPTIONS: Record<string, { label: string; value: string }[]> = {
  product_level: [...LEVELS.map(l => ({ label: `${l} 级`, value: l })),
    { label: "未定级", value: EMPTY_FILTER_VALUE }],
  life_cycle: [...LIFECYCLES.map(l => ({ label: l, value: l })),
    { label: "未知", value: EMPTY_FILTER_VALUE }],
  product_type: TYPES.map(t => ({ label: t, value: t })),
  product_stage: ["新品", "老品"].map(v => ({ label: v, value: v })),
  // 决策等级与「计算结果」页级别筛选同一三档口径
  calc_level: ["立即采购", "观察", "暂停"].map(v => ({ label: v, value: v })),
};
// 数值范围筛选的列
const FILTER_NUMERIC_KEYS = new Set([
  "price", "listing_price", "landed_price", "regular_price", "list_price", "b2b_price",
  "fba_fee", "referral_fee", "shipping", "history_price",
  "yesterday_amount", "seven_amount", "fourteen_amount", "thirty_amount",
  "yesterday_spend", "seven_spend", "fourteen_spend", "thirty_spend",
  "cost_sea_profit", "cost_price", "cost_sea_margin", "profit_rate",
  "thirty_volume", "average_thirty_volume", "average_seven_volume", "average_fourteen_volume",
  "afn_fulfillable_quantity", "afn_reserved_quantity", "reserved_fc_transfers", "reserved_fc_processing",
  "reserved_customerorders", "afn_inbound_shipped_quantity", "afn_unsellable_quantity",
  "afn_inbound_working_quantity", "afn_inbound_receiving_quantity", "quantity",
  "rank", "seller_rank", "category_rank", "small_rank", "reviews_num", "stars",
  "total_volume", "yesterday_volume", "seven_volume", "fourteen_volume",
  "lx_id", "store_id", "category_id", "brand_id", "lead_time", "box_quantity", "min_order_qty",
  "calc_score", "calc_base_score", "calc_qty", "calc_inventory_days", "calc_cycle",
  "inv_fba_available", "inv_inbound", "inv_available_days", "inv_estimated_daily_sales",
]);
// 日期范围筛选的列
const FILTER_DATE_KEYS = new Set([
  "list_date", "open_date_time", "first_order_time", "on_sale_time", "create_time", "update_time",
  "calc_date", "inv_snapshot_date", "created_at", "updated_at",
]);
// 默认显示筛选按钮的列（原顶部快速筛选，保留同等能力）
const FILTER_DEFAULT_ON = ["calc_date", "product_level", "life_cycle", "product_type", "primary_operator", "status"];

function filterTypeOf(key: keyof Product): "select" | "range" | "date" | "text" {
  if (FILTER_SELECT_FIELDS.includes(key as string)) return "select";
  if (FILTER_NUMERIC_KEYS.has(key)) return "range";
  if (FILTER_DATE_KEYS.has(key)) return "date";
  return "text";
}

/**
 * 类目排名 / 小类排名取排名数值（与后端 _json_rank 同口径）：
 * 类目排名是单个对象 {"rank": N}；小类排名是数组，取最优（数值最小）的排名。
 */
function jsonRank(raw: unknown): number | null {
  if (raw === null || raw === undefined || raw === "") return null;
  let data: unknown = raw;
  if (typeof raw === "string") {
    try {
      data = JSON.parse(raw);
    } catch {
      return null;
    }
  }
  const rows = Array.isArray(data) ? data : [data];
  const ranks = rows
    .map(r => (r && typeof r === "object" ? Number((r as { rank?: unknown }).rank) : NaN))
    .filter(n => Number.isFinite(n));
  return ranks.length ? Math.min(...ranks) : null;
}

/** 筛选条件摘要（导出工单「数据范围」展示用） */
function productsFilterSummary(
  keyword: string,
  statusFilter: "active" | "deleted",
  fs: Record<string, FilterVal>,
  asins: string[] = [],
  planName?: string,
): string {
  const parts: string[] = [];
  if (planName) parts.push(`方案 ${planName}`);
  if (asins.length) parts.push(`精确搜索 ${asins.length} 个 ASIN`);
  else if (keyword.trim()) parts.push(`关键词 ${keyword.trim()}`);
  parts.push(statusFilter === "active" ? "状态 在售（已排除已删除/停用）" : "状态 停用");
  const labelOf = (key: string) => COLUMNS.find(c => c.key === key)?.label || key;
  for (const [key, v] of Object.entries(fs)) {
    if (v.op === "range") {
      const min = String(v.min ?? "");
      const max = String(v.max ?? "");
      if (min || max) parts.push(`${labelOf(key)} ${min || "*"}~${max || "*"}`);
    } else if (v.op === "in") {
      if (!v.values.length) continue;
      const shown = v.values.map(val => {
        const opt = FILTER_OPTIONS[key]?.find(o => o.value === val);
        return opt?.label ?? (val === EMPTY_FILTER_VALUE ? "未填（空值）" : val);
      });
      parts.push(`${labelOf(key)} ${shown.join(" / ")}`);
    } else {
      const val = String(v.value ?? "").trim();
      if (!val) continue;
      const opt = FILTER_OPTIONS[key]?.find(o => o.value === val);
      const shown = opt?.label ?? (val === EMPTY_FILTER_VALUE ? "未填（空值）" : val);
      parts.push(`${labelOf(key)} ${shown}`);
    }
  }
  return parts.join(" ｜ ");
}

function loadFilterVisibility(): Record<string, boolean> {
  try {
    const raw = localStorage.getItem(FILTER_STORAGE_KEY);
    if (raw) {
      const saved = JSON.parse(raw) as Record<string, boolean>;
      // 旧记录里缺失的新增默认列补为显示，避免默认筛选控件隐形生效
      const merged = { ...saved };
      delete merged.asin;
      FILTER_DEFAULT_ON.forEach(k => { if (!(k in merged)) merged[k] = true; });
      return merged;
    }
  } catch {
    /* ignore */
  }
  return Object.fromEntries(FILTER_DEFAULT_ON.map(k => [k, true]));
}

// 序列化列筛选为后端 JSON；status 列由 statusFilter 单独处理
function serializeFilters(fs: Record<string, FilterVal>): string | undefined {
  const entries = Object.entries(fs)
    .filter(([field]) => field !== "status")
    .filter(([, v]) => {
      if (v.op === "like" || v.op === "eq") return String(v.value ?? "").trim() !== "";
      if (v.op === "in") return v.values.length > 0;
      return String(v.min ?? "") !== "" || String(v.max ?? "") !== "";
    })
    .map(([field, v]) => ({ field, ...v }));
  return entries.length ? JSON.stringify(entries) : undefined;
}

/** 稳定序列化筛选对象，用于判断是否存在未应用的草稿改动。 */
function filterSetSignature(fs: Record<string, FilterVal>): string {
  return JSON.stringify(
    Object.entries(fs).sort(([a], [b]) => a.localeCompare(b)),
  );
}

/** 兼容旧的 eq 单值条件，把当前筛选项统一读成多选数组。 */
function selectedFilterValues(v?: FilterVal): string[] {
  if (!v) return [];
  if (v.op === "in") return v.values;
  if (v.op === "eq" && String(v.value ?? "").trim()) return [v.value];
  return [];
}

/** 数值区间仅允许最小值 <= 最大值。 */
function invalidNumericRange(v?: FilterVal): boolean {
  if (!v || v.op !== "range" || v.min === undefined || v.max === undefined) return false;
  if (String(v.min).trim() === "" || String(v.max).trim() === "") return false;
  const min = Number(v.min);
  const max = Number(v.max);
  return Number.isFinite(min) && Number.isFinite(max) && min > max;
}

function loadVisibility(): Record<string, boolean> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw);
  } catch {
    /* ignore */
  }
  return Object.fromEntries(COLUMNS.map(c => [c.key, c.defaultVisible]));
}

// ── 列表状态持久化（点开 ASIN 详情后返回时恢复筛选/分页） ──
const STATE_STORAGE_KEY = "products-list-state";

/**
 * 默认筛选条件：无。
 *
 * 曾经默认「计算日期 = 今天」，导致页面只显示当天算过的产品（约 940/1635 条），
 * 当天没跑计算时整页显示「未找到产品」。改为默认不限，需要时再自行筛选计算日期。
 */
function defaultFilters(): Record<string, FilterVal> {
  return {};
}

interface ListState {
  keyword: string;
  asins: string[];
  statusFilter: "active" | "deleted";
  filters: Record<string, FilterVal>;
  page: number;
  pageSize: number;
  planId: number;
}

/**
 * 丢掉旧版本自动塞进来的「计算日期=今天」默认筛选。
 *
 * 旧版本把该默认值写进了 sessionStorage，改默认值后同一个标签页仍会恢复它，
 * 表现为「怎么还是只显示今天算过的」。只丢弃「仅剩单日 calc_date 一项」的旧状态，
 * 用户自己配的多条件筛选原样保留。
 */
function dropLegacyDefaultFilter(fs: Record<string, FilterVal>): Record<string, FilterVal> {
  const { asin: _legacyAsin, ...withoutAsin } = fs;
  void _legacyAsin;
  const keys = Object.keys(withoutAsin);
  const v = withoutAsin.calc_date;
  if (keys.length === 1 && v && v.op === "range" && v.min && v.min === v.max) {
    const { calc_date: _legacy, ...rest } = withoutAsin;
    void _legacy;
    return rest;
  }
  return withoutAsin;
}

/** 从 sessionStorage 恢复列表状态；无记录时用默认值（不限） */
function loadListState(): ListState {
  const fallback: ListState = {
    keyword: "",
    asins: [],
    statusFilter: "active",
    filters: defaultFilters(),
    page: 0,
    pageSize: 50,
    planId: 0,
  };
  try {
    const raw = sessionStorage.getItem(STATE_STORAGE_KEY);
    if (!raw) return fallback;
    const p = JSON.parse(raw) as Partial<ListState>;
    return {
      keyword: typeof p.keyword === "string" ? p.keyword : "",
      asins: Array.isArray(p.asins) ? p.asins.filter(v => typeof v === "string") : [],
      statusFilter: p.statusFilter === "deleted" ? "deleted" : "active",
      filters: p.filters && typeof p.filters === "object"
        ? dropLegacyDefaultFilter(p.filters)
        : defaultFilters(),
      page: Number.isInteger(p.page) && (p.page as number) >= 0 ? (p.page as number) : 0,
      pageSize: PAGE_SIZES.includes(p.pageSize as number) ? (p.pageSize as number) : 50,
      planId: Number.isInteger(p.planId) && (p.planId as number) > 0 ? (p.planId as number) : 0,
    };
  } catch {
    return fallback;
  }
}

function cellValue(item: Product, key: keyof Product): string {
  const v = item[key];
  if (v === null || v === undefined || v === "") return "-";
  const usdKeys = new Set([
    "price", "listing_price", "landed_price", "regular_price", "list_price", "b2b_price",
    "fba_fee", "referral_fee", "shipping", "history_price",
    "yesterday_amount", "seven_amount", "fourteen_amount", "thirty_amount",
    "yesterday_spend", "seven_spend", "fourteen_spend", "thirty_spend",
    "cost_sea_profit",
  ]);
  if (key === "cost_price") return `￥${v}`;
  if (key === "cost_sea_margin") return `${(Number(v) * 100).toFixed(1)}%`;
  if (usdKeys.has(key)) return `$${Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
  const numericKeys = new Set([
    "thirty_volume", "average_thirty_volume", "average_seven_volume", "average_fourteen_volume",
    "afn_fulfillable_quantity", "afn_reserved_quantity", "reserved_fc_transfers", "reserved_fc_processing",
    "reserved_customerorders", "afn_inbound_shipped_quantity", "afn_unsellable_quantity",
    "afn_inbound_working_quantity", "afn_inbound_receiving_quantity", "quantity",
    "rank", "seller_rank", "reviews_num", "total_volume", "yesterday_volume", "seven_volume",
    "fourteen_volume",
    "lx_id", "store_id", "category_id", "brand_id", "lead_time", "box_quantity", "min_order_qty",
    "calc_score", "calc_base_score", "calc_qty", "calc_inventory_days", "calc_cycle",
    "inv_fba_available", "inv_inbound", "inv_available_days", "inv_estimated_daily_sales",
  ]);
  if (numericKeys.has(key)) return Number(v).toLocaleString();
  if (key === "profit_rate") return `${(Number(v) * 100).toFixed(1)}%`;
  if (key === "list_date" || key === "calc_date" || key === "inv_snapshot_date") return String(v).slice(0, 10);
  if (key === "tags") {
    try {
      const arr = JSON.parse(String(v));
      if (Array.isArray(arr)) return arr.slice(0, 8).join("、");
    } catch { /* ignore */ }
  }
  return String(v);
}

export default function ProductsPage() {
  const router = useRouter();
  const [initial] = useState<ListState>(loadListState);
  const [data, setData] = useState<ProductPage | null>(null);
  const [loading, setLoading] = useState(true);
  // 列显隐/筛选显隐来自 localStorage。首屏先渲染与 SSR 相同的占位，
  // 挂载后再显示本地配置，避免服务端与客户端首帧不一致造成 React 水合错误。
  const [clientReady, setClientReady] = useState(false);
  const [keyword, setKeyword] = useState(initial.keyword);
  const [appliedKeyword, setAppliedKeyword] = useState(initial.keyword.trim());
  const [asinText, setAsinText] = useState(initial.asins.join("\n"));
  const [appliedAsins, setAppliedAsins] = useState(initial.asins);
  const [statusFilter, setStatusFilter] = useState<"active" | "deleted">(initial.statusFilter);
  const [appliedStatusFilter, setAppliedStatusFilter] = useState<"active" | "deleted">(initial.statusFilter);
  const [planId, setPlanId] = useState(initial.planId);
  const [appliedPlanId, setAppliedPlanId] = useState(initial.planId);
  const [plans, setPlans] = useState<AnalysisPlan[]>([]);
  const [operatorNames, setOperatorNames] = useState<string[]>([]);
  const [page, setPage] = useState(initial.page);
  const [pageSize, setPageSize] = useState(initial.pageSize);
  const [visibility, setVisibility] = useState<Record<string, boolean>>(loadVisibility);
  const [showColumnConfig, setShowColumnConfig] = useState(false);
  const [showAsinOps, setShowAsinOps] = useState(false);
  const [filterVisibility, setFilterVisibility] = useState<Record<string, boolean>>(loadFilterVisibility);
  const [filters, setFilters] = useState<Record<string, FilterVal>>(initial.filters);
  const [appliedFilters, setAppliedFilters] = useState<Record<string, FilterVal>>(initial.filters);
  const [filterNotice, setFilterNotice] = useState<string | null>(null);
  const [asinList, setAsinList] = useState<string[]>([]);
  const [compareResult, setCompareResult] = useState<AsinCompareResult | null>(null);
  const [uploading, setUploading] = useState(false);
  const [checking, setChecking] = useState(false);
  const [showMissing, setShowMissing] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [exporting, setExporting] = useState(false);
  const [showExportFields, setShowExportFields] = useState(false);
  const [exportFields, setExportFields] = useState<string[]>([]);
  const [exportMsg, setExportMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [excludeUploading, setExcludeUploading] = useState(false);
  const [keepUploading, setKeepUploading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  // ── ASIN 排除/保留列表弹窗（实时增删改查，保存后经 config 接口生效） ──
  const [listEditor, setListEditor] = useState<{
    key: string;
    label: string;
    asins: string[];
    expectedValue: string;
  } | null>(null);
  const [listInput, setListInput] = useState("");
  const [listSaving, setListSaving] = useState(false);
  const [configLoading, setConfigLoading] = useState(false);
  // 顶部提示通知（导出工单提交/完成）
  const { items: toasts, push: pushToast, close: closeToast } = useToasts();

  // 行内操作触发列表刷新时保留滚动位置（窗口 + 表格内部），避免刷新后跳回顶部
  const tableWrapRef = useRef<HTMLDivElement | null>(null);
  const scrollRestoreRef = useRef<{ win: number; tbl: number } | null>(null);
  // 列表请求序号：快速改筛选时，丢弃过期响应，避免旧结果覆盖新结果
  const loadSeqRef = useRef(0);

  useEffect(() => { setClientReady(true); }, []);

  const load = useCallback((opts?: { keepScroll?: boolean }) => {
    if (opts?.keepScroll) {
      scrollRestoreRef.current = {
        win: typeof window !== "undefined" ? window.scrollY : 0,
        tbl: tableWrapRef.current?.scrollTop ?? 0,
      };
    }
    setLoading(true);
    const seq = ++loadSeqRef.current;
    api.products
      .list({
        skip: page * pageSize,
        limit: pageSize,
        keyword: appliedKeyword || undefined,
        asins: appliedAsins.length ? appliedAsins : undefined,
        filters: serializeFilters(appliedFilters),
        status: appliedStatusFilter === "deleted" ? false : undefined,
        plan_id: appliedPlanId || undefined,
      })
      .then(d => { if (seq === loadSeqRef.current) setData(d); })
      .catch(() => { if (seq === loadSeqRef.current) setData(null); })
      .finally(() => { if (seq === loadSeqRef.current) setLoading(false); });
  }, [appliedKeyword, appliedAsins, appliedStatusFilter, appliedFilters, appliedPlanId, page, pageSize]);

  useEffect(() => { load(); }, [load]);

  // 刷新完成后把之前记录的滚动位置恢复回去（DOM 更新后再执行）
  useEffect(() => {
    const snap = scrollRestoreRef.current;
    if (!snap || loading) return;
    scrollRestoreRef.current = null;
    const raf = requestAnimationFrame(() => {
      if (tableWrapRef.current) tableWrapRef.current.scrollTop = snap.tbl;
      if (typeof window !== "undefined") window.scrollTo(0, snap.win);
    });
    return () => cancelAnimationFrame(raf);
  }, [data, loading]);

  // 列表状态写入 sessionStorage：点开 ASIN 详情返回后可恢复筛选与分页
  useEffect(() => {
    try {
      sessionStorage.setItem(
        STATE_STORAGE_KEY,
        JSON.stringify({
          keyword: appliedKeyword,
          asins: appliedAsins,
          statusFilter: appliedStatusFilter,
          filters: appliedFilters,
          page,
          pageSize,
          planId: appliedPlanId,
        }),
      );
    } catch {
      /* ignore */
    }
  }, [appliedKeyword, appliedAsins, appliedStatusFilter, appliedFilters, appliedPlanId, page, pageSize]);

  // 恢复的分页超出当前结果范围时回退到最后一页
  useEffect(() => {
    if (!data) return;
    const tp = Math.max(1, Math.ceil(data.total / pageSize));
    if (page > tp - 1) setPage(tp - 1);
  }, [data, page, pageSize]);

  useEffect(() => {
    api.operators.distinctNames().then(r => setOperatorNames(r.names)).catch(() => setOperatorNames([]));
    api.plans.list().then(result => setPlans(result.items)).catch(() => setPlans([]));
  }, []);

  const uploadFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setUploading(true);
    setUploadMsg(null);
    setCompareResult(null);
    try {
      const res = await api.products.uploadAsins(file);
      setAsinList(res.asins);
      setCompareResult(res);
      setUploadMsg({
        ok: true,
        text: `共 ${res.total} 个ASIN：匹配 ${res.matched}，缺失 ${res.missing}` +
          (res.sync_triggered ? "，已自动触发产品同步（稍等片刻后点「重新比对」）" : ""),
      });
    } catch (err) {
      setUploadMsg({ ok: false, text: err instanceof Error ? err.message : "上传失败" });
    } finally {
      setUploading(false);
    }
  };

  const reCompare = async () => {
    if (asinList.length === 0) return;
    setChecking(true);
    setUploadMsg(null);
    try {
      const res = await api.products.compareAsins(asinList);
      setCompareResult(res);
      setUploadMsg({ ok: true, text: `重新比对：共 ${res.total}，匹配 ${res.matched}，缺失 ${res.missing}` });
    } catch (err) {
      setUploadMsg({ ok: false, text: err instanceof Error ? err.message : "比对失败" });
    } finally {
      setChecking(false);
    }
  };

  const openExportFields = () => {
    setExportFields(COLUMNS.filter(c => visibility[c.key]).map(c => c.key));
    setShowExportFields(true);
  };

  const exportAsins = async (fields: string[]) => {
    setExporting(true);
    setUploadMsg(null);
    setExportMsg(null);
    try {
      const params: Record<string, unknown> = {
        keyword: appliedKeyword || undefined,
        asins: appliedAsins.length ? appliedAsins : undefined,
        filters: serializeFilters(appliedFilters),
        status: appliedStatusFilter === "deleted" ? false : undefined,
      };
      const job = await api.exportCenter.create({
        source: "products",
        params,
        fields,
        summary: productsFilterSummary(
          appliedKeyword,
          appliedStatusFilter,
          appliedFilters,
          appliedAsins,
          plans.find(plan => plan.id === appliedPlanId)?.name,
        ),
        source_path: "/products",
      });
      const text = `已提交导出工单 ${job.job_id}（当前筛选 ${total} 条、${fields.length} 个字段），完成后在「导出中心」下载`;
      setUploadMsg({ ok: true, text });
      setExportMsg({ ok: true, text });
      pushToast(`已提交导出工单 ${job.job_id}（${total} 条 / ${fields.length} 个字段），生成完成后会自动下载`, "info", 6000);
      setShowExportFields(false);
      // 后台轮询：完成后自动下载一次并提示（失败则在顶部给出提示）
      watchExportJob(job.job_id, {
        onDone: (j, err) => {
          if (err) {
            pushToast(`导出完成，但自动下载失败（${err}）：请到「导出中心」手动下载 ${j.file_name ?? ""}`, "error", 10000);
          } else {
            pushToast(`导出完成，已自动下载 ${j.file_name ?? "CSV"}（${j.total_rows ?? 0} 行）`, "success", 8000);
          }
        },
        onFail: j => pushToast(`导出失败：${j.error_message || "生成失败"}，可在「导出中心」查看详情`, "error", 10000),
      });
    } catch (err) {
      const text = err instanceof Error ? err.message : "导出失败";
      setUploadMsg({ ok: false, text });
      setExportMsg({ ok: false, text });
      pushToast(`导出提交失败：${text}`, "error", 10000);
    } finally {
      setExporting(false);
    }
  };

  const exportExclude = async () => {
    setExporting(true);
    setUploadMsg(null);
    try {
      await api.products.exportExcludeAsins();
      setUploadMsg({ ok: true, text: "排除列表已导出（TXT，每行一个 ASIN）" });
    } catch (err) {
      setUploadMsg({ ok: false, text: err instanceof Error ? err.message : "导出失败" });
    } finally {
      setExporting(false);
    }
  };

  const excludeClean = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setExcludeUploading(true);
    setUploadMsg(null);
    try {
      const res = await api.products.excludeAsins(file, true);
      setUploadMsg({
        ok: true,
        text: `清洗完成：共 ${res.total} 个ASIN，排除 ${res.excluded_count} 个（保留 ${res.kept_count} 个），库中已标记停用 ${res.marked_stopped} 个` +
          (res.sync_triggered ? "，已自动触发产品重新获取（排除列表生效）" : ""),
      });
    } catch (err) {
      setUploadMsg({ ok: false, text: err instanceof Error ? err.message : "清洗失败" });
    } finally {
      setExcludeUploading(false);
    }
  };

  const keepClean = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setKeepUploading(true);
    setUploadMsg(null);
    try {
      const res = await api.products.keepAsins(file, true);
      setUploadMsg({
        ok: true,
        text: `恢复完成：共 ${res.total} 个ASIN，从排除列表移除 ${res.removed_from_exclude} 个，库中恢复在售 ${res.restored} 个` +
          (res.sync_triggered ? "，已自动触发产品重新获取（保留列表生效）" : ""),
      });
    } catch (err) {
      setUploadMsg({ ok: false, text: err instanceof Error ? err.message : "恢复失败" });
    } finally {
      setKeepUploading(false);
    }
  };

  const resyncProducts = async () => {
    setSyncing(true);
    setUploadMsg(null);
    try {
      const res = await api.syncLogs.run("product");
      setUploadMsg({ ok: true, text: `${res.message}：已提交重新获取，同步完成后排除列表自动生效` });
    } catch (err) {
      setUploadMsg({ ok: false, text: err instanceof Error ? err.message : "同步提交失败" });
    } finally {
      setSyncing(false);
    }
  };

  // ── ASIN 排除/保留列表弹窗：打开时从参数读取，支持实时增删改查 ──
  const openListEditor = async (key: "listing_exclude_asins" | "listing_keep_asins") => {
    setConfigLoading(true);
    setUploadMsg(null);
    try {
      const params = await api.config.list();
      const item = params.find(p => p.key === key);
      const raw = String(item?.value ?? "");
      const asins = raw.split(/[\s,;，；]+/).filter(Boolean);
      setListEditor({
        key,
        label: key === "listing_exclude_asins" ? "ASIN排除列表" : "ASIN保留列表",
        asins,
        expectedValue: raw,
      });
      setListInput("");
    } catch (err) {
      setUploadMsg({ ok: false, text: err instanceof Error ? err.message : "读取参数失败" });
    } finally {
      setConfigLoading(false);
    }
  };

  const addListAsins = () => {
    if (!listEditor || !listInput.trim()) return;
    const add = listInput.split(/[\s,;，；]+/).filter(Boolean);
    setListEditor({ ...listEditor, asins: Array.from(new Set([...listEditor.asins, ...add])) });
    setListInput("");
  };

  const removeListAsin = (asin: string) => {
    if (!listEditor) return;
    setListEditor({ ...listEditor, asins: listEditor.asins.filter(a => a !== asin) });
  };

  const saveListEditor = async () => {
    if (!listEditor) return;
    setListSaving(true);
    setUploadMsg(null);
    try {
      const value = listEditor.asins.join(",");
      await api.config.update(listEditor.key, value, listEditor.expectedValue);
      setUploadMsg({ ok: true, text: `${listEditor.label} 已保存并生效（${listEditor.asins.length} 个ASIN），产品状态已同步` });
      setListEditor(null);
      setListInput("");
    } catch (err) {
      setUploadMsg({ ok: false, text: err instanceof Error ? err.message : "保存失败" });
    } finally {
      setListSaving(false);
    }
  };

  const products = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const visibleColumns = COLUMNS.filter(c => visibility[c.key]);
  const asinDraft = parseAsins(asinText);
  const effectiveKeywordDraft = asinDraft.length ? "" : keyword.trim();
  const pending = (
    effectiveKeywordDraft !== appliedKeyword
    || JSON.stringify(asinDraft) !== JSON.stringify(appliedAsins)
    || statusFilter !== appliedStatusFilter
    || planId !== appliedPlanId
    || filterSetSignature(filters) !== filterSetSignature(appliedFilters)
  );
  const invalidFilter = Object.entries(filters).find(([key, value]) =>
    FILTER_NUMERIC_KEYS.has(key) && invalidNumericRange(value));

  const filterPending = (key: keyof Product) =>
    JSON.stringify(filters[key] ?? null) !== JSON.stringify(appliedFilters[key] ?? null);

  const removeFilters = (keys: string[]) => {
    const drop = new Set(keys);
    setFilterNotice(null);
    setFilters(prev => Object.fromEntries(Object.entries(prev).filter(([key]) => !drop.has(key))));
    setAppliedFilters(prev => Object.fromEntries(Object.entries(prev).filter(([key]) => !drop.has(key))));
  };

  const applyFilters = () => {
    if (asinDraft.length > 500) {
      setFilterNotice("多项精确搜索一次最多 500 个 ASIN，请分批查询");
      return;
    }
    if (invalidFilter) {
      const label = COLUMNS.find(c => c.key === invalidFilter[0])?.label || invalidFilter[0];
      setFilterNotice(`${label}：最小值不能大于最大值`);
      return;
    }
    setFilterNotice(null);
    setKeyword(effectiveKeywordDraft);
    setAppliedKeyword(effectiveKeywordDraft);
    setAppliedAsins(asinDraft);
    setAppliedStatusFilter(statusFilter);
    setAppliedPlanId(planId);
    setAppliedFilters(filters);
    setPage(0);
  };

  const cancelFilter = (key: keyof Product) => {
    setFilterNotice(null);
    setFilters(prev => {
      const next = { ...prev };
      if (appliedFilters[key]) next[key] = appliedFilters[key];
      else delete next[key];
      return next;
    });
  };

  const toggleColumn = (key: keyof Product) => {
    const next = { ...visibility, [key]: !visibility[key] };
    setVisibility(next);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  };

  const toggleFilterColumn = (key: keyof Product) => {
    const next = { ...filterVisibility, [key]: !filterVisibility[key] };
    setFilterVisibility(next);
    localStorage.setItem(FILTER_STORAGE_KEY, JSON.stringify(next));
    if (!next[key]) {
      if (key === "status") {
        setStatusFilter("active");
        setAppliedStatusFilter("active");
      } else {
        removeFilters([key]);
      }
      setPage(0);
    }
  };

  // ── 列配置弹窗：字段显隐 / 筛选显隐 的批量操作（与逐项勾选同源，均记忆在本机）──
  const applyVisibility = (value: boolean | "default") => {
    const next = Object.fromEntries(
      COLUMNS.map(c => [c.key, value === "default" ? c.defaultVisible : value]),
    );
    setVisibility(next);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  };

  const applyFilterVisibility = (value: boolean | "default") => {
    const next = value === "default"
      ? Object.fromEntries(FILTER_DEFAULT_ON.map(k => [k, true]))
      : Object.fromEntries(FILTERABLE_COLUMNS.map(c => [c.key, value]));
    setFilterVisibility(next);
    localStorage.setItem(FILTER_STORAGE_KEY, JSON.stringify(next));

    const visible = new Set(Object.entries(next).filter(([, shown]) => shown).map(([key]) => key));
    const hiddenFilterKeys = FILTERABLE_COLUMNS
      .map(c => c.key)
      .filter(key => key !== "status" && !visible.has(key));
    removeFilters(hiddenFilterKeys);
    if (!visible.has("status")) {
      setStatusFilter("active");
      setAppliedStatusFilter("active");
    }
    setPage(0);
  };

  // 刷新当前页面：保持筛选与分页，重新拉取列表（保留滚动位置）
  const refreshList = () => load({ keepScroll: true });

  const setFilterValue = (key: keyof Product, val: FilterVal) => {
    setFilterNotice(null);
    setFilters(prev => {
      const empty =
        (val.op === "like" || val.op === "eq")
          ? String(val.value ?? "").trim() === ""
          : val.op === "in"
            ? val.values.length === 0
          : String(val.min ?? "") === "" && String(val.max ?? "") === "";
      const next = { ...prev };
      if (empty) delete next[key];
      else next[key] = val;
      return next;
    });
  };

  const filterInputStyle: React.CSSProperties = {
    backgroundColor: "var(--bg-secondary)",
    borderColor: "var(--border-color)",
    color: "var(--text-primary)",
  };

  // 筛选控件（按列类型渲染）
  const renderFilterInput = (c: ColumnDef) => {
    const key = c.key;
    const v = filters[key];
    if (key === "status") {
      return (
        <ColumnFilterPopover
          label={c.label}
          summary={`状态：${statusFilter === "active" ? "在售" : "停用"}`}
          active={statusFilter === "deleted"}
          pending={statusFilter !== appliedStatusFilter}
          onSearch={applyFilters}
          onCancel={() => setStatusFilter(appliedStatusFilter)}
        >
          <select
            value={statusFilter}
            onChange={e => setStatusFilter(e.target.value as "active" | "deleted")}
            className="w-full px-2 py-1.5 rounded border text-xs"
            style={filterInputStyle}
          >
            <option value="active">在售</option>
            <option value="deleted">停用</option>
          </select>
        </ColumnFilterPopover>
      );
    }
    if (key === "primary_operator") {
      return (
        <MultiSelectFilter
          label={c.label}
          allLabel="全部负责人"
          options={operatorNames.map(n => ({ value: n, label: n }))}
          emptyOption={{ label: "未分配", value: EMPTY_FILTER_VALUE }}
          value={selectedFilterValues(v)}
          onChange={values => setFilterValue(key, { op: "in", values })}
          onSearch={applyFilters}
          width="8.5rem"
        />
      );
    }
    const t = filterTypeOf(key);
    if (t === "select") {
      const all = FILTER_OPTIONS[key] || [];
      const emptyOption = all.find(o => o.value === EMPTY_FILTER_VALUE);
      const allLabel = key === "product_level"
        ? "全部产品等级"
        : key === "life_cycle"
          ? "全部生命周期"
          : `全部${c.label}`;
      return (
        <MultiSelectFilter
          label={c.label}
          allLabel={allLabel}
          options={all.filter(o => o.value !== EMPTY_FILTER_VALUE)}
          emptyOption={emptyOption}
          value={selectedFilterValues(v)}
          onChange={values => setFilterValue(key, { op: "in", values })}
          onSearch={applyFilters}
          width="8.5rem"
        />
      );
    }
    if (t === "range") {
      const rangeMin = (v && v.op === "range" && v.min) || "";
      const rangeMax = (v && v.op === "range" && v.max) || "";
      return (
        <ColumnFilterPopover
          label={c.label}
          summary={rangeMin || rangeMax ? `${rangeMin || "*"} ~ ${rangeMax || "*"}` : `全部${c.label}`}
          active={Boolean(rangeMin || rangeMax)}
          pending={filterPending(key)}
          onSearch={applyFilters}
          onCancel={() => cancelFilter(key)}
        >
          <div className="flex items-center gap-2">
            <input
              type="number"
              value={rangeMin}
              placeholder="最小"
              autoFocus
              onChange={e => setFilterValue(key, { op: "range", min: e.target.value, max: rangeMax })}
              className="w-full px-2 py-1.5 rounded border text-xs"
              style={{
                ...filterInputStyle,
                borderColor: invalidNumericRange(v) ? "var(--accent-red)" : filterInputStyle.borderColor,
              }}
            />
            <span style={{ color: "var(--text-tertiary)" }}>~</span>
            <input
              type="number"
              value={rangeMax}
              placeholder="最大"
              onChange={e => setFilterValue(key, { op: "range", min: rangeMin, max: e.target.value })}
              className="w-full px-2 py-1.5 rounded border text-xs"
              style={{
                ...filterInputStyle,
                borderColor: invalidNumericRange(v) ? "var(--accent-red)" : filterInputStyle.borderColor,
              }}
            />
          </div>
        </ColumnFilterPopover>
      );
    }
    if (t === "date") {
      return (
        <DateRangeFilter
          value={{ min: (v && v.op === "range" && v.min) || undefined, max: (v && v.op === "range" && v.max) || undefined }}
          onChange={next => setFilterValue(key, { op: "range", ...next })}
          onSearch={applyFilters}
          onCancel={() => cancelFilter(key)}
          pending={filterPending(key)}
          style={filterInputStyle}
        />
      );
    }
    const textValue = (v && (v.op === "like" || v.op === "eq")) ? String(v.value ?? "") : "";
    return (
      <ColumnFilterPopover
        label={c.label}
        summary={textValue ? `${c.label}：${textValue}` : `全部${c.label}`}
        active={Boolean(textValue)}
        pending={filterPending(key)}
        onSearch={applyFilters}
        onCancel={() => cancelFilter(key)}
      >
        <input
          type="text"
          value={textValue}
          placeholder="输入筛选内容..."
          autoFocus
          onChange={e => setFilterValue(key, { op: "like", value: e.target.value })}
          className="w-full px-2 py-1.5 rounded border text-xs"
          style={filterInputStyle}
        />
      </ColumnFilterPopover>
    );
  };

  const selectStyle: React.CSSProperties = {
    backgroundColor: "var(--bg-secondary)",
    borderColor: "var(--border-color)",
    color: "var(--text-primary)",
  };

  if (!clientReady) {
    return <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>加载中...</div>;
  }

  return (
    <div>
      <ToastStack items={toasts} onClose={closeToast} />
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold">产品列表</h1>
          <InventoryFreshnessBadge compact />
        </div>
        <div className="flex gap-3 items-center flex-wrap">
          <button
            onClick={() => setShowAsinOps(true)}
            className="px-3 py-1.5 rounded-md text-sm font-medium"
            style={{
              backgroundColor: showAsinOps ? "var(--accent-blue)" : "var(--bg-tertiary)",
              color: showAsinOps ? "#fff" : "var(--text-primary)",
            }}
            title="ASIN 比对 / 导出 / 清洗 / 排除与保留列表"
          >
            ASIN操作
          </button>
        </div>
      </div>

      {showAsinOps && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ backgroundColor: "rgba(15,23,42,0.5)" }}
          onClick={() => setShowAsinOps(false)}>
          <div className="card w-full max-w-4xl max-h-[90vh] overflow-y-auto"
            style={{ backgroundColor: "var(--bg-secondary)" }}
            onClick={e => e.stopPropagation()}>
            <div className="flex items-start justify-between gap-3 mb-3">
              <div>
                <h3 className="text-lg font-semibold">ASIN 操作</h3>
                <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                  上传比对、按字段导出当前筛选结果、导出/维护排除与保留列表、上传清洗并触发重新获取
                </p>
              </div>
              <button onClick={() => setShowAsinOps(false)} aria-label="关闭"
                className="px-2 py-1 rounded text-sm font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                关闭
              </button>
            </div>

            {/* ── 上传 ASIN 比对 ── */}
            <div className="rounded-lg p-3 mb-4" style={{ backgroundColor: "var(--bg-primary)" }}>
                <div className="flex flex-wrap items-center gap-3">
                  <h2 className="text-sm font-semibold">上传 ASIN 比对</h2>
                  <label className="text-sm px-3 py-1.5 rounded-md border cursor-pointer" style={selectStyle}>
                    {uploading ? "解析中..." : "选择文件"}
                    <input type="file" accept=".txt,.csv,.xlsx,.xls" className="hidden" onChange={uploadFile} disabled={uploading} />
                  </label>
                  <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
                    支持 txt/csv/xlsx，自动读取 ASIN 与库中比对（不看状态）；缺失的自动触发产品同步
                  </span>
                  {asinList.length > 0 && (
                    <button onClick={reCompare} disabled={checking}
                      className="px-3 py-1.5 rounded-md text-sm font-medium"
                      style={{ backgroundColor: checking ? "#94a3b8" : "var(--bg-tertiary)", color: "var(--text-primary)" }}>
                      {checking ? "比对中..." : "重新比对"}
                    </button>
                  )}
                  {compareResult && compareResult.missing > 0 && (
                    <button onClick={() => setShowMissing(s => !s)}
                      className="px-3 py-1.5 rounded-md text-sm font-medium"
                      style={{ backgroundColor: "rgba(239,68,68,0.12)", color: "var(--accent-red)" }}>
                      {showMissing ? "收起缺失列表" : `查看缺失列表（${compareResult.missing}）`}
                    </button>
                  )}
                </div>
                {uploadMsg && (
                  <p className="text-xs mt-2" style={{ color: uploadMsg.ok ? "var(--accent-green)" : "var(--accent-red)" }}>{uploadMsg.text}</p>
                )}
                {showMissing && compareResult && compareResult.missing_asins.length > 0 && (
                  <div className="mt-3">
                    <p className="text-xs font-medium mb-2" style={{ color: "var(--accent-red)" }}>
                      缺失 ASIN（{compareResult.missing_asins.length}）— 可在同步完成后点「重新比对」
                    </p>
                    <div className="max-h-40 overflow-y-auto rounded-md p-2" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                      <p className="font-mono text-xs break-all" style={{ color: "var(--text-secondary)" }}>
                        {compareResult.missing_asins.join("、")}
                      </p>
                    </div>
                  </div>
                )}
            </div>

            {/* ── ASIN 导出与清洗 ── */}
            <div className="rounded-lg p-3" style={{ backgroundColor: "var(--bg-primary)" }}>
                <div className="flex flex-wrap items-center gap-3">
                  <h2 className="text-sm font-semibold">ASIN 导出与清洗</h2>
                  <button onClick={openExportFields} disabled={exporting}
                    className="px-3 py-1.5 rounded-md text-sm font-medium"
                    style={{ backgroundColor: exporting ? "#94a3b8" : "var(--bg-tertiary)", color: "var(--text-primary)" }}>
                    {exporting ? "导出中..." : "导出 ASIN(CSV) 选字段"}
                  </button>
                  <button onClick={exportExclude} disabled={exporting}
                    className="px-3 py-1.5 rounded-md text-sm font-medium"
                    style={{ backgroundColor: exporting ? "#94a3b8" : "var(--bg-tertiary)", color: "var(--text-primary)" }}>
                    导出排除列表(TXT)
                  </button>
                  <button onClick={() => openListEditor("listing_exclude_asins")} disabled={configLoading}
                    className="px-3 py-1.5 rounded-md text-sm font-medium"
                    style={{ backgroundColor: configLoading ? "#94a3b8" : "var(--bg-tertiary)", color: "var(--text-primary)" }}>
                    ASIN排除列表
                  </button>
                  <button onClick={() => openListEditor("listing_keep_asins")} disabled={configLoading}
                    className="px-3 py-1.5 rounded-md text-sm font-medium"
                    style={{ backgroundColor: configLoading ? "#94a3b8" : "var(--bg-tertiary)", color: "var(--text-primary)" }}>
                    ASIN保留列表
                  </button>
                  <label className="text-sm px-3 py-1.5 rounded-md border cursor-pointer"
                    style={{ backgroundColor: excludeUploading ? "#94a3b8" : "rgba(239,68,68,0.12)", color: excludeUploading ? "#fff" : "var(--accent-red)", borderColor: "var(--border-color)" }}>
                    {excludeUploading ? "清洗中..." : "上传不需要的ASIN并清洗"}
                    <input type="file" accept=".txt,.csv,.xlsx,.xls" className="hidden" onChange={excludeClean} disabled={excludeUploading} />
                  </label>
                  <label className="text-sm px-3 py-1.5 rounded-md border cursor-pointer"
                    style={{ backgroundColor: keepUploading ? "#94a3b8" : "rgba(16,185,129,0.12)", color: keepUploading ? "#fff" : "var(--accent-green)", borderColor: "var(--border-color)" }}>
                    {keepUploading ? "恢复中..." : "上传需要的ASIN并恢复"}
                    <input type="file" accept=".txt,.csv,.xlsx,.xls" className="hidden" onChange={keepClean} disabled={keepUploading} />
                  </label>
                  <button onClick={resyncProducts} disabled={syncing}
                    className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
                    style={{ backgroundColor: syncing ? "#94a3b8" : "var(--accent-blue)" }}>
                    {syncing ? "提交中..." : "重新获取产品数据"}
                  </button>
                  <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
                    导出当前筛选 ASIN → 标记不需要的 → 上传清洗（合并进排除列表并停用）→ 自动重新获取；误排除可用「上传需要的ASIN并恢复」加回
                  </span>
                </div>
              {exportMsg && (
                <p className="text-xs mt-2" style={{ color: exportMsg.ok ? "var(--accent-green)" : "var(--accent-red)" }}>{exportMsg.text}</p>
              )}
            </div>
          </div>
        </div>
      )}

      <div className="card mb-4">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <CalcSearchBar
            keyword={keyword}
            onKeywordChange={next => {
              setKeyword(next);
              if (asinText) setAsinText("");
            }}
            asinText={asinText}
            onAsinTextChange={next => {
              setAsinText(next);
              if (keyword) setKeyword("");
            }}
            appliedAsinCount={appliedAsins.length}
            onSearch={applyFilters}
            onClearPrecise={() => {
              setAsinText("");
              setAppliedAsins([]);
              setPage(0);
            }}
            pending={pending}
          />
          <label className="flex items-center gap-2 text-sm">
            <span className="whitespace-nowrap text-xs font-medium" style={{ color: "var(--text-tertiary)" }}>方案</span>
            <select
              value={planId || ""}
              onChange={event => setPlanId(Number(event.target.value) || 0)}
              className="px-2 py-1.5 rounded-md text-xs min-w-[150px]"
              style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
            >
              <option value="">全部方案</option>
              {plans.map(plan => <option key={plan.id} value={plan.id}>{plan.name}（{plan.asin_count}）</option>)}
            </select>
          </label>
          {FILTERABLE_COLUMNS.filter(c => filterVisibility[c.key]).map(c => {
            const needsLabel = filterTypeOf(c.key) === "date";
            return (
              <div key={c.key} className="flex flex-wrap items-center gap-2 text-sm">
                {needsLabel && (
                  <span className="whitespace-nowrap text-xs font-medium" style={{ color: "var(--text-tertiary)" }}>{c.label}</span>
                )}
                {renderFilterInput(c)}
              </div>
            );
          })}
        </div>
        {filterNotice && (
          <p className="text-xs mt-3" style={{ color: "var(--accent-red)" }}>{filterNotice}</p>
        )}
        {pending && (
          <p className="text-[11px] mt-3" style={{ color: "var(--accent-orange, #f59e0b)" }}>
            当前有未应用的筛选改动，点击任一【搜索】应用全部条件；点击【取消】只回滚对应项。
          </p>
        )}
      </div>

      {showColumnConfig && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ backgroundColor: "rgba(15,23,42,0.5)" }}
          onClick={() => setShowColumnConfig(false)}>
          <div className="card w-full max-w-4xl max-h-[90vh] overflow-y-auto"
            style={{ backgroundColor: "var(--bg-secondary)" }}
            onClick={e => e.stopPropagation()}>
            <div className="flex items-start justify-between gap-3 mb-3">
              <div>
                <h3 className="text-lg font-semibold">列配置</h3>
                <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                  上半部分控制表格显示哪些字段，下半部分控制哪些列在列表上方显示筛选控件；选择会记忆在本机
                </p>
              </div>
              <button onClick={() => setShowColumnConfig(false)} aria-label="关闭"
                className="px-2 py-1 rounded text-sm font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                关闭
              </button>
            </div>

            {/* ── 字段显隐 ── */}
            <div className="rounded-lg p-3 mb-4" style={{ backgroundColor: "var(--bg-primary)" }}>
              <h4 className="text-sm font-semibold mb-2">字段显隐（表格显示哪些列）</h4>
              <div className="flex flex-wrap items-center gap-2 mb-3">
                <button onClick={() => applyVisibility(true)}
                  className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>全选</button>
                <button onClick={() => applyVisibility(false)}
                  className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>清空</button>
                <button onClick={() => applyVisibility("default")}
                  className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>恢复默认</button>
                <span className="text-xs self-center" style={{ color: "var(--text-tertiary)" }}>
                  已显示 {COLUMNS.filter(c => visibility[c.key]).length} / {COLUMNS.length} 个字段
                </span>
              </div>
              <div className="flex flex-wrap gap-x-5 gap-y-3">
                {COLUMNS.map(c => (
                  <label key={c.key} className="flex items-center gap-2 text-sm cursor-pointer">
                    <input type="checkbox" checked={!!visibility[c.key]} onChange={() => toggleColumn(c.key)} />
                    {c.label}
                  </label>
                ))}
              </div>
            </div>

            {/* ── 筛选显隐 ── */}
            <div className="rounded-lg p-3" style={{ backgroundColor: "var(--bg-primary)" }}>
              <h4 className="text-sm font-semibold mb-1">筛选显隐（哪些列显示筛选控件）</h4>
              <p className="text-xs mb-2" style={{ color: "var(--text-tertiary)" }}>
                  勾选后该列会在列表上方出现筛选控件；ASIN 统一使用顶部搜索，不再重复提供列筛选。筛选条件对列表与导出同时生效
              </p>
              <div className="flex flex-wrap items-center gap-2 mb-3">
                <button onClick={() => applyFilterVisibility(true)}
                  className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>全选</button>
                <button onClick={() => applyFilterVisibility(false)}
                  className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>清空</button>
                <button onClick={() => applyFilterVisibility("default")}
                  className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>恢复默认</button>
                <span className="text-xs self-center" style={{ color: "var(--text-tertiary)" }}>
                  已开启 {FILTERABLE_COLUMNS.filter(c => filterVisibility[c.key]).length} / {FILTERABLE_COLUMNS.length} 列
                </span>
              </div>
              <div className="flex flex-wrap gap-x-5 gap-y-3">
                {FILTERABLE_COLUMNS.map(c => (
                  <label key={c.key} className="flex items-center gap-2 text-sm cursor-pointer">
                    <input type="checkbox" checked={!!filterVisibility[c.key]}
                      onChange={() => toggleFilterColumn(c.key)} />
                    {c.label}
                    <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
                      {c.key === "primary_operator" || filterTypeOf(c.key) === "select" ? "多选" : filterTypeOf(c.key) === "range" ? "数值区间" : filterTypeOf(c.key) === "date" ? "日期区间" : "文本"}
                    </span>
                  </label>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {listEditor && (
        <div className="fixed inset-0 z-50 flex items-center justify-center" style={{ backgroundColor: "rgba(15,23,42,0.5)" }}>
          <div className="card w-full max-w-2xl max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-semibold mb-1">{listEditor.label}</h3>
            <p className="text-sm mb-3" style={{ color: "var(--text-tertiary)" }}>
              支持逐行/逗号分隔；保存后会与产品库同步（排除列表停用、保留列表恢复在售），保留列表优先级高于排除列表
            </p>
            <div className="flex flex-wrap items-center gap-2 mb-3">
              <input
                value={listInput}
                onChange={e => setListInput(e.target.value)}
                onKeyDown={e => { if (e.key === "Enter") addListAsins(); }}
                placeholder="输入一个或多个 ASIN（逗号/换行分隔），回车添加"
                className="flex-1 min-w-[240px] px-3 py-1.5 rounded-md text-sm border"
                style={{ backgroundColor: "var(--bg-primary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}
              />
              <button onClick={addListAsins}
                className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: "var(--accent-blue)" }}>
                添加
              </button>
              <span className="text-xs self-center" style={{ color: "var(--text-tertiary)" }}>共 {listEditor.asins.length} 个ASIN</span>
            </div>
            <div className="flex flex-wrap gap-1.5 min-h-[120px] max-h-[300px] overflow-y-auto p-2 rounded-md"
              style={{ backgroundColor: "var(--bg-tertiary)" }}>
              {listEditor.asins.length === 0 && (
                <span className="text-xs self-center" style={{ color: "var(--text-tertiary)" }}>列表为空</span>
              )}
              {listEditor.asins.map(a => (
                <span key={a} className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-xs font-medium"
                  style={{ backgroundColor: "var(--bg-primary)", color: "var(--text-primary)" }}>
                  <span className="font-mono">{a}</span>
                  <button onClick={() => removeListAsin(a)} aria-label={`删除 ${a}`}
                    style={{ color: "var(--accent-red)" }}>×</button>
                </span>
              ))}
            </div>
            <div className="flex justify-end gap-2 mt-4">
              <button onClick={() => { setListEditor(null); setListInput(""); }}
                className="px-3 py-1.5 rounded-md text-sm font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>取消</button>
              <button onClick={saveListEditor} disabled={listSaving}
                className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: listSaving ? "#94a3b8" : "var(--accent-blue)" }}>
                {listSaving ? "保存中..." : "保存并生效"}
              </button>
            </div>
          </div>
        </div>
      )}

      {showExportFields && (
        <div className="fixed inset-0 z-50 flex items-center justify-center" style={{ backgroundColor: "rgba(15,23,42,0.5)" }}>
          <div className="card w-full max-w-3xl max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-semibold mb-1">选择导出字段（共 {COLUMNS.length} 个，与字段显隐范围一致）</h3>
            <p className="text-sm mb-3" style={{ color: "var(--text-tertiary)" }}>
              导出范围：当前筛选数据结果（共 {total} 条，全量不分页）；默认与当前字段显隐一致，可全选/清空/按当前显隐调整
            </p>
            <div className="flex flex-wrap items-center gap-2 mb-3">
              <button onClick={() => setExportFields(COLUMNS.map(c => c.key))}
                className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>全选</button>
              <button onClick={() => setExportFields([])}
                className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>清空</button>
              <button onClick={() => setExportFields(COLUMNS.filter(c => visibility[c.key]).map(c => c.key))}
                className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>按当前显隐</button>
              <span className="text-xs self-center" style={{ color: "var(--text-tertiary)" }}>已选 {exportFields.length} 个字段</span>
            </div>
            <div className="flex flex-wrap gap-4">
              {COLUMNS.map(c => (
                <label key={c.key} className="flex items-center gap-2 text-sm cursor-pointer">
                  <input type="checkbox" checked={exportFields.includes(c.key)}
                    onChange={() => setExportFields(prev =>
                      prev.includes(c.key) ? prev.filter(k => k !== c.key) : [...prev, c.key])} />
                  {c.label}
                </label>
              ))}
            </div>
            <div className="flex justify-end gap-2 mt-4">
              <button onClick={() => setShowExportFields(false)}
                className="px-3 py-1.5 rounded-md text-sm font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>取消</button>
              <button onClick={() => exportAsins(exportFields)} disabled={exporting || exportFields.length === 0}
                className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: exporting || exportFields.length === 0 ? "#94a3b8" : "var(--accent-blue)" }}>
                {exporting ? "导出中..." : `导出（${exportFields.length} 个字段）`}
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>
          {appliedKeyword ? `搜索 "${appliedKeyword}"：` : ""}共 {total} 个产品（{appliedStatusFilter === "active" ? "已排除已删除/停用商品" : "仅显示已删除/停用商品"}）
        </p>
        <div className="flex items-center gap-0.5">
          <button
            className="icon-btn"
            onClick={refreshList}
            disabled={loading}
            title="刷新当前页面"
            aria-label="刷新当前页面"
          >
            <IconRefresh />
          </button>
          <HelpLink docId="page-products" label="帮助：产品列表使用教程（开发指南）" />
          <span className="icon-btn-sep" aria-hidden="true" />
          <button
            className="icon-btn"
            onClick={openExportFields}
            disabled={exporting}
            title={exporting ? "导出中..." : "导出（导出当前筛选数据结果，可选字段）"}
            aria-label="导出"
          >
            <IconDownload />
          </button>
          <button
            className="icon-btn"
            onClick={() => setShowColumnConfig(true)}
            style={{ color: showColumnConfig ? "var(--accent-blue)" : undefined }}
            title="列配置（字段显隐 / 筛选显隐）"
            aria-label="列配置"
          >
            <IconColumns />
          </button>
        </div>
      </div>

      {loading && <p>加载中...</p>}
      {!loading && products.length === 0 && <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>未找到产品</div>}
      {!loading && products.length > 0 && (
        <div ref={tableWrapRef} className="data-table-wrap" style={{ maxHeight: "calc(100vh - 240px)" }}>
          <table className="data-table data-table-striped data-table-compact">
            <thead>
              <tr>
                {visibleColumns.map(c => (
                  <th key={c.key} className={c.align === "right" ? "text-right" : c.align === "center" ? "text-center" : "text-left"}>{c.label}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {products.map(p => (
                <tr
                  key={p.asin}
                  onClick={() => router.push(`/products/${p.asin}`)}
                  className="cursor-pointer"
                >
                  {visibleColumns.map(c => {
                    if (c.key === "product_level") {
                      const lv = p.product_level || "";
                      const ls = LEVEL_STYLE[lv] || LEVEL_STYLE.D;
                      return (
                        <td key={c.key} className="py-2 pr-3">
                          {lv && <span className="px-1.5 py-0.5 rounded text-xs font-bold" style={{ backgroundColor: ls.bg, color: ls.color }}>{lv}</span>}
                        </td>
                      );
                    }
                    if (c.key === "status") {
                      return (
                        <td key={c.key} className="py-2 pr-3">
                          <span className={`inline-block w-2 h-2 rounded-full ${p.status ? "bg-green-500" : "bg-red-400"}`} />
                        </td>
                      );
                    }
                    if (c.key === "calc_level") {
                      const lv = p.calc_level || "";
                      // 与「计算结果」页级别列同色：立即采购=橙、观察=蓝、暂停=灰
                      const bg = lv === "立即采购" ? "#fef3c7" : lv === "观察" ? "#dbeafe" : "#f1f5f9";
                      return (
                        <td key={c.key} className="py-2 pr-3" title={p.calc_raw_level && p.calc_raw_level !== lv ? `原始等级：${p.calc_raw_level}` : undefined}>
                          {lv && <span className="px-1.5 py-0.5 rounded text-xs font-medium" style={{ backgroundColor: bg }}>{lv}</span>}
                        </td>
                      );
                    }
                    if (c.key === "category_rank" || c.key === "small_rank") {
                      // 库里存的是领星 JSON，这里只显示排名数值（悬停可看原始内容）
                      const rank = jsonRank(p[c.key]);
                      return (
                        <td key={c.key} className="py-2 pr-3 text-right" title={String(p[c.key] ?? "")}>
                          {rank === null ? "-" : rank.toLocaleString()}
                        </td>
                      );
                    }
                    if (c.key === "asin") {
                      return <td key={c.key} className="py-2 pr-3 font-mono text-xs whitespace-nowrap">{p.asin}</td>;
                    }
                    if (c.key === "product_name") {
                      return <td key={c.key} className="py-2 pr-3 truncate max-w-[170px]">{p.product_name}</td>;
                    }
                    return (
                      <td key={c.key} className={`py-2 pr-3 truncate max-w-[170px] ${c.align === "right" ? "text-right" : ""}`}>{cellValue(p, c.key)}</td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {total > pageSize && (
        <div className="flex items-center justify-between mt-4 text-sm flex-wrap gap-3">
          <div className="flex items-center gap-2" style={{ color: "var(--text-tertiary)" }}>
            <span>每页</span>
            <select
              value={pageSize}
              onChange={e => { setPageSize(Number(e.target.value)); setPage(0); }}
              className="px-2 py-1 rounded border text-xs"
              style={selectStyle}
            >
              {PAGE_SIZES.map(n => <option key={n} value={n}>{n} 条</option>)}
            </select>
          </div>
          <div className="flex items-center gap-2">
            <span style={{ color: "var(--text-tertiary)" }}>第 {page + 1} / {totalPages} 页</span>
            <button
              disabled={page === 0}
              onClick={() => setPage(p => Math.max(0, p - 1))}
              className="px-3 py-1.5 rounded-md"
              style={{ backgroundColor: page === 0 ? "var(--bg-tertiary)" : "var(--accent-blue)", color: page === 0 ? "var(--text-tertiary)" : "#fff" }}
            >
              上一页
            </button>
            <button
              disabled={page + 1 >= totalPages}
              onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))}
              className="px-3 py-1.5 rounded-md"
              style={{ backgroundColor: page + 1 >= totalPages ? "var(--bg-tertiary)" : "var(--accent-blue)", color: page + 1 >= totalPages ? "var(--text-tertiary)" : "#fff" }}
            >
              下一页
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
