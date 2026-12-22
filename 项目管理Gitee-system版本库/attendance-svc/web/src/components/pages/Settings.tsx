"use client";

import { useEffect, useState } from "react";
import {
  DEFAULT_BOOT_CONFIG,
  type BootConfig,
  type BootMode,
  type BootStyle,
} from "@/lib/boot-config";
import type { ServiceHealth } from "@/lib/attendance-api";

type Theme = "light" | "dark";

function readTheme(): Theme {
  try {
    return localStorage.getItem("attendance-theme") === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

export default function Settings() {
  const [theme, setTheme] = useState<Theme>("light");
  const [config, setConfig] = useState<BootConfig>(DEFAULT_BOOT_CONFIG);
  const [canManage, setCanManage] = useState(true);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState("");
  const [statusTone, setStatusTone] = useState<"ok" | "bad" | "">("");
  const [health, setHealth] = useState<ServiceHealth | null>(null);
  const [healthError, setHealthError] = useState("");

  useEffect(() => {
    const current = readTheme();
    setTheme(current);
    document.documentElement.dataset.theme = current;
    let cancelled = false;
    fetch("/api/boot-config", { cache: "no-store" })
      .then(async (response) => {
        const payload = await response.json().catch(() => null);
        if (!response.ok) {
          throw new Error(payload?.detail || `读取失败：HTTP ${response.status}`);
        }
        return payload;
      })
      .then((payload) => {
        if (cancelled) return;
        setConfig(payload?.config || DEFAULT_BOOT_CONFIG);
        setCanManage(payload?.canManage === true);
      })
      .catch((exc) => {
        if (cancelled) return;
        setStatus(exc instanceof Error ? exc.message : "读取启动配置失败");
        setStatusTone("bad");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/hr-attendance/health", {
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => null);
        if (!response.ok) {
          throw new Error(payload?.detail || "健康状态读取失败");
        }
        return payload as ServiceHealth;
      })
      .then((payload) => {
        if (!cancelled) {
          setHealth(payload);
          setHealthError("");
        }
      })
      .catch((exc) => {
        if (!cancelled) {
          setHealthError(
            exc instanceof Error ? exc.message : "健康状态读取失败",
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const changeTheme = (next: Theme) => {
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("attendance-theme", next);
    } catch {
      // 当前页面仍然立即生效。
    }
  };

  const persist = async (preview = false) => {
    if (!canManage || saving) return false;
    setSaving(true);
    setStatus(preview ? "保存并准备预览…" : "保存中…");
    setStatusTone("");
    try {
      const response = await fetch("/api/boot-config", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(config),
      });
      const payload = await response.json().catch(() => null);
      if (!response.ok) {
        throw new Error(payload?.detail || `保存失败：HTTP ${response.status}`);
      }
      setConfig(payload?.config || config);
      setStatus("已保存。新配置将在下次打开页面时生效。");
      setStatusTone("ok");
      if (preview) {
        window.location.href = "/?boot=1";
      }
      return true;
    } catch (exc) {
      setStatus(exc instanceof Error ? exc.message : "保存启动配置失败");
      setStatusTone("bad");
      return false;
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="page settings-page">
      <section className="page-hero">
        <p className="eyebrow">SYSTEM MANAGEMENT</p>
        <h1>系统设置</h1>
        <p>
          汇总运行状态、安全能力、界面主题和启动体验；配置遵循企业门户权限并写入审计日志。
        </p>
      </section>

      {!loading && !canManage && (
        <div className="settings-denied">
          当前账号没有系统配置权限，请联系人事考勤管理员。
        </div>
      )}

      <div className="metrics settings-runtime-metrics">
        <article className="metric">
          <span>服务状态</span>
          <strong className={health?.status === "ok" ? "text-success" : ""}>
            {health?.status === "ok" ? "运行正常" : healthError ? "异常" : "检查中"}
          </strong>
          <small>{health?.module || "人事考勤 API"}</small>
        </article>
        <article className="metric">
          <span>数据库</span>
          <strong>{health?.database === "up" ? "已连接" : "检查中"}</strong>
          <small>PostgreSQL 业务数据库</small>
        </article>
        <article className="metric">
          <span>自动排班任务</span>
          <strong>{health?.scheduler_enabled ? "已启用" : "未启用"}</strong>
          <small>滚动生成未来 13 个月</small>
        </article>
        <article className="metric">
          <span>飞书自动同步</span>
          <strong>{health?.connector_sync_enabled ? "已启用" : "未启用"}</strong>
          <small>
            每 {health?.connector_sync_interval_hours || 6} 小时拉取人员与班次
          </small>
        </article>
        <article className="metric">
          <span>飞书排班写入</span>
          <strong>
            {health?.feishu_schedule_write_enabled ? "已启用" : "安全关闭"}
          </strong>
          <small>
            {health?.feishu_schedule_write_enabled
              ? "仅开放创建排班，其他写入关闭"
              : "当前只允许查询和提交预演"}
          </small>
        </article>
      </div>

      <article className="card settings-card">
        <div className="card-head">
          <div>
            <p className="eyebrow">RUNTIME & SECURITY</p>
            <h2>运行与安全</h2>
            <p className="settings-description">
              只读展示服务运行配置。JWT 身份、RBAC 权限和数据范围由企业门户统一注入。
            </p>
          </div>
          <span className={`badge ${health?.status === "ok" ? "ok" : "warn"}`}>
            {health?.status === "ok" ? "服务健康" : "状态待确认"}
          </span>
        </div>
        <div className="settings-runtime-grid">
          <div>
            <span>系统版本</span>
            <strong className="mono">{health?.version || "—"}</strong>
          </div>
          <div>
            <span>身份认证</span>
            <strong>企业门户 JWT + 可信身份头</strong>
          </div>
          <div>
            <span>权限模型</span>
            <strong>RBAC + 公司数据范围</strong>
          </div>
          <div>
            <span>审计范围</span>
            <strong>业务动作 + 全部 API 请求</strong>
          </div>
          <div>
            <span>飞书排班写入</span>
            <strong>
              {health?.feishu_schedule_write_enabled
                ? "仅创建排班已启用"
                : "未开放，仅执行预演检查"}
            </strong>
          </div>
          <div>
            <span>外部入口</span>
            <strong>
              <a href="/docs" target="_blank" rel="noreferrer">
                API 文档
              </a>
              <i>·</i>
              <a href="/api/health" target="_blank" rel="noreferrer">
                健康检查
              </a>
            </strong>
          </div>
        </div>
        {healthError && <div className="settings-inline-error">{healthError}</div>}
      </article>

      <article className="card settings-card">
        <div className="card-head">
          <div>
            <p className="eyebrow">APPEARANCE</p>
            <h2>外观 / 主题</h2>
            <p className="settings-description">
              主题设置仅保存在当前浏览器，不改变其他用户的界面。
            </p>
          </div>
          <span className="badge ok">本地生效</span>
        </div>
        <div className="settings-body">
          <div className="settings-row">
            <div className="settings-label">
              <strong>主题模式</strong>
              <small>亮色适合日常办公；暗色适合低光环境和长时间查看。</small>
            </div>
            <div className="theme-segment settings-theme-segment">
              <button
                type="button"
                className={theme === "light" ? "is-active" : ""}
                aria-pressed={theme === "light"}
                onClick={() => changeTheme("light")}
              >
                ☀ 亮色
              </button>
              <button
                type="button"
                className={theme === "dark" ? "is-active" : ""}
                aria-pressed={theme === "dark"}
                onClick={() => changeTheme("dark")}
              >
                ☾ 暗色
              </button>
            </div>
          </div>
        </div>
      </article>

      <article className="card settings-card">
        <div className="card-head">
          <div>
            <p className="eyebrow">STARTUP EXPERIENCE</p>
            <h2>启动动画</h2>
            <p className="settings-description">
              门户身份核验成功后播放；配置保存在服务端，对所有打开本系统的用户生效。
            </p>
          </div>
          <span className="badge">HCC 暖白主题</span>
        </div>
        <div className="settings-body">
          <div className="settings-row">
            <div className="settings-label">
              <strong>启用启动动画</strong>
              <small>关闭后直接进入排班总览，不影响身份核验和业务接口。</small>
            </div>
            <label className="settings-switch">
              <input
                type="checkbox"
                checked={config.enabled}
                disabled={!canManage || loading}
                onChange={(event) =>
                  setConfig((current) => ({
                    ...current,
                    enabled: event.target.checked,
                  }))
                }
              />
              <span />
            </label>
          </div>

          <div className="settings-row">
            <div className="settings-label">
              <strong>显示模式</strong>
              <small>
                每次会话：每个浏览器会话一次；每次打开：每次打开页面；
                每天一次：同一账号每天只播放一次。
              </small>
            </div>
            <select
              className="select settings-select"
              value={config.mode}
              disabled={!canManage || loading}
              onChange={(event) =>
                setConfig((current) => ({
                  ...current,
                  mode: event.target.value as BootMode,
                }))
              }
            >
              <option value="session">每次会话</option>
              <option value="always">每次打开</option>
              <option value="daily">每天一次</option>
            </select>
          </div>

          <div className="settings-row">
            <div className="settings-label">
              <strong>动画样式</strong>
              <small>
                完整：五幕约 8.4 秒；轻量：三幕约 2.8 秒，节奏更快。
              </small>
            </div>
            <select
              className="select settings-select"
              value={config.style}
              disabled={!canManage || loading}
              onChange={(event) =>
                setConfig((current) => ({
                  ...current,
                  style: event.target.value as BootStyle,
                }))
              }
            >
              <option value="full">完整</option>
              <option value="light">轻量</option>
            </select>
          </div>

          <div className="settings-row">
            <div className="settings-label">
              <strong>允许跳过</strong>
              <small>允许通过右上角按钮、Esc 键或点击画面提前进入系统。</small>
            </div>
            <label className="settings-switch">
              <input
                type="checkbox"
                checked={config.allowSkip}
                disabled={!canManage || loading}
                onChange={(event) =>
                  setConfig((current) => ({
                    ...current,
                    allowSkip: event.target.checked,
                  }))
                }
              />
              <span />
            </label>
          </div>

          <div className="settings-actions">
            <button
              type="button"
              className="btn"
              disabled={!canManage || saving || loading}
              onClick={() => persist(false)}
            >
              {saving ? "保存中…" : "保存设置"}
            </button>
            <button
              type="button"
              className="btn-secondary"
              disabled={!canManage || saving || loading}
              onClick={() => persist(true)}
            >
              保存并预览
            </button>
            {status && (
              <span className={`settings-status ${statusTone}`}>{status}</span>
            )}
          </div>
        </div>
      </article>
    </div>
  );
}
