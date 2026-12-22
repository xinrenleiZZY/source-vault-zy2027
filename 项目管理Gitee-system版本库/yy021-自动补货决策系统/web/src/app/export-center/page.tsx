"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, type ExportJob } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const STATUS_STYLE: Record<string, { bg: string; color: string }> = {
  pending: { bg: "#f1f5f9", color: "#334155" },
  running: { bg: "#dbeafe", color: "#1e40af" },
  done: { bg: "#dcfce7", color: "#166534" },
  failed: { bg: "#fee2e2", color: "#b91c1c" },
};

const POLL_MS = 2500;

function fmtSize(bytes: number): string {
  if (!bytes) return "-";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

function fmtTime(v: string | null): string {
  if (!v) return "-";
  return v.slice(0, 19).replace("T", " ");
}

/** 耗时（秒）：已完成的取创建→完成，进行中的取创建→现在 */
function elapsed(job: ExportJob): string {
  if (!job.created_at) return "-";
  const start = new Date(job.created_at).getTime();
  const end = job.finished_at ? new Date(job.finished_at).getTime() : Date.now();
  const sec = Math.max(0, Math.round((end - start) / 1000));
  return sec < 60 ? `${sec} 秒` : `${Math.floor(sec / 60)} 分 ${sec % 60} 秒`;
}

export default function ExportCenterPage() {
  const { can } = useAuth();
  const canDownload = can("func.export.download");
  const canDelete = can("func.export.delete");
  const [jobs, setJobs] = useState<ExportJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState<Record<string, boolean>>({});
  const [onlyActive, setOnlyActive] = useState(false);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const loadingRef = useRef(false);

  const load = useCallback(async (silent = false) => {
    if (loadingRef.current) return;
    loadingRef.current = true;
    if (!silent) setLoading(true);
    try {
      const res = await api.exportCenter.list(200);
      setJobs(res.items);
      setError(null);
    } catch (e) {
      if (!silent) setError(e instanceof Error ? e.message : "加载导出工单失败");
    } finally {
      loadingRef.current = false;
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  // 有进行中的工单时轮询刷新（进度/状态实时可见）
  const hasActive = jobs.some(j => j.status === "pending" || j.status === "running");
  useEffect(() => {
    if (!autoRefresh || !hasActive) return;
    const t = setInterval(() => load(true), POLL_MS);
    return () => clearInterval(t);
  }, [autoRefresh, hasActive, load]);

  const download = async (job: ExportJob) => {
    setBusy(prev => ({ ...prev, [job.job_id]: true }));
    setError(null);
    try {
      await api.exportCenter.download(job.job_id, job.file_name || `${job.job_id}.csv`);
      setNotice(`已下载 ${job.file_name || job.job_id}（${job.total_rows ?? 0} 行）`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "下载失败");
    } finally {
      setBusy(prev => ({ ...prev, [job.job_id]: false }));
    }
  };

  const remove = async (job: ExportJob) => {
    setBusy(prev => ({ ...prev, [job.job_id]: true }));
    setError(null);
    try {
      await api.exportCenter.remove(job.job_id);
      setNotice(`工单 ${job.job_id} 已删除（含已生成文件）`);
      await load(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "删除失败");
    } finally {
      setBusy(prev => ({ ...prev, [job.job_id]: false }));
    }
  };

  const shown = onlyActive ? jobs.filter(j => j.status === "pending" || j.status === "running") : jobs;
  const stat = {
    running: jobs.filter(j => j.status === "running" || j.status === "pending").length,
    done: jobs.filter(j => j.status === "done").length,
    failed: jobs.filter(j => j.status === "failed").length,
  };

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h1 className="text-2xl font-bold">导出中心</h1>
        <div className="flex items-center gap-3 text-sm">
          <label className="flex items-center gap-1.5 cursor-pointer" style={{ color: "var(--text-secondary)" }}>
            <input type="checkbox" checked={autoRefresh} onChange={() => setAutoRefresh(v => !v)} />
            自动刷新
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer" style={{ color: "var(--text-secondary)" }}>
            <input type="checkbox" checked={onlyActive} onChange={() => setOnlyActive(v => !v)} />
            只看进行中
          </label>
          <button onClick={() => load()} disabled={loading}
            className="px-3 py-1.5 rounded-md text-sm font-medium"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}>
            {loading ? "刷新中..." : "刷新"}
          </button>
        </div>
      </div>

      <div className="card mb-4 text-sm flex flex-wrap items-center gap-x-6 gap-y-1" style={{ color: "var(--text-secondary)" }}>
        <span>进行中 <strong style={{ color: "var(--accent-blue)" }}>{stat.running}</strong></span>
        <span>已完成 <strong style={{ color: "var(--accent-green)" }}>{stat.done}</strong></span>
        <span>失败 <strong style={{ color: "var(--accent-red)" }}>{stat.failed}</strong></span>
        <span style={{ color: "var(--text-tertiary)" }}>
          工单文件保留 7 天，超期自动清理；数据范围＝提交时页面上的筛选结果（全量，不分页）
        </span>
      </div>

      {error && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-red)", color: "var(--accent-red)" }}>{error}</div>}
      {notice && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-green)" }}>{notice}</div>}

      {loading && jobs.length === 0 && <p>加载中...</p>}
      {!loading && shown.length === 0 && (
        <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>
          {jobs.length === 0 ? "暂无导出工单：在产品列表、成本管理或计算结果页提交导出" : "没有进行中的工单"}
        </div>
      )}

      {shown.length > 0 && (
        <div className="data-table-wrap">
          <table className="data-table data-table-striped">
            <thead>
              <tr>
                <th className="text-left">工单号</th>
                <th className="text-left">来源页面</th>
                <th className="text-left">数据范围（筛选条件）</th>
                <th className="text-center">字段数</th>
                <th className="text-left">状态 / 进度</th>
                <th className="text-right">行数</th>
                <th className="text-right">文件大小</th>
                <th className="text-left">耗时</th>
                <th className="text-left">创建时间</th>
                <th className="text-center">操作</th>
              </tr>
            </thead>
            <tbody>
              {shown.map(job => {
                const st = STATUS_STYLE[job.status] || STATUS_STYLE.pending;
                const active = job.status === "pending" || job.status === "running";
                return (
                  <tr key={job.job_id}>
                    <td className="font-mono text-xs whitespace-nowrap">{job.job_id}</td>
                    <td className="whitespace-nowrap">
                      <Link href={job.source_path || "/"} className="underline" style={{ color: "var(--accent-blue)" }}>
                        {job.source_label}
                      </Link>
                    </td>
                    <td className="max-w-[320px] truncate" title={job.params_summary || ""}>
                      {job.params_summary || <span style={{ color: "var(--text-tertiary)" }}>全部数据</span>}
                    </td>
                    <td className="text-center">{job.field_count}</td>
                    <td>
                      <div className="flex items-center gap-2">
                        <span className="px-1.5 py-0.5 rounded text-xs font-medium whitespace-nowrap"
                          style={{ backgroundColor: st.bg, color: st.color }}>
                          {job.status_label}
                          {active && job.progress > 0 ? ` ${job.progress}%` : ""}
                        </span>
                        <div className="flex-1 min-w-[80px]" style={{ height: 6, borderRadius: 3, backgroundColor: "var(--bg-tertiary)", overflow: "hidden" }}>
                          <div style={{
                            height: "100%",
                            width: `${job.status === "done" ? 100 : job.progress}%`,
                            backgroundColor: job.status === "failed" ? "var(--accent-red)" : job.status === "done" ? "var(--accent-green)" : "var(--accent-blue)",
                            transition: "width .4s",
                          }} />
                        </div>
                      </div>
                      {job.status === "failed" && (
                        <div className="text-xs mt-0.5" style={{ color: "var(--accent-red)" }}>
                          {job.error_message || "生成失败"}
                        </div>
                      )}
                      {active && (
                        <div className="text-xs mt-0.5" style={{ color: "var(--text-tertiary)" }}>
                          {job.stage || ""}
                        </div>
                      )}
                    </td>
                    <td className="text-right">{job.total_rows ?? "-"}</td>
                    <td className="text-right">{fmtSize(job.file_size)}</td>
                    <td className="whitespace-nowrap">{elapsed(job)}</td>
                    <td className="whitespace-nowrap text-xs">{fmtTime(job.created_at)}</td>
                    <td className="text-center whitespace-nowrap">
                      <div className="flex gap-1 justify-center">
                        <button
                          onClick={() => download(job)}
                          disabled={!job.downloadable || busy[job.job_id] || !canDownload}
                          className="px-2 py-0.5 rounded text-xs font-medium text-white"
                          style={{ backgroundColor: !job.downloadable || busy[job.job_id] || !canDownload ? "#94a3b8" : "var(--accent-blue)" }}
                          title={job.downloadable ? "下载导出文件" : "工单完成后才能下载"}
                        >
                          下载
                        </button>
                        <button
                          onClick={() => remove(job)}
                          disabled={busy[job.job_id] || !canDelete}
                          className="px-2 py-0.5 rounded text-xs font-medium"
                          style={{ backgroundColor: "var(--bg-tertiary)", color: canDelete ? "var(--accent-red)" : "#94a3b8" }}
                          title="删除工单及文件"
                        >
                          删除
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
