"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type ConfigParamItem, type HealthStatus } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function SettingsPage() {
  const { can } = useAuth();
  const canToggle = can("func.settings.toggle");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [params, setParams] = useState<ConfigParamItem[]>([]);
  const [fxSaving, setFxSaving] = useState(false);
  const [fxMessage, setFxMessage] = useState<string | null>(null);
  const [bootSaving, setBootSaving] = useState(false);
  const [bootMessage, setBootMessage] = useState<string | null>(null);
  const [bootDraft, setBootDraft] = useState({
    enabled: true,
    mode: "daily" as "daily" | "session" | "always",
    style: "full" as "light" | "full",
    allowSkip: true,
  });

  const loadParams = useCallback(() => {
    return api.config.list().then(setParams);
  }, []);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
    loadParams().catch(() => setParams([]));
  }, [loadParams]);

  const param = (key: string) => params.find(item => item.key === key);
  const fxSwitch = param("fx_realtime_enabled");
  const fxEnabled = String(fxSwitch?.value ?? "1") === "1";
  const usdRate = param("usd_cny_rate")?.value;
  const costRate = param("cost_exchange_rate")?.value;
  const fxUpdatedAt = param("fx_updated_at")?.value;
  const bootEnabledParam = param("startup_animation_enabled");
  const bootModeParam = param("startup_animation_mode");
  const bootStyleParam = param("startup_animation_style");
  const bootSkipParam = param("startup_animation_allow_skip");
  const dbOk = health?.database === "ok";

  useEffect(() => {
    if (!bootEnabledParam || !bootModeParam || !bootStyleParam || !bootSkipParam) return;
    const mode = String(bootModeParam.value);
    const style = String(bootStyleParam.value);
    setBootDraft({
      enabled: String(bootEnabledParam.value) === "1",
      mode: mode === "session" || mode === "always" ? mode : "daily",
      style: style === "light" ? "light" : "full",
      allowSkip: String(bootSkipParam.value) === "1",
    });
  }, [bootEnabledParam, bootModeParam, bootSkipParam, bootStyleParam]);

  const toggleFxRealtime = async () => {
    if (!fxSwitch || fxSaving) return;
    setFxSaving(true);
    setFxMessage(null);
    const next = fxEnabled ? "0" : "1";
    try {
      await api.config.update("fx_realtime_enabled", next, String(fxSwitch.value));
      await loadParams();
      setFxMessage(
        next === "1"
          ? "实时汇率已开启，将在下次汇率同步任务执行时更新。"
          : `实时汇率已关闭，将固定使用当前 usd_cny_rate=${usdRate ?? "-"}、cost_exchange_rate=${costRate ?? "-"}。`,
      );
    } catch (error) {
      setFxMessage(error instanceof Error ? error.message : "实时汇率开关保存失败");
    } finally {
      setFxSaving(false);
    }
  };

  const saveBootConfig = async () => {
    if (bootSaving || !canToggle) return;
    const entries: Array<[string, ConfigParamItem | undefined, string]> = [
      ["startup_animation_enabled", bootEnabledParam, bootDraft.enabled ? "1" : "0"],
      ["startup_animation_mode", bootModeParam, bootDraft.mode],
      ["startup_animation_style", bootStyleParam, bootDraft.style],
      ["startup_animation_allow_skip", bootSkipParam, bootDraft.allowSkip ? "1" : "0"],
    ];
    setBootSaving(true);
    setBootMessage(null);
    try {
      for (const [key, item, nextValue] of entries) {
        if (!item || String(item.value) === nextValue) continue;
        await api.config.update(key, nextValue, String(item.value));
      }
      await loadParams();
      setBootMessage("启动动画配置已保存，下次打开或刷新页面生效。");
    } catch (error) {
      setBootMessage(error instanceof Error ? error.message : "启动动画配置保存失败");
    } finally {
      setBootSaving(false);
    }
  };

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">设置</h1>

      <div className="card mb-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold">实时汇率</h2>
            <p className="text-sm mt-1" style={{ color: "var(--text-tertiary)" }}>
              开启后每日 08:22 自动更新；关闭后停止实时更新，固定使用参数设置中的当前汇率。
            </p>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={fxEnabled}
            disabled={!fxSwitch || fxSaving || !canToggle}
            onClick={toggleFxRealtime}
            className="relative inline-flex items-center rounded-full transition-colors"
            style={{
              width: 52,
              height: 28,
              padding: 3,
              backgroundColor: fxEnabled ? "var(--accent-green)" : "#94a3b8",
              opacity: !fxSwitch || fxSaving || !canToggle ? 0.6 : 1,
            }}
          >
            <span
              className="inline-block rounded-full bg-white transition-transform"
              style={{
                width: 22,
                height: 22,
                transform: `translateX(${fxEnabled ? 24 : 0}px)`,
                boxShadow: "0 1px 3px rgba(0,0,0,.25)",
              }}
            />
          </button>
        </div>
        {!canToggle && (
          <p className="mt-3 text-xs" style={{ color: "var(--accent-red)" }}>
            当前账号没有系统开关修改权限。
          </p>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-5 text-sm">
          <div className="rounded-lg p-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>usd_cny_rate</p>
            <p className="text-lg font-semibold mt-1">{usdRate ?? "-"}</p>
          </div>
          <div className="rounded-lg p-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>cost_exchange_rate</p>
            <p className="text-lg font-semibold mt-1">{costRate ?? "-"}</p>
          </div>
          <div className="rounded-lg p-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>最近实时更新</p>
            <p className="text-lg font-semibold mt-1">{fxUpdatedAt || "-"}</p>
          </div>
        </div>

        <div className="mt-4 text-sm">
          <span
            className="px-2 py-1 rounded text-xs font-medium"
            style={{
              backgroundColor: fxEnabled ? "#dcfce7" : "#f1f5f9",
              color: fxEnabled ? "#166534" : "#475569",
            }}
          >
            {fxEnabled ? "实时更新已开启" : "实时更新已关闭，使用参数当前值"}
          </span>
        </div>
        {fxMessage && (
          <p className="text-xs mt-3" style={{ color: fxMessage.includes("失败") ? "var(--accent-red)" : "var(--text-secondary)" }}>
            {fxMessage}
          </p>
        )}
      </div>

      <div className="card mb-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold">启动动画</h2>
            <p className="text-sm mt-1" style={{ color: "var(--text-tertiary)" }}>
              统一首屏授权过场。默认每天首次轻量播放，认证和数据加载期间不会露出业务页面。
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              window.location.href = "/?boot=1";
            }}
            className="rounded-lg px-3 py-2 text-sm font-medium"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}
          >
            立即预览
          </button>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="rounded-xl p-4" style={{ backgroundColor: "var(--bg-tertiary)" }}>
            <div className="flex items-center justify-between gap-4">
              <div>
                <p className="text-sm font-medium">启用启动动画</p>
                <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
                  关闭后认证完成即直接进入系统
                </p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={bootDraft.enabled}
                onClick={() => setBootDraft((current) => ({ ...current, enabled: !current.enabled }))}
                className="relative inline-flex items-center rounded-full transition-colors"
                style={{
                  width: 52,
                  height: 28,
                  padding: 3,
                  backgroundColor: bootDraft.enabled ? "var(--accent-green)" : "#94a3b8",
                }}
              >
                <span
                  className="inline-block rounded-full bg-white transition-transform"
                  style={{
                    width: 22,
                    height: 22,
                    transform: `translateX(${bootDraft.enabled ? 24 : 0}px)`,
                    boxShadow: "0 1px 3px rgba(0,0,0,.25)",
                  }}
                />
              </button>
            </div>
          </div>

          <div className="rounded-xl p-4" style={{ backgroundColor: "var(--bg-tertiary)" }}>
            <div className="flex items-center justify-between gap-4">
              <div>
                <p className="text-sm font-medium">允许跳过</p>
                <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
                  支持点击、Esc 或“跳过”按钮
                </p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={bootDraft.allowSkip}
                onClick={() => setBootDraft((current) => ({ ...current, allowSkip: !current.allowSkip }))}
                className="relative inline-flex items-center rounded-full transition-colors"
                style={{
                  width: 52,
                  height: 28,
                  padding: 3,
                  backgroundColor: bootDraft.allowSkip ? "var(--accent-green)" : "#94a3b8",
                }}
              >
                <span
                  className="inline-block rounded-full bg-white transition-transform"
                  style={{
                    width: 22,
                    height: 22,
                    transform: `translateX(${bootDraft.allowSkip ? 24 : 0}px)`,
                    boxShadow: "0 1px 3px rgba(0,0,0,.25)",
                  }}
                />
              </button>
            </div>
          </div>

          <label className="rounded-xl p-4 text-sm" style={{ backgroundColor: "var(--bg-tertiary)" }}>
            <span className="font-medium">播放频率</span>
            <select
              value={bootDraft.mode}
              onChange={(event) => setBootDraft((current) => ({
                ...current,
                mode: event.target.value as typeof current.mode,
              }))}
              className="mt-3 w-full rounded-lg border px-3 py-2"
              style={{
                borderColor: "var(--border-color)",
                backgroundColor: "var(--bg-secondary)",
                color: "var(--text-primary)",
              }}
            >
              <option value="daily">每天首次</option>
              <option value="session">每次浏览器会话</option>
              <option value="always">每次打开</option>
            </select>
          </label>

          <label className="rounded-xl p-4 text-sm" style={{ backgroundColor: "var(--bg-tertiary)" }}>
            <span className="font-medium">动画样式</span>
            <select
              value={bootDraft.style}
              onChange={(event) => setBootDraft((current) => ({
                ...current,
                style: event.target.value as typeof current.style,
              }))}
              className="mt-3 w-full rounded-lg border px-3 py-2"
              style={{
                borderColor: "var(--border-color)",
                backgroundColor: "var(--bg-secondary)",
                color: "var(--text-primary)",
              }}
            >
              <option value="light">轻量三幕（约 3 秒）</option>
              <option value="full">完整五幕（约 8 秒）</option>
            </select>
          </label>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={bootSaving || !canToggle || !bootEnabledParam}
            onClick={() => void saveBootConfig()}
            className="rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            style={{ backgroundColor: "var(--accent-blue)" }}
          >
            {bootSaving ? "保存中..." : "保存启动动画设置"}
          </button>
          {!canToggle && (
            <span className="text-xs" style={{ color: "var(--accent-red)" }}>
              当前账号没有系统开关修改权限
            </span>
          )}
          {bootMessage && (
            <span
              className="text-xs"
              style={{ color: bootMessage.includes("失败") || bootMessage.includes("权限") ? "var(--accent-red)" : "var(--text-secondary)" }}
            >
              {bootMessage}
            </span>
          )}
        </div>
      </div>

      <div className="card mb-6">
        <h2 className="text-lg font-semibold mb-4">系统状态</h2>
        <div className="space-y-2 text-sm">
          <div className="flex gap-2">
            <span style={{ color: "var(--text-tertiary)", width: 100 }}>API 状态：</span>
            <span style={{ color: health?.status === "ok" ? "var(--accent-green)" : "var(--accent-red)" }}>
              {health ? (health.status === "ok" ? "正常" : "异常") : "未知"}
            </span>
          </div>
          <div className="flex gap-2">
            <span style={{ color: "var(--text-tertiary)", width: 100 }}>数据库：</span>
            <span style={{ color: health ? (dbOk ? "var(--accent-green)" : "var(--accent-red)") : "var(--text-tertiary)" }}>
              {health ? (dbOk ? "正常" : "异常") : "未知"}
            </span>
          </div>
          <div className="flex gap-2">
            <span style={{ color: "var(--text-tertiary)", width: 100 }}>环境：</span>
            <span>{health?.env ?? "-"}</span>
          </div>
        </div>
      </div>

      <div className="card">
        <h2 className="text-lg font-semibold mb-4">端口规划</h2>
        <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
          Web 前端 (Next.js)：9100 | API 后端 (FastAPI)：9101 | 数据库 (PostgreSQL)：5433
        </p>
        <p className="text-xs mt-2" style={{ color: "var(--text-tertiary)" }}>
          选用新端口前请先检查 Docker 是否已占用
        </p>
      </div>
    </div>
  );
}
