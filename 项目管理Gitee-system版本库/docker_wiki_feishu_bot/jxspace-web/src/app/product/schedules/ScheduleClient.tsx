"use client";

import { useState } from "react";
import { ScheduleRule, createSchedule, updateSchedule, deleteSchedule } from "@/lib/product-api";

const MODE_LABELS: Record<string, string> = {
  "1": "模式1（首次提醒）— 明天截止",
  "2": "模式2（再次提醒）— 今天截止",
  "3": "模式3（最终提醒）— 初稿为空",
  "4": "模式4（逾期提醒）— 原因为空",
};

const MODE_OPTIONS = [
  { value: "1", label: "模式1 — 明天截止" },
  { value: "2", label: "模式2 — 今天截止" },
  { value: "3", label: "模式3 — 初稿为空" },
  { value: "4", label: "模式4 — 原因为空（17:00）" },
];

const DAY_OPTIONS = [
  { value: "*", label: "每天" },
  { value: "0", label: "周一" },
  { value: "1", label: "周二" },
  { value: "2", label: "周三" },
  { value: "3", label: "周四" },
  { value: "4", label: "周五" },
  { value: "5", label: "周六" },
  { value: "6", label: "周日" },
  { value: "0-4", label: "工作日" },
  { value: "5,6", label: "周末" },
];

interface Props {
  rules: ScheduleRule[];
}

export default function ScheduleClient({ rules: initial }: Props) {
  const [rules, setRules] = useState(initial);
  const [showForm, setShowForm] = useState(false);
  const [hour, setHour] = useState("9");
  const [minute, setMinute] = useState("0");
  const [mode, setMode] = useState("1");
  const [dayOfWeek, setDayOfWeek] = useState("*");
  const [cronExpr, setCronExpr] = useState("");
  const [useCron, setUseCron] = useState(false);
  const [saving, setSaving] = useState(false);

  const handleToggle = async (rule: ScheduleRule) => {
    await updateSchedule(rule.id, { enabled: !rule.enabled });
    setRules(rules.map(r => r.id === rule.id ? { ...r, enabled: !r.enabled } : r));
  };

  const handleDelete = async (id: number) => {
    if (!confirm("确定删除此规则？")) return;
    await deleteSchedule(id);
    setRules(rules.filter(r => r.id !== id));
  };

  const handleAdd = async () => {
    setSaving(true);
    try {
      const h = parseInt(hour) || 9;
      const m = parseInt(minute) || 0;
      const result = await createSchedule({
        hour: h, minute: m, mode,
        day_of_week: useCron ? "*" : dayOfWeek,
        cron_expr: useCron ? cronExpr : "",
        enabled: true,
      });
      setRules([...rules, {
        id: result.id, hour: h, minute: m, mode,
        day_of_week: useCron ? "*" : dayOfWeek,
        day_of_week_label: useCron ? "自定义" : DAY_OPTIONS.find(d => d.value === dayOfWeek)?.label || "每天",
        cron_expr: useCron ? cronExpr : "",
        enabled: true, name: "",
      }]);
      setShowForm(false);
    } catch {}
    setSaving(false);
  };

  return (
    <div className="space-y-4">
      {!showForm && (
        <button onClick={() => setShowForm(true)}
          className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium text-white bg-green-500 hover:opacity-90 transition-opacity">
          ➕ 新增定时规则
        </button>
      )}

      {showForm && (
        <div className="jxspace-card">
          <h3 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>新增规则</h3>

          {/* 简单模式 / Cron 模式切换 */}
          <div className="flex gap-4 mb-4">
            <label className="flex items-center gap-1.5 text-xs" style={{ color: "var(--text-secondary)" }}>
              <input type="checkbox" checked={useCron} onChange={e => setUseCron(e.target.checked)} className="w-3 h-3" />
              使用 Cron 表达式
            </label>
          </div>

          {useCron ? (
            <div className="flex flex-wrap items-end gap-4">
              <div>
                <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>Cron 表达式</label>
                <input type="text" value={cronExpr} onChange={e => setCronExpr(e.target.value)}
                  className="w-56 px-3 py-2 rounded-lg text-sm outline-none font-mono"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
                  placeholder="分 时 日 月 周，如 0 9 * * 1-5" />
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>模式</label>
                <select value={mode} onChange={e => setMode(e.target.value)}
                  className="px-3 py-2 rounded-lg text-sm outline-none"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}>
                  {MODE_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap items-end gap-4">
              <div>
                <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>重复</label>
                <select value={dayOfWeek} onChange={e => setDayOfWeek(e.target.value)}
                  className="w-28 px-3 py-2 rounded-lg text-sm outline-none"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}>
                  {DAY_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>时 (0-23)</label>
                <input type="number" min={0} max={23} value={hour} onChange={e => setHour(e.target.value)}
                  className="w-20 px-3 py-2 rounded-lg text-sm outline-none"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>分 (0-59)</label>
                <input type="number" min={0} max={59} value={minute} onChange={e => setMinute(e.target.value)}
                  className="w-20 px-3 py-2 rounded-lg text-sm outline-none"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>模式</label>
                <select value={mode} onChange={e => setMode(e.target.value)}
                  className="px-3 py-2 rounded-lg text-sm outline-none"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}>
                  {MODE_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              </div>
            </div>
          )}

          <div className="flex gap-2 mt-4">
            <button onClick={handleAdd} disabled={saving}
              className="px-4 py-2 rounded-lg text-sm font-medium text-white bg-blue-500 hover:opacity-90 disabled:opacity-50">
              {saving ? "保存中..." : "保存"}
            </button>
            <button onClick={() => setShowForm(false)}
              className="px-4 py-2 rounded-lg text-sm font-medium"
              style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}>
              取消
            </button>
          </div>
        </div>
      )}

      {/* 规则列表 */}
      <div className="jxspace-card">
        <table className="w-full text-sm">
          <thead>
            <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
              <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>名称</th>
              <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>时间</th>
              <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>重复</th>
              <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>模式</th>
              <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>状态</th>
              <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {rules.length === 0 ? (
              <tr><td colSpan={6} className="text-center py-8" style={{ color: "var(--text-tertiary)" }}>暂无规则，点击上方按钮添加</td></tr>
            ) : (
              rules.map(rule => (
                <tr key={rule.id} className="border-t transition-colors hover:bg-[var(--hover-bg)]" style={{ borderColor: "var(--border-color)" }}>
                  <td className="px-4 py-3 font-medium" style={{ color: "var(--text-primary)" }}>{rule.name}</td>
                  <td className="px-4 py-3">
                    <code className="px-1.5 py-0.5 rounded text-xs" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                      {String(rule.hour).padStart(2, "0")}:{String(rule.minute).padStart(2, "0")}
                    </code>
                  </td>
                  <td className="px-4 py-3 text-xs" style={{ color: "var(--text-secondary)" }}>
                    {(rule as any).day_of_week_label || "每天"}
                  </td>
                  <td className="px-4 py-3 text-xs" style={{ color: "var(--text-secondary)" }}>{MODE_LABELS[rule.mode] || `模式${rule.mode}`}</td>
                  <td className="px-4 py-3">
                    <button onClick={() => handleToggle(rule)}
                      className="text-xs font-medium px-2 py-0.5 rounded"
                      style={{
                        color: rule.enabled ? "var(--accent-green)" : "var(--text-tertiary)",
                        backgroundColor: rule.enabled ? "rgba(63,185,80,0.15)" : "var(--bg-tertiary)",
                      }}>
                      {rule.enabled ? "启用" : "停用"}
                    </button>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button onClick={() => handleDelete(rule.id)}
                      className="text-xs px-2 py-1 rounded hover:bg-red-100"
                      style={{ color: "var(--accent-red)" }}>删除</button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
