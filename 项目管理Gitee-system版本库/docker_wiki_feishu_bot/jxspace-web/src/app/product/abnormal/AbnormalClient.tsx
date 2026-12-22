"use client";

import { useState, useCallback } from "react";
import {
  AbnormalReportItem, AbnormalReportDetail,
  getAbnormalReports, getAbnormalReportDetail,
  triggerAbnormalReport, triggerMarkYellow,
  getAbnormalExportUrl, API_BASE,
} from "@/lib/product-api";

interface Props {
  reports: AbnormalReportItem[];
}

export default function AbnormalClient({ reports: initial }: Props) {
  const [reports, setReports] = useState(initial);
  const [date, setDate] = useState("");
  const [loading, setLoading] = useState(false);
  const [triggering, setTriggering] = useState(false);
  const [marking, setMarking] = useState(false);
  const [detail, setDetail] = useState<AbnormalReportDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const fetchList = useCallback(async (d?: string) => {
    setLoading(true);
    try {
      const data = await getAbnormalReports(d);
      setReports(data);
    } catch (e: any) {
      setMsg(`❌ 加载失败: ${e.message}`);
    }
    setLoading(false);
  }, []);

  const handleFilter = () => {
    fetchList(date || undefined);
  };

  const handleView = async (id: number) => {
    setDetailLoading(true);
    try {
      const d = await getAbnormalReportDetail(id);
      setDetail(d);
    } catch (e: any) {
      setMsg(`❌ 加载详情失败: ${e.message}`);
    }
    setDetailLoading(false);
  };

  const handleTrigger = async () => {
    if (!confirm("确定立即生成并发送一次异常任务清单？")) return;
    setTriggering(true);
    setMsg(null);
    try {
      const r = await triggerAbnormalReport(false);
      setMsg(`✅ 汇报完成：共 ${r.total_count} 项异常任务（逾期 ${r.overdue_count} / 原因未填 ${r.no_reason_count} / 待确认 ${r.pending_count}），发送 ${r.sent_chats} 个群`);
      fetchList(date || undefined);
    } catch (e: any) {
      setMsg(`❌ 触发失败: ${e.message}`);
    }
    setTriggering(false);
  };

  const handleMarkYellow = async () => {
    if (!confirm("确定立即同步一次「异常标记」字段？符合条件的标记「异常」，已补充的自动清除")) return;
    setMarking(true);
    setMsg(null);
    try {
      const r = await triggerMarkYellow();
      const cleared = r.cleared ?? 0;
      setMsg(`✅ 同步完成：标记 ${r.updated ?? 0} 条，清除 ${cleared} 条${r.field_ready ? "" : "（异常标记字段未就绪）"}`);
    } catch (e: any) {
      setMsg(`❌ 同步失败: ${e.message}`);
    }
    setMarking(false);
  };

  const handleExport = () => {
    const url = detail
      ? getAbnormalExportUrl(undefined, detail.id)
      : getAbnormalExportUrl(date || undefined);
    window.open(url, "_blank");
  };

  const sections: { key: "overdue" | "no_reason" | "pending"; label: string; color: string }[] = [
    { key: "overdue", label: "超过要求结束时间（逾期）", color: "var(--accent-red)" },
    { key: "no_reason", label: "到期未填写原因", color: "var(--accent-orange)" },
    { key: "pending", label: "待确认的设计任务", color: "var(--accent-blue)" },
  ];

  const summary = detail?.summary || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            📋 异常任务清单
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            每周四 08:00 自动汇总 · 逾期 / 原因未填 / 待确认
          </p>
        </div>
        <div className="flex items-center gap-2">
          <input
            type="date" value={date} onChange={e => setDate(e.target.value)}
            className="px-3 py-2 rounded-lg text-sm outline-none"
            style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
          />
          <button onClick={handleFilter} disabled={loading}
            className="px-3 py-2 rounded-lg text-sm font-medium"
            style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-tertiary)" }}>
            {loading ? "筛选..." : "🔍 筛选"}
          </button>
          <button onClick={handleExport}
            className="px-3 py-2 rounded-lg text-sm font-medium text-white bg-green-500 hover:opacity-90">
            📥 导出
          </button>
          <button onClick={handleMarkYellow} disabled={marking}
            className="px-3 py-2 rounded-lg text-sm font-medium text-white bg-yellow-500 hover:opacity-90 disabled:opacity-50">
            {marking ? "同步中..." : "🟡 更新异常标记"}
          </button>
          <button onClick={handleTrigger} disabled={triggering}
            className="px-3 py-2 rounded-lg text-sm font-medium text-white bg-blue-500 hover:opacity-90 disabled:opacity-50">
            {triggering ? "汇总中..." : "🚀 立即汇总"}
          </button>
        </div>
      </div>

      {msg && (
        <div className="rounded-lg px-4 py-2 text-sm"
          style={{ backgroundColor: msg.includes("❌") ? "rgba(248,81,73,0.15)" : "rgba(63,185,80,0.15)", color: msg.includes("❌") ? "var(--accent-red)" : "var(--accent-green)" }}>
          {msg}
        </div>
      )}

      {/* 汇总次数卡片 */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="jxspace-card">
          <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-tertiary)" }}>汇报次数</p>
          <p className="text-3xl font-bold mt-2" style={{ color: "var(--accent-blue)" }}>{reports.length}</p>
          <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>{date ? `筛选日期 ${date}` : "累计"}</p>
        </div>
        {sections.map(s => (
          <div key={s.key} className="jxspace-card">
            <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-tertiary)" }}>{s.label}</p>
            <p className="text-3xl font-bold mt-2" style={{ color: s.color }}>
              {detail ? (summary[s.key] ?? []).length : reports.reduce((a, r) => a + (r[`${s.key}_count` as keyof AbnormalReportItem] as number || 0), 0)}
            </p>
            <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>{detail ? "本次汇报" : "全部累计"}</p>
          </div>
        ))}
      </div>

      {/* 汇报列表 */}
      <div className="jxspace-card">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>日期</th>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>周目</th>
                <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>总计</th>
                <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>逾期</th>
                <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>原因未填</th>
                <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>待确认</th>
                <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>发送群数</th>
                <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {reports.length === 0 ? (
                <tr><td colSpan={8} className="text-center py-8" style={{ color: "var(--text-tertiary)" }}>暂无汇报记录，点击右上角「立即汇总」或等待每周四自动汇总</td></tr>
              ) : (
                reports.map(r => (
                  <tr key={r.id} className="border-t transition-colors hover:bg-[var(--hover-bg)]" style={{ borderColor: "var(--border-color)" }}>
                    <td className="px-4 py-3 font-medium" style={{ color: "var(--text-primary)" }}>{r.report_date}</td>
                    <td className="px-4 py-3" style={{ color: "var(--text-secondary)" }}>{r.week_label}</td>
                    <td className="px-4 py-3 text-center font-medium" style={{ color: "var(--accent-blue)" }}>{r.total_count}</td>
                    <td className="px-4 py-3 text-center" style={{ color: "var(--accent-red)" }}>{r.overdue_count}</td>
                    <td className="px-4 py-3 text-center" style={{ color: "var(--accent-orange)" }}>{r.no_reason_count}</td>
                    <td className="px-4 py-3 text-center" style={{ color: "var(--accent-blue)" }}>{r.pending_count}</td>
                    <td className="px-4 py-3 text-center" style={{ color: "var(--text-secondary)" }}>{r.sent_chats}</td>
                    <td className="px-4 py-3 text-right space-x-2">
                      <button onClick={() => handleView(r.id)} disabled={detailLoading}
                        className="text-xs px-2 py-1 rounded"
                        style={{ color: "var(--accent-blue)", backgroundColor: "rgba(73,132,255,0.1)" }}>
                        {detailLoading ? "..." : "查看"}
                      </button>
                      <a href={getAbnormalExportUrl(undefined, r.id)} target="_blank" rel="noreferrer"
                        className="text-xs px-2 py-1 rounded"
                        style={{ color: "var(--accent-green)", backgroundColor: "rgba(63,185,80,0.1)" }}>
                        导出
                      </a>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* 汇报详情 */}
      {detail && (
        <div className="jxspace-card">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              汇报详情 — {detail.report_date}（{detail.week_label}）· 触发于 {detail.trigger_time}
            </h3>
            <button onClick={() => setDetail(null)} className="text-xs px-2 py-1 rounded"
              style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}>
              关闭
            </button>
          </div>
          {sections.map(s => {
            const tasks = (summary[s.key] || []) as any[];
            if (!tasks.length) return null;
            return (
              <div key={s.key} className="mb-4">
                <p className="text-sm font-semibold mb-2" style={{ color: s.color }}>{s.label}（{tasks.length} 项）</p>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
                        <th className="text-left px-3 py-2 font-medium" style={{ color: "var(--text-secondary)" }}>产品名</th>
                        <th className="text-left px-3 py-2 font-medium" style={{ color: "var(--text-secondary)" }}>跟进负责人</th>
                        <th className="text-left px-3 py-2 font-medium" style={{ color: "var(--text-secondary)" }}>要求结束时间</th>
                        <th className="text-left px-3 py-2 font-medium" style={{ color: "var(--text-secondary)" }}>进度</th>
                        <th className="text-left px-3 py-2 font-medium" style={{ color: "var(--text-secondary)" }}>负责人（开发）</th>
                        <th className="text-left px-3 py-2 font-medium" style={{ color: "var(--text-secondary)" }}>原因</th>
                        <th className="text-left px-3 py-2 font-medium" style={{ color: "var(--text-secondary)" }}>异常类型</th>
                      </tr>
                    </thead>
                    <tbody>
                      {tasks.map((t, i) => (
                        <tr key={i} className="border-t" style={{ borderColor: "var(--border-color)" }}>
                          <td className="px-3 py-2" style={{ color: "var(--text-primary)" }}>{t["产品名"] || "-"}</td>
                          <td className="px-3 py-2" style={{ color: "var(--text-secondary)" }}>{t["跟进负责人"] || "-"}</td>
                          <td className="px-3 py-2" style={{ color: "var(--text-secondary)" }}>{t["要求结束时间"] || "-"}</td>
                          <td className="px-3 py-2" style={{ color: "var(--text-secondary)" }}>{t["进度"] || "-"}</td>
                          <td className="px-3 py-2" style={{ color: "var(--text-secondary)" }}>{t["负责人（开发）"] || "-"}</td>
                          <td className="px-3 py-2" style={{ color: "var(--accent-orange)" }}>{t["原因"] || "（空）"}</td>
                          <td className="px-3 py-2" style={{ color: "var(--accent-red)" }}>{t["异常类型"] || "-"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          })}
          {!sections.some(s => (summary[s.key] || []).length > 0) && (
            <p className="text-sm py-4 text-center" style={{ color: "var(--text-tertiary)" }}>本次汇报无异常任务</p>
          )}
        </div>
      )}
    </div>
  );
}
