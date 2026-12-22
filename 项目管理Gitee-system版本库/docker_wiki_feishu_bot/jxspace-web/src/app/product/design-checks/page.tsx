"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  DesignCheckBatch,
  DesignCheckStats,
  DesignPerson,
  getDesignPersons,
  getDesignCheckStats,
  importDesignPersons,
  triggerDesignCheck,
  updateDesignPerson,
} from "@/lib/product-api";

function shanghaiToday(): string {
  return new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

function formatTime(value: string | null): string {
  if (!value) return "-";
  return value.replace("T", " ").slice(0, 19);
}

const statusStyle: Record<string, { color: string; background: string }> = {
  responded: { color: "var(--accent-green)", background: "rgba(63,185,80,0.14)" },
  late: { color: "var(--accent-orange)", background: "rgba(210,153,34,0.16)" },
  pending: { color: "var(--accent-blue)", background: "rgba(56,139,253,0.14)" },
  missing: { color: "var(--accent-red)", background: "rgba(248,81,73,0.14)" },
};

export default function DesignChecksPage() {
  const [checkDate, setCheckDate] = useState(shanghaiToday);
  const [data, setData] = useState<DesignCheckStats | null>(null);
  const [selectedBatchId, setSelectedBatchId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [persons, setPersons] = useState<DesignPerson[]>([]);
  const [personsLoading, setPersonsLoading] = useState(true);
  const [personBusy, setPersonBusy] = useState<number | null>(null);

  const load = useCallback(async (date: string) => {
    setLoading(true);
    try {
      const result = await getDesignCheckStats(date);
      setData(result);
      setSelectedBatchId((current) => {
        if (current && result.batches.some((batch) => batch.id === current)) return current;
        return result.batches[0]?.id ?? null;
      });
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "加载统计失败");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadPersons = useCallback(async () => {
    setPersonsLoading(true);
    try {
      setPersons(await getDesignPersons());
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "加载设计人员失败");
    } finally {
      setPersonsLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(checkDate);
  }, [checkDate, load]);

  useEffect(() => {
    void loadPersons();
  }, [loadPersons]);

  const selectedBatch: DesignCheckBatch | undefined = useMemo(() => {
    if (!data) return undefined;
    return data.batches.find((batch) => batch.id === selectedBatchId) || data.batches[0];
  }, [data, selectedBatchId]);

  async function syncPersons() {
    setBusy(true);
    setMessage("");
    try {
      const result = await importDesignPersons();
      setMessage(`设计人员同步完成：新增 ${result.added} 人，更新 ${result.updated} 人`);
      await loadPersons();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "同步设计人员失败");
    } finally {
      setBusy(false);
    }
  }

  async function toggleParticipation(person: DesignPerson) {
    const nextEnabled = !person.enabled;
    setPersonBusy(person.id);
    setPersons((current) => current.map((item) =>
      item.id === person.id ? { ...item, enabled: nextEnabled } : item
    ));
    try {
      await updateDesignPerson(person.id, { enabled: nextEnabled });
      setMessage(
        `${person.name} 已设为${nextEnabled ? "参与" : "不参与"}每日统计；新的确认批次将按此设置生成`,
      );
    } catch (error) {
      setPersons((current) => current.map((item) =>
        item.id === person.id ? { ...item, enabled: person.enabled } : item
      ));
      setMessage(error instanceof Error ? error.message : "更新参与状态失败");
    } finally {
      setPersonBusy(null);
    }
  }

  async function sendTest() {
    if (!window.confirm("确认向“开发群-桓荣”发送一张测试确认卡片？")) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await triggerDesignCheck(true);
      setMessage(
        result.status === "success"
          ? `测试卡片已发送，批次 ID：${result.batch_id}`
          : `未发送：${result.reason || result.error || result.status}`,
      );
      await load(checkDate);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "发送测试卡片失败");
    } finally {
      setBusy(false);
    }
  }

  const counts = selectedBatch?.counts;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            ✅ 设计确认统计
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            按日期查看设计人员对“可接任务时间”的回复情况
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            value={checkDate}
            onChange={(event) => setCheckDate(event.target.value)}
            className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--text-primary)", background: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
          />
          <button onClick={() => load(checkDate)} disabled={loading} className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--accent-blue)", border: "1px solid var(--border-color)" }}>
            刷新
          </button>
          <button onClick={syncPersons} disabled={busy} className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--text-primary)", border: "1px solid var(--border-color)" }}>
            同步设计人员
          </button>
          <button onClick={sendTest} disabled={busy} className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--accent-green)", border: "1px solid var(--border-color)" }}>
            发送测试卡片
          </button>
        </div>
      </div>

      {message && (
        <div className="rounded-lg px-4 py-3 text-sm"
          style={{
            color: message.includes("失败") || message.includes("Error") ? "var(--accent-red)" : "var(--accent-blue)",
            background: "var(--bg-secondary)",
            border: "1px solid var(--border-color)",
          }}>
          {message}
        </div>
      )}

      <div className="jxspace-card">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div>
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              参与每日统计
            </h2>
            <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
              只有“参与”的人员会被写入新批次并在卡片中 @；已发送的历史批次保持原名单。
            </p>
          </div>
          <div className="text-xs px-2.5 py-1 rounded"
            style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}>
            {persons.filter((person) => person.enabled).length} / {persons.length} 人参与
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
                <th className="text-left px-4 py-2.5 font-medium" style={{ color: "var(--text-secondary)" }}>设计人员</th>
                <th className="text-left px-4 py-2.5 font-medium" style={{ color: "var(--text-secondary)" }}>open_id</th>
                <th className="text-center px-4 py-2.5 font-medium" style={{ color: "var(--text-secondary)" }}>参与每日统计</th>
              </tr>
            </thead>
            <tbody>
              {personsLoading ? (
                <tr><td colSpan={3} className="text-center py-6" style={{ color: "var(--text-secondary)" }}>加载中...</td></tr>
              ) : persons.length === 0 ? (
                <tr><td colSpan={3} className="text-center py-6" style={{ color: "var(--text-tertiary)" }}>暂无设计人员，请先同步群成员</td></tr>
              ) : persons.map((person) => (
                <tr key={person.id} className="border-t" style={{ borderColor: "var(--border-color)" }}>
                  <td className="px-4 py-2.5" style={{ color: "var(--text-primary)" }}>{person.name}</td>
                  <td className="px-4 py-2.5 text-xs font-mono" style={{ color: "var(--text-tertiary)" }}>{person.open_id}</td>
                  <td className="px-4 py-2.5 text-center">
                    <button
                      onClick={() => toggleParticipation(person)}
                      disabled={personBusy === person.id}
                      className="text-xs px-3 py-1.5 rounded disabled:opacity-50"
                      style={{
                        color: person.enabled ? "var(--accent-green)" : "var(--text-tertiary)",
                        backgroundColor: person.enabled ? "rgba(63,185,80,0.15)" : "var(--bg-tertiary)",
                      }}
                    >
                      {personBusy === person.id ? "保存中..." : person.enabled ? "✅ 参与" : "— 不参与"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {data && data.batches.length > 0 && (
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm" style={{ color: "var(--text-secondary)" }}>选择批次：</span>
          <select
            value={selectedBatchId ?? ""}
            onChange={(event) => setSelectedBatchId(Number(event.target.value))}
            className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--text-primary)", background: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
          >
            {data.batches.map((batch) => (
              <option key={batch.id} value={batch.id}>
                #{batch.id} · {batch.is_test ? "测试" : "正式"} · {batch.status}
              </option>
            ))}
          </select>
        </div>
      )}

      {counts && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          {[
            ["应回复", counts.total, "var(--text-primary)"],
            ["按时回复", counts.on_time, "var(--accent-green)"],
            ["逾期回复", counts.late, "var(--accent-orange)"],
            ["待回复", counts.pending, "var(--accent-blue)"],
            ["未回复", counts.missing, "var(--accent-red)"],
          ].map(([label, value, color]) => (
            <div key={String(label)} className="jxspace-card p-4">
              <div className="text-xs" style={{ color: "var(--text-secondary)" }}>{label}</div>
              <div className="text-2xl font-semibold mt-1" style={{ color: String(color) }}>{value}</div>
            </div>
          ))}
        </div>
      )}

      <div className="jxspace-card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr style={{ background: "var(--bg-secondary)" }}>
              {["设计人员", "回复状态", "选择结果", "回复时间", "回复来源", "关联提醒"].map((label) => (
                <th key={label} className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan={6} className="text-center py-8" style={{ color: "var(--text-secondary)" }}>加载中...</td></tr>
            ) : !selectedBatch ? (
              <tr><td colSpan={6} className="text-center py-8" style={{ color: "var(--text-tertiary)" }}>该日期暂无确认批次</td></tr>
            ) : selectedBatch.recipients.map((person) => {
              const style = statusStyle[person.status] || statusStyle.pending;
              return (
                <tr key={person.id} className="border-t" style={{ borderColor: "var(--border-color)" }}>
                  <td className="px-4 py-3" style={{ color: "var(--text-primary)" }}>{person.name}</td>
                  <td className="px-4 py-3">
                    <span className="text-xs px-2 py-1 rounded" style={style}>{person.status_label}</span>
                  </td>
                  <td className="px-4 py-3" style={{ color: "var(--text-primary)" }}>{person.answer_label || "-"}</td>
                  <td className="px-4 py-3 text-xs" style={{ color: "var(--text-secondary)" }}>{formatTime(person.responded_at)}</td>
                  <td className="px-4 py-3 text-xs" style={{ color: "var(--text-secondary)" }}>
                    {person.response_source === "button" ? "按钮" : person.response_source === "message" ? "文字回复" : "-"}
                  </td>
                  <td className="px-4 py-3 text-xs" style={{ color: "var(--text-secondary)" }}>
                    {selectedBatch.message_id || "-"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
