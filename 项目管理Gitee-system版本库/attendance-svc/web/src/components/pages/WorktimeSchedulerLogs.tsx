"use client";

import { useEffect, useState } from "react";

interface SchedulerDetail {
  company_id?: string;
  company_name?: string;
  status?: string;
  run_id?: string;
  error?: string;
}

interface SchedulerRun {
  id: string;
  task_type: string;
  trigger_type?: "MANUAL" | "SCHEDULED";
  company_id?: string | null;
  period_start: string;
  period_end: string;
  status: string;
  company_count: number;
  previous_people: number;
  current_people: number;
  added_people: number;
  removed_people: number;
  changed_people: number;
  details: SchedulerDetail[];
  error?: string | null;
  started_at: string;
  finished_at?: string | null;
  operator_uid?: string | null;
  operator_name?: string | null;
}

function formatTime(value?: string | null) {
  if (!value) return "—";
  return new Date(value).toLocaleString("zh-CN", { hour12: false });
}

function taskName(run: SchedulerRun) {
  if (run.task_type === "MANUAL") return "手动计算";
  if (run.task_type === "DAILY_CURRENT_MONTH") return "每日计算本月";
  return "月初计算上月";
}

export default function WorktimeSchedulerLogs() {
  const [runs, setRuns] = useState<SchedulerRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [runType, setRunType] = useState<"ALL" | "MANUAL" | "SCHEDULED">("ALL");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const response = await fetch(
        "/api/hr/v1/attendance/worktime/scheduler/runs?limit=100",
        { cache: "no-store" },
      );
      const payload = await response.json().catch(() => null);
      if (!response.ok) throw new Error(payload?.detail || "工时计算日志加载失败");
      setRuns(payload.runs || []);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "工时计算日志加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  const visibleRuns = runs.filter(
    (run) =>
      runType === "ALL" ||
      (run.trigger_type || (run.task_type === "MANUAL" ? "MANUAL" : "SCHEDULED")) ===
        runType,
  );

  return (
    <section className="card scheduler-log-table-card">
      <div className="card-head">
        <div>
          <h2>工时计算日志</h2>
          <small>数据来自 PostgreSQL，展示手动触发和定时触发的计算批次</small>
        </div>
        <div className="card-head-actions">
          <span className="badge">{visibleRuns.length} 条</span>
          <button type="button" className="btn-secondary" onClick={() => void load()} disabled={loading}>
            {loading ? "刷新中…" : "刷新"}
          </button>
        </div>
      </div>
      <div className="tabs scheduler-log-type-tabs" role="tablist">
        <button type="button" className={`tab ${runType === "ALL" ? "active" : ""}`} onClick={() => setRunType("ALL")}>全部</button>
        <button type="button" className={`tab ${runType === "MANUAL" ? "active" : ""}`} onClick={() => setRunType("MANUAL")}>手动触发</button>
        <button type="button" className={`tab ${runType === "SCHEDULED" ? "active" : ""}`} onClick={() => setRunType("SCHEDULED")}>定时触发</button>
      </div>
      {error ? <div className="card error">{error}</div> : null}
      {!visibleRuns.length && !loading ? (
        <div className="empty-state">当前类型暂无工时计算记录。</div>
      ) : (
        <div className="table-wrap scheduler-log-table-wrap">
          <table className="table scheduler-log-table">
            <thead>
              <tr>
                <th>触发类型</th>
                <th>任务</th>
                <th>状态</th>
                <th>操作人</th>
                <th>开始时间</th>
                <th>完成时间</th>
                <th>统计期间</th>
                <th>公司</th>
                <th>上次人数</th>
                <th>本次人数</th>
                <th>新增</th>
                <th>减少</th>
                <th>结果变化</th>
                <th>说明</th>
              </tr>
            </thead>
            <tbody>
              {visibleRuns.map((run) => {
                const manual = run.trigger_type === "MANUAL" || run.task_type === "MANUAL";
                const scope = manual
                  ? run.details?.[0]?.company_name || run.company_id || "单公司"
                  : `${run.company_count} 家公司`;
                return (
                  <tr key={run.id}>
                    <td><span className={`badge ${manual ? "warn" : "ok"}`}>{manual ? "手动触发" : "定时触发"}</span></td>
                    <td><strong>{taskName(run)}</strong></td>
                    <td><span className={`badge ${run.status === "SUCCESS" ? "ok" : run.status === "FAILED" ? "error" : "warn"}`}>{run.status}</span></td>
                    <td>{run.operator_name || run.operator_uid || "系统定时任务"}</td>
                    <td className="mono">{formatTime(run.started_at)}</td>
                    <td className="mono">{formatTime(run.finished_at)}</td>
                    <td className="mono">{run.period_start} 至 {run.period_end}</td>
                    <td>{scope}</td>
                    <td>{run.previous_people}</td>
                    <td>{run.current_people}</td>
                    <td>{run.added_people}</td>
                    <td>{run.removed_people}</td>
                    <td>{run.changed_people}</td>
                    <td className="reason-cell">{run.error || run.details?.find((item) => item.error)?.error || "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
