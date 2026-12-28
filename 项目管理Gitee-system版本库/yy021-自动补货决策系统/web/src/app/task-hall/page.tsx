"use client";

import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { api, type Operator, type TaskHallJob } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import PlanTaskModal from "@/components/PlanTaskModal";

const LEVEL_OPTIONS = ["S", "A", "B", "C", "D"];
const LIFECYCLE_OPTIONS = ["启动期", "增长期", "热卖期", "成熟期", "下降期", "未知"];
const REFRESH_MS = 30_000;

const STATUS_STYLE: Record<string, { bg: string; color: string; label: string }> = {
  pending: { bg: "#f1f5f9", color: "#475569", label: "等待中" },
  scheduled: { bg: "#fef3c7", color: "#92400e", label: "待执行" },
  running: { bg: "#dbeafe", color: "#1e40af", label: "执行中" },
  done: { bg: "#dcfce7", color: "#166534", label: "成功" },
  failed: { bg: "#fee2e2", color: "#b91c1c", label: "失败" },
  cancelled: { bg: "#f1f5f9", color: "#64748b", label: "已取消" },
  interrupted: { bg: "#ffedd5", color: "#9a3412", label: "已中断" },
};

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="px-3 py-1 rounded-md text-sm transition-all"
      style={{
        backgroundColor: active ? "var(--accent-green)" : "var(--bg-tertiary)",
        color: active ? "#fff" : "var(--text-secondary)",
        fontWeight: active ? 600 : 400,
      }}
    >
      {children}
    </button>
  );
}

function fmtTime(value: string | null): string {
  return value ? value.replace("T", " ").slice(0, 19) : "-";
}

function taskScope(job: TaskHallJob): string {
  const params = job.params || {};
  if (job.kind === "task-hall-multi") {
    return `等级 ${String(params.levels || "-")} ｜ ${String(params.lifecycles || "全部生命周期")}`;
  }
  if (job.kind === "task-hall-single") return String(params.asin || "单 ASIN");
  if (job.kind === "plan-analysis") return String(params.plan_name || `方案 #${params.plan_id || "-"}`);
  if (job.kind === "cost-import") return String(params.file_name || "成本表 Excel");
  return job.type_label;
}

function taskResult(job: TaskHallJob): string {
  if (job.error) return job.error;
  const result = job.result || {};
  if (job.status === "pending" || job.status === "scheduled") return "已进入队列，等待执行";
  if (job.kind === "cost-import") {
    return String(result.message || (job.status === "done" ? "导入并核验成功" : "-"));
  }
  if (job.kind === "task-hall-multi") {
    const calc = (result.calc || {}) as Record<string, unknown>;
    if (job.status === "running") return String(job.progress?.stage || "正在计算并生成任务结果");
    if (job.status === "done") {
      return `计算 ${Number(calc.total || 0)} 个，成功 ${Number(calc.success || 0)}，失败 ${Number(calc.failed || 0)}`;
    }
  }
  if (job.kind === "task-hall-single") {
    if (job.status === "done") return "计算完成并已私发负责人";
    if (job.status === "running") return "正在使用现有数据计算并私发";
  }
  if (job.kind === "plan-analysis") {
    if (job.status === "running") return String(job.progress?.stage || "正在分析方案 ASIN");
    if (job.status === "done") {
      const calc = (result.calc || {}) as Record<string, unknown>;
      return `方案 ${Number(calc.total || 0)} 个 ASIN，成功 ${Number(calc.success || 0)}，失败 ${Number(calc.failed || 0)}`;
    }
  }
  return job.status === "done" ? "执行成功" : "-";
}

export default function TaskHallPage() {
  const router = useRouter();
  const { can } = useAuth();
  const canManageTasks = can("func.calc.task_hall");
  const [jobs, setJobs] = useState<TaskHallJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "done" | "failed">("all");
  const [operators, setOperators] = useState<Operator[]>([]);

  const [showCreate, setShowCreate] = useState(false);
  const [showPlanTask, setShowPlanTask] = useState(false);
  const [createType, setCreateType] = useState<"multi" | "single" | null>(null);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const [levels, setLevels] = useState<string[]>(["S", "A"]);
  const [lifecycles, setLifecycles] = useState<string[]>([]);
  const [withReport, setWithReport] = useState(true);
  const [withImage, setWithImage] = useState(false);

  const [singleOperator, setSingleOperator] = useState("");
  const [singleAsin, setSingleAsin] = useState("");
  const [singleRunAt, setSingleRunAt] = useState("");

  const load = useCallback(async (silent = false) => {
    if (silent) setRefreshing(true);
    else setLoading(true);
    try {
      const response = await api.calculation.taskHallJobs(300);
      setJobs(response.items);
      setError(null);
      setLastRefresh(new Date());
    } catch (err) {
      if (!silent) setError(err instanceof Error ? err.message : "加载任务失败");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    load();
    api.operators.list({ status: true }).then(setOperators).catch(() => setOperators([]));
    const timer = setInterval(() => load(true), REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  const shownJobs = useMemo(() => {
    if (statusFilter === "active") {
      return jobs.filter(job => ["pending", "scheduled", "running"].includes(job.status));
    }
    if (statusFilter === "done") return jobs.filter(job => job.status === "done");
    if (statusFilter === "failed") {
      return jobs.filter(job => ["failed", "cancelled", "interrupted"].includes(job.status));
    }
    return jobs;
  }, [jobs, statusFilter]);

  const stats = useMemo(() => ({
    total: jobs.length,
    active: jobs.filter(job => ["pending", "scheduled", "running"].includes(job.status)).length,
    done: jobs.filter(job => job.status === "done").length,
    failed: jobs.filter(job => ["failed", "cancelled", "interrupted"].includes(job.status)).length,
  }), [jobs]);

  const openCreate = () => {
    setShowCreate(true);
    setCreateType(null);
    setCreateError(null);
  };

  const closeCreate = () => {
    if (creating) return;
    setShowCreate(false);
    setCreateType(null);
    setCreateError(null);
  };

  const toggleLevel = (level: string) => {
    setLevels(previous => (
      previous.includes(level) ? previous.filter(value => value !== level) : [...previous, level]
    ));
  };

  const toggleLifecycle = (lifecycle: string) => {
    setLifecycles(previous => (
      previous.includes(lifecycle) ? previous.filter(value => value !== lifecycle) : [...previous, lifecycle]
    ));
  };

  const createTask = async () => {
    setCreating(true);
    setCreateError(null);
    try {
      if (createType === "multi") {
        if (!levels.length) throw new Error("请至少选择一个产品等级");
        await api.calculation.taskHallMulti({
          levels: levels.join(","),
          lifecycles: lifecycles.length ? lifecycles.join(",") : undefined,
          with_report: withReport,
          with_image: withReport && withImage,
        });
        setNotice("多 ASIN 任务已创建并进入任务列表");
      } else if (createType === "single") {
        if (!singleAsin.trim()) throw new Error("请填写 ASIN");
        await api.calculation.taskHallSingleCreate({
          asin: singleAsin.trim(),
          operator: singleOperator || undefined,
          run_at: singleRunAt || undefined,
        });
        setSingleAsin("");
        setSingleRunAt("");
        setNotice("单 ASIN 报告私发任务已创建并进入任务列表");
      } else {
        throw new Error("请选择任务类型");
      }
      setShowCreate(false);
      setCreateType(null);
      await load(true);
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : "创建任务失败");
    } finally {
      setCreating(false);
    }
  };

  const cancelSingle = async (jobId: string) => {
    try {
      await api.calculation.taskHallSingleCancel(jobId);
      setNotice("单 ASIN 任务已取消");
      await load(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "取消失败");
    }
  };

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div>
          <h1 className="text-2xl font-bold">任务大厅</h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-tertiary)" }}>
            多 ASIN 任务、单 ASIN 报告私发和成本表导入统一展示；每 30 秒自动刷新。
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => setShowPlanTask(true)} disabled={!canManageTasks}
            className="px-3 py-1.5 rounded-md text-sm font-medium disabled:opacity-45"
            style={{ backgroundColor: "rgba(37,99,235,.12)", color: "var(--accent-blue)" }}>
            按方案创建任务
          </button>
          <button type="button" onClick={() => load(true)} disabled={refreshing}
            className="px-3 py-1.5 rounded-md text-sm"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}>
            {refreshing ? "刷新中..." : "刷新"}
          </button>
          <button type="button" onClick={openCreate} disabled={!canManageTasks}
            className="px-4 py-1.5 rounded-md text-sm font-medium text-white disabled:opacity-45"
            style={{ backgroundColor: "var(--accent-green)" }}>
            创建任务
          </button>
        </div>
      </div>

      <div className="card mb-4 flex flex-wrap items-center gap-2">
        {([
          ["all", "全部", stats.total],
          ["active", "进行中", stats.active],
          ["done", "成功", stats.done],
          ["failed", "失败/中断", stats.failed],
        ] as const).map(([value, label, count]) => (
          <button key={value} type="button" onClick={() => setStatusFilter(value)}
            className="px-3 py-1.5 rounded-md text-sm"
            style={{
              backgroundColor: statusFilter === value ? "var(--accent-blue)" : "var(--bg-tertiary)",
              color: statusFilter === value ? "#fff" : "var(--text-secondary)",
            }}>
            {label} {count}
          </button>
        ))}
        <span className="ml-auto text-xs" style={{ color: "var(--text-tertiary)" }}>
          最近刷新：{lastRefresh ? lastRefresh.toLocaleTimeString("zh-CN", { hour12: false }) : "-"}
        </span>
      </div>

      {error && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-red)", color: "var(--accent-red)" }}>{error}</div>}
      {notice && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-green)" }}>{notice}</div>}

      <div className="data-table-wrap">
        <table className="data-table data-table-striped">
          <thead>
            <tr>
              <th className="text-left">任务</th>
              <th className="text-left">任务范围</th>
              <th className="text-left">创建人</th>
              <th className="text-left">负责人</th>
              <th className="text-left">状态 / 进度</th>
              <th className="text-left">结果</th>
              <th className="text-left">创建时间</th>
              <th className="text-right">操作</th>
            </tr>
          </thead>
          <tbody>
            {shownJobs.map(job => {
              const style = STATUS_STYLE[job.status] || STATUS_STYLE.pending;
              const percent = Math.max(0, Math.min(100, Number(job.progress?.percent ?? 0)));
              return (
                <tr key={job.job_id}>
                  <td className="whitespace-nowrap">
                    <div className="font-medium">{job.type_label}</div>
                    <div className="text-xs font-mono" style={{ color: "var(--text-tertiary)" }}>{job.job_id}</div>
                  </td>
                  <td className="max-w-[280px] truncate" title={taskScope(job)}>{taskScope(job)}</td>
                  <td className="whitespace-nowrap">{job.created_by || "-"}</td>
                  <td className="whitespace-nowrap">{job.operator || "-"}</td>
                  <td className="min-w-[210px]">
                    <div className="flex items-center gap-2">
                      <span className="px-2 py-0.5 rounded text-xs font-medium whitespace-nowrap"
                        style={{ backgroundColor: style.bg, color: style.color }}>
                        {job.status_label || style.label}
                      </span>
                      <div className="flex-1 min-w-[80px]" style={{ height: 6, borderRadius: 3, backgroundColor: "var(--bg-tertiary)", overflow: "hidden" }}>
                        <div style={{
                          height: "100%",
                          width: `${job.status === "done" ? 100 : percent}%`,
                          backgroundColor: job.status === "failed" ? "var(--accent-red)" : job.status === "done" ? "var(--accent-green)" : "var(--accent-blue)",
                          transition: "width .3s",
                        }} />
                      </div>
                      <span className="text-xs font-mono" style={{ color: "var(--text-tertiary)" }}>
                        {job.status === "done" ? "100%" : `${percent}%`}
                      </span>
                    </div>
                    {job.progress?.stage && (
                      <div className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>{job.progress.stage}</div>
                    )}
                  </td>
                  <td className="max-w-[360px] text-xs" style={{ color: job.error ? "var(--accent-red)" : "var(--text-secondary)" }}>
                    {taskResult(job)}
                  </td>
                  <td className="whitespace-nowrap text-xs">{fmtTime(job.created_at)}</td>
                  <td className="text-right whitespace-nowrap">
                    {job.kind === "plan-analysis" && job.params?.plan_id ? (
                      <button type="button"
                        onClick={() => router.push(`/plans/${job.params?.plan_id}`)}
                        className="px-2 py-0.5 rounded text-xs"
                        style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--accent-blue)" }}>
                        查看分析报告
                      </button>
                    ) : job.kind === "task-hall-single" && ["pending", "scheduled"].includes(job.status) ? (
                      <button type="button" onClick={() => cancelSingle(job.job_id)}
                        disabled={!canManageTasks}
                        className="px-2 py-0.5 rounded text-xs disabled:opacity-45"
                        style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--accent-red)" }}>
                        取消
                      </button>
                    ) : <span style={{ color: "var(--text-tertiary)" }}>-</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {loading && shownJobs.length === 0 && (
          <div className="text-center py-12 text-sm" style={{ color: "var(--text-tertiary)" }}>加载中...</div>
        )}
        {!loading && shownJobs.length === 0 && (
          <div className="text-center py-12 text-sm" style={{ color: "var(--text-tertiary)" }}>当前没有任务</div>
        )}
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ backgroundColor: "rgba(15,23,42,0.5)" }}
          onClick={closeCreate}>
          <div className="card w-full max-w-2xl max-h-[90vh] overflow-y-auto"
            style={{ backgroundColor: "var(--bg-secondary)" }}
            onClick={event => event.stopPropagation()}>
            <div className="flex items-start justify-between gap-4 mb-4">
              <div>
                <h2 className="text-lg font-semibold">创建任务</h2>
                <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                  选择任务类型后填写对应参数，提交后立即进入任务列表。
                </p>
              </div>
              <button type="button" onClick={closeCreate} disabled={creating}
                className="w-8 h-8 rounded-md text-lg leading-none"
                style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}
                aria-label="关闭创建任务窗口">
                ×
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-5">
              <button type="button" onClick={() => setCreateType("multi")}
                className="text-left rounded-lg p-4"
                style={{
                  border: `1px solid ${createType === "multi" ? "var(--accent-green)" : "var(--border-color)"}`,
                  backgroundColor: createType === "multi" ? "rgba(22,101,52,.08)" : "var(--bg-tertiary)",
                }}>
                <div className="font-semibold">多 ASIN 任务</div>
                <div className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                  按产品等级和生命周期批量计算，可选推送日报。
                </div>
              </button>
              <button type="button" onClick={() => setCreateType("single")}
                className="text-left rounded-lg p-4"
                style={{
                  border: `1px solid ${createType === "single" ? "var(--accent-green)" : "var(--border-color)"}`,
                  backgroundColor: createType === "single" ? "rgba(22,101,52,.08)" : "var(--bg-tertiary)",
                }}>
                <div className="font-semibold">单 ASIN 报告私发任务</div>
                <div className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                  直接使用现有数据计算并私发负责人，不再同步领星数据。
                </div>
              </button>
            </div>

            {createType === "multi" && (
              <div>
                <p className="text-sm font-medium mb-2">产品等级</p>
                <div className="flex flex-wrap gap-2 mb-4">
                  {LEVEL_OPTIONS.map(level => (
                    <Chip key={level} active={levels.includes(level)} onClick={() => toggleLevel(level)}>{level}</Chip>
                  ))}
                </div>
                <p className="text-sm font-medium mb-2">生命周期 <span className="font-normal" style={{ color: "var(--text-tertiary)" }}>（不选=全部）</span></p>
                <div className="flex flex-wrap gap-2 mb-4">
                  {LIFECYCLE_OPTIONS.map(lifecycle => (
                    <Chip key={lifecycle} active={lifecycles.includes(lifecycle)} onClick={() => toggleLifecycle(lifecycle)}>
                      {lifecycle}
                    </Chip>
                  ))}
                </div>
                <div className="flex flex-wrap gap-5 mb-5 text-sm">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input type="checkbox" checked={withReport} onChange={event => setWithReport(event.target.checked)} />
                    生成并推送日报
                  </label>
                  <label className="flex items-center gap-2 cursor-pointer" style={{ opacity: withReport ? 1 : 0.5 }}>
                    <input type="checkbox" checked={withImage} disabled={!withReport}
                      onChange={event => setWithImage(event.target.checked)} />
                    附带推送大屏大图
                  </label>
                </div>
              </div>
            )}

            {createType === "single" && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-5">
                <label className="text-sm">
                  <span className="block mb-1 font-medium">ASIN</span>
                  <input value={singleAsin} onChange={event => setSingleAsin(event.target.value)}
                    placeholder="如 B0XXXXXXXX"
                    className="w-full px-3 py-1.5 rounded-md font-mono"
                    style={{ backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
                </label>
                <label className="text-sm">
                  <span className="block mb-1 font-medium">负责人校验</span>
                  <select value={singleOperator} onChange={event => setSingleOperator(event.target.value)}
                    className="w-full px-3 py-1.5 rounded-md"
                    style={{ backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}>
                    <option value="">按产品负责人发送</option>
                    {operators.map(operator => <option key={operator.id} value={operator.name}>{operator.name}</option>)}
                  </select>
                </label>
                <label className="text-sm sm:col-span-2">
                  <span className="block mb-1 font-medium">定时时间（可选，不填立即执行）</span>
                  <input type="datetime-local" value={singleRunAt} onChange={event => setSingleRunAt(event.target.value)}
                    className="w-full px-3 py-1.5 rounded-md"
                    style={{ backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
                </label>
              </div>
            )}

            {createError && (
              <div className="rounded-md px-3 py-2 text-sm mb-4"
                style={{ color: "var(--accent-red)", backgroundColor: "var(--bg-tertiary)" }}>
                {createError}
              </div>
            )}

            <div className="flex justify-end gap-2">
              <button type="button" onClick={closeCreate} disabled={creating}
                className="px-4 py-1.5 rounded-md text-sm"
                style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>
                取消
              </button>
              <button type="button" onClick={createTask} disabled={creating || !createType}
                className="px-4 py-1.5 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: creating || !createType ? "#94a3b8" : "var(--accent-green)" }}>
                {creating ? "创建中..." : "创建任务"}
              </button>
            </div>
          </div>
        </div>
      )}
      <PlanTaskModal
        open={showPlanTask}
        onClose={() => setShowPlanTask(false)}
        onCreated={message => {
          setNotice(message);
          void load(true);
        }}
      />
    </div>
  );
}
