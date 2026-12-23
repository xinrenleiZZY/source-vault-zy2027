"use client";

import { type ReactNode, useCallback, useEffect, useState } from "react";

interface RunnerState {
  running?: boolean;
  last_started?: number;
  last_finished?: number;
  last_error?: string;
}

interface LastRun {
  ts?: string;
  pending?: number;
  plans?: number;
  unprocessed?: number;
  missing?: number;
  notified?: boolean;
  silent?: boolean;
}

interface PlanItem {
  product?: string;
  category?: string;
  source?: string;
  bundle?: string;
}

interface DetailState {
  ts?: string;
  plans?: PlanItem[];
  writeback?: {
    planned?: number;
    written?: number;
  };
}

interface StatusPayload {
  runner?: RunnerState;
  reminder?: RunnerState;
  next_run?: string;
  last_run?: LastRun;
  last_reminder?: LastRun;
  detail?: DetailState;
  config?: Record<string, boolean>;
}

async function readJson(response: Response) {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.detail || `HTTP ${response.status}`);
  }
  return payload;
}

function formatTime(value?: string | number) {
  if (!value) return "—";
  const date =
    typeof value === "number"
      ? new Date(value * 1000)
      : new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(date);
}

function InfoTable({ rows }: { rows: Array<[string, ReactNode]> }) {
  return (
    <div className="overflow-hidden rounded-xl" style={{ border: "1px solid var(--border-color)" }}>
      <table className="w-full text-sm">
        <tbody>
          {rows.map(([label, value]) => (
            <tr key={label} style={{ borderTop: "1px solid var(--border-color)" }}>
              <th
                className="w-44 px-4 py-3 text-left font-medium"
                style={{ color: "var(--text-tertiary)", backgroundColor: "var(--bg-secondary)" }}
              >
                {label}
              </th>
              <td className="px-4 py-3" style={{ color: "var(--text-primary)" }}>
                {value}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ProductCategorySyncPage() {
  const [data, setData] = useState<StatusPayload>({});
  const [loading, setLoading] = useState(true);
  const [action, setAction] = useState<"run" | "remind" | "">("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const payload = (await readJson(
        await fetch("/api/product-category-sync-zzytest-platform/status", {
          cache: "no-store",
        }),
      )) as StatusPayload;
      setData(payload);
      setError("");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "加载状态失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 15_000);
    return () => window.clearInterval(timer);
  }, [load]);

  async function trigger(kind: "run" | "remind") {
    setAction(kind);
    setMessage(kind === "run" ? "正在提交分类任务…" : "正在提交审核提醒…");
    setError("");
    try {
      await readJson(
        await fetch(`/api/product-category-sync-zzytest-platform/${kind}`, {
          method: "POST",
        }),
      );
      setMessage(kind === "run" ? "分类任务已提交，后台运行中。" : "审核提醒已提交。");
      window.setTimeout(() => void load(), 1500);
    } catch (exc) {
      setMessage("");
      setError(exc instanceof Error ? exc.message : "任务提交失败");
    } finally {
      setAction("");
    }
  }

  const runner = data.runner || {};
  const reminder = data.reminder || {};
  const last = data.last_run || {};
  const detail = data.detail || {};
  const plans = detail.plans || [];
  const missing = Object.entries(data.config || {})
    .filter(([, ok]) => !ok)
    .map(([key]) => key);
  const ready = !missing.length;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
              新品产品分类（zzytest平台）
            </h1>
            <span
              className="rounded-full px-2.5 py-1 text-xs font-medium"
              style={{
                color: runner.running || ready ? "var(--accent-green)" : "var(--accent-red)",
                backgroundColor: runner.running || ready ? "rgba(63,185,80,0.12)" : "rgba(248,81,73,0.12)",
              }}
            >
              {runner.running ? "运行中" : ready ? "就绪" : "配置缺失"}
            </span>
          </div>
          <p className="mt-1 text-sm" style={{ color: "var(--text-tertiary)" }}>
            周一至周六 9:00–20:30，每半小时一轮，由插件内置调度器执行。
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="rounded-xl px-4 py-2 text-sm font-medium"
          style={{
            color: "var(--text-primary)",
            backgroundColor: "var(--bg-secondary)",
            border: "1px solid var(--border-color)",
          }}
        >
          刷新
        </button>
      </div>

      <div
        className="flex flex-wrap items-center gap-3 rounded-2xl p-4"
        style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
      >
        <button
          type="button"
          disabled={Boolean(runner.running) || action === "run"}
          onClick={() => void trigger("run")}
          className="rounded-xl px-4 py-2.5 text-sm font-medium text-white disabled:opacity-50"
          style={{ backgroundColor: "var(--accent-blue)" }}
        >
          {action === "run" ? "提交中…" : "立即运行一轮"}
        </button>
        <button
          type="button"
          disabled={Boolean(reminder.running) || action === "remind"}
          onClick={() => void trigger("remind")}
          className="rounded-xl px-4 py-2.5 text-sm font-medium disabled:opacity-50"
          style={{
            color: "var(--text-primary)",
            backgroundColor: "var(--bg-tertiary)",
            border: "1px solid var(--border-color)",
          }}
        >
          {action === "remind" ? "提交中…" : "立即提醒审核"}
        </button>
        {(message || loading) && (
          <span className="text-sm" style={{ color: "var(--text-tertiary)" }}>
            {loading ? "正在加载…" : message}
          </span>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl px-4 py-3 text-sm"
          style={{
            color: "var(--accent-red)",
            backgroundColor: "rgba(248,81,73,0.12)",
            border: "1px solid rgba(248,81,73,0.25)",
          }}
        >
          {error}
        </div>
      )}

      <section
        className="rounded-2xl p-4"
        style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
      >
        <h2 className="mb-3 text-base font-semibold" style={{ color: "var(--text-primary)" }}>
          调度与配置
        </h2>
        <InfoTable
          rows={[
            ["下一轮", formatTime(data.next_run)],
            ["上一次开始", formatTime(runner.last_started)],
            ["上一次结束", formatTime(runner.last_finished)],
            ["配置缺失", missing.join("、") || "无"],
            [
              "最近错误",
              runner.last_error ? (
                <span className="whitespace-pre-wrap" style={{ color: "var(--accent-red)" }}>
                  {runner.last_error}
                </span>
              ) : (
                "无"
              ),
            ],
          ]}
        />
      </section>

      <section
        className="rounded-2xl p-4"
        style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
      >
        <h2 className="mb-3 text-base font-semibold" style={{ color: "var(--text-primary)" }}>
          最近一轮
        </h2>
        <InfoTable
          rows={[
            ["时间", last.ts || detail.ts || "—"],
            ["待分类", last.pending ?? "—"],
            ["建议", last.plans ?? plans.length ?? "—"],
            ["未处理", last.unprocessed ?? "—"],
            ["缺采购表", last.missing ?? "—"],
            ["群提醒", last.notified ? "已发" : last.silent ? "无新品，未发" : "未发"],
            [
              "写回",
              detail.writeback
                ? `计划 ${detail.writeback.planned ?? 0} 格，写入 ${detail.writeback.written ?? 0} 格`
                : "—",
            ],
            [
              "上次审核提醒",
              data.last_reminder?.ts
                ? `${data.last_reminder.ts}（待审 ${data.last_reminder.pending ?? 0} 个，${
                    data.last_reminder.notified
                      ? "已发"
                      : data.last_reminder.silent
                        ? "无待审未发"
                        : "未发"
                  }）`
                : "—",
            ],
          ]}
        />
      </section>

      <section
        className="rounded-2xl p-4"
        style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
      >
        <h2 className="mb-3 text-base font-semibold" style={{ color: "var(--text-primary)" }}>
          本轮建议
        </h2>
        {plans.length ? (
          <div className="space-y-3">
            {plans.map((plan, index) => (
              <div
                key={`${plan.product || "plan"}-${index}`}
                className="rounded-xl p-3"
                style={{ backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)" }}
              >
                <div className="font-medium" style={{ color: "var(--text-primary)" }}>
                  {plan.product || "未命名产品"}
                </div>
                <div className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>
                  {plan.category || "无分类"}
                  {plan.source ? ` · ${plan.source}` : ""}
                </div>
                {plan.bundle ? (
                  <div className="mt-1 whitespace-pre-wrap text-xs" style={{ color: "var(--text-tertiary)" }}>
                    {plan.bundle}
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        ) : (
          <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>
            本轮没有建议
          </p>
        )}
      </section>
    </div>
  );
}
