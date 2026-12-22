"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type ChangeEvent } from "react";
import ColumnConfigModal from "@/components/ColumnConfigModal";
import ColumnFilterPopover from "@/components/ColumnFilterPopover";
import TableToolbar from "@/components/TableToolbar";
import { api, type CostManagementItem, type CostManagementPage, type ExportJob } from "@/lib/api";
import { watchExportJob } from "@/lib/export-jobs";
import { useColumnVisibility, type ColumnDef } from "@/lib/table-columns";

const LEVELS = ["S", "A", "B", "C", "D"];
const LIFECYCLES = ["启动期", "增长期", "热卖期", "成熟期", "下降期", "未知"];
const PRODUCT_TYPES = [
  "节日产品",
  "长期产品",
  "单节日+长期产品",
  "多节日+长期产品",
  "多节日分类异常",
  "未分类",
];
const PAGE_SIZES = [20, 30, 50, 100, 200];
const EMPTY_FILTER_VALUE = "__empty__";
const COLUMN_STORAGE_KEY = "product-costs-column-visibility";
const FILTER_STORAGE_KEY = "product-costs-filter-visibility";

type FilterKind = "text" | "number" | "select" | "boolean";
type CostColumn = ColumnDef<CostManagementItem> & { filterKind: FilterKind };
type FilterVal =
  | { op: "like"; value: string }
  | { op: "eq"; value: string }
  | { op: "in"; values: string[] }
  | { op: "range"; min?: string; max?: string };

function column(
  key: keyof CostManagementItem,
  label: string,
  filterKind: FilterKind = "text",
  align: "left" | "right" | "center" = "left",
): CostColumn {
  return { key, label, filterKind, defaultVisible: true, align };
}

const COST_COLUMNS: CostColumn[] = [
  column("asin", "ASIN"),
  column("product_name", "产品名称"),
  column("msku", "MSKU"),
  column("primary_operator", "负责人"),
  column("operator", "全部负责人"),
  column("product_level", "等级", "select", "center"),
  column("life_cycle", "生命周期", "select"),
  column("product_type", "产品类型", "select"),
  column("category", "分类"),
  column("shop", "店铺"),
  column("status", "状态", "select", "center"),
  column("price", "售价($)", "number", "right"),
  column("cost_cny", "采购总成本(¥)", "number", "right"),
  column("unit_cost_usd", "单件采购成本($)", "number", "right"),
  column("exchange_rate", "汇率", "number", "right"),
  column("length_cm", "包装长(cm)", "number", "right"),
  column("width_cm", "包装宽(cm)", "number", "right"),
  column("height_cm", "包装高(cm)", "number", "right"),
  column("lingxing_gross_weight_kg", "领星单件毛重(kg)", "number", "right"),
  column("cost_table_weight_kg", "物流成本表毛重(kg)", "number", "right"),
  column("lingxing_box_weight_kg", "领星箱重折算(kg)", "number", "right"),
  column("volume_weight_kg", "体积重(kg)", "number", "right"),
  column("actual_weight_kg", "显示毛重(kg)", "number", "right"),
  column("display_weight_source", "显示毛重来源"),
  column("weight_kg", "计费重量(kg)", "number", "right"),
  column("chargeable_weight_source", "计费重量来源"),
  column("freight_basis", "计费口径", "select", "center"),
  column("is_peak", "运费旺季", "boolean", "center"),
  column("freight_sea_cny", "海运单价(¥/kg)", "number", "right"),
  column("freight_air_cny", "空派单价(¥/kg)", "number", "right"),
  column("freight_express_cny", "快递单价(¥/kg)", "number", "right"),
  column("sorting_fee", "分拣/FBA费($)", "number", "right"),
  column("referral_fee", "佣金($)", "number", "right"),
  column("packing_fee", "P卡费($)", "number", "right"),
  column("inbound_fee", "入库配置费($)", "number", "right"),
  column("storage_fee", "仓储费/月($)", "number", "right"),
  column("storage_volume_cf", "仓储体积(ft³)", "number", "right"),
  column("storage_rate_usd_per_cf", "仓储费率($/ft³)", "number", "right"),
  column("storage_fee_basis", "仓储费口径", "select", "center"),
  column("is_storage_peak", "仓储旺季", "boolean", "center"),
  column("ad_fee", "广告费预算($)", "number", "right"),
  column("return_loss", "退货亏损($)", "number", "right"),
  column("over_threshold_loss", "超阈值亏损($)", "number", "right"),
  column("misc_fee", "附加费($，仅展示)", "number", "right"),
  column("sea_freight_usd", "海运运费($)", "number", "right"),
  column("sea_mc", "海运MC($)", "number", "right"),
  column("sea_profit", "海运单件利润($)", "number", "right"),
  column("sea_margin", "海运毛利率", "number", "right"),
  column("sea_profitable", "海运盈利", "boolean", "center"),
  column("air_freight_usd", "空派运费($)", "number", "right"),
  column("air_mc", "空派MC($)", "number", "right"),
  column("air_profit", "空派单件利润($)", "number", "right"),
  column("air_margin", "空派毛利率", "number", "right"),
  column("air_profitable", "空派盈利", "boolean", "center"),
  column("express_freight_usd", "快递运费($)", "number", "right"),
  column("express_mc", "快递MC($)", "number", "right"),
  column("express_profit", "快递单件利润($)", "number", "right"),
  column("express_margin", "快递毛利率", "number", "right"),
  column("express_profitable", "快递盈利", "boolean", "center"),
  column("profitable_modes", "盈利渠道"),
  column("all_profitable", "存在盈利渠道", "boolean", "center"),
  column("overridden", "覆盖字段"),
  column("notes", "备注"),
];

const COLUMN_BY_KEY = new Map(COST_COLUMNS.map(item => [String(item.key), item]));
const FILTERABLE_COLUMNS = COST_COLUMNS.filter(item => item.key !== "asin");
const FILTER_DEFAULT_ON: (keyof CostManagementItem)[] = [
  "product_level", "life_cycle", "product_type", "status", "sea_profit", "sea_margin",
];

const FILTER_OPTIONS: Partial<Record<keyof CostManagementItem, { label: string; value: string }[]>> = {
  product_level: [
    ...LEVELS.map(value => ({ label: `${value} 级`, value })),
    { label: "未定级", value: EMPTY_FILTER_VALUE },
  ],
  life_cycle: [
    ...LIFECYCLES.map(value => ({ label: value, value })),
    { label: "未知（空值）", value: EMPTY_FILTER_VALUE },
  ],
  product_type: [
    ...PRODUCT_TYPES.map(value => ({ label: value, value })),
    { label: "未分类", value: EMPTY_FILTER_VALUE },
  ],
  status: [
    { label: "在售", value: "true" },
    { label: "停用", value: "false" },
  ],
  freight_basis: [
    { label: "按最大重量", value: "weight" },
    { label: "四源均缺失", value: "missing_weight" },
  ],
  storage_fee_basis: [
    { label: "手工覆盖", value: "override" },
    { label: "按体积", value: "volume" },
    { label: "缺尺寸兜底", value: "fallback" },
  ],
};

const CNY_KEYS = new Set([
  "cost_cny", "freight_sea_cny", "freight_air_cny", "freight_express_cny",
]);
const USD_KEYS = new Set([
  "price", "unit_cost_usd", "sorting_fee", "referral_fee", "packing_fee", "inbound_fee",
  "storage_fee", "storage_rate_usd_per_cf", "ad_fee", "return_loss", "over_threshold_loss",
  "misc_fee", "sea_freight_usd", "sea_mc", "sea_profit", "air_freight_usd", "air_mc",
  "air_profit", "express_freight_usd", "express_mc", "express_profit",
]);
const MARGIN_KEYS = new Set(["sea_margin", "air_margin", "express_margin"]);
const BOOLEAN_KEYS = new Set([
  "is_peak", "is_storage_peak", "sea_profitable", "air_profitable",
  "express_profitable", "all_profitable",
]);
const STICKY_COLUMN_WIDTH: Partial<Record<keyof CostManagementItem, number>> = {
  asin: 118,
  product_name: 220,
};
const CHANNEL_COLUMN_GROUP: Partial<Record<keyof CostManagementItem, "sea" | "air" | "express">> = {
  sea_profit: "sea",
  sea_margin: "sea",
  air_profit: "air",
  air_margin: "air",
  express_profit: "express",
  express_margin: "express",
};
const CHANNEL_CELL_BG = {
  sea: "rgba(14, 165, 233, 0.08)",
  air: "rgba(99, 102, 241, 0.08)",
  express: "rgba(245, 158, 11, 0.10)",
};
const CHANNEL_HEADER_BG = {
  sea: "rgba(14, 165, 233, 0.18)",
  air: "rgba(99, 102, 241, 0.18)",
  express: "rgba(245, 158, 11, 0.22)",
};

function money(value: unknown, symbol: "$" | "¥"): string {
  const number = Number(value);
  return value == null || !Number.isFinite(number)
    ? "-"
    : `${symbol}${number.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function costCellValue(item: CostManagementItem, key: keyof CostManagementItem): string {
  const value = item[key];
  if (CNY_KEYS.has(String(key))) return money(value, "¥");
  if (USD_KEYS.has(String(key))) return money(value, "$");
  if (MARGIN_KEYS.has(String(key))) {
    const number = Number(value);
    return value == null || !Number.isFinite(number) ? "-" : `${(number * 100).toFixed(1)}%`;
  }
  if (key === "status") return value ? "在售" : "停用";
  if (key === "freight_basis") return value === "weight" ? "按最大重量" : value === "missing_weight" ? "四源均缺失" : "-";
  if (key === "storage_fee_basis") {
    return value === "override" ? "手工覆盖" : value === "volume" ? "按体积" : value === "fallback" ? "缺尺寸兜底" : "-";
  }
  if (key === "is_peak") return value ? "旺季" : "淡季";
  if (key === "is_storage_peak") return value ? "旺季" : "淡季";
  if (BOOLEAN_KEYS.has(String(key))) return value ? "是" : "否";
  if (key === "overridden") {
    const keys = String(value ?? "").split(",").filter(Boolean);
    return keys.length
      ? keys.map(field => COLUMN_BY_KEY.get(field)?.label ?? field).join("、")
      : "无";
  }
  if (value == null || value === "") return "-";
  const number = Number(value);
  if (key === "weight_kg") return Number.isFinite(number) ? number.toFixed(3) : String(value);
  if (key === "length_cm" || key === "width_cm" || key === "height_cm") {
    return Number.isFinite(number) ? number.toFixed(2) : String(value);
  }
  if (key === "storage_volume_cf") return Number.isFinite(number) ? number.toFixed(4) : String(value);
  if (key === "exchange_rate") return Number.isFinite(number) ? number.toFixed(4) : String(value);
  return String(value);
}

function selectedFilterValues(value?: FilterVal): string[] {
  if (!value) return [];
  if (value.op === "in") return value.values;
  if (value.op === "eq" && String(value.value ?? "").trim()) return [value.value];
  return [];
}

function filterSetSignature(filters: Record<string, FilterVal>): string {
  return JSON.stringify(Object.entries(filters).sort(([a], [b]) => a.localeCompare(b)));
}

function invalidNumericRange(value?: FilterVal): boolean {
  if (!value || value.op !== "range" || value.min === undefined || value.max === undefined) return false;
  if (String(value.min).trim() === "" || String(value.max).trim() === "") return false;
  const min = Number(value.min);
  const max = Number(value.max);
  return Number.isFinite(min) && Number.isFinite(max) && min > max;
}

function serializeFilters(filters: Record<string, FilterVal>): string | undefined {
  const entries = Object.entries(filters).filter(([, value]) => {
    if (value.op === "like" || value.op === "eq") return String(value.value ?? "").trim() !== "";
    if (value.op === "in") return value.values.length > 0;
    return String(value.min ?? "").trim() !== "" || String(value.max ?? "").trim() !== "";
  }).map(([field, value]) => ({ field, ...value }));
  return entries.length ? JSON.stringify(entries) : undefined;
}

function loadFilterVisibility(): Record<string, boolean> {
  const defaults = Object.fromEntries(FILTER_DEFAULT_ON.map(key => [key, true]));
  try {
    const raw = localStorage.getItem(FILTER_STORAGE_KEY);
    const saved = raw ? JSON.parse(raw) : null;
    return saved && typeof saved === "object" ? { ...defaults, ...saved } : defaults;
  } catch {
    return defaults;
  }
}

function filterSummary(filters: Record<string, FilterVal>): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(filters)) {
    const label = COLUMN_BY_KEY.get(key)?.label ?? key;
    if (value.op === "range") {
      if (String(value.min ?? "").trim() || String(value.max ?? "").trim()) {
        parts.push(`${label} ${value.min || "*"}~${value.max || "*"}`);
      }
    } else if (value.op === "in") {
      if (value.values.length) parts.push(`${label} ${value.values.join(" / ")}`);
    } else if (String(value.value ?? "").trim()) {
      const definition = COLUMN_BY_KEY.get(key);
      const option = FILTER_OPTIONS[key as keyof CostManagementItem]
        ?.find(option => option.value === value.value);
      const shown = option?.label
        ?? (definition?.filterKind === "boolean"
          ? (value.value === "true" ? "是" : "否")
          : value.value);
      parts.push(`${label} ${shown}`);
    }
  }
  return parts.join(" ｜ ");
}

export default function ProductCostsPage() {
  const [data, setData] = useState<CostManagementPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [clientReady, setClientReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [keywordDraft, setKeywordDraft] = useState("");
  const [appliedKeyword, setAppliedKeyword] = useState("");
  const [filters, setFilters] = useState<Record<string, FilterVal>>({
    status: { op: "eq", value: "true" },
  });
  const [appliedFilters, setAppliedFilters] = useState<Record<string, FilterVal>>({
    status: { op: "eq", value: "true" },
  });
  const [appliedStatus, setAppliedStatus] = useState(true);
  const [filterVisibility, setFilterVisibility] = useState<Record<string, boolean>>(loadFilterVisibility);
  const [showColumnConfig, setShowColumnConfig] = useState(false);
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(50);
  const [showImport, setShowImport] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importing, setImporting] = useState(false);
  const [importMessage, setImportMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [exportingMode, setExportingMode] = useState<"template" | "data" | null>(null);
  const loadSeq = useRef(0);
  const tableWrapRef = useRef<HTMLDivElement | null>(null);
  const scrollRestoreRef = useRef<number | null>(null);
  const {
    visibility, visibleColumns, toggleColumn, setAll, reset,
  } = useColumnVisibility(COLUMN_STORAGE_KEY, COST_COLUMNS);

  useEffect(() => { setClientReady(true); }, []);

  const load = useCallback((keepScroll = false) => {
    if (keepScroll) scrollRestoreRef.current = tableWrapRef.current?.scrollTop ?? 0;
    const seq = ++loadSeq.current;
    setLoading(true);
    setError(null);
    api.products.cost.list({
      skip: page * pageSize,
      limit: pageSize,
      keyword: appliedKeyword || undefined,
      status: appliedStatus,
      filters: serializeFilters(appliedFilters),
    })
      .then(result => {
        if (seq === loadSeq.current) setData(result);
      })
      .catch(err => {
        if (seq === loadSeq.current) {
          setData(null);
          setError(err instanceof Error ? err.message : "加载产品成本失败");
        }
      })
      .finally(() => {
        if (seq === loadSeq.current) setLoading(false);
      });
  }, [appliedFilters, appliedKeyword, appliedStatus, page, pageSize]);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (loading || scrollRestoreRef.current == null) return;
    const scrollTop = scrollRestoreRef.current;
    scrollRestoreRef.current = null;
    const frame = requestAnimationFrame(() => {
      if (tableWrapRef.current) tableWrapRef.current.scrollTop = scrollTop;
    });
    return () => cancelAnimationFrame(frame);
  }, [data, loading]);

  const total = data?.total ?? 0;
  const products = data?.items ?? [];
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const pending = keywordDraft.trim() !== appliedKeyword
    || filterSetSignature(filters) !== filterSetSignature(appliedFilters);
  const stickyOffsets = new Map<string, number>();
  let stickyOffset = 0;
  for (const item of visibleColumns) {
    const width = STICKY_COLUMN_WIDTH[item.key];
    if (!width) break;
    stickyOffsets.set(String(item.key), stickyOffset);
    stickyOffset += width;
  }
  const lastStickyKey = [...stickyOffsets.keys()].at(-1);

  const applyFilters = () => {
    const invalid = Object.entries(filters).find(([, value]) => invalidNumericRange(value));
    if (invalid) {
      setError(`${COLUMN_BY_KEY.get(invalid[0])?.label ?? invalid[0]}：最小值不能大于最大值`);
      return;
    }
    setError(null);
    setAppliedKeyword(keywordDraft.trim());
    setAppliedFilters({ ...filters });
    const statusValue = selectedFilterValues(filters.status)[0];
    setAppliedStatus(statusValue !== "false");
    setPage(0);
  };

  const resetFilters = () => {
    const next = { status: { op: "eq" as const, value: "true" } };
    setError(null);
    setKeywordDraft("");
    setAppliedKeyword("");
    setFilters(next);
    setAppliedFilters(next);
    setAppliedStatus(true);
    setPage(0);
  };

  const setFilterValue = (key: keyof CostManagementItem, value: FilterVal) => {
    setError(null);
    setFilters(prev => {
      const empty = value.op === "like" || value.op === "eq"
        ? String(value.value ?? "").trim() === ""
        : value.op === "in"
          ? value.values.length === 0
          : String(value.min ?? "").trim() === "" && String(value.max ?? "").trim() === "";
      const next = { ...prev };
      if (empty) delete next[key];
      else next[key] = value;
      return next;
    });
  };

  const cancelFilter = (key: keyof CostManagementItem) => {
    setFilters(prev => {
      const next = { ...prev };
      if (appliedFilters[key]) next[key] = appliedFilters[key];
      else delete next[key];
      return next;
    });
  };

  const persistFilterVisibility = (next: Record<string, boolean>) => {
    setFilterVisibility(next);
    try {
      localStorage.setItem(FILTER_STORAGE_KEY, JSON.stringify(next));
    } catch {
      /* 本机存储不可用时仅保留当前会话状态 */
    }
  };

  const toggleFilterColumn = (key: string) => {
    const next = { ...filterVisibility, [key]: !filterVisibility[key] };
    persistFilterVisibility(next);
    if (!next[key]) {
      setFilters(prev => Object.fromEntries(Object.entries(prev).filter(([field]) => field !== key)));
      setAppliedFilters(prev => Object.fromEntries(Object.entries(prev).filter(([field]) => field !== key)));
      if (key === "status") setAppliedStatus(true);
      setPage(0);
    }
  };

  const setAllFilterColumns = (value: boolean) => {
    const next = Object.fromEntries(FILTERABLE_COLUMNS.map(item => [item.key, value]));
    if (value) next.status = true;
    persistFilterVisibility(next);
    if (!value) {
      setFilters({});
      setAppliedFilters({});
      setAppliedStatus(true);
      setPage(0);
    }
  };

  const resetFilterColumns = () => {
    const next = {
      ...Object.fromEntries(FILTERABLE_COLUMNS.map(item => [item.key, false])),
      ...Object.fromEntries(FILTER_DEFAULT_ON.map(key => [key, true])),
    };
    persistFilterVisibility(next);
    const allowed = new Set(Object.entries(next).filter(([, shown]) => shown).map(([key]) => key));
    setFilters(prev => Object.fromEntries(Object.entries(prev).filter(([key]) => allowed.has(key))));
    setAppliedFilters(prev => Object.fromEntries(Object.entries(prev).filter(([key]) => allowed.has(key))));
    setPage(0);
  };

  const renderFilterInput = (item: CostColumn) => {
    const key = item.key;
    const value = filters[key];
    if (key === "status") {
      const current = selectedFilterValues(value)[0] || "true";
      return (
        <ColumnFilterPopover
          label={item.label}
          summary={`状态：${current === "false" ? "停用" : "在售"}`}
          active={Boolean(value)}
          pending={pending}
          onSearch={applyFilters}
          onCancel={() => cancelFilter(key)}
        >
          <select
            value={current}
            onChange={event => setFilterValue(key, { op: "eq", value: event.target.value })}
            className="w-full px-2 py-1.5 rounded border text-xs"
            style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}
          >
            {FILTER_OPTIONS.status?.map(option => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </ColumnFilterPopover>
      );
    }

    if (item.filterKind === "select") {
      const current = selectedFilterValues(value)[0] || "";
      const options = FILTER_OPTIONS[key] ?? [];
      return (
        <ColumnFilterPopover
          label={item.label}
          summary={current ? `${item.label}：${options.find(option => option.value === current)?.label ?? current}` : `全部${item.label}`}
          active={Boolean(current)}
          pending={pending}
          onSearch={applyFilters}
          onCancel={() => cancelFilter(key)}
        >
          <select
            value={current}
            onChange={event => setFilterValue(key, { op: "eq", value: event.target.value })}
            className="w-full px-2 py-1.5 rounded border text-xs"
            style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}
          >
            <option value="">全部{item.label}</option>
            {options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
          </select>
        </ColumnFilterPopover>
      );
    }

    if (item.filterKind === "boolean") {
      const current = selectedFilterValues(value)[0] || "";
      return (
        <ColumnFilterPopover
          label={item.label}
          summary={current ? `${item.label}：${current === "true" ? "是" : "否"}` : `全部${item.label}`}
          active={Boolean(current)}
          pending={pending}
          onSearch={applyFilters}
          onCancel={() => cancelFilter(key)}
        >
          <select
            value={current}
            onChange={event => setFilterValue(key, { op: "eq", value: event.target.value })}
            className="w-full px-2 py-1.5 rounded border text-xs"
            style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}
          >
            <option value="">全部{item.label}</option>
            <option value="true">是</option>
            <option value="false">否</option>
          </select>
        </ColumnFilterPopover>
      );
    }

    if (item.filterKind === "number") {
      const rangeMin = value?.op === "range" ? value.min ?? "" : "";
      const rangeMax = value?.op === "range" ? value.max ?? "" : "";
      return (
        <ColumnFilterPopover
          label={item.label}
          summary={rangeMin || rangeMax ? `${rangeMin || "*"} ~ ${rangeMax || "*"}` : `全部${item.label}`}
          active={Boolean(rangeMin || rangeMax)}
          pending={pending}
          onSearch={applyFilters}
          onCancel={() => cancelFilter(key)}
        >
          <div className="flex items-center gap-2">
            <input
              type="number"
              value={rangeMin}
              placeholder="最小"
              onChange={event => setFilterValue(key, { op: "range", min: event.target.value, max: rangeMax })}
              className="w-full px-2 py-1.5 rounded border text-xs"
              style={{
                backgroundColor: "var(--bg-secondary)",
                borderColor: invalidNumericRange(value) ? "var(--accent-red)" : "var(--border-color)",
                color: "var(--text-primary)",
              }}
            />
            <span style={{ color: "var(--text-tertiary)" }}>~</span>
            <input
              type="number"
              value={rangeMax}
              placeholder="最大"
              onChange={event => setFilterValue(key, { op: "range", min: rangeMin, max: event.target.value })}
              className="w-full px-2 py-1.5 rounded border text-xs"
              style={{
                backgroundColor: "var(--bg-secondary)",
                borderColor: invalidNumericRange(value) ? "var(--accent-red)" : "var(--border-color)",
                color: "var(--text-primary)",
              }}
            />
          </div>
        </ColumnFilterPopover>
      );
    }

    const textValue = value && (value.op === "like" || value.op === "eq") ? String(value.value ?? "") : "";
    return (
      <ColumnFilterPopover
        label={item.label}
        summary={textValue ? `${item.label}：${textValue}` : `全部${item.label}`}
        active={Boolean(textValue)}
        pending={pending}
        onSearch={applyFilters}
        onCancel={() => cancelFilter(key)}
      >
        <input
          type="text"
          value={textValue}
          placeholder={`输入${item.label}筛选内容`}
          onChange={event => setFilterValue(key, { op: "like", value: event.target.value })}
          className="w-full px-2 py-1.5 rounded border text-xs"
          style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}
        />
      </ColumnFilterPopover>
    );
  };

  const startExport = async (mode: "template" | "data") => {
    setExportingMode(mode);
    setError(null);
    setNotice(null);
    try {
      const summary = mode === "template"
        ? "导入模板"
        : `全字段数据｜${filterSummary(appliedFilters) || "全部"}${appliedKeyword ? `｜关键词 ${appliedKeyword}` : ""}`;
      const job = await api.exportCenter.create({
        source: "product_costs",
        params: {
          keyword: appliedKeyword || undefined,
          status: appliedStatus,
          filters: serializeFilters(appliedFilters),
          mode,
        },
        fields: [],
        summary,
        source_path: "/product-costs",
      });
      setNotice(`已提交${mode === "template" ? "模板" : "数据"}导出任务 ${job.job_id}，完成后自动下载，也可在导出中心查看。`);
      watchExportJob(job.job_id, {
        onDone: (finished: ExportJob, downloadError?: string) => {
          setNotice(
            downloadError
              ? `导出已完成，但自动下载失败：${downloadError}。请到导出中心手动下载。`
              : `导出完成，已下载 ${finished.file_name || "Excel 文件"}。`,
          );
        },
        onFail: failed => setError(`导出失败：${failed.error_message || "生成文件失败"}`),
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "导出任务提交失败");
    } finally {
      setExportingMode(null);
    }
  };

  const chooseImportFile = (event: ChangeEvent<HTMLInputElement>) => {
    setImportFile(event.target.files?.[0] ?? null);
    setImportMessage(null);
  };

  const submitImport = async () => {
    if (!importFile) {
      setImportMessage({ ok: false, text: "请先选择 xlsx 或 xls 文件" });
      return;
    }
    setImporting(true);
    setImportMessage(null);
    try {
      const result = await api.products.cost.importTask(importFile);
      setImportMessage({
        ok: true,
        text: `${result.message}。任务号 ${result.task_id}，关闭窗口不会影响执行。`,
      });
      setImportFile(null);
    } catch (err) {
      setImportMessage({ ok: false, text: err instanceof Error ? err.message : "导入任务提交失败" });
    } finally {
      setImporting(false);
    }
  };

  if (!clientReady) {
    return <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>加载中...</div>;
  }

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
        <div>
          <h1 className="text-2xl font-bold">产品成本管理</h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-tertiary)" }}>
            展示产品成本、费用、三渠道运费、MC、利润及数据来源；支持任意字段筛选、显隐和导出。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => startExport("template")}
            disabled={exportingMode !== null}
            className="px-3 py-1.5 rounded-md text-sm font-medium"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}
          >
            {exportingMode === "template" ? "提交中..." : "模板导出"}
          </button>
          <button
            type="button"
            onClick={() => { setShowImport(true); setImportMessage(null); }}
            className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
            style={{ backgroundColor: "var(--accent-green)" }}
          >
            成本表导入
          </button>
          <TableToolbar
            onRefresh={() => load(true)}
            refreshing={loading}
            helpDocId="page-product-costs"
            helpLabel="帮助：产品成本管理使用教程"
            onExport={() => startExport("data")}
            exporting={exportingMode === "data"}
            onOpenColumnConfig={() => setShowColumnConfig(true)}
            columnConfigOpen={showColumnConfig}
          />
        </div>
      </div>

      <div className="card mb-4">
        <div className="flex flex-wrap items-end gap-2">
          <label className="text-sm min-w-[250px] flex-1">
            <span className="block mb-1 font-medium">ASIN / 产品名称</span>
            <input
              value={keywordDraft}
              onChange={event => setKeywordDraft(event.target.value)}
              onKeyDown={event => { if (event.key === "Enter") applyFilters(); }}
              placeholder="输入 ASIN 或产品名称"
              className="w-full px-3 py-1.5 rounded-md"
              style={{ backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
            />
          </label>
          {FILTERABLE_COLUMNS.filter(item => filterVisibility[item.key]).map(item => (
            <div key={item.key} className="text-sm">
              <span className="block mb-1 font-medium text-xs" style={{ color: "var(--text-tertiary)" }}>{item.label}</span>
              {renderFilterInput(item)}
            </div>
          ))}
          <button
            type="button"
            onClick={resetFilters}
            className="px-3 py-1.5 rounded-md text-sm"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}
          >
            重置
          </button>
          <button
            type="button"
            onClick={applyFilters}
            className="px-4 py-1.5 rounded-md text-sm font-medium text-white"
            style={{ backgroundColor: "var(--accent-blue)" }}
          >
            查询
          </button>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 mt-3 text-xs" style={{ color: "var(--text-tertiary)" }}>
          <span>
            共 <strong style={{ color: "var(--text-primary)" }}>{total}</strong> 个产品
            {filterSummary(appliedFilters) ? ` ｜ ${filterSummary(appliedFilters)}` : ""}
          </span>
          <span>
            已显示 {visibleColumns.length} / {COST_COLUMNS.length} 个字段，
            已启用 {FILTERABLE_COLUMNS.filter(item => filterVisibility[item.key]).length} 个字段筛选
          </span>
        </div>
        {pending && (
          <p className="text-xs mt-2" style={{ color: "var(--accent-orange, #f59e0b)" }}>
            当前有未应用的筛选改动，点击任一【搜索】或【查询】应用全部条件。
          </p>
        )}
      </div>

      {error && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-red)", color: "var(--accent-red)" }}>{error}</div>}
      {notice && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-green)" }}>{notice}</div>}

      <div ref={tableWrapRef} className="data-table-wrap" style={{ maxHeight: "calc(100vh - 285px)" }}>
        <table className="data-table data-table-striped data-table-compact">
          <thead>
            <tr>
              {visibleColumns.map(item => {
                const stickyLeft = stickyOffsets.get(String(item.key));
                const channel = CHANNEL_COLUMN_GROUP[item.key];
                return (
                  <th key={item.key}
                    className={[
                      item.align === "right" ? "text-right" : item.align === "center" ? "text-center" : "text-left",
                      stickyLeft !== undefined ? "cost-sticky-col" : "",
                      lastStickyKey === String(item.key) ? "cost-sticky-edge" : "",
                    ].join(" ")}
                    style={stickyLeft !== undefined ? {
                      left: stickyLeft,
                      width: STICKY_COLUMN_WIDTH[item.key],
                      minWidth: STICKY_COLUMN_WIDTH[item.key],
                      maxWidth: STICKY_COLUMN_WIDTH[item.key],
                    } : channel ? {
                      backgroundColor: CHANNEL_HEADER_BG[channel],
                    } : undefined}>
                    {item.label}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {products.map(item => (
              <tr key={item.asin}>
                {visibleColumns.map(columnItem => {
                  const key = columnItem.key;
                  const stickyLeft = stickyOffsets.get(String(key));
                  const channel = CHANNEL_COLUMN_GROUP[key];
                  const visualStyle = stickyLeft !== undefined ? {
                    left: stickyLeft,
                    width: STICKY_COLUMN_WIDTH[key],
                    minWidth: STICKY_COLUMN_WIDTH[key],
                    maxWidth: STICKY_COLUMN_WIDTH[key],
                  } : channel ? {
                    backgroundColor: CHANNEL_CELL_BG[channel],
                  } : undefined;
                  const visualClass = [
                    stickyLeft !== undefined ? "cost-sticky-col" : "",
                    lastStickyKey === String(key) ? "cost-sticky-edge" : "",
                  ].join(" ");
                  if (key === "asin") {
                    return (
                      <td key={key} className={`font-mono text-xs whitespace-nowrap ${visualClass}`} style={visualStyle}>
                        <Link href={`/products/${item.asin}`} className="underline" style={{ color: "var(--accent-blue)" }}>
                          {item.asin}
                        </Link>
                      </td>
                    );
                  }
                  if (key === "product_name") {
                    return (
                      <td key={key} className={`whitespace-nowrap overflow-hidden text-ellipsis ${visualClass}`}
                        style={visualStyle} title={item.product_name || ""}>
                        {item.product_name || "-"}
                      </td>
                    );
                  }
                  if (key === "status") {
                    return (
                      <td key={key} className={`text-center whitespace-nowrap ${visualClass}`} style={visualStyle}>
                        <span className={`inline-block w-2 h-2 rounded-full mr-1 ${item.status ? "bg-green-500" : "bg-red-400"}`} />
                        {item.status ? "在售" : "停用"}
                      </td>
                    );
                  }
                  if (key === "product_level") {
                    return (
                      <td key={key} className={`text-center ${visualClass}`} style={visualStyle}>
                        {item.product_level || "-"}
                      </td>
                    );
                  }
                  if (key === "all_profitable") {
                    return (
                      <td key={key} className={`text-center ${visualClass}`} style={visualStyle}>
                        <span
                          className="px-2 py-0.5 rounded text-xs font-medium"
                          style={{
                            color: item.all_profitable ? "var(--accent-green)" : "var(--accent-red)",
                            backgroundColor: item.all_profitable ? "rgba(22,101,52,.10)" : "rgba(220,38,38,.10)",
                          }}
                        >
                          {item.all_profitable ? "是" : "否"}
                        </span>
                      </td>
                    );
                  }
                  return (
                    <td
                      key={key}
                      className={`whitespace-nowrap ${columnItem.align === "right" ? "text-right" : columnItem.align === "center" ? "text-center" : "text-left"} ${visualClass}`}
                      style={visualStyle}
                      title={costCellValue(item, key)}
                    >
                      {costCellValue(item, key)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
        {!loading && products.length === 0 && (
          <div className="text-center py-12 text-sm" style={{ color: "var(--text-tertiary)" }}>没有符合条件的产品</div>
        )}
        {loading && products.length === 0 && (
          <div className="text-center py-12 text-sm" style={{ color: "var(--text-tertiary)" }}>加载中...</div>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 mt-4 text-sm">
        <label className="flex items-center gap-2" style={{ color: "var(--text-secondary)" }}>
          每页
          <select
            value={pageSize}
            onChange={event => { setPageSize(Number(event.target.value)); setPage(0); }}
            className="px-2 py-1 rounded"
            style={{ backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
          >
            {PAGE_SIZES.map(size => <option key={size} value={size}>{size}</option>)}
          </select>
          条
        </label>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={page === 0}
            onClick={() => setPage(value => Math.max(0, value - 1))}
            className="px-3 py-1 rounded"
            style={{ backgroundColor: "var(--bg-tertiary)", color: page === 0 ? "var(--text-tertiary)" : "var(--text-primary)" }}
          >
            上一页
          </button>
          <span style={{ color: "var(--text-secondary)" }}>{page + 1} / {totalPages}</span>
          <button
            type="button"
            disabled={page + 1 >= totalPages}
            onClick={() => setPage(value => Math.min(totalPages - 1, value + 1))}
            className="px-3 py-1 rounded"
            style={{ backgroundColor: "var(--bg-tertiary)", color: page + 1 >= totalPages ? "var(--text-tertiary)" : "var(--text-primary)" }}
          >
            下一页
          </button>
        </div>
      </div>

      {showColumnConfig && (
        <ColumnConfigModal
          columns={COST_COLUMNS}
          visibility={visibility}
          onToggle={toggleColumn}
          onSetAll={setAll}
          onReset={reset}
          onClose={() => setShowColumnConfig(false)}
          hint="勾选需要显示的字段，并在下方选择字段筛选控件；配置会记忆在本机。"
          filterColumns={FILTERABLE_COLUMNS}
          filterVisibility={filterVisibility}
          onToggleFilter={toggleFilterColumn}
          onFilterSetAll={setAllFilterColumns}
          onFilterReset={resetFilterColumns}
        />
      )}

      {showImport && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ backgroundColor: "rgba(15,23,42,0.5)" }}
          onClick={() => setShowImport(false)}
        >
          <div
            className="card w-full max-w-xl"
            style={{ backgroundColor: "var(--bg-secondary)" }}
            onClick={event => event.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-4 mb-4">
              <div>
                <h2 className="text-lg font-semibold">成本表导入</h2>
                <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                  按 ASIN 更新成本表覆盖字段。任务提交后进入队列，数据库回读核验通过才标记成功。
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowImport(false)}
                className="w-8 h-8 rounded-md text-lg leading-none"
                style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}
                aria-label="关闭导入窗口"
              >
                ×
              </button>
            </div>
            <label
              className="block rounded-lg p-5 text-center cursor-pointer"
              style={{ border: "1px dashed var(--border-color)", backgroundColor: "var(--bg-tertiary)" }}
            >
              <input type="file" accept=".xlsx,.xls" className="hidden" onChange={chooseImportFile} />
              <div className="text-sm font-medium">{importFile ? importFile.name : "选择成本表 Excel"}</div>
              <div className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                支持 xlsx / xls，必须包含 ASIN 列；建议先使用“模板导出”
              </div>
            </label>
            <p className="text-xs mt-3 leading-5" style={{ color: "var(--text-tertiary)" }}>
              支持字段：售价、采购总成本、汇率、包装长宽高、毛重、三渠道运费、FBA/分拣费、佣金、P卡、
              入库配置费、仓储费、广告费、退货成本、超阈值亏损、附加费和备注。
              附加费仅展示，已包含在FBA/分拣费中，不重复计入利润。
            </p>
            {importMessage && (
              <div
                className="mt-4 rounded-md px-3 py-2 text-sm"
                style={{
                  color: importMessage.ok ? "var(--accent-green)" : "var(--accent-red)",
                  backgroundColor: "var(--bg-tertiary)",
                }}
              >
                {importMessage.text}
              </div>
            )}
            <div className="flex justify-end gap-2 mt-5">
              <button
                type="button"
                onClick={() => setShowImport(false)}
                className="px-4 py-1.5 rounded-md text-sm"
                style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}
              >
                关闭
              </button>
              <button
                type="button"
                onClick={submitImport}
                disabled={importing || !importFile}
                className="px-4 py-1.5 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: importing || !importFile ? "#94a3b8" : "var(--accent-green)" }}
              >
                {importing ? "提交中..." : "确认导入"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
