"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  type FestivalCalendar,
  type FestivalCalendarImportResult,
  type FestivalCalendarImportValidation,
  type FestivalCalendarPayload,
  type FestivalCalendarYears,
  type LifecycleApplyResult,
  type LifecycleDistribution,
  type LifecycleStats,
} from "@/lib/api";

const PHASES = [
  { phase: "启动期", strategy: "小批测试", color: "#dbeafe" },
  { phase: "增长期", strategy: "逐步增加采购", color: "#dcfce7" },
  { phase: "热卖期", strategy: "保证不断货", color: "#fef3c7" },
  { phase: "成熟期", strategy: "稳定补货", color: "#f1f5f9" },
  { phase: "下降期", strategy: "减少采购/不采购", color: "#ffe4e6" },
];

const LEVELS = [
  { lv: "S", sales: "≥5000" },
  { lv: "A", sales: "2000-4999" },
  { lv: "B", sales: "1000-1999" },
  { lv: "C", sales: "300-999" },
  { lv: "D", sales: "1-299" },
];

const CURRENT_YEAR = new Date().getFullYear();

const emptyForm = (year = CURRENT_YEAR): FestivalCalendarPayload => ({
  festival_year: year,
  festival: "",
  festival_en: "",
  listing_start: "",
  festival_date: "",
  festival_end: "",
  hot_period: "",
  hot_start_month: null,
  hot_end_month: null,
  launch_stage: "",
  growth_stage: "",
  mature_stage: "",
  decline_stage: "",
  notes: "",
});

function fmtDate(v?: string | null) {
  return v ? v.slice(0, 10) : "-";
}

export default function LifecyclePage() {
  const [stats, setStats] = useState<LifecycleStats | null>(null);
  const [dist, setDist] = useState<LifecycleDistribution | null>(null);
  const [yearView, setYearView] = useState<FestivalCalendarYears | null>(null);
  const [selectedYear, setSelectedYear] = useState(CURRENT_YEAR);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [editing, setEditing] = useState<FestivalCalendar | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<FestivalCalendarPayload>(() => emptyForm());
  const [importOpen, setImportOpen] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importValidation, setImportValidation] = useState<FestivalCalendarImportValidation | null>(null);
  const [importValidating, setImportValidating] = useState(false);
  const [importDragActive, setImportDragActive] = useState(false);
  const importInputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      const [s, d, y] = await Promise.all([
        api.products.lifecycleStats().catch(() => null),
        api.festivalCalendar.lifecycleDistribution("S,A").catch(() => null),
        api.festivalCalendar.years(CURRENT_YEAR).catch(() => null),
      ]);
      setStats(s);
      setDist(d);
      setYearView(y);
      if (y) {
        setSelectedYear(prev => y.years.some(item => item.year === prev) ? prev : y.center_year);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const flash = (type: "ok" | "err", text: string) => {
    setMsg({ type, text });
    setTimeout(() => setMsg(null), 5000);
  };

  const openAdd = () => {
    setEditing(null);
    setForm(emptyForm(selectedYear));
    setFormOpen(true);
  };

  const openEdit = (f: FestivalCalendar) => {
    setEditing(f);
    setForm({
      festival: f.festival,
      festival_en: f.festival_en ?? "",
      listing_start: f.listing_start ?? "",
      festival_date: f.festival_date ?? "",
      festival_end: f.festival_end ?? "",
      hot_period: f.hot_period ?? "",
      hot_start_month: f.hot_start_month,
      hot_end_month: f.hot_end_month,
      launch_stage: f.launch_stage ?? "",
      growth_stage: f.growth_stage ?? "",
      mature_stage: f.mature_stage ?? "",
      decline_stage: f.decline_stage ?? "",
      notes: f.notes ?? "",
      festival_year: f.festival_year,
    });
    setFormOpen(true);
  };

  const save = async () => {
    if (!form.festival?.trim()) {
      flash("err", "节日/主题 必填");
      return;
    }
    setBusy(true);
    try {
      const payload: FestivalCalendarPayload = { ...form, festival: form.festival.trim() };
      if (editing) {
        const { festival_year: _year, ...updatePayload } = payload;
        await api.festivalCalendar.update(editing.id, updatePayload);
        flash("ok", `已更新 ${editing.festival_year} 年度记录`);
      } else {
        await api.festivalCalendar.create(payload);
        flash("ok", `已在 ${selectedYear} 年度新增`);
      }
      setEditing(null);
      setForm(emptyForm(selectedYear));
      setFormOpen(false);
      await load();
    } catch (e) {
      flash("err", String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (f: FestivalCalendar) => {
    if (!window.confirm(`确定删除「${f.festival}」的去年、今年、下年三条记录？`)) return;
    setBusy(true);
    try {
      await api.festivalCalendar.remove(f.id);
      flash("ok", "已删除");
      await load();
    } catch (e) {
      flash("err", String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  };

  const openImport = () => {
    setImportFile(null);
    setImportValidation(null);
    setImportDragActive(false);
    setImportOpen(true);
  };

  const handleImportFile = (file: File | null) => {
    setImportFile(file);
    setImportValidation(null);
    if (file) void validateImport(file);
  };

  const validateImport = async (file: File) => {
    setImportValidating(true);
    setImportValidation(null);
    try {
      const result = await api.festivalCalendar.validateImportFile(file, selectedYear);
      setImportValidation(result);
    } catch (e) {
      setImportValidation({
        ok: false,
        can_import: false,
        requires_confirmation: false,
        festival_year: selectedYear,
        rows: 0,
        empty_series_keys: [],
        duplicate_series_keys: [],
        name_conflicts: [],
        warnings: [],
        errors: [String((e as Error).message || e)],
      });
    } finally {
      setImportValidating(false);
    }
  };

  const confirmImport = async () => {
    if (!importFile || !importValidation?.can_import) return;
    if (importValidation.requires_confirmation) {
      const confirmed = window.confirm(
        "检验发现空 series_key 或节日名称变更。确认后将创建新系列或覆盖对应系列的三年名称，是否继续？"
      );
      if (!confirmed) return;
    }
    setBusy(true);
    try {
      const result: FestivalCalendarImportResult = await api.festivalCalendar.importFile(
        importFile,
        selectedYear,
        importValidation.name_conflicts.length > 0,
        importValidation.empty_series_keys.length > 0
      );
      flash("ok", `导入成功：更新 ${result.updated} 条，新增 ${result.added} 条`);
      setImportOpen(false);
      setImportFile(null);
      setImportValidation(null);
      await load();
    } catch (e) {
      flash("err", String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  };

  const applyLifecycle = async () => {
    if (!window.confirm("按「节日时间点表 + 当前时间」重算 S/A 生命周期并写库？（无节日产品跳过，保持原值）")) return;
    setBusy(true);
    try {
      const r: LifecycleApplyResult = await api.festivalCalendar.applyLifecycle("S,A");
      flash("ok", `重算完成：匹配 ${r.matched} / 更新 ${r.updated} / 未匹配 ${r.fallback}`);
      await load();
    } catch (e) {
      flash("err", String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  };

  const countOf = (map: Record<string, number> | undefined, label: string) => map?.[label] ?? 0;
  const arrCountOf = (list: { label: string; count: number }[] | undefined, label: string) =>
    list?.find(x => x.label === label)?.count ?? 0;
  const total = dist?.total ?? 0;
  const festivals = yearView?.years.find(item => item.year === selectedYear)?.rows ?? [];

  return (
    <div>
      <h1 className="text-2xl font-bold mb-2">生命周期分析</h1>
      <p className="text-sm mb-6" style={{ color: "var(--text-tertiary)" }}>
        生命周期按「节日时间点表（节日 + 当前时间）」判定；无节日/匹配不到保持原值。
        当前统计（S/A 级）：{loading ? "加载中..." : `${total} 个产品，其中 ${dist?.fallback ?? 0} 个未匹配`}
      </p>

      {msg && (
        <div className={`card px-4 py-2 mb-4 text-sm ${msg.type === "ok" ? "" : ""}`}
          style={{ backgroundColor: msg.type === "ok" ? "#dcfce7" : "#ffe4e6", color: msg.type === "ok" ? "#166534" : "#991b1b" }}>
          {msg.text}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4 mb-6">
        {PHASES.map(item => (
          <div key={item.phase} className="card" style={{ borderLeft: `4px solid ${item.color}` }}>
            <div className="flex items-center justify-between mb-1">
              <h3 className="font-semibold text-sm">{item.phase}</h3>
              <span className="text-xs px-2 py-0.5 rounded" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                {loading ? "-" : countOf(dist?.by_lifecycle, item.phase)} 个
              </span>
            </div>
            <p className="text-xs mt-2" style={{ color: "var(--text-tertiary)" }}>策略：{item.strategy}</p>
          </div>
        ))}
      </div>

      <div className="card mb-6">
        <h2 className="text-lg font-semibold mb-3">等级分布（全量启用产品）</h2>
        <div className="grid grid-cols-5 gap-3 text-sm text-center">
          {LEVELS.map(item => (
            <div key={item.lv} className="p-3 rounded-md" style={{ backgroundColor: "var(--bg-tertiary)" }}>
              <p className="text-lg font-bold">{item.lv}</p>
              <p className="text-xs mt-1">{item.sales}</p>
              <p className="text-xs mt-1 font-medium">{loading ? "-" : arrCountOf(stats?.by_product_level, item.lv)} 个</p>
            </div>
          ))}
        </div>
      </div>

      <div className="card mb-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-lg font-semibold">节日生命周期时间点（festival_calendar）</h2>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              三张年度表均支持编辑；系统计算仍固定读取今年数据。跨年节日的具体日期可以落在下一年。
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={openAdd} className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
              style={{ backgroundColor: "var(--accent-blue)" }}>＋ 新增</button>
            <button onClick={() => api.festivalCalendar.downloadTemplate().catch(e => flash("err", String((e as Error).message || e)))}
              className="px-3 py-1.5 rounded-md text-sm font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>下载模板</button>
            <button onClick={() => api.festivalCalendar.exportYear(selectedYear).catch(e => flash("err", String((e as Error).message || e)))}
              className="px-3 py-1.5 rounded-md text-sm font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>
              导出当前表
            </button>
            <button onClick={openImport} className="px-3 py-1.5 rounded-md text-sm font-medium"
              style={{ backgroundColor: "var(--bg-tertiary)" }}>导入当前年度</button>
            <button onClick={applyLifecycle} disabled={busy} className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
              style={{ backgroundColor: busy ? "#94a3b8" : "var(--accent-green, #16a34a)" }}>
              {busy ? "处理中..." : "按节日时间点重算 S/A 生命周期"}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap gap-2 mb-4" role="tablist" aria-label="节日生命周期年度">
          {(yearView?.years ?? []).map(item => {
            const active = item.year === selectedYear;
            return (
              <button
                key={item.year}
                role="tab"
                aria-selected={active}
                onClick={() => setSelectedYear(item.year)}
                className="px-4 py-2 rounded-md text-sm font-medium border"
                style={{
                  backgroundColor: active ? "var(--accent-blue)" : "var(--bg-secondary)",
                  color: active ? "#fff" : "var(--text-primary)",
                  borderColor: active ? "var(--accent-blue)" : "var(--border-color)",
                }}
              >
                {item.label} · {item.year}
                <span className="ml-2 text-xs opacity-80">{item.rows.length} 条</span>
              </button>
            );
          })}
        </div>

        <div className="overflow-x-auto">
          <table className="data-table data-table-striped">
            <thead><tr>
              <th className="text-left">节日/主题</th>
              <th className="text-center">编辑状态</th>
              <th className="text-left">上架开售</th>
              <th className="text-left">节日时间</th>
              <th className="text-left">结束时间</th>
              <th className="text-center">启动期</th>
              <th className="text-center">增长期</th>
              <th className="text-center">热卖期</th>
              <th className="text-center">成熟期</th>
              <th className="text-center">下降期</th>
              <th className="text-center">操作</th>
            </tr></thead>
            <tbody>
              {festivals.map(f => (
                <tr key={f.id}>
                  <td className="py-2 pr-3 font-medium">{f.festival}</td>
                  <td className="py-2 pr-3 text-center">
                    <span
                      className="px-2 py-0.5 rounded text-[11px]"
                      style={{
                        backgroundColor: f.is_manual ? "#fef3c7" : "var(--bg-tertiary)",
                        color: f.is_manual ? "#92400e" : "var(--text-tertiary)",
                      }}
                    >
                      {f.is_manual ? "手工调整" : "自动同步"}
                    </span>
                  </td>
                  <td className="py-2 pr-3 text-xs font-mono">{fmtDate(f.listing_start)}</td>
                  <td className="py-2 pr-3 text-xs font-mono">{fmtDate(f.festival_date)}</td>
                  <td className="py-2 pr-3 text-xs font-mono">{fmtDate(f.festival_end)}</td>
                  <td className="py-2 pr-3 text-center text-xs">{f.launch_stage || "-"}</td>
                  <td className="py-2 pr-3 text-center text-xs">{f.growth_stage || "-"}</td>
                  <td className="py-2 pr-3 text-center text-xs">{f.hot_period || "-"}</td>
                  <td className="py-2 pr-3 text-center text-xs">{f.mature_stage || "-"}</td>
                  <td className="py-2 pr-3 text-center text-xs">{f.decline_stage || "-"}</td>
                  <td className="py-2 text-center whitespace-nowrap">
                    <button onClick={() => openEdit(f)} className="px-2 py-1 rounded text-xs font-medium mr-1"
                      style={{ backgroundColor: "var(--bg-tertiary)" }}>编辑</button>
                    <button onClick={() => remove(f)} className="px-2 py-1 rounded text-xs font-medium"
                      style={{ backgroundColor: "#ffe4e6", color: "#991b1b" }}>删除</button>
                  </td>
                </tr>
              ))}
              {!loading && festivals.length === 0 && (
                <tr><td colSpan={11} className="py-8 text-center" style={{ color: "var(--text-tertiary)" }}>该年度暂无节日时间点数据</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {formOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center" style={{ backgroundColor: "rgba(15,23,42,0.5)" }}>
          <div className="card w-full max-w-3xl max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-semibold mb-4">
              {editing ? `编辑：${editing.festival}（${editing.festival_year}）` : `新增节日时间点（${selectedYear}）`}
            </h3>
            <div className="grid grid-cols-2 gap-3 text-sm">
              <label className="col-span-2">周期年份
                <input
                  className="w-full mt-1 p-2 rounded-md border"
                  style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-tertiary)" }}
                  value={form.festival_year ?? selectedYear}
                  readOnly
                />
              </label>
              <label className="col-span-2">节日/主题 *
                <input className="w-full mt-1 p-2 rounded-md border" style={{ borderColor: "var(--border-color)" }}
                  value={form.festival} onChange={e => setForm({ ...form, festival: e.target.value })} /></label>
              <label>亚马逊预计上架开售时间
                <input type="date" className="w-full mt-1 p-2 rounded-md border" style={{ borderColor: "var(--border-color)" }}
                  value={form.listing_start ? form.listing_start.slice(0, 10) : ""}
                  onChange={e => setForm({ ...form, listing_start: e.target.value })} /></label>
              <label>节日/主题时间
                <input type="date" className="w-full mt-1 p-2 rounded-md border" style={{ borderColor: "var(--border-color)" }}
                  value={form.festival_date ? form.festival_date.slice(0, 10) : ""}
                  onChange={e => setForm({ ...form, festival_date: e.target.value })} /></label>
              <label>预计节日/主题结束时间
                <input type="date" className="w-full mt-1 p-2 rounded-md border" style={{ borderColor: "var(--border-color)" }}
                  value={form.festival_end ? form.festival_end.slice(0, 10) : ""}
                  onChange={e => setForm({ ...form, festival_end: e.target.value })} /></label>
              <label>启动期（如 7月）
                <input className="w-full mt-1 p-2 rounded-md border" style={{ borderColor: "var(--border-color)" }}
                  value={form.launch_stage ?? ""} onChange={e => setForm({ ...form, launch_stage: e.target.value })} /></label>
              <label>增长期（如 8月-9月上旬）
                <input className="w-full mt-1 p-2 rounded-md border" style={{ borderColor: "var(--border-color)" }}
                  value={form.growth_stage ?? ""} onChange={e => setForm({ ...form, growth_stage: e.target.value })} /></label>
              <label>热卖期（如 9月中旬-10月上旬）
                <input className="w-full mt-1 p-2 rounded-md border" style={{ borderColor: "var(--border-color)" }}
                  value={form.hot_period ?? ""} onChange={e => setForm({ ...form, hot_period: e.target.value })} /></label>
              <label>成熟期（如 10月中旬）
                <input className="w-full mt-1 p-2 rounded-md border" style={{ borderColor: "var(--border-color)" }}
                  value={form.mature_stage ?? ""} onChange={e => setForm({ ...form, mature_stage: e.target.value })} /></label>
              <label>下降期（如 10月下旬）
                <input className="w-full mt-1 p-2 rounded-md border" style={{ borderColor: "var(--border-color)" }}
                  value={form.decline_stage ?? ""} onChange={e => setForm({ ...form, decline_stage: e.target.value })} /></label>
              <label className="col-span-2">备注
                <textarea className="w-full mt-1 p-2 rounded-md border" rows={2} style={{ borderColor: "var(--border-color)" }}
                  value={form.notes ?? ""} onChange={e => setForm({ ...form, notes: e.target.value })} /></label>
            </div>
            <div className="flex justify-end gap-2 mt-4">
              <button onClick={() => { setEditing(null); setForm(emptyForm(selectedYear)); setFormOpen(false); }}
                className="px-3 py-1.5 rounded-md text-sm font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>取消</button>
              <button onClick={save} disabled={busy} className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: busy ? "#94a3b8" : "var(--accent-blue)" }}>{busy ? "保存中..." : "保存"}</button>
            </div>
          </div>
        </div>
      )}

      {importOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center" style={{ backgroundColor: "rgba(15,23,42,0.55)" }}>
          <div className="card w-full max-w-3xl max-h-[90vh] overflow-y-auto">
            <div className="flex items-start justify-between gap-4 mb-4">
              <div>
                <h3 className="text-lg font-semibold">导入当前年度 · {selectedYear}</h3>
                <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                  仅接受包含 series_key 列的新版 Excel；旧 Excel 不兼容。上传后先检验，确认无误才写入。
                </p>
              </div>
              <button
                onClick={() => setImportOpen(false)}
                className="px-2 py-1 rounded text-sm"
                style={{ backgroundColor: "var(--bg-tertiary)" }}
              >
                关闭
              </button>
            </div>

            <input
              ref={importInputRef}
              type="file"
              accept=".xlsx"
              className="hidden"
              onChange={event => {
                const file = event.target.files?.[0] ?? null;
                event.target.value = "";
                handleImportFile(file);
              }}
            />

            <div
              role="button"
              tabIndex={0}
              aria-label="选择或拖拽 Excel 文件"
              onClick={() => importInputRef.current?.click()}
              onKeyDown={event => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  importInputRef.current?.click();
                }
              }}
              onDragEnter={event => {
                event.preventDefault();
                event.stopPropagation();
                setImportDragActive(true);
              }}
              onDragOver={event => {
                event.preventDefault();
                event.stopPropagation();
                setImportDragActive(true);
              }}
              onDragLeave={event => {
                event.preventDefault();
                event.stopPropagation();
                setImportDragActive(false);
              }}
              onDrop={event => {
                event.preventDefault();
                event.stopPropagation();
                setImportDragActive(false);
                handleImportFile(event.dataTransfer.files?.[0] ?? null);
              }}
              className="rounded-xl border-2 transition-colors cursor-pointer"
              style={{
                borderStyle: "dashed",
                borderColor: importDragActive ? "var(--accent-blue)" : "var(--border-color)",
                backgroundColor: importDragActive ? "#eff6ff" : "var(--bg-secondary)",
                minHeight: 150,
              }}
            >
              <div className="pointer-events-none flex min-h-[148px] flex-col items-center justify-center px-6 py-5 text-center">
                <div
                  className="flex h-11 w-11 items-center justify-center rounded-full text-xl mb-3"
                  style={{
                    backgroundColor: importDragActive ? "#dbeafe" : "var(--bg-tertiary)",
                    color: importDragActive ? "var(--accent-blue)" : "var(--text-secondary)",
                  }}
                >
                  ↥
                </div>
                <p className="text-sm font-semibold">
                  {importFile ? importFile.name : "点击选择，或将 Excel 拖拽到这里"}
                </p>
                <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                  {importFile
                    ? `已选择 · ${(importFile.size / 1024).toFixed(1)} KB · 正在自动检验`
                    : "仅支持包含 series_key 列的新版 .xlsx 文件"}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-3 mt-3">
              <button
                onClick={() => {
                  if (importFile) void validateImport(importFile);
                  else importInputRef.current?.click();
                }}
                disabled={importValidating}
                className="px-3 py-1.5 rounded-md text-sm font-medium"
                style={{ backgroundColor: "var(--bg-tertiary)", opacity: importValidating ? 0.5 : 1 }}
              >
                {!importFile ? "选择文件" : importValidating ? "检验中..." : "重新检验"}
              </button>
            </div>

            {importValidation && (
              <div className="mt-5 space-y-3">
                <div
                  className="rounded-md px-3 py-2 text-sm"
                  style={{
                    backgroundColor: importValidation.can_import ? "#eff6ff" : "#fee2e2",
                    color: importValidation.can_import ? "#1e40af" : "#991b1b",
                  }}
                >
                  检验结果：{importValidation.rows} 行；
                  {importValidation.can_import
                    ? importValidation.requires_confirmation
                      ? "可以导入，但需要二次确认"
                      : "校验通过"
                    : "存在错误，禁止导入"}
                </div>

                {importValidation.errors.length > 0 && (
                  <div className="rounded-md p-3" style={{ backgroundColor: "#fee2e2", color: "#991b1b" }}>
                    <p className="text-sm font-semibold mb-2">错误</p>
                    <ul className="text-xs space-y-1">
                      {importValidation.errors.map((item, index) => <li key={index}>• {item}</li>)}
                    </ul>
                  </div>
                )}

                {importValidation.empty_series_keys.length > 0 && (
                  <div className="rounded-md p-3" style={{ backgroundColor: "#fffbeb", color: "#92400e" }}>
                    <p className="text-sm font-semibold mb-2">series_key 为空</p>
                    <ul className="text-xs space-y-1">
                      {importValidation.empty_series_keys.map(item => (
                        <li key={`${item.row}-${item.festival}`}>
                          • 第 {item.row} 行 {item.festival} 的 series_key 为空，坚持导入会创建新的节日生命周期时间节点并注册 series_key
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {importValidation.name_conflicts.length > 0 && (
                  <div className="rounded-md p-3" style={{ backgroundColor: "#fff7ed", color: "#9a3412" }}>
                    <p className="text-sm font-semibold mb-2">series_key 对应节日名称不一致</p>
                    <ul className="text-xs space-y-1">
                      {importValidation.name_conflicts.map(item => (
                        <li key={item.series_key}>
                          • {item.series_key}：系统中为「{item.existing_festivals.join(" / ")}」，导入为「{item.imported_festival}」
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}

            <div className="flex justify-end gap-2 mt-5">
              <button
                onClick={() => setImportOpen(false)}
                className="px-3 py-1.5 rounded-md text-sm font-medium"
                style={{ backgroundColor: "var(--bg-tertiary)" }}
              >
                取消
              </button>
              <button
                onClick={confirmImport}
                disabled={busy || importValidating || !importFile || !importValidation?.can_import}
                className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
                style={{
                  backgroundColor:
                    busy || importValidating || !importFile || !importValidation?.can_import
                      ? "#94a3b8"
                      : importValidation?.requires_confirmation
                        ? "#d97706"
                        : "var(--accent-blue)",
                }}
              >
                {busy
                  ? "导入中..."
                  : importValidation?.requires_confirmation
                    ? "二次确认并导入"
                    : "确认导入"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
