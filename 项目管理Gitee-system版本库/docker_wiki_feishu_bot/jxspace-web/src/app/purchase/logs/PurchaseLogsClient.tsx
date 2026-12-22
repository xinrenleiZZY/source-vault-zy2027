"use client";

import { useState, useEffect, useCallback } from "react";
import {
  PurchaseLogItem, PurchaseLogDetail,
  getPurchaseLogs, getPurchaseLogDetail,
} from "@/lib/product-api";

export default function PurchaseLogsClient() {
  const [logs, setLogs] = useState<PurchaseLogItem[]>([]);
  const [detail, setDetail] = useState<PurchaseLogDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState<number | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [slotFilter, setSlotFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [keyword, setKeyword] = useState("");

  const load = useCallback(async () => {
    try {
      const r = await getPurchaseLogs(100);
      setLogs(r.logs);
    } catch (e: any) {
      setMsg(`❌ 加载失败: ${e.message}`);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setSlotFilter(params.get("slot") || "all");
    setStatusFilter(params.get("status") || "all");
    load();
  }, [load]);

  const handleView = async (id: number) => {
    setDetailLoading(id);
    try {
      const d = await getPurchaseLogDetail(id);
      setDetail(d);
    } catch (e: any) {
      setMsg(`❌ 加载详情失败: ${e.message}`);
    }
    setDetailLoading(null);
  };

  const statusColor = (s: string) =>
    s === "success" ? "var(--accent-green)" : s === "skipped" ? "var(--accent-orange)" : "var(--accent-red)";
  const statusText = (s: string) =>
    s === "success" ? "成功" : s === "skipped" ? "待补充" : "失败";
  const filteredLogs = logs.filter((log) =>
    (slotFilter === "all" || log.slot === slotFilter) &&
    (statusFilter === "all" || log.status === statusFilter) &&
    (!keyword.trim() || `${log.slot_name} ${log.detail}`.toLowerCase().includes(keyword.trim().toLowerCase()))
  );
  const slotOptions = [...new Map(logs.map((log) => [log.slot, log.slot_name])).entries()];
  const successCount = logs.filter((log) => log.status === "success").length;
  const failedCount = logs.filter((log) => log.status === "failed").length;

  return (
    <div className="space-y-6">
      {msg && (
        <div className="rounded-lg px-4 py-2 text-sm"
          style={{ backgroundColor: "rgba(248,81,73,0.15)", color: "var(--accent-red)" }}>
          {msg}
        </div>
      )}

      <div className="jxspace-card">
        <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
          <div>
            <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              📜 执行日志
            </h3>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              最近 {logs.length} 条 · 成功 {successCount} · 失败 {failedCount}
            </p>
          </div>
          <button onClick={load} disabled={loading}
            className="px-3 py-1.5 rounded-lg text-xs font-medium disabled:opacity-50"
            style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}>
            {loading ? "刷新中..." : "刷新"}
          </button>
        </div>
        <div className="flex flex-wrap gap-2 mb-4">
          <select value={slotFilter} onChange={(event) => setSlotFilter(event.target.value)}
            className="px-3 py-2 rounded-lg text-xs outline-none"
            style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}>
            <option value="all">全部任务</option>
            {slotOptions.map(([slot, name]) => <option key={slot} value={slot}>{name}</option>)}
          </select>
          <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}
            className="px-3 py-2 rounded-lg text-xs outline-none"
            style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}>
            <option value="all">全部状态</option>
            <option value="success">成功</option>
            <option value="failed">失败</option>
            <option value="skipped">待补充</option>
          </select>
          <input value={keyword} onChange={(event) => setKeyword(event.target.value)}
            placeholder="搜索摘要..."
            className="flex-1 min-w-40 px-3 py-2 rounded-lg text-xs outline-none"
            style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }} />
          <span className="self-center text-xs" style={{ color: "var(--text-tertiary)" }}>
            显示 {filteredLogs.length} 条
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>ID</th>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>触发时间</th>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>时段</th>
                <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>状态</th>
                <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>发送</th>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>摘要</th>
                <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={7} className="text-center py-6" style={{ color: "var(--text-tertiary)" }}>加载中...</td></tr>
              ) : filteredLogs.length === 0 ? (
                <tr><td colSpan={7} className="text-center py-6" style={{ color: "var(--text-tertiary)" }}>暂无符合条件的执行记录</td></tr>
              ) : filteredLogs.map(lg => (
                <tr key={lg.id} className="border-t" style={{ borderColor: "var(--border-color)" }}>
                  <td className="px-4 py-3" style={{ color: "var(--text-tertiary)" }}>{lg.id}</td>
                  <td className="px-4 py-3 font-mono text-xs" style={{ color: "var(--text-secondary)" }}>{lg.trigger_time}</td>
                  <td className="px-4 py-3" style={{ color: "var(--text-primary)" }}>{lg.slot_name}</td>
                  <td className="px-4 py-3 text-center">
                    <span className="text-xs px-2 py-0.5 rounded-full" style={{ color: statusColor(lg.status), backgroundColor: "var(--bg-tertiary)" }}>
                      {statusText(lg.status)}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-center" style={{ color: "var(--text-primary)" }}>{lg.sent_count}</td>
                  <td className="px-4 py-3 text-xs max-w-md truncate" style={{ color: "var(--text-tertiary)" }} title={lg.detail}>{lg.detail || "-"}</td>
                  <td className="px-4 py-3 text-right">
                    <button onClick={() => handleView(lg.id)} disabled={detailLoading !== null}
                      className="text-xs px-2 py-1 rounded"
                      style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
                      {detailLoading === lg.id ? "..." : "查看详情"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* 详情弹层 */}
      {detail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setDetail(null)}>
          <div className="w-full max-w-2xl rounded-xl p-6 space-y-4"
            style={{ backgroundColor: "var(--bg-primary)", border: "1px solid var(--border-color)" }}
            onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
                执行详情 #{detail.id} · {detail.slot_name}
              </h3>
              <button onClick={() => setDetail(null)} className="text-lg" style={{ color: "var(--text-tertiary)" }}>✕</button>
            </div>
            <div className="flex flex-wrap gap-4 text-xs" style={{ color: "var(--text-secondary)" }}>
              <span>触发：{detail.trigger_time}</span>
              <span>状态：{statusText(detail.status)}</span>
              <span>发送：{detail.sent_count} 条</span>
            </div>
            <pre className="rounded-lg p-4 text-xs overflow-auto max-h-96"
              style={{ backgroundColor: "var(--bg-secondary)", color: "var(--text-primary)", whiteSpace: "pre-wrap", wordBreak: "break-all" }}>
              {detail.full_detail || detail.detail || "（无详细输出）"}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
