"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import Modal from "@/components/Modal";
import {
  DateRangePicker,
  MonthPicker,
  type DateRangeValue,
} from "@/components/CalendarControls";
import { useCompanies } from "@/components/useCompanies";
import { useAuthPermissions } from "@/lib/use-auth-permissions";

interface SheetDefinition {
  key: string;
  label: string;
  columns: string[];
}

interface ResultSheet {
  run_id: string;
  key: string;
  columns: string[];
  rows: Array<Array<string | number | null>>;
  row_count: number;
}

interface RunSummary {
  run_id: string;
  company_id: string;
  period: { start_date: string; end_date: string };
  status: string;
  warnings: string[];
  source_counts: Record<string, number>;
  created_at?: string | null;
}

interface SchedulerRun {
  id: string;
  task_type: string;
  trigger_type?: "MANUAL" | "SCHEDULED";
  company_id?: string | null;
  scheduled_for: string;
  period_start: string;
  period_end: string;
  status: string;
  company_count: number;
  previous_people: number;
  current_people: number;
  added_people: number;
  removed_people: number;
  changed_people: number;
  started_at: string;
  finished_at?: string | null;
  operator_uid?: string | null;
  operator_name?: string | null;
}

interface SchedulerCatalogItem {
  task_type: string;
  name: string;
  schedule: string;
  next_run_at: string;
}

function defaultMonth() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function monthEnd(value: string) {
  const [year, month] = value.split("-").map(Number);
  const lastDay = new Date(year, month, 0).getDate();
  return `${value}-${String(lastDay).padStart(2, "0")}`;
}

function filenameFromResponse(response: Response, fallback: string) {
  const disposition = response.headers.get("content-disposition") || "";
  const matched = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  return matched ? decodeURIComponent(matched[1]) : fallback;
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

function statusLabel(status: string) {
  if (status === "COMPLETED") return "已完成";
  if (status === "PARTIAL") return "部分成功";
  if (status === "FAILED") return "失败";
  return status || "未计算";
}

function cellText(value: string | number | null | undefined) {
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

export default function WorktimeMonthly() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { companies, companyId, setCompanyId, loading: companiesLoading } =
    useCompanies();
  const { ready: permissionsReady, can } = useAuthPermissions();
  const canRun = can("attendance:worktime:run");
  const canExport = can("attendance:worktime:export");
  const month = defaultMonth();
  const [quickMonth, setQuickMonth] = useState(month);
  const [startDate, setStartDate] = useState(`${month}-01`);
  const [endDate, setEndDate] = useState(monthEnd(month));
  const [definitions, setDefinitions] = useState<SheetDefinition[]>([]);
  const [activeTab, setActiveTab] = useState(searchParams.get("tab") || "summary");
  const [run, setRun] = useState<RunSummary | null>(null);
  const [activeSheet, setActiveSheet] = useState<ResultSheet | null>(null);
  const [sheetCache, setSheetCache] = useState<Record<string, ResultSheet>>({});
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [calculatingLocal, setCalculatingLocal] = useState(false);
  const [sheetBusy, setSheetBusy] = useState(false);
  const [error, setError] = useState("");
  const [exportOpen, setExportOpen] = useState(false);
  const [exportScope, setExportScope] = useState<"current" | "selected">("current");
  const [exportFormat, setExportFormat] = useState<"full" | "current">("full");
  const [exportCompanyIds, setExportCompanyIds] = useState<string[]>([]);
  const [schedulerOpen, setSchedulerOpen] = useState(false);
  const [schedulerLoading, setSchedulerLoading] = useState(false);
  const [schedulerError, setSchedulerError] = useState("");
  const [schedulerCatalog, setSchedulerCatalog] = useState<SchedulerCatalogItem[]>([]);
  const [schedulerRuns, setSchedulerRuns] = useState<SchedulerRun[]>([]);
  const [manualRunning, setManualRunning] = useState(false);
  const [resultRefresh, setResultRefresh] = useState(0);
  const hadManualRunning = useRef(false);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/hr/v1/attendance/worktime/sheet-definitions", {
      cache: "no-store",
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => null);
        if (!response.ok) throw new Error(payload?.detail || "工作表定义加载失败");
        return payload.sheets as SheetDefinition[];
      })
      .then((items) => {
        if (!cancelled) setDefinitions(items || []);
      })
      .catch((exc) => {
        if (!cancelled) {
          setError(exc instanceof Error ? exc.message : "工作表定义加载失败");
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const fromUrl = searchParams.get("tab");
    if (fromUrl && definitions.some((item) => item.key === fromUrl)) {
      setActiveTab(fromUrl);
    }
  }, [definitions, searchParams]);

  useEffect(() => {
    if (!companyId || !startDate || !endDate || endDate < startDate) return;
    let cancelled = false;
    setError("");
    const params = new URLSearchParams({
      company_id: companyId,
      start_date: startDate,
      end_date: endDate,
    });
    fetch(`/api/hr/v1/attendance/worktime/runs/latest?${params.toString()}`, {
      cache: "no-store",
    })
      .then(async (response) => {
        if (response.status === 404) return null;
        const payload = await response.json().catch(() => null);
        if (!response.ok) throw new Error(payload?.detail || "工时结果加载失败");
        return payload as RunSummary;
      })
      .then((payload) => {
        if (cancelled) return;
        setRun(payload);
        setSheetCache({});
        setActiveSheet(null);
      })
      .catch((exc) => {
        if (!cancelled) {
          setRun(null);
          setError(exc instanceof Error ? exc.message : "工时结果加载失败");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [companyId, startDate, endDate, resultRefresh]);

  useEffect(() => {
    if (!companyId || !startDate || !endDate) {
      setManualRunning(false);
      return;
    }
    let cancelled = false;
    let timer: number | null = null;
    const params = new URLSearchParams({
      company_id: companyId,
      trigger_type: "MANUAL",
      start_date: startDate,
      end_date: endDate,
      limit: "10",
    });
    const check = async () => {
      try {
        const response = await fetch(
          `/api/hr/v1/attendance/worktime/scheduler/runs?${params.toString()}`,
          { cache: "no-store" },
        );
        if (!response.ok || cancelled) return;
        const payload = await response.json();
        const running = (payload.runs || []).some(
          (item: SchedulerRun) => item.status === "RUNNING",
        );
        setManualRunning(running);
        if (running) {
          hadManualRunning.current = true;
          timer = window.setTimeout(() => void check(), 2500);
        } else if (hadManualRunning.current) {
          hadManualRunning.current = false;
          setResultRefresh((value) => value + 1);
        }
      } catch {
        if (!cancelled) {
          timer = window.setTimeout(() => void check(), 4000);
        }
      }
    };
    void check();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [companyId, startDate, endDate]);

  useEffect(() => {
    if (!run?.run_id) return;
    const cached = sheetCache[activeTab];
    if (cached) {
      setActiveSheet(cached);
      return;
    }
    let cancelled = false;
    setSheetBusy(true);
    fetch(
      `/api/hr/v1/attendance/worktime/runs/${encodeURIComponent(run.run_id)}/sheets/${encodeURIComponent(activeTab)}`,
      { cache: "no-store" },
    )
      .then(async (response) => {
        const payload = await response.json().catch(() => null);
        if (!response.ok) throw new Error(payload?.detail || "工作表加载失败");
        return payload as ResultSheet;
      })
      .then((payload) => {
        if (cancelled) return;
        setActiveSheet(payload);
        setSheetCache((current) => ({ ...current, [activeTab]: payload }));
      })
      .catch((exc) => {
        if (!cancelled) {
          setActiveSheet(null);
          setError(exc instanceof Error ? exc.message : "工作表加载失败");
        }
      })
      .finally(() => {
        if (!cancelled) setSheetBusy(false);
      });
    return () => {
      cancelled = true;
    };
  }, [run, activeTab, sheetCache]);

  const currentDefinition = definitions.find((item) => item.key === activeTab);
  const currentCompany = companies.find((item) => item.company_id === companyId);
  const columns = activeSheet?.columns || currentDefinition?.columns || [];
  const rows = useMemo(() => {
    const source = activeSheet?.rows || [];
    const keyword = search.trim().toLowerCase();
    if (!keyword) return source;
    return source.filter((row) =>
      row.slice(0, 8).some((value) => cellText(value).toLowerCase().includes(keyword)),
    );
  }, [activeSheet, search]);

  async function calculate() {
    if (!canRun) {
      setError("当前账号没有重新计算月度工时的权限。");
      return;
    }
    if (!companyId) return;
    setBusy(true);
    setCalculatingLocal(true);
    setError("");
    try {
      const response = await fetch(
        `/api/hr/v1/attendance/worktime/companies/${encodeURIComponent(companyId)}/preview`,
        {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({
            start_date: startDate,
            end_date: endDate,
            collect_approvals: true,
          }),
          cache: "no-store",
        },
      );
      const payload = await response.json().catch(() => null);
      if (!response.ok) {
        throw new Error(payload?.detail || `计算失败：HTTP ${response.status}`);
      }
      const runId = payload?.persistence?.run_id;
      if (!runId) throw new Error("计算完成但未返回结果批次");
      setRun({
        run_id: runId,
        company_id: companyId,
        period: payload.period,
        status: payload.warnings?.length ? "PARTIAL" : "COMPLETED",
        warnings: payload.warnings || [],
        source_counts: payload.source_counts || {},
        created_at: payload.generated_at,
      });
      setSheetCache({});
      setActiveSheet(null);
      setSearch("");
      setManualRunning(false);
      setResultRefresh((value) => value + 1);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "月度工时计算失败");
    } finally {
      setBusy(false);
      setCalculatingLocal(false);
    }
  }

  function chooseQuickMonth(value: string) {
    if (!/^\d{4}-\d{2}$/.test(value)) return;
    setQuickMonth(value);
    setStartDate(`${value}-01`);
    setEndDate(monthEnd(value));
  }

  function changeDateRange(value: DateRangeValue) {
    setStartDate(value.start);
    setEndDate(value.end);
    if (/^\d{4}-\d{2}/.test(value.start || "")) {
      setQuickMonth(value.start.slice(0, 7));
    }
  }

  async function openScheduler() {
    setSchedulerOpen(true);
    setSchedulerLoading(true);
    setSchedulerError("");
    try {
      const response = await fetch(
        "/api/hr/v1/attendance/worktime/scheduler/runs?limit=20",
        { cache: "no-store" },
      );
      const payload = await response.json().catch(() => null);
      if (!response.ok) throw new Error(payload?.detail || "定时任务加载失败");
      setSchedulerCatalog(payload.schedules || []);
      setSchedulerRuns(payload.runs || []);
    } catch (exc) {
      setSchedulerError(exc instanceof Error ? exc.message : "定时任务加载失败");
    } finally {
      setSchedulerLoading(false);
    }
  }

  const latestSchedulerRun = (taskType: string) =>
    schedulerRuns.find(
      (item) => item.task_type === taskType && item.trigger_type !== "MANUAL",
    );
  const scheduledRuns = schedulerRuns.filter(
    (item) => item.trigger_type !== "MANUAL" && item.task_type !== "MANUAL",
  );
  const calculationRunning = calculatingLocal || manualRunning;

  function openExport() {
    if (!canExport) return;
    setExportCompanyIds(companyId ? [companyId] : []);
    setExportScope("current");
    setExportFormat("full");
    setExportOpen(true);
  }

  async function exportWorkbook() {
    if (!canExport) {
      setError("当前账号没有导出月度工时的权限。");
      return;
    }
    const targets =
      exportScope === "current"
        ? companyId
          ? [companyId]
          : []
        : exportCompanyIds;
    if (!targets.length) {
      setError("请选择至少一家公司");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const sheet = exportFormat === "current" ? activeTab : "full";
      const response = await fetch("/api/hr/v1/attendance/worktime/export", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          start_date: startDate,
          end_date: endDate,
          company_ids: targets,
          sheet,
          run_id: targets.length === 1 ? run?.run_id || null : null,
        }),
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => null);
        throw new Error(payload?.detail || `导出失败：HTTP ${response.status}`);
      }
      const blob = await response.blob();
      const scopeName =
        targets.length > 1
          ? "多公司合并"
          : companies.find((item) => item.company_id === targets[0])?.company_name ||
            "公司";
      const sheetName =
        sheet === "full"
          ? "工时汇总"
          : definitions.find((item) => item.key === sheet)?.label || sheet;
      downloadBlob(
        blob,
        filenameFromResponse(
          response,
          `${scopeName}_${startDate}-${endDate}_${sheetName}.xlsx`,
        ),
      );
      setExportOpen(false);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "月度工时导出失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page worktime-page">
      <section className="page-hero worktime-hero">
        <div>
          <p className="eyebrow">ATTENDANCE / WORKTIME</p>
          <h1>月度工时</h1>
          <p>从飞书读取考勤统计与审批数据，按公司和期间计算并保存结果批次。</p>
        </div>
        {manualRunning ? (
          <span className="badge warn">正在计算</span>
        ) : run ? (
          <span className={`badge ${run.status === "COMPLETED" ? "ok" : "warn"}`}>
            {statusLabel(run.status)} · {run.created_at ? new Date(run.created_at).toLocaleString("zh-CN", { hour12: false }) : "已计算"}
          </span>
        ) : (
          <span className="badge">尚未计算</span>
        )}
      </section>

      <div className="toolbar worktime-context-bar">
        <select
          className="select"
          value={companyId}
          onChange={(event) => setCompanyId(event.target.value)}
          disabled={companiesLoading}
          aria-label="公司"
        >
          <option value="">请选择公司</option>
          {!companies.length && <option value="">暂无公司</option>}
          {companies.map((company) => (
            <option key={company.company_id} value={company.company_id}>
              {company.company_name}
            </option>
          ))}
        </select>
        <label className="worktime-quick-month">
          <span>快捷月份</span>
          <MonthPicker
            value={quickMonth}
            onChange={chooseQuickMonth}
            ariaLabel="快捷选择工时月份"
          />
        </label>
        <label className="worktime-range-field">
          <span>统计日期区间</span>
          <DateRangePicker
            value={{ start: startDate, end: endDate }}
            onChange={changeDateRange}
            ariaLabel="月度工时统计日期区间"
            className="worktime-range-picker"
            combined
          />
        </label>
        <div className="worktime-action-group">
          <button
            type="button"
            className="btn-secondary"
            onClick={() => void openScheduler()}
          >
            查看定时任务
          </button>
          {permissionsReady && canExport ? (
            <button
              type="button"
              className="btn-secondary"
              onClick={openExport}
              disabled={busy || calculationRunning || !companyId}
            >
              导出
            </button>
          ) : null}
          {permissionsReady && canRun ? (
            <button
              type="button"
              className="btn"
              onClick={() => void calculate()}
              disabled={busy || calculationRunning || !companyId || endDate < startDate}
              title="重新调用飞书只读接口，获取最新考勤统计与审批数据后生成新的计算批次"
            >
              {calculationRunning
                ? "正在获取并计算…"
                : run
                  ? "重新获取飞书并计算"
                  : "获取飞书并计算"}
            </button>
          ) : null}
        </div>
      </div>

      {error ? <div className="card error">{error}</div> : null}

      {run ? (
        <section
          className={`card worktime-result-card ${
            calculationRunning ? "is-calculating" : ""
          }`}
        >
          {calculationRunning ? (
            <div className="worktime-loading-overlay" role="status" aria-live="polite">
              <span className="worktime-spinner" aria-hidden="true" />
              <strong>正在重新获取飞书并计算</strong>
              <small>结果表已锁定，计算完成后自动刷新</small>
            </div>
          ) : null}
          <div className="worktime-result-head">
            <div>
              <strong>{currentCompany?.company_name || "当前公司"}</strong>
              <span>
                {run.period.start_date} 至 {run.period.end_date}
              </span>
            </div>
            <div className="worktime-result-tools">
              <input
                className="input search-input"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="筛选当前工作表"
              />
              <span className="badge">{rows.length} / {activeSheet?.row_count || 0} 行</span>
            </div>
          </div>

          <div className="tabs worktime-tabs" role="tablist" aria-label="月度工时工作表">
            {definitions.map((item) => (
              <button
                key={item.key}
                type="button"
                role="tab"
                aria-selected={activeTab === item.key}
                className={`tab ${activeTab === item.key ? "active" : ""}`}
                onClick={() => {
                  setActiveTab(item.key);
                  setSearch("");
                  router.replace(`${pathname}?tab=${item.key}`, { scroll: false });
                }}
              >
                {item.label}
              </button>
            ))}
          </div>

          {activeSheet && activeSheet.row_count === 0 ? (
            <div className="empty-state">当前工作表没有数据。</div>
          ) : (
            <div className={`table-wrap worktime-table-wrap ${sheetBusy ? "is-loading" : ""}`}>
              <table className="table worktime-table">
                <thead>
                  <tr>
                    {columns.map((column, index) => (
                      <th key={`${column}-${index}`}>{column}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, rowIndex) => (
                    <tr key={rowIndex}>
                      {columns.map((_, columnIndex) => (
                        <td key={columnIndex}>{cellText(row[columnIndex])}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : (
        <section className={`card worktime-empty ${calculationRunning ? "is-calculating" : ""}`}>
          {calculationRunning ? (
            <div className="worktime-loading-overlay" role="status" aria-live="polite">
              <span className="worktime-spinner" aria-hidden="true" />
              <strong>正在获取飞书数据并计算</strong>
              <small>请稍候，页面交互已暂时锁定</small>
            </div>
          ) : (
            <>
              <strong>尚未计算</strong>
              <p>选择公司和统计期间后生成月度工时，系统会自动保存结果批次。</p>
            </>
          )}
        </section>
      )}

      <Modal
        open={exportOpen}
        title="导出工时文件"
        eyebrow="WORKTIME EXPORT"
        description="选择导出范围和内容；当前公司会优先导出页面正在查看的计算批次。"
        size="md"
        onClose={() => setExportOpen(false)}
      >
        <div className="modal-form">
          <div className="form-grid">
            <div className="field span-2">
              <label>公司范围</label>
              <div className="worktime-export-choices">
                <label>
                  <input
                    type="radio"
                    checked={exportScope === "current"}
                    onChange={() => setExportScope("current")}
                  />
                  <span>当前公司：{currentCompany?.company_name || "—"}</span>
                </label>
                <label>
                  <input
                    type="radio"
                    checked={exportScope === "selected"}
                    onChange={() => setExportScope("selected")}
                  />
                  <span>选择多家公司合并导出</span>
                </label>
              </div>
            </div>
            {exportScope === "selected" ? (
              <div className="field span-2">
                <label>公司</label>
                <div className="worktime-export-companies">
                  {companies.map((company) => (
                    <label key={company.company_id}>
                      <input
                        type="checkbox"
                        checked={exportCompanyIds.includes(company.company_id)}
                        onChange={() =>
                          setExportCompanyIds((current) =>
                            current.includes(company.company_id)
                              ? current.filter((id) => id !== company.company_id)
                              : [...current, company.company_id],
                          )
                        }
                      />
                      <span>{company.company_name}</span>
                    </label>
                  ))}
                </div>
              </div>
            ) : null}
            <div className="field span-2">
              <label>导出内容</label>
              <div className="worktime-export-choices">
                <label>
                  <input
                    type="radio"
                    checked={exportFormat === "full"}
                    onChange={() => setExportFormat("full")}
                  />
                  <span>完整工作簿</span>
                </label>
                <label>
                  <input
                    type="radio"
                    checked={exportFormat === "current"}
                    onChange={() => setExportFormat("current")}
                  />
                  <span>当前工作表：{currentDefinition?.label || "月度汇总"}</span>
                </label>
              </div>
            </div>
          </div>
          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setExportOpen(false)}
              disabled={busy}
            >
              取消
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => void exportWorkbook()}
              disabled={
                busy ||
                (exportScope === "selected" && exportCompanyIds.length === 0)
              }
            >
              {busy ? "正在导出…" : "开始导出"}
            </button>
          </div>
        </div>
      </Modal>

      <Modal
        open={schedulerOpen}
        title="定时任务"
        eyebrow="WORKTIME SCHEDULES"
        description="工作日每天 09:30 自动计算本月；每月 1 日 09:30 自动计算上个月。执行记录和公司数量变化保存在后端。"
        size="xl"
        onClose={() => setSchedulerOpen(false)}
      >
        <div className="scheduler-modal">
          {schedulerLoading ? <div className="empty-state">正在读取定时任务状态…</div> : null}
          {schedulerError ? <div className="card error">{schedulerError}</div> : null}
          <div className="scheduler-definition-grid">
            {schedulerCatalog.map((item) => {
              const latest = latestSchedulerRun(item.task_type);
              return (
                <article className="scheduler-definition-card" key={item.task_type}>
                  <div>
                    <span>{item.name}</span>
                    <strong>{item.schedule}</strong>
                  </div>
                  <dl>
                    <div><dt>下次执行</dt><dd>{new Date(item.next_run_at).toLocaleString("zh-CN", { hour12: false })}</dd></div>
                    <div><dt>最近同步</dt><dd>{latest?.finished_at ? new Date(latest.finished_at).toLocaleString("zh-CN", { hour12: false }) : "尚未执行"}</dd></div>
                    <div><dt>人数变化</dt><dd>{latest ? `${latest.previous_people} → ${latest.current_people}（+${latest.added_people} / -${latest.removed_people}，变化 ${latest.changed_people}）` : "—"}</dd></div>
                    <div><dt>状态</dt><dd>{latest?.status || "—"}</dd></div>
                  </dl>
                </article>
              );
            })}
          </div>
          <section className="card scheduler-recent-runs">
            <div className="card-head"><h2>最近执行</h2><span className="badge">{scheduledRuns.length}</span></div>
            {!scheduledRuns.length ? <div className="empty-state">暂无执行记录。</div> : (
              <div className="table-wrap">
                <table className="table">
                  <thead><tr><th>任务</th><th>同步时间</th><th>统计期间</th><th>公司</th><th>人数变化</th><th>新增/减少/变化</th><th>状态</th></tr></thead>
                  <tbody>
                    {scheduledRuns.slice(0, 8).map((item) => (
                      <tr key={item.id}>
                        <td>{item.task_type === "DAILY_CURRENT_MONTH" ? "每日本月" : "月初上月"}</td>
                        <td>{item.finished_at ? new Date(item.finished_at).toLocaleString("zh-CN", { hour12: false }) : "—"}</td>
                        <td className="mono">{item.period_start} 至 {item.period_end}</td>
                        <td>{item.company_count}</td>
                        <td>{item.previous_people} → {item.current_people}</td>
                        <td>+{item.added_people} / -{item.removed_people} / {item.changed_people}</td>
                        <td><span className={`badge ${item.status === "SUCCESS" ? "ok" : item.status === "FAILED" ? "error" : "warn"}`}>{item.status}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <div className="modal-footer">
            <button type="button" className="btn-secondary" onClick={() => setSchedulerOpen(false)}>关闭</button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                setSchedulerOpen(false);
                router.push("/hr/attendance/logs?tab=scheduler");
              }}
            >
              查看日志
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
