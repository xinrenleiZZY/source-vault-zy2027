"use client";

import { Fragment, useCallback, useEffect, useState } from "react";
import { api, type FestivalCalendar } from "@/lib/api";

function fmtDate(dt?: string | null) {
  if (!dt) return "-";
  return dt.slice(0, 10);
}

interface PeriodRow {
  start: string;
  end: string;
  label: string;
}

/** festival_periods JSON → 可编辑行（容错：非法 JSON 返回空） */
function parsePeriods(raw: string | null): PeriodRow[] {
  if (!raw) return [];
  try {
    const arr = JSON.parse(raw);
    if (!Array.isArray(arr)) return [];
    return arr.map((p: Record<string, unknown>) => ({
      start: String(p?.start ?? "").slice(0, 10),
      end: String(p?.end ?? p?.start ?? "").slice(0, 10),
      label: String(p?.label ?? ""),
    }));
  } catch {
    return [];
  }
}

function periodsText(raw: string | null): string {
  const rows = parsePeriods(raw);
  if (rows.length === 0) return "—";
  return rows.map(r => `${r.start}~${r.end}${r.label ? `(${r.label})` : ""}`).join("；");
}

const KIND_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "普通节日" },
  { value: "季节类", label: "季节类（整季销售）" },
];

export default function FestivalCalendarPage() {
  const [festivals, setFestivals] = useState<FestivalCalendar[]>([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState<string | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState<PeriodRow[]>([]);
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    api.festivalCalendar
      .list()
      .then(setFestivals)
      .catch(() => setFestivals([]))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const now = new Date().getMonth() + 1;
  const inSeason = (f: FestivalCalendar): boolean | null => {
    const s = f.hot_start_month;
    const e = f.hot_end_month;
    if (s == null || e == null) return null;
    return s <= e ? now >= s && now <= e : now >= s || now <= e;
  };

  const save = async (f: FestivalCalendar, payload: Record<string, unknown>) => {
    setSaving(true);
    setMsg(null);
    try {
      await api.festivalCalendar.update(f.id, payload);
      setMsg(`${f.festival} 已保存`);
      setEditing(null);
      load();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const startEditPeriods = (f: FestivalCalendar) => {
    setEditing(f.id);
    setDraft(parsePeriods(f.festival_periods));
    setMsg(null);
  };

  const inputCls = "px-2 py-1 rounded border text-xs font-mono";
  const inputStyle = { backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" };

  return (
    <div>
      <h1 className="text-2xl font-bold mb-2">节日日历</h1>
      <p className="text-sm mb-1" style={{ color: "var(--text-tertiary)" }}>
        {loading ? "加载中..." : `共 ${festivals.length} 条节日记录`}
      </p>
      <p className="text-xs mb-4" style={{ color: "var(--text-tertiary)" }}>
        类型「季节类」= 整季销售（冬季类/夏季类/春季类/秋季类），采购门禁按「季末 − 缓冲 → 最晚采购日」判断；
        销售时间段（festival_periods）用于普通节日的"进段即不可采购"判定与第二高峰期识别。
      </p>
      {msg && <p className="text-xs mb-3" style={{ color: msg.includes("失败") ? "var(--accent-red)" : "var(--accent-green)" }}>{msg}</p>}
      {!loading && festivals.length === 0 && <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>暂无节日数据</div>}
      {festivals.length > 0 && (
        <div className="card overflow-x-auto">
          <table className="data-table data-table-striped">
            <thead><tr>
              <th className="text-left">节日</th>
              <th className="text-left">类型</th>
              <th className="text-left">日期</th>
              <th className="text-left">销售时间段</th>
              <th className="text-left">热卖期</th>
              <th className="text-center">热卖开始</th>
              <th className="text-center">热卖结束</th>
              <th className="text-center">状态</th>
            </tr></thead>
            <tbody>{festivals.map(f => {
              const season = inSeason(f);
              return (
                <Fragment key={f.id}>
                  <tr>
                    <td className="py-2 pr-4">{f.festival}</td>
                    <td className="py-2 pr-4">
                      <select
                        className={inputCls}
                        style={inputStyle}
                        value={f.festival_kind ?? ""}
                        disabled={saving}
                        onChange={(e) => save(f, { festival_kind: e.target.value || null })}
                      >
                        {KIND_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                      </select>
                    </td>
                    <td className="py-2 pr-4 font-mono text-xs">{fmtDate(f.festival_date)}</td>
                    <td className="py-2 pr-4 text-xs">
                      <span className="mr-2">{periodsText(f.festival_periods)}</span>
                      <button
                        className="px-2 py-0.5 rounded text-[11px]"
                        style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}
                        onClick={() => (editing === f.id ? setEditing(null) : startEditPeriods(f))}
                      >
                        {editing === f.id ? "收起" : "编辑"}
                      </button>
                    </td>
                    <td className="py-2 pr-4 text-xs">{f.hot_period || "-"}</td>
                    <td className="py-2 pr-4 text-center">{f.hot_start_month != null ? `${f.hot_start_month}月` : "-"}</td>
                    <td className="py-2 pr-4 text-center">{f.hot_end_month != null ? `${f.hot_end_month}月` : "-"}</td>
                    <td className="py-2 text-center">
                      {season === true && <span className="px-2 py-0.5 rounded text-xs font-medium" style={{ backgroundColor: "#dcfce7", color: "#166534" }}>🔥 热卖中</span>}
                      {season === false && <span className="px-2 py-0.5 rounded text-xs font-medium" style={{ backgroundColor: "#f1f5f9", color: "#64748b" }}>非热卖期</span>}
                      {season === null && "-"}
                    </td>
                  </tr>
                  {editing === f.id && (
                    <tr>
                      <td colSpan={8} className="py-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                        <p className="text-xs font-semibold mb-2">销售时间段（festival_periods）：支持多段，多段之间是"或"关系</p>
                        <div className="space-y-2">
                          {draft.map((p, i) => (
                            <div key={i} className="flex items-center gap-2">
                              <input type="date" className={inputCls} style={inputStyle} value={p.start}
                                onChange={e => setDraft(d => d.map((x, j) => j === i ? { ...x, start: e.target.value } : x))} />
                              <span className="text-xs">~</span>
                              <input type="date" className={inputCls} style={inputStyle} value={p.end}
                                onChange={e => setDraft(d => d.map((x, j) => j === i ? { ...x, end: e.target.value } : x))} />
                              <input className={inputCls} style={inputStyle} placeholder="标签（可选，如 万圣节）" value={p.label}
                                onChange={e => setDraft(d => d.map((x, j) => j === i ? { ...x, label: e.target.value } : x))} />
                              <button className="px-2 py-0.5 rounded text-[11px]"
                                style={{ backgroundColor: "#fee2e2", color: "#b91c1c" }}
                                onClick={() => setDraft(d => d.filter((_, j) => j !== i))}>删除</button>
                            </div>
                          ))}
                          {draft.length === 0 && <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>暂无时间段（空=不参与"进段"判定，季节类应为空）</p>}
                        </div>
                        <div className="flex items-center gap-2 mt-3">
                          <button className="px-2 py-1 rounded text-xs"
                            style={{ backgroundColor: "var(--bg-secondary)", color: "var(--text-primary)" }}
                            onClick={() => setDraft(d => [...d, { start: "", end: "", label: "" }])}>+ 添加时间段</button>
                          <button className="px-3 py-1 rounded text-xs font-medium text-white"
                            style={{ backgroundColor: saving ? "#94a3b8" : "var(--accent-blue)" }}
                            disabled={saving}
                            onClick={() => {
                              const clean = draft.filter(p => p.start && p.end)
                                .map(p => ({ start: p.start, end: p.end, label: p.label }));
                              save(f, { festival_periods: JSON.stringify(clean) });
                            }}>保存时间段</button>
                          <button className="px-2 py-1 rounded text-xs"
                            style={{ backgroundColor: "var(--bg-secondary)", color: "var(--text-primary)" }}
                            onClick={() => setDraft([])}>清空（设为空数组）</button>
                          <span className="text-[11px]" style={{ color: "var(--text-tertiary)" }}>
                            留空段会被丢弃；清空后保存 = '[]'
                          </span>
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}
