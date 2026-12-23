"use client";

import { useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import { api, type Shift } from "@/lib/attendance-api";

const specialNames = ["temu", "IT", "JIT", "财务", "值班"];

function category(shift: Shift) {
  return specialNames.some((name) =>
    shift.shift_name.toLowerCase().includes(name.toLowerCase()),
  )
    ? "特殊班次"
    : shift.shift_name.includes("仓")
      ? "仓库班次"
      : "正常班次";
}

function firstRule(shift: Shift, key: string) {
  const value = shift.rules?.[key];
  if (!Array.isArray(value) || !value.length) return null;
  return value[0] && typeof value[0] === "object"
    ? (value[0] as Record<string, unknown>)
    : null;
}

export default function Shifts({
  embedded = false,
  sharedCompanyId,
  onSharedCompanyChange,
}: {
  embedded?: boolean;
  sharedCompanyId?: string;
  onSharedCompanyChange?: (companyId: string) => void;
} = {}) {
  const companyState = useCompanies();
  const { companies, loading: companyLoading } = companyState;
  const companyId = sharedCompanyId || companyState.companyId;
  const setCompanyId = onSharedCompanyChange || companyState.setCompanyId;
  const [items, setItems] = useState<Shift[]>([]);
  const [selected, setSelected] = useState<Shift | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.shifts(companyId);
      setItems(result);
      setSelected((current) =>
        result.find((item) => item.shift_id === current?.shift_id) ||
        result[0] ||
        null,
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "班次加载失败");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId]);

  const counts = useMemo(() => {
    const values = { 正常班次: 0, 仓库班次: 0, 特殊班次: 0 };
    items.forEach((item) => {
      values[category(item) as keyof typeof values] += 1;
    });
    return values;
  }, [items]);

  return (
    <div className={embedded ? "shifts-embedded" : "page"}>
      {!embedded ? (
        <section className="page-hero">
          <p className="eyebrow">SHIFT CATALOG</p>
          <h1>班次信息</h1>
          <p>
            只读展示飞书同步的班次时间与规则摘要，不提供本地新增、编辑或删除。
          </p>
        </section>
      ) : null}
      <div className="toolbar">
        <select
          className="select"
          value={companyId}
          onChange={(event) => setCompanyId(event.target.value)}
          disabled={companyLoading || !companies.length}
        >
          {!companies.length && <option value="">暂无公司</option>}
          {companies.map((company) => (
            <option key={company.company_id} value={company.company_id}>
              {company.company_name}
            </option>
          ))}
        </select>
        <button className="btn-secondary" onClick={load} disabled={busy}>
          刷新
        </button>
      </div>
      {error && <div className="card error">{error}</div>}
      <div className="metrics">
        <article className="metric">
          <span>全部班次</span>
          <strong>{items.length}</strong>
          <small>飞书来源</small>
        </article>
        <article className="metric">
          <span>正常班次</span>
          <strong>{counts["正常班次"]}</strong>
          <small>A / B 等</small>
        </article>
        <article className="metric">
          <span>仓库班次</span>
          <strong>{counts["仓库班次"]}</strong>
          <small>固定单休场景</small>
        </article>
        <article className="metric">
          <span>特殊班次</span>
          <strong>{counts["特殊班次"]}</strong>
          <small>temu / IT / 值班</small>
        </article>
      </div>
      <div className="split-layout">
        <section className="card">
          <div className="card-head">
            <h2>班次清单</h2>
            <span className="badge">{items.length} 个</span>
          </div>
          <div className="list">
            {!items.length ? (
              <div className="empty-state">暂无班次，请先执行飞书同步。</div>
            ) : (
              items.map((shift) => (
                <button
                  key={shift.shift_id}
                  className={`shift-card ${
                    selected?.shift_id === shift.shift_id ? "selected" : ""
                  }`}
                  onClick={() => setSelected(shift)}
                >
                  <span className="shift-symbol">
                    {shift.shift_name.slice(0, 1)}
                  </span>
                  <span>
                    <strong>{shift.shift_name}</strong>
                    <small className="mono">{shift.shift_id}</small>
                  </span>
                  <span className="badge">{category(shift)}</span>
                </button>
              ))
            )}
          </div>
        </section>
        <section className="card detail-card">
          <div className="card-head">
          <h2>班次信息详情</h2>
            {selected && <span className="badge ok">{category(selected)}</span>}
          </div>
          {!selected ? (
            <div className="empty-state">选择一个班次查看详情。</div>
          ) : (
            <>
              <div className="detail-title">
                <div className="shift-symbol large-symbol">
                  {selected.shift_name.slice(0, 1)}
                </div>
                <div>
                  <h3>{selected.shift_name}</h3>
                  <p className="mono">{selected.shift_id}</p>
                </div>
              </div>
              <div className="detail-grid">
                <div>
                  <span>上班时间</span>
                  <strong>{String(firstRule(selected, "punch_time_rule")?.on_time || "—")}</strong>
                </div>
                <div>
                  <span>下班时间</span>
                  <strong>{String(firstRule(selected, "punch_time_rule")?.off_time || "—")}</strong>
                </div>
                <div>
                  <span>午休时间</span>
                  <strong>
                    {firstRule(selected, "rest_time_rule")
                      ? `${String(firstRule(selected, "rest_time_rule")?.rest_begin_time || "—")} - ${String(firstRule(selected, "rest_time_rule")?.rest_end_time || "—")}`
                      : "—"}
                  </strong>
                </div>
                <div>
                  <span>每日打卡次数</span>
                  <strong>{String(selected.rules?.punch_times ?? "—")}</strong>
                </div>
                <div>
                  <span>弹性班次</span>
                  <strong>{selected.rules?.is_flexible ? `是 · ${String(selected.rules.flexible_minutes || 0)} 分钟` : "否"}</strong>
                </div>
                <div>
                  <span>迟到/早退认定</span>
                  <strong>
                    迟到 {String(firstRule(selected, "punch_time_rule")?.late_minutes_as_late ?? "—")} 分钟 · 早退 {String(firstRule(selected, "punch_time_rule")?.early_minutes_as_early ?? "—")} 分钟
                  </strong>
                </div>
                <div>
                  <span>班次分类</span>
                  <strong>{category(selected)}</strong>
                </div>
                <div>
                  <span>来源更新时间</span>
                  <strong>{selected.source_updated_at ? new Date(selected.source_updated_at).toLocaleString("zh-CN") : "—"}</strong>
                </div>
              </div>
            </>
          )}
        </section>
      </div>
      <section className="card">
        <div className="card-head">
          <h2>分类口径</h2>
          <span className="badge">展示层归类</span>
        </div>
        <div className="shortcut-grid">
          <div className="shortcut-card">
            <strong>正常班次</strong>
            <span>A班、B班、仓库班</span>
          </div>
          <div className="shortcut-card">
            <strong>特殊班次</strong>
            <span>temu班、IT部A班、JIT值班、财务值班</span>
          </div>
          <div className="shortcut-card">
            <strong>休息状态</strong>
            <span>正常休息、调休、补班是日期状态，不是固定班次</span>
          </div>
        </div>
      </section>
    </div>
  );
}
