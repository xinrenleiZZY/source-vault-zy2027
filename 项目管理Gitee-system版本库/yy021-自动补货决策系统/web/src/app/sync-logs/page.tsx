"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  type CalculationRunSummary,
  type CalculationSkipLog,
  type OpsAlert,
  type StationConcurrencyCheck,
  type StationRiskControl,
  type SyncAutomationState,
  type SyncLog,
  type SyncScheduleState,
  type SyncTypeOption,
} from "@/lib/api";
import ConfirmButton from "@/components/ConfirmButton";
import { useAuth } from "@/lib/auth";

/** 一键全量同步的父记录类型（与后端 sync_logs.FULL_SYNC_TYPE 一致） */
const FULL_SYNC_KEY = "daily_full";
/** 一键流程的另外两步（后端 app/services/ops_pipeline.py） */
const FOUNDATION_KEY = "foundation_refresh";
const ANALYSIS_KEY = "full_analysis_report";

/** 一键流程三步（与每天 09:00 主流程同口径，互相独立可单独执行） */
const ONE_CLICK_FLOWS = [
  { key: FULL_SYNC_KEY, label: "① 数据同步" },
  { key: FOUNDATION_KEY, label: "② 基础数据刷新" },
  { key: ANALYSIS_KEY, label: "③ 全量分析+日报" },
] as const;

/**
 * 同步项清单兜底：正常情况下按钮由后端 `GET /sync-logs/types` 下发
 * （清单单一事实来源 = app/tasks/sync_sequence.py，与每日定时任务同函数同参数），
 * 接口不可用时用这份等价副本渲染，避免页面没有按钮。
 */
const FALLBACK_TYPES: SyncTypeOption[] = [
  { key: "product", label: "📦 产品同步", name: "同步产品数据", schedule: "每 5 分钟", in_daily_full: true, note: "", interval_minutes: 5, auto_enabled: true },
  { key: "product_tags", label: "🏷️ 标签同步", name: "同步产品标签", schedule: "每 10 分钟", in_daily_full: true, note: "", interval_minutes: 10, auto_enabled: true },
  { key: "sales", label: "📈 销量同步", name: "同步销量数据", schedule: "每 5 分钟", in_daily_full: true, note: "", interval_minutes: 5, auto_enabled: true },
  { key: "inventory", label: "📋 库存同步", name: "同步库存数据", schedule: "每 5 分钟", in_daily_full: true, note: "", interval_minutes: 5, auto_enabled: true },
  { key: "purchase_orders", label: "🚚 采购待到货", name: "同步待到货量", schedule: "每 5 分钟", in_daily_full: true, note: "", interval_minutes: 5, auto_enabled: true },
  { key: "box_quantity", label: "📦 箱规同步", name: "同步箱规数据", schedule: "每 10 分钟", in_daily_full: true, note: "", interval_minutes: 10, auto_enabled: true },
  { key: "sales_statistics", label: "📊 销售统计", name: "同步销售统计", schedule: "每 10 分钟", in_daily_full: true, note: "", interval_minutes: 10, auto_enabled: true },
  { key: "fx_rate", label: "💱 汇率", name: "实时汇率同步", schedule: "每 30 分钟", in_daily_full: true, note: "", interval_minutes: 30, auto_enabled: true },
  { key: "monthly_lingxing", label: "📅 领星月度回填", name: "领星月度回填", schedule: "已停用（MCP下线）", in_daily_full: false, note: "领星MCP旧直调工具已下线；当前销量、利润和广告由网页服务站接口同步", interval_minutes: null, auto_enabled: false },
  { key: "profit_report", label: "💹 经营利润报表", name: "经营利润报表", schedule: "每 10 分钟", in_daily_full: true, note: "", interval_minutes: 10, auto_enabled: true },
  { key: "daily_sales", label: "📈 逐日销量", name: "逐日销量", schedule: "每 10 分钟", in_daily_full: true, note: "", interval_minutes: 10, auto_enabled: true },
  { key: "purchase_sources", label: "🚚 采购计划/采购单", name: "采购计划+采购单看板", schedule: "每 10 分钟", in_daily_full: true, note: "", interval_minutes: 10, auto_enabled: true },
  { key: "logistics_arrival", label: "🚚 物流到货", name: "物流实时到货时间", schedule: "每 5 分钟", in_daily_full: true, note: "", interval_minutes: 5, auto_enabled: true },
  { key: "purchase_order_items", label: "🧾 采购单产品明细", name: "采购单产品明细近60天", schedule: "每 10 分钟", in_daily_full: true, note: "", interval_minutes: 10, auto_enabled: true },
  { key: "ad_campaign", label: "🎯 广告活动报表", name: "广告活动报表", schedule: "每 60 分钟", in_daily_full: true, note: "网页服务站广告活动报表；成功后自动串联ACOS回填", interval_minutes: 60, auto_enabled: true },
  { key: "base_analysis", label: "🧪 基础数据分析", name: "基础数据分析", schedule: "每 30 分钟强制刷新", in_daily_full: true, note: "", interval_minutes: 30, auto_enabled: true },
  { key: "acos", label: "🎯 ACOS回填(兜底)", name: "ACOS回填兜底", schedule: "仅手动", in_daily_full: false, note: "", interval_minutes: null, auto_enabled: false },
];

/** 日志表格的类型文案（含非同步项：一键全量同步父记录 / 数据门禁核验） */
const TYPE_LABEL: Record<string, string> = {
  [FULL_SYNC_KEY]: "🔁 一键全量同步（每日口径）",
  product: "📦 产品同步",
  product_tags: "🏷️ 标签同步",
  sales: "📈 销量同步",
  inventory: "📋 库存同步",
  box_quantity: "📦 箱规同步",
  purchase_orders: "🚚 采购待到货",
  sales_statistics: "📊 销售统计",
  fx_rate: "💱 汇率",
  acos: "🎯 ACOS回填",
  monthly_lingxing: "📅 领星月度回填",
  daily_sales: "📈 逐日销量",
  profit_report: "💹 经营利润报表",
  purchase_sources: "🚚 采购计划/采购单",
  logistics_arrival: "🚚 物流到货",
  base_analysis: "🧪 基础数据分析",
  ad_campaign: "🎯 广告活动报表",
  purchase_order_items: "🧾 采购单产品明细",
  data_gate: "🚧 数据门禁核验",
  [FOUNDATION_KEY]: "♻️ 一键刷新数据（基础数据）",
  [ANALYSIS_KEY]: "📊 一键全量分析并发送日报",
};

function fmtTime(iso?: string | null) {
  if (!iso) return "-";
  return iso.replace("T", " ").slice(0, 19);
}

function fmtDuration(seconds?: number | null) {
  if (!seconds || seconds <= 0) return "0 秒";
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const secs = seconds % 60;
  if (hours) return `${hours} 小时 ${minutes} 分`;
  if (minutes) return `${minutes} 分 ${secs} 秒`;
  return `${secs} 秒`;
}

export default function SyncLogsPage() {
  const { can } = useAuth();
  const canSync = can("func.sync.run");
  const canBatch = can("func.calc.batch");
  const canPushReport = can("func.daily_report.push");
  const [logs, setLogs] = useState<SyncLog[]>([]);
  // 同步项清单（后端单一事实来源下发；接口失败用等价兜底副本）
  const [types, setTypes] = useState<SyncTypeOption[]>(FALLBACK_TYPES);
  // Phase 0 / G-06 + Phase 1 / G-18：今日计算漏斗 / 静默跳过明细 / 同步告警
  const [funnel, setFunnel] = useState<CalculationRunSummary | null>(null);
  const [skips, setSkips] = useState<CalculationSkipLog[]>([]);
  const [alerts, setAlerts] = useState<OpsAlert[]>([]);
  const [stationConfigErrors, setStationConfigErrors] = useState<string[]>([]);
  const [schedules, setSchedules] = useState<SyncScheduleState[]>([]);
  const [automation, setAutomation] = useState<SyncAutomationState | null>(null);
  const [riskControls, setRiskControls] = useState<StationRiskControl[]>([]);
  const [riskCooldownSeconds, setRiskCooldownSeconds] = useState(7200);
  const [automationDraft, setAutomationDraft] = useState({
    timed_window_enabled: true,
    window_start: "08:00",
    window_end: "21:00",
  });
  const [refreshStatus, setRefreshStatus] = useState<{
    revision: number;
    last_refresh_at: string | null;
    last_status: string | null;
    pending_events: number;
  } | null>(null);
  const [scheduleDrafts, setScheduleDrafts] = useState<Record<string, { interval_minutes: number; enabled: boolean }>>({});
  const [controlBusy, setControlBusy] = useState<string | null>(null);
  const [concurrencyCheck, setConcurrencyCheck] = useState<StationConcurrencyCheck | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState<string | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  // 定时/其它同步正在跑导致全量同步被拒时，允许用户显式强制执行
  const [forceHint, setForceHint] = useState(false);
  // 被拒的是哪一步（决定「强制执行」按钮重试哪一步）
  const [forceFor, setForceFor] = useState<string | null>(null);
  const pollTimer = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    api.syncLogs
      .list()
      .then(setLogs)
      .catch((e: Error) => setMessage({ ok: false, text: e.message }))
      .finally(() => setLoading(false));
    // 运行事实与告警：任一接口失败都不影响同步日志表展示
    api.calculation.runSummary().then(setFunnel).catch(() => { /* ignore */ });
    api.calculation.skipLogs().then(r => setSkips(r.items || [])).catch(() => { /* ignore */ });
    api.ops.alerts().then(r => setAlerts(r.alerts || [])).catch(() => { /* ignore */ });
    api.syncLogs
      .types()
      .then(r => {
        if (r.types?.length) setTypes(r.types);
        setStationConfigErrors(r.station_config_errors || []);
        setSchedules(r.schedules || []);
        setAutomation(r.automation || null);
        setRiskControls(r.risk_controls || []);
        setRiskCooldownSeconds(r.risk_cooldown_seconds || 7200);
        if (r.automation) {
          setAutomationDraft({
            timed_window_enabled: r.automation.timed_window_enabled,
            window_start: r.automation.window_start,
            window_end: r.automation.window_end,
          });
        }
        setScheduleDrafts(Object.fromEntries((r.schedules || []).map(s => [
          s.sync_key,
          { interval_minutes: s.interval_minutes, enabled: s.enabled },
        ])));
      })
      .catch(() => { /* ignore：用兜底清单 */ });
    api.syncLogs.refreshStatus().then(setRefreshStatus).catch(() => { /* ignore */ });
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    const timer = setInterval(() => {
      api.syncLogs.types().then(r => {
        if (r.types?.length) setTypes(r.types);
        setSchedules(r.schedules || []);
        setAutomation(r.automation || null);
        setRiskControls(r.risk_controls || []);
        setRiskCooldownSeconds(r.risk_cooldown_seconds || 7200);
      }).catch(() => { /* ignore */ });
      api.syncLogs.refreshStatus().then(setRefreshStatus).catch(() => { /* ignore */ });
    }, 30_000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    return () => {
      if (pollTimer.current) clearInterval(pollTimer.current);
    };
  }, []);

  /** 轮询日志直到没有 running（全量同步耗时长，上限单独给） */
  const startPolling = useCallback((maxMs: number) => {
    if (pollTimer.current) clearInterval(pollTimer.current);
    const deadline = Date.now() + maxMs;
    pollTimer.current = setInterval(() => {
      api.syncLogs
        .list()
        .then(list => {
          setLogs(list);
          const finished = !list.some(l => l.status === "running");
          if (finished || Date.now() > deadline) {
            if (pollTimer.current) clearInterval(pollTimer.current);
            setRunning(null);
            if (finished) load();
          }
        })
        .catch(() => { /* ignore */ });
    }, 5000);
  }, [load]);

  const trigger = async (syncType: string) => {
    setRunning(syncType);
    setMessage(null);
    setForceHint(false);
    setForceFor(null);
    try {
      const res = await api.syncLogs.run(syncType);
      setMessage({ ok: true, text: res.message });
      startPolling(3 * 60 * 1000); // 单项同步兜底 3 分钟
    } catch (e) {
      setMessage({ ok: false, text: e instanceof Error ? e.message : "触发失败" });
      setRunning(null);
    }
  };

  /** 一键全量同步：全部步骤进入并发调度，按依赖和写入资源安全并行 */
  const triggerAll = async (force = false) => {
    setRunning(FULL_SYNC_KEY);
    setMessage(null);
    setForceHint(false);
    setForceFor(null);
    try {
      const res = await api.syncLogs.runAll(force);
      setMessage({ ok: true, text: res.message });
      startPolling(180 * 60 * 1000); // 全量同步可能跑 1~3 小时
    } catch (e) {
      const text = e instanceof Error ? e.message : "触发失败";
      setMessage({ ok: false, text });
      setRunning(null);
      if (text.includes("正在执行")) { setForceHint(true); setForceFor(FULL_SYNC_KEY); }
    }
  };

  /** 一键刷新数据：基础数据刷新（新老品/等级/节日/生命周期） */
  const triggerFoundation = async (force = false) => {
    setRunning(FOUNDATION_KEY);
    setMessage(null);
    setForceHint(false);
    setForceFor(null);
    try {
      const res = await api.calculation.refreshFoundation(force);
      setMessage({ ok: true, text: res.message });
      startPolling(30 * 60 * 1000);
    } catch (e) {
      const text = e instanceof Error ? e.message : "触发失败";
      setMessage({ ok: false, text });
      setRunning(null);
      if (text.includes("正在执行")) { setForceHint(true); setForceFor(FOUNDATION_KEY); }
    }
  };

  /** 一键全量分析并发送日报：全量计算（忽略等级频率）→ 生成并推送日报 */
  const triggerAnalysis = async (force = false) => {
    setRunning(ANALYSIS_KEY);
    setMessage(null);
    setForceHint(false);
    setForceFor(null);
    try {
      const res = await api.calculation.fullAnalysisReport({ force });
      setMessage({ ok: true, text: res.message });
      startPolling(24 * 60 * 60 * 1000); // 全量计算可能数小时，由后端 run 状态决定何时停
    } catch (e) {
      const text = e instanceof Error ? e.message : "触发失败";
      setMessage({ ok: false, text });
      setRunning(null);
      if (text.includes("正在执行")) { setForceHint(true); setForceFor(ANALYSIS_KEY); }
    }
  };

  const saveSchedule = async (syncKey: string) => {
    const draft = scheduleDrafts[syncKey];
    if (!draft) return;
    setControlBusy(`schedule:${syncKey}`);
    setMessage(null);
    try {
      await api.syncLogs.updateSchedule(syncKey, draft);
      setMessage({ ok: true, text: `已更新 ${syncKey} 的独立调度配置` });
      const response = await api.syncLogs.types();
      setSchedules(response.schedules || []);
      setAutomation(response.automation || null);
    } catch (e) {
      setMessage({ ok: false, text: e instanceof Error ? e.message : "调度配置保存失败" });
    } finally {
      setControlBusy(null);
    }
  };

  const startAutomation = async () => {
    setControlBusy("start");
    setMessage(null);
    try {
      const result = await api.syncLogs.startAutomation(automationDraft);
      setAutomation(result);
      setMessage({
        ok: result.effective_active,
        text: result.effective_active
          ? "自动同步循环已启动"
          : `总开关已开启，但当前${result.reason}`,
      });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof Error ? e.message : "启动失败" });
    } finally {
      setControlBusy(null);
    }
  };

  const stopAutomation = async () => {
    setControlBusy("stop");
    setMessage(null);
    try {
      const result = await api.syncLogs.stopAutomation();
      setAutomation(result);
      setMessage({ ok: true, text: "自动同步已停止；当前正在执行的单次任务会正常结束" });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof Error ? e.message : "停止失败" });
    } finally {
      setControlBusy(null);
    }
  };

  const saveAutomationWindow = async () => {
    setControlBusy("window");
    setMessage(null);
    try {
      const result = await api.syncLogs.updateAutomation({
        ...automationDraft,
        enabled: automation?.enabled ?? false,
      });
      setAutomation(result);
      setMessage({ ok: true, text: "定时启停窗口已保存" });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof Error ? e.message : "定时窗口保存失败" });
    } finally {
      setControlBusy(null);
    }
  };

  const checkStationConcurrency = async () => {
    setControlBusy("concurrency");
    setMessage(null);
    try {
      const result = await api.syncLogs.concurrencyCheck();
      setConcurrencyCheck(result);
      setMessage({
        ok: result.ok,
        text: result.ok
          ? `P1–P7 并发自检通过：${result.success_count}/${result.total}，总耗时 ${(result.elapsed_ms / 1000).toFixed(1)} 秒`
          : `并发自检未全部通过：${result.success_count}/${result.total}`,
      });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof Error ? e.message : "并发自检失败" });
    } finally {
      setControlBusy(null);
    }
  };

  const resumeRiskControl = async (profileKey: string) => {
    setControlBusy(`risk:${profileKey}`);
    setMessage(null);
    try {
      await api.syncLogs.resumeRiskControl(profileKey);
      const response = await api.syncLogs.types();
      setRiskControls(response.risk_controls || []);
      setSchedules(response.schedules || []);
      setMessage({ ok: true, text: `${profileKey} 风控冷却已解除，相关任务将在下一轮调度恢复` });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof Error ? e.message : "解除风控冷却失败" });
    } finally {
      setControlBusy(null);
    }
  };

  const statusStyle = (status: string) => {
    if (status === "success") return { backgroundColor: "#dcfce7", color: "#166534" };
    if (status === "failed") return { backgroundColor: "#fee2e2", color: "#dc2626" };
    if (status === "partial") return { backgroundColor: "#fef3c7", color: "#b45309" };
    if (status === "interrupted") return { backgroundColor: "#ede9fe", color: "#6d28d9" };
    if (status === "skipped") return { backgroundColor: "#e2e8f0", color: "#475569" };
    if (status === "blocked") return { backgroundColor: "#f3e8ff", color: "#7e22ce" };
    if (status === "cooling") return { backgroundColor: "#ffedd5", color: "#c2410c" };
    return { backgroundColor: "#dbeafe", color: "#1e40af" };
  };

  const STATUS_LABEL: Record<string, string> = {
    running: "运行中", success: "成功", partial: "部分成功",
    failed: "失败", interrupted: "已中断", skipped: "已跳过", blocked: "前置未成功",
    cooling: "429 冷却中",
  };

  // 一键全量同步：清单 = 后端下发的每日定时清单（兜底副本同序同参）
  const fullSyncSteps = types.filter(t => t.in_daily_full);
  const scheduleByKey = Object.fromEntries(schedules.map(s => [s.sync_key, s]));
  const automationActive = automation?.effective_active === true;

  /** 一键流程某一步最近一次运行的状态文案（进行中 → 显示后端写入的进度 step） */
  const flowText = (key: string) => {
    const row = logs.find(l => l.sync_type === key);
    if (!row) return "尚未执行";
    const runningNow = row.status === "running";
    const status = runningNow ? "进行中" : (STATUS_LABEL[row.status] || row.status);
    const step = row.step ? ` · ${row.step}` : "";
    const counts = !runningNow && row.total_count != null
      ? ` · 成功 ${row.success_count ?? 0}/${row.total_count}` : "";
    return `${status}${step}${counts}`;
  };
  const flowBusy = (key: string) => logs.some(l => l.sync_type === key && l.status === "running");

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
        <h1 className="text-2xl font-bold">同步日志</h1>
        <button
          onClick={load}
          className="px-3 py-1.5 rounded-md text-sm font-medium"
          style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}
        >
          刷新
        </button>
      </div>
      <p className="text-sm mb-4" style={{ color: "var(--text-tertiary)" }}>
        每个接口使用独立周期并运行在各自领星业务账号上；数据库提交后约一分钟合并变更并增量刷新。
        下方「立即同步」与自动循环调用<b>同一个函数、同一份参数</b>。
        一键全量同步仍作为人工兜底，不触发全量分析和日报。
      </p>
      {stationConfigErrors.length > 0 && (
        <div className="card mb-6" style={{ borderColor: "#f59e0b", color: "#b45309" }}>
          <div className="text-sm font-semibold mb-2">领星服务站配置不完整</div>
          {stationConfigErrors.map(error => (
            <div key={error} className="text-xs mb-1">{error}</div>
          ))}
        </div>
      )}

      <div className="card mb-6">
        <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
          <div>
            <h2 className="text-sm font-semibold">自动同步控制</h2>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              全局开关控制所有独立接口循环。定时窗口只约束自动循环，不影响下方手动同步。
            </p>
          </div>
          <span
            className="px-2.5 py-1 rounded text-xs font-semibold"
            style={{
              backgroundColor: automationActive ? "#dcfce7" : "#e2e8f0",
              color: automationActive ? "#166534" : "#475569",
            }}
          >
            {automationActive ? "自动循环运行中" : "自动循环已停止"}
          </span>
        </div>

        <div className="grid gap-3 md:grid-cols-2">
          <div className="rounded-md p-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
            <div className="text-xs font-medium mb-2">一键启停</div>
            <div className="flex flex-wrap gap-2">
              <ConfirmButton
                onConfirm={startAutomation}
                confirmText={`确认启动全部已启用的接口循环？${automationDraft.timed_window_enabled ? `仅每日 ${automationDraft.window_start}-${automationDraft.window_end} 生效。` : ""}`}
                disabled={controlBusy !== null || !canSync}
                className="px-3 py-1.5 rounded-md text-sm font-semibold text-white"
                style={{ backgroundColor: "#15803d" }}
              >
                {controlBusy === "start" ? "启动中..." : "启动自动循环"}
              </ConfirmButton>
              <ConfirmButton
                onConfirm={stopAutomation}
                confirmText="确认停止后续自动调度？正在执行的任务会正常结束。"
                disabled={controlBusy !== null || !canSync || !automation?.enabled}
                className="px-3 py-1.5 rounded-md text-sm font-semibold text-white"
                style={{ backgroundColor: "#b91c1c" }}
              >
                {controlBusy === "stop" ? "停止中..." : "停止自动循环"}
              </ConfirmButton>
            </div>
            <p className="text-xs mt-2" style={{ color: "var(--text-secondary)" }}>
              状态：{automation?.reason || "尚未读取"} · 服务器时间：{fmtTime(automation?.server_time)}
            </p>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              数据版本：{refreshStatus?.revision ?? "-"} · 待合并事件：{refreshStatus?.pending_events ?? "-"} ·
              最近刷新：{fmtTime(refreshStatus?.last_refresh_at)}
            </p>
          </div>

          <div className="rounded-md p-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
            <div className="text-xs font-medium mb-2">定时启停窗口</div>
            <label className="flex items-center gap-2 text-xs mb-2">
              <input
                type="checkbox"
                checked={automationDraft.timed_window_enabled}
                onChange={e => setAutomationDraft(v => ({ ...v, timed_window_enabled: e.target.checked }))}
              />
              仅在指定时段运行
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="time"
                value={automationDraft.window_start}
                onChange={e => setAutomationDraft(v => ({ ...v, window_start: e.target.value }))}
                className="px-2 py-1.5 rounded border text-sm"
                style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-primary)" }}
              />
              <span className="text-xs">至</span>
              <input
                type="time"
                value={automationDraft.window_end}
                onChange={e => setAutomationDraft(v => ({ ...v, window_end: e.target.value }))}
                className="px-2 py-1.5 rounded border text-sm"
                style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-primary)" }}
              />
              <button
                onClick={saveAutomationWindow}
                disabled={controlBusy !== null || !canSync}
                className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: "var(--accent-blue)" }}
              >
                {controlBusy === "window" ? "保存中..." : "保存窗口"}
              </button>
            </div>
            <p className="text-xs mt-2" style={{ color: "var(--text-tertiary)" }}>
              默认 08:00–21:00。窗口外不会启动新的自动任务。
            </p>
            <div className="mt-3 pt-3" style={{ borderTop: "1px solid var(--border-color)" }}>
              <ConfirmButton
                onConfirm={checkStationConcurrency}
                confirmText="将让 P1–P7 七个账号并发请求一次轻量领星接口，用于验证服务站并发能力。不会写入同步业务表。"
                disabled={controlBusy !== null || !canSync}
                className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: "#0369a1" }}
              >
                {controlBusy === "concurrency" ? "检测中..." : "P1–P7 并发自检"}
              </ConfirmButton>
              {concurrencyCheck && (
                <div className="mt-2 space-y-1">
                  {concurrencyCheck.results.map(row => (
                    <p key={row.route} className="text-xs font-mono"
                       style={{ color: row.ok ? "var(--accent-green)" : "var(--accent-red)" }}>
                      {row.station?.profile || "-"} · {row.station?.account || "-"}
                      ：{row.ok ? "成功" : "失败"} · {(row.duration_ms / 1000).toFixed(2)}s
                      {row.total != null ? ` · total=${row.total}` : ""}
                      {row.error ? ` · ${row.error}` : ""}
                    </p>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="card mb-6">
        <div className="flex flex-wrap items-start justify-between gap-2 mb-3">
          <div>
            <h2 className="text-sm font-semibold">账号风控冷却</h2>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              任一接口命中 HTTP 429 后，同账号全部自动请求立即暂停；默认静默
              {fmtDuration(riskCooldownSeconds)}，Retry-After 更长时服从上游要求，到期自动恢复。
            </p>
          </div>
          <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
            自动恢复，无需重启
          </span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-2">
          {riskControls.map(control => {
            const cooling = control.status === "cooling" && control.seconds_remaining > 0;
            return (
              <div
                key={control.profile_key}
                className="rounded-md p-3"
                style={{
                  backgroundColor: cooling ? "#fff7ed" : "var(--bg-tertiary)",
                  border: `1px solid ${cooling ? "#fdba74" : "var(--border-color)"}`,
                }}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="text-sm font-semibold">
                    {control.profile_key}
                    <span className="ml-2 font-normal text-xs" style={{ color: "var(--text-tertiary)" }}>
                      {control.account || "未配置业务账号"}
                    </span>
                  </div>
                  <span
                    className="px-2 py-0.5 rounded text-xs font-medium"
                    style={{
                      backgroundColor: cooling ? "#ffedd5" : "#dcfce7",
                      color: cooling ? "#c2410c" : "#166534",
                    }}
                  >
                    {cooling ? "429 冷却" : "正常"}
                  </span>
                </div>
                {cooling ? (
                  <>
                    <div className="text-xs mt-2" style={{ color: "#9a3412" }}>
                      剩余 {fmtDuration(control.seconds_remaining)}，预计 {fmtTime(control.cooldown_until)} 恢复
                    </div>
                    <div className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                      影响：{control.affected_sync_keys.join("、") || "-"}
                    </div>
                    <button
                      onClick={() => resumeRiskControl(control.profile_key)}
                      disabled={controlBusy !== null || !canSync}
                      className="mt-2 px-2.5 py-1 rounded text-xs font-medium text-white"
                      style={{ backgroundColor: "#b45309" }}
                    >
                      {controlBusy === `risk:${control.profile_key}` ? "解除中..." : "人工提前解除"}
                    </button>
                  </>
                ) : (
                  <div className="text-xs mt-2" style={{ color: "var(--text-tertiary)" }}>
                    {control.trigger_count > 0
                      ? `上次 429：${fmtTime(control.triggered_at)}，已恢复`
                      : "未触发 429"}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      <div className="card mb-6 overflow-x-auto">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-sm font-semibold">全部接口调度</h2>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              每个接口独立保存周期和启停状态；基础分析由变更事件驱动，不单独循环。
            </p>
          </div>
        </div>
        <table className="data-table data-table-striped min-w-[920px]">
          <thead><tr>
            <th className="text-left">接口</th>
            <th className="text-left">账号</th>
            <th className="text-left">周期（分钟）</th>
            <th className="text-center">启用</th>
            <th className="text-left">上次状态</th>
            <th className="text-left">下次运行</th>
            <th className="text-right">操作</th>
          </tr></thead>
          <tbody>
            {types.map(type => {
              const schedule = scheduleByKey[type.key];
              const draft = scheduleDrafts[type.key];
              const scheduled = Boolean(schedule && type.interval_minutes);
              return (
                <tr key={type.key}>
                  <td className="py-2 pr-3">
                    <div className="text-sm">{type.label}</div>
                    <div className="text-xs font-mono" style={{ color: "var(--text-tertiary)" }}>{type.key}</div>
                  </td>
                  <td className="py-2 pr-3 text-xs">
                    {type.stations?.length
                      ? type.stations.map(s => `${s.profile} · ${s.account || "-"}`).join(" / ")
                      : "-"}
                  </td>
                  <td className="py-2 pr-3">
                    {scheduled && draft ? (
                      <input
                        type="number"
                        min={1}
                        max={1440}
                        value={draft.interval_minutes}
                        onChange={e => setScheduleDrafts(v => ({
                          ...v,
                          [type.key]: { ...v[type.key], interval_minutes: Number(e.target.value) },
                        }))}
                        className="w-20 px-2 py-1 rounded border text-sm"
                        style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-primary)" }}
                      />
                    ) : (
                      <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
                        {type.key === "ad_campaign" ? "可配置，默认关闭" : "不自动循环"}
                      </span>
                    )}
                  </td>
                  <td className="py-2 pr-3 text-center">
                    {scheduled && draft ? (
                      <input
                        type="checkbox"
                        checked={draft.enabled}
                        onChange={e => setScheduleDrafts(v => ({
                          ...v,
                          [type.key]: { ...v[type.key], enabled: e.target.checked },
                        }))}
                      />
                    ) : "-"}
                  </td>
                  <td className="py-2 pr-3">
                    <span className="px-2 py-0.5 rounded text-xs" style={statusStyle(schedule?.last_status || "idle")}>
                      {STATUS_LABEL[schedule?.last_status || ""] || schedule?.last_status || "未运行"}
                    </span>
                    {schedule?.last_error && (
                      <div className="text-xs mt-1 max-w-xs truncate" title={schedule.last_error} style={{ color: "var(--accent-red)" }}>
                        {schedule.last_error}
                      </div>
                    )}
                  </td>
                  <td className="py-2 pr-3 font-mono text-xs">{fmtTime(schedule?.next_run_at)}</td>
                  <td className="py-2 text-right">
                    {scheduled && draft ? (
                      <button
                        onClick={() => saveSchedule(type.key)}
                        disabled={controlBusy !== null || !canSync}
                        className="px-2.5 py-1 rounded text-xs font-medium text-white"
                        style={{ backgroundColor: "var(--accent-blue)" }}
                      >
                        {controlBusy === `schedule:${type.key}` ? "保存中" : "保存"}
                      </button>
                    ) : "-"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="card mb-6">
        <h2 className="text-sm font-semibold mb-3">立即同步</h2>
        <div className="rounded-md p-3 mb-4" style={{ backgroundColor: "var(--bg-tertiary)" }}>
          <p className="text-xs mb-2" style={{ color: "var(--text-tertiary)" }}>
            一键流程（与每天 09:00 主流程同口径，三步互相独立可单独执行）：
            ① 同步数据 → ② 刷新基础数据 → ③ 全量分析并发送日报。
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <ConfirmButton
              onConfirm={() => triggerAll(false)}
              confirmText={`将让 ${fullSyncSteps.length} 个同步任务同时进入调度，按依赖和服务站并发上限并行执行（含领星全量抓取），确认提交？`}
              disabled={running !== null || !canSync}
              className="px-3.5 py-2 rounded-md text-sm font-semibold text-white"
              style={{ backgroundColor: running ? "#94a3b8" : "var(--accent-green)" }}
            >
              {running === FULL_SYNC_KEY ? "全量同步进行中..." : "🔁 一键全量同步（人工兜底）"}
            </ConfirmButton>
            <ConfirmButton
              onConfirm={() => triggerFoundation(false)}
              confirmText="确认刷新基础数据（新老品 / 等级 / 节日 / 生命周期 / 语义分类）？不抓外部数据，约 1~3 分钟。"
              disabled={running !== null || !canBatch}
              className="px-3.5 py-2 rounded-md text-sm font-semibold text-white"
              style={{ backgroundColor: running ? "#94a3b8" : "#0f766e" }}
            >
              {running === FOUNDATION_KEY ? "刷新中..." : "♻️ 一键刷新数据（基础数据）"}
            </ConfirmButton>
            <ConfirmButton
              onConfirm={() => triggerAnalysis(false)}
              confirmText="确认全量分析所有启用产品并推送日报到飞书？忽略等级频率全量重算，产品多时可能跑几十分钟。"
              disabled={running !== null || (!canBatch && !canPushReport)}
              className="px-3.5 py-2 rounded-md text-sm font-semibold text-white"
              style={{ backgroundColor: running ? "#94a3b8" : "#7c3aed" }}
            >
              {running === ANALYSIS_KEY ? "全量分析进行中..." : "📊 一键全量分析并发送日报"}
            </ConfirmButton>
            {forceHint && (
              <ConfirmButton
                onConfirm={() => (forceFor === ANALYSIS_KEY ? triggerAnalysis(true)
                  : forceFor === FOUNDATION_KEY ? triggerFoundation(true) : triggerAll(true))}
                confirmText="有同步任务正在执行，仍要并发强制执行？可能抢占领星接口配额"
                disabled={forceFor === FULL_SYNC_KEY ? !canSync : !canBatch}
                className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: "#b45309" }}
              >
                强制执行（force）
              </ConfirmButton>
            )}
          </div>
          <div className="mt-2">
            {ONE_CLICK_FLOWS.map(f => (
              <p key={f.key} className="text-xs"
                 style={{ color: flowBusy(f.key) ? "var(--accent-blue)" : "var(--text-secondary)" }}>
                {f.label}：{flowText(f.key)}
              </p>
            ))}
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              ① 共 {fullSyncSteps.length} 步：{fullSyncSteps.map(t => t.key).join(" → ")}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {types.map(t => (
            <ConfirmButton
              key={t.key}
              onConfirm={() => trigger(t.key)}
              confirmText={t.in_daily_full
                ? `确认立即同步「${t.label}」？（与自动周期 ${t.schedule} 使用同一函数/参数）`
                : `确认立即同步「${t.label}」？`}
              disabled={running !== null || !canSync}
              className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
              style={{ backgroundColor: running ? "#94a3b8" : "var(--accent-blue)", opacity: t.in_daily_full ? 1 : 0.75 }}
              title={`${t.name}｜自动周期：${t.schedule}${t.note ? `｜口径：${t.note}` : ""}`}
            >
              {running === t.key ? "同步中..." : t.label}
            </ConfirmButton>
          ))}
        </div>
        {running && <p className="text-xs mt-2" style={{ color: "var(--accent-blue)" }}>后台同步进行中，完成后自动刷新日志…</p>}
        {message && (
          <p className="text-xs mt-2" style={{ color: message.ok ? "var(--accent-green)" : "var(--accent-red)" }}>{message.text}</p>
        )}
      </div>

      {/* Phase 0 / G-06：今日计算漏斗 —— 回答"今天为什么只算了 N 个" */}
      {funnel && (
        <div className="card mb-6">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h2 className="text-sm font-semibold">今日计算漏斗（{funnel.date}）</h2>
            <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
              允许生命周期：{funnel.allowed_lifecycles?.length ? funnel.allowed_lifecycles.join(" / ") : "全部"}
            </span>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {[
              { label: "启用产品", value: funnel.enabled_products, color: "var(--accent-blue)" },
              { label: "到期", value: funnel.due, color: "var(--accent-blue)" },
              { label: "过滤后（未计算）", value: Math.max(funnel.due - funnel.computed, 0), color: "#b45309" },
              { label: "实际计算", value: funnel.computed, color: "var(--accent-green)" },
            ].map(x => (
              <div key={x.label} className="rounded-md px-3 py-2" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                <div className="text-xs" style={{ color: "var(--text-tertiary)" }}>{x.label}</div>
                <div className="text-xl font-semibold" style={{ color: x.color }}>{x.value}</div>
              </div>
            ))}
          </div>
          {Object.keys(funnel.skipped_by_gate || {}).length > 0 && (
            <p className="text-xs mt-3" style={{ color: "var(--text-secondary)" }}>
              跳过分布：{Object.entries(funnel.skipped_by_gate).map(([k, v]) => `${k} ${v}`).join("；")}
            </p>
          )}
          {skips.length > 0 ? (
            <div className="mt-3">
              <p className="text-xs font-medium mb-1">静默跳过明细（{skips.length} 条：只写 skip-logs，不进结果表）</p>
              <div className="max-h-40 overflow-y-auto">
                {skips.slice(0, 50).map(s => (
                  <p key={`${s.asin}-${s.gate || "-"}`} className="text-xs" style={{ color: "var(--text-secondary)" }}>
                    {s.asin}｜{s.gate || "-"}{s.festival_name ? `｜${s.festival_name}` : ""}
                    {s.days_until != null ? `｜还有 ${s.days_until} 天` : ""}｜{s.reason || ""}
                  </p>
                ))}
              </div>
            </div>
          ) : (
            <p className="text-xs mt-3" style={{ color: "var(--text-tertiary)" }}>当日无静默跳过记录。</p>
          )}
          {funnel.notes && funnel.notes.length > 0 && (
            <ul className="text-xs mt-2 list-disc pl-5" style={{ color: "var(--text-tertiary)" }}>
              {funnel.notes.map(n => <li key={n}>{n}</li>)}
            </ul>
          )}
        </div>
      )}

      {/* Phase 1 / G-18：需要人工处理的同步告警 */}
      <div className="card mb-6">
        <div className="flex items-center justify-between gap-3 mb-3">
          <h2 className="text-sm font-semibold">同步告警（需人工处理）</h2>
          <span className="rounded-full px-2 py-0.5 text-xs font-medium"
            style={{
              backgroundColor: alerts.length ? "rgba(239,68,68,.10)" : "rgba(34,197,94,.10)",
              color: alerts.length ? "var(--accent-red)" : "var(--accent-green)",
            }}>
            {alerts.length} 条
          </span>
        </div>
        <div
          className="rounded-lg border p-3"
          style={{
            height: "320px",
            overflowY: "auto",
            overscrollBehavior: "contain",
            backgroundColor: "var(--bg-primary)",
            borderColor: "var(--border-color)",
          }}
        >
          {alerts.length === 0 ? (
            <p className="text-xs" style={{ color: "var(--accent-green)" }}>无告警。</p>
          ) : (
            <div className="space-y-2">
              {alerts.map((a, i) => (
                <div key={`${a.target}-${i}`}
                  className="rounded-md px-3 py-2 text-xs whitespace-pre-wrap"
                  style={{
                    color: a.level === "error" ? "var(--accent-red)" : "var(--accent-orange)",
                    backgroundColor: a.level === "error" ? "rgba(239,68,68,.06)" : "rgba(249,115,22,.07)",
                    borderLeft: `3px solid ${a.level === "error" ? "var(--accent-red)" : "var(--accent-orange)"}`,
                    wordBreak: "break-word",
                  }}>
                  [{a.level}] {a.target} · {a.detail}{a.error_message ? ` —— ${a.error_message.slice(0, 200)}` : ""}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {loading && <p>加载中...</p>}
      {!loading && logs.length === 0 && (
        <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>
          暂无同步记录：启动自动循环或点击上方按钮立即同步后会在这里显示日志。
        </div>
      )}
      {logs.length > 0 && (
        <div className="data-table-wrap" style={{ height: "560px", maxHeight: "560px", overscrollBehavior: "contain" }}>
          <table className="data-table data-table-striped">
            <thead><tr>
              <th className="text-left">类型</th><th className="text-center">状态</th>
              <th className="text-right">总记录</th><th className="text-right">成功</th>
              <th className="text-left">开始时间</th><th className="text-left">完成时间</th>
            </tr></thead>
            <tbody>{logs.map(log => (
              <tr key={log.id}>
                <td className="py-2 pr-3">{TYPE_LABEL[log.sync_type] || log.sync_type}</td>
                <td className="py-2 pr-3 text-center">
                  <span className="px-2 py-0.5 rounded text-xs font-medium" style={statusStyle(log.status)}>
                    {STATUS_LABEL[log.status] || log.status}
                  </span>
                </td>
                <td className="py-2 pr-3 text-right">{log.total_count ?? "-"}</td>
                <td className="py-2 pr-3 text-right">{log.success_count ?? "-"}</td>
                <td className="py-2 pr-3 font-mono text-xs">{fmtTime(log.started_at)}</td>
                <td className="py-2 font-mono text-xs">{fmtTime(log.completed_at)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      {logs.some(l => l.error_message) && (
        <div className="card mt-4">
          <h2 className="text-lg font-semibold mb-3">错误详情</h2>
          {logs.filter(l => l.error_message).map(l => (
            <p key={l.id} className="text-xs mb-2 whitespace-pre-wrap" style={{ color: "var(--accent-red)" }}>
              [{fmtTime(l.started_at)}] {l.error_message}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
