"use client";

import { useCallback, useEffect, useState } from "react";
import type { CSSProperties } from "react";

const API = "/api/product-category-sync";

type ConfigField = {
  key: string;
  label: string;
  secret: boolean;
  required: boolean;
  configured: boolean;
  source: string;
  value?: string;
};

type TaskMeta = {
  id: string;
  title: string;
  description: string;
  default_cron: string;
  dry_run_meaning: string;
  effects: string;
};

type RunnerSnap = {
  running?: boolean;
  last_started?: number;
  last_finished?: number;
  last_error?: string;
  last_outcome?: Record<string, unknown>;
};

type PlanRow = { product?: string; category?: string; source?: string; bundle?: string };

type StatusPayload = {
  runner?: RunnerSnap;
  reminder?: RunnerSnap;
  last_run?: Record<string, unknown>;
  last_reminder?: Record<string, unknown>;
  detail?: { ts?: string; plans?: PlanRow[]; writeback?: Record<string, unknown> };
};

type MetaPayload = {
  tasks?: TaskMeta[];
  dry_run?: boolean;
  weekdays?: string;
  scheduler?: { enabled?: boolean };
};

type ScheduleRow = { id: string; job: string; title: string; cron: string; next_run: string };

const CARD: CSSProperties = {
  background: "#fff",
  borderRadius: 14,
  padding: "16px 18px",
  boxShadow: "0 1px 2px rgba(16,24,40,.06)",
  marginBottom: 14,
};
const STAT: CSSProperties = {
  background: "#fff",
  borderRadius: 14,
  padding: "14px 18px",
  boxShadow: "0 1px 2px rgba(16,24,40,.06)",
};
const MUTED: CSSProperties = { color: "#6b7280", fontSize: 13, margin: "4px 0" };
const INPUT: CSSProperties = {
  width: "100%",
  padding: "6px 8px",
  border: "1px solid #dcdfe6",
  borderRadius: 6,
  fontSize: 13,
};
const BTN: CSSProperties = {
  fontSize: 13,
  padding: "7px 14px",
  borderRadius: 8,
  border: "1px solid #dcdfe6",
  background: "#fff",
  cursor: "pointer",
  color: "#374151",
};
const BTN_SIM: CSSProperties = { ...BTN, background: "#eef2ff", borderColor: "#c7d2fe", color: "#4338ca" };
const BTN_REAL: CSSProperties = { ...BTN, background: "#ef4444", borderColor: "#ef4444", color: "#fff" };
const CHIP: CSSProperties = {
  fontSize: 12,
  padding: "2px 8px",
  borderRadius: 999,
  background: "#fef3c7",
  color: "#92400e",
};

function fmtTs(sec?: number): string {
  if (!sec) return "—";
  return new Date(sec * 1000).toLocaleString("zh-CN", { hour12: false });
}

function val(v: unknown): string {
  return v === undefined || v === null ? "—" : String(v);
}

export default function ProductCategorySyncPage() {
  const [meta, setMeta] = useState<MetaPayload>({});
  const [status, setStatus] = useState<StatusPayload>({});
  const [schedules, setSchedules] = useState<ScheduleRow[]>([]);
  const [fields, setFields] = useState<ConfigField[]>([]);
  const [tab, setTab] = useState("tasks");
  const [toast, setToast] = useState("");
  const [cfgHint, setCfgHint] = useState("");
  const [form, setForm] = useState<Record<string, string>>({});
  const [logTask, setLogTask] = useState("run_once");
  const [logText, setLogText] = useState("加载中…");
  const [logSrc, setLogSrc] = useState("");

  const load = useCallback(async () => {
    try {
      const [m, s, sc, se] = await Promise.all([
        fetch(`${API}/meta`, { cache: "no-store" }).then((r) => r.json()),
        fetch(`${API}/status`, { cache: "no-store" }).then((r) => r.json()),
        fetch(`${API}/schedules`, { cache: "no-store" }).then((r) => r.json()),
        fetch(`${API}/settings`, { cache: "no-store" }).then((r) => r.json()),
      ]);
      setMeta(m);
      setStatus(s);
      setSchedules(sc.rows || []);
      setFields(se.fields || []);
    } catch (err) {
      setToast(`加载失败：${err}`);
    }
  }, []);

  const loadLog = useCallback(async () => {
    try {
      const data = await fetch(`${API}/tasks/${logTask}/log?lines=200`, { cache: "no-store" }).then(
        (r) => r.json(),
      );
      setLogText(data.text || "（暂无日志）");
      setLogSrc(data.file ? `来源：${data.file}` : data.ts ? `时间：${data.ts}` : "");
    } catch (err) {
      setLogText(`加载失败：${err}`);
    }
  }, [logTask]);

  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), 15000);
    return () => clearInterval(timer);
  }, [load]);

  useEffect(() => {
    if (tab === "logs") void loadLog();
  }, [tab, loadLog]);

  async function triggerTask(task: string, simulate: boolean) {
    setToast(`${simulate ? "模拟执行" : "真实执行"} 已提交（${task}）…`);
    try {
      const resp = await fetch(`${API}/tasks/${task}/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dry_run: simulate }),
      });
      const data = await resp.json();
      setToast(data.status === "started" ? "已开始，稍后自动刷新…" : data.detail || data.status || "未知结果");
    } catch (err) {
      setToast(`提交失败：${err}`);
    }
    setTimeout(() => void load(), 1500);
  }

  async function saveConfig() {
    const payload: Record<string, string> = {};
    Object.entries(form).forEach(([key, value]) => {
      const text = (value || "").trim();
      if (text) payload[key] = text;
    });
    if (Object.keys(payload).length === 0) {
      setCfgHint("没有填写任何新值");
      return;
    }
    try {
      const resp = await fetch(`${API}/settings`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) {
        setCfgHint(`保存失败：${data.detail || resp.status}`);
        return;
      }
      setFields(data.fields || []);
      setForm({});
      setCfgHint("已保存，下一轮执行生效（密钥不回显）");
      void load();
    } catch (err) {
      setCfgHint(`保存失败：${err}`);
    }
  }

  const tasks = meta.tasks || [];
  const schedEnabled = Boolean(meta.scheduler && meta.scheduler.enabled);
  const runners: Record<string, RunnerSnap> = {
    run_once: status.runner || {},
    remind: status.reminder || {},
  };
  const last = status.last_run || {};
  const detail = status.detail || {};
  const rem = status.last_reminder || {};
  const plans = detail.plans || [];

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 16 }}>
        <div>
          <h1 style={{ fontSize: 22, fontWeight: 600, margin: "0 0 4px" }}>🏷️ 新品产品分类</h1>
          <p style={{ color: "#6b7280", fontSize: 13, margin: 0 }}>
            开发部 · 定时读分类表待分类新品 → 视觉识别与判定 → 试算/写回 → 飞书群提醒；17:30 审核提醒
          </p>
        </div>
        <button style={BTN} onClick={() => void load()}>
          刷新
        </button>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", gap: 14, marginBottom: 14 }}>
        <div style={STAT}>
          <div style={{ color: "#6b7280", fontSize: 12, marginBottom: 8 }}>任务数量</div>
          <div style={{ fontSize: 22, fontWeight: 600 }}>{tasks.length || "—"}</div>
        </div>
        <div style={STAT}>
          <div style={{ color: "#6b7280", fontSize: 12, marginBottom: 8 }}>自带调度</div>
          <div style={{ fontSize: 22, fontWeight: 600, color: schedEnabled ? "#16a34a" : "#dc2626" }}>
            {schedEnabled ? "运行中" : "已停止"}
          </div>
        </div>
        <div style={STAT}>
          <div style={{ color: "#6b7280", fontSize: 12, marginBottom: 8 }}>安全模式</div>
          <div style={{ fontSize: 22, fontWeight: 600, color: meta.dry_run ? "#16a34a" : "#dc2626" }}>
            {meta.dry_run ? "只试算" : "真实执行"}
          </div>
        </div>
        <div style={STAT}>
          <div style={{ color: "#6b7280", fontSize: 12, marginBottom: 8 }}>运行窗口</div>
          <div style={{ fontSize: 22, fontWeight: 600 }}>{meta.weekdays || "周一至周六"}</div>
        </div>
      </div>

      {toast ? <div style={{ ...MUTED, marginBottom: 8 }}>{toast}</div> : null}

      <div style={{ display: "flex", gap: 6, marginBottom: 14 }}>
        {[
          ["tasks", "任务面板"],
          ["config", "配置中心"],
          ["schedule", "调度设置"],
          ["logs", "运行日志"],
        ].map(([key, label]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            style={{
              ...BTN,
              border: tab === key ? "1px solid #e0e7ff" : "1px solid transparent",
              background: tab === key ? "#fff" : "transparent",
              color: tab === key ? "#4f46e5" : "#4b5563",
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "tasks" ? (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 14 }}>
            {tasks.map((task) => {
              const st = runners[task.id] || {};
              const busy = Boolean(st.running);
              const outcome = st.last_outcome || {};
              const outcomeKeys = Object.keys(outcome);
              return (
                <div key={task.id} style={CARD}>
                  <h2 style={{ fontSize: 16, margin: "0 0 6px", display: "flex", alignItems: "center", gap: 8 }}>
                    {task.title} <span style={CHIP}>{task.id}</span>
                  </h2>
                  <div style={MUTED}>{task.description}</div>
                  <div style={MUTED}>
                    默认 cron：<code>{task.default_cron}</code>　·　模拟执行：{task.dry_run_meaning}
                  </div>
                  <div style={MUTED}>副作用：{task.effects}</div>
                  <div style={{ display: "flex", gap: 8, marginTop: 12, alignItems: "center", flexWrap: "wrap" }}>
                    <button style={BTN_SIM} disabled={busy} onClick={() => void triggerTask(task.id, true)}>
                      模拟执行
                    </button>
                    <button style={BTN_REAL} disabled={busy} onClick={() => void triggerTask(task.id, false)}>
                      真实执行
                    </button>
                    <span style={MUTED}>
                      {busy ? "运行中…" : st.last_finished ? `上次：${fmtTs(st.last_finished)}` : "尚未运行"}
                    </span>
                  </div>
                  {st.last_error ? (
                    <div style={{ color: "#b91c1c", fontSize: 13 }}>最近错误：{st.last_error}</div>
                  ) : null}
                  {outcomeKeys.length ? (
                    <div style={MUTED}>
                      上次结果：<code>{outcomeKeys.map((k) => `${k}=${val(outcome[k])}`).join(", ")}</code>
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>

          <div style={CARD}>
            <h2 style={{ fontSize: 16, margin: "0 0 6px", display: "flex", alignItems: "center", gap: 8 }}>
              最近一轮新品分类 <span style={{ ...CHIP, background: "#e0e7ff", color: "#3730a3" }}>{String(last.ts || detail.ts || "—")}</span>
            </h2>
            <div style={MUTED}>
              待分类 {val(last.pending)}　·　建议 {val(last.plans)}　·　未处理 {val(last.unprocessed)}　·　缺采购表{" "}
              {val(last.missing)}　·　群提醒：{last.notified ? "已发" : last.silent ? "无新品，未发" : "未发"}
              {rem.ts ? `　·　上次审核提醒：${String(rem.ts)}（待审 ${val(rem.pending)} 个）` : ""}
            </div>
            {plans.length ? (
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                <thead>
                  <tr style={{ color: "#6b7280" }}>
                    <th style={{ textAlign: "left", padding: 8 }}>产品</th>
                    <th style={{ textAlign: "left", padding: 8 }}>建议类目</th>
                    <th style={{ textAlign: "left", padding: 8 }}>来源</th>
                    <th style={{ textAlign: "left", padding: 8 }}>固定搭配</th>
                  </tr>
                </thead>
                <tbody>
                  {plans.map((p, index) => (
                    <tr key={`${p.product}-${index}`}>
                      <td style={{ padding: 8, borderTop: "1px solid #f1f2f4" }}>{p.product}</td>
                      <td style={{ padding: 8, borderTop: "1px solid #f1f2f4" }}>{p.category}</td>
                      <td style={{ padding: 8, borderTop: "1px solid #f1f2f4" }}>{p.source}</td>
                      <td style={{ padding: 8, borderTop: "1px solid #f1f2f4" }}>{p.bundle}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div style={MUTED}>本轮无建议</div>
            )}
          </div>
        </>
      ) : null}

      {tab === "config" ? (
        <div style={CARD}>
          <h2 style={{ fontSize: 16, margin: "0 0 6px" }}>
            配置中心 <span style={MUTED}>密钥类只写不读；不填则沿用平台环境变量 / .env</span>
          </h2>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <thead>
              <tr style={{ color: "#6b7280" }}>
                <th style={{ textAlign: "left", padding: 8, width: 250 }}>配置项</th>
                <th style={{ textAlign: "left", padding: 8, width: 150 }}>当前状态</th>
                <th style={{ textAlign: "left", padding: 8 }}>填入新值</th>
              </tr>
            </thead>
            <tbody>
              {fields.map((field) => (
                <tr key={field.key}>
                  <td style={{ padding: 8, borderTop: "1px solid #f1f2f4" }}>
                    <code>{field.key}</code>
                    {field.required ? <span style={{ ...CHIP, marginLeft: 6 }}>必填</span> : null}
                    <div style={MUTED}>{field.label}</div>
                  </td>
                  <td style={{ padding: 8, borderTop: "1px solid #f1f2f4" }}>
                    {field.configured ? `已配置（${field.source}）` : "未配置"}
                  </td>
                  <td style={{ padding: 8, borderTop: "1px solid #f1f2f4" }}>
                    {field.key === "DRY_RUN" ? (
                      <select
                        style={{ ...BTN }}
                        value={form[field.key] || ""}
                        onChange={(e) => setForm({ ...form, [field.key]: e.target.value })}
                      >
                        <option value="">不修改</option>
                        <option value="true">true（只试算）</option>
                        <option value="false">false（真实写回）</option>
                      </select>
                    ) : (
                      <input
                        type={field.secret ? "password" : "text"}
                        autoComplete="new-password"
                        style={INPUT}
                        placeholder={field.configured ? "已配置（留空不修改）" : "未配置，请填写"}
                        value={form[field.key] ?? (field.secret ? "" : field.value || "")}
                        onChange={(e) => setForm({ ...form, [field.key]: e.target.value })}
                      />
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 12 }}>
            <button style={BTN_SIM} onClick={() => void saveConfig()}>
              保存配置
            </button>
            <span style={MUTED}>{cfgHint}</span>
          </div>
        </div>
      ) : null}

      {tab === "schedule" ? (
        <div style={CARD}>
          <h2 style={{ fontSize: 16, margin: "0 0 6px" }}>
            调度设置 <span style={MUTED}>只读；改 cron 需改 app/timetable.py 重新发版</span>
          </h2>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <thead>
              <tr style={{ color: "#6b7280" }}>
                <th style={{ textAlign: "left", padding: 8 }}>任务</th>
                <th style={{ textAlign: "left", padding: 8 }}>job</th>
                <th style={{ textAlign: "left", padding: 8 }}>cron</th>
                <th style={{ textAlign: "left", padding: 8 }}>下次触发</th>
              </tr>
            </thead>
            <tbody>
              {schedules.map((row) => (
                <tr key={row.id}>
                  <td style={{ padding: 8, borderTop: "1px solid #f1f2f4" }}>{row.title}</td>
                  <td style={{ padding: 8, borderTop: "1px solid #f1f2f4" }}>
                    <code>{row.job}</code>
                  </td>
                  <td style={{ padding: 8, borderTop: "1px solid #f1f2f4" }}>
                    <code>{row.cron}</code>
                  </td>
                  <td style={{ padding: 8, borderTop: "1px solid #f1f2f4" }}>{row.next_run || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {tab === "logs" ? (
        <div style={CARD}>
          <h2 style={{ fontSize: 16, margin: "0 0 6px", display: "flex", alignItems: "center", gap: 8 }}>
            运行日志
            <select style={BTN} value={logTask} onChange={(e) => setLogTask(e.target.value)}>
              <option value="run_once">新品分类</option>
              <option value="remind">审核提醒</option>
            </select>
            <span style={MUTED}>{logSrc}</span>
          </h2>
          <pre
            style={{
              background: "#0b1020",
              color: "#d1e0ff",
              padding: 12,
              borderRadius: 10,
              fontSize: 12,
              lineHeight: 1.5,
              overflow: "auto",
              maxHeight: 380,
              whiteSpace: "pre-wrap",
              wordBreak: "break-all",
              margin: 0,
            }}
          >
            {logText}
          </pre>
        </div>
      ) : null}
    </div>
  );
}
