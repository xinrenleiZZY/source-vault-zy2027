"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

interface Settings {
  theme?: string;
  err_report?: boolean;
  err_email?: string;
  [key: string]: unknown;
}

export default function SettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errEmail, setErrEmail] = useState("");
  const [errReport, setErrReport] = useState(false);
  const [message, setMessage] = useState("");
  const [restarting, setRestarting] = useState(false);
  const [restartMsg, setRestartMsg] = useState("");

  useEffect(() => {
    fetch("/api/settings")
      .then((r) => r.json())
      .then((data: Settings) => {
        setSettings(data);
        setErrEmail(data.err_email || "");
        setErrReport(data.err_report || false);
      })
      .catch(() => setMessage("加载设置失败"))
      .finally(() => setLoading(false));
  }, []);

  const saveSettings = useCallback(async () => {
    setSaving(true);
    setMessage("");
    try {
      const res = await fetch("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ err_email: errEmail, err_report: errReport }),
      });
      if (res.ok) {
        setMessage("设置已保存");
        setTimeout(() => setMessage(""), 3000);
      } else {
        setMessage("保存失败");
      }
    } catch {
      setMessage("网络错误");
    } finally {
      setSaving(false);
    }
  }, [errEmail, errReport]);

  const restartSystem = useCallback(async () => {
    if (!window.confirm(
      "确定要重启所有应用服务吗？\n\n将重启：群监控 / Web 前端 / API 后端（不含数据库）\n服务将在数秒内重启，期间页面会短暂无法访问。"
    )) {
      return;
    }
    setRestarting(true);
    setRestartMsg("");
    try {
      const res = await fetch("/api/system/restart", { method: "POST" });
      const data = await res.json();
      setRestartMsg(data.message || (res.ok ? "重启指令已发送" : "重启失败"));
    } catch {
      setRestartMsg("重启指令已发送，服务正在重启，请稍候刷新页面");
    } finally {
      setRestarting(false);
    }
  }, []);

  if (loading) {
    return (
      <div className="text-center py-12" style={{ color: "var(--text-secondary)" }}>
        加载中...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
          ⚙️ 设置
        </h1>
        <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
          系统配置管理
        </p>
      </div>

      {message && (
        <div
          className="rounded-lg px-4 py-2 text-sm"
          style={{
            backgroundColor: message.includes("成功")
              ? "rgba(63,185,80,0.15)"
              : "rgba(248,81,73,0.15)",
            color: message.includes("成功")
              ? "var(--accent-green)"
              : "var(--accent-red)",
          }}
        >
          {message}
        </div>
      )}

      {/* 部门配置入口 */}
      <div
        className="rounded-xl p-6"
        style={{
          backgroundColor: "var(--card-bg)",
          border: "1px solid var(--border-color)",
          boxShadow: "var(--card-shadow)",
        }}
      >
        <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
          🏢 部门配置
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { href: "/procurement/config", label: "采购部配置", icon: "🏭", desc: "群监控与采购业务设置" },
            { href: "/product/config", label: "产品部配置", icon: "📦", desc: "默认机器人与 Wiki 节点" },
            { href: "/product/schedules", label: "运营部配置", icon: "⚙️", desc: "定时任务规则" },
            { href: "/hr", label: "人事部配置", icon: "👥", desc: "功能开发中" },
            { href: "/development", label: "开发部任务", icon: "🧾", desc: "问题记录催填与周汇总" },
            { href: "/settings/modules", label: "应用·插件", icon: "🧩", desc: "发现、安装、更新与回滚" },
          ].map((dept) => (
            <Link
              key={dept.href}
              href={dept.href}
              className="rounded-lg p-4 transition-all hover:opacity-80"
              style={{
                backgroundColor: "var(--bg-secondary)",
                border: "1px solid var(--border-color)",
              }}
            >
              <div className="text-2xl mb-2">{dept.icon}</div>
              <div className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                {dept.label}
              </div>
              <div className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                {dept.desc}
              </div>
            </Link>
          ))}
        </div>
      </div>

      {/* Error report settings */}
      <div
        className="rounded-xl p-6"
        style={{
          backgroundColor: "var(--card-bg)",
          border: "1px solid var(--border-color)",
          boxShadow: "var(--card-shadow)",
        }}
      >
        <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
          错误报告
        </h2>
        <div className="space-y-4">
          <label className="flex items-center justify-between">
            <span className="text-sm" style={{ color: "var(--text-secondary)" }}>
              错误时自动发送报告
            </span>
            <button
              onClick={() => setErrReport(!errReport)}
              className={`relative w-10 h-5 rounded-full transition-colors ${
                errReport ? "bg-green-500" : "bg-gray-400"
              }`}
            >
              <span
                className={`absolute top-0.5 left-0.5 w-4 h-4 bg-white rounded-full transition-transform ${
                  errReport ? "translate-x-5" : ""
                }`}
              />
            </button>
          </label>
          <div>
            <label className="block text-sm mb-1" style={{ color: "var(--text-secondary)" }}>
              收件邮箱
            </label>
            <input
              type="email"
              value={errEmail}
              onChange={(e) => setErrEmail(e.target.value)}
              className="w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors focus:ring-2"
              style={{
                backgroundColor: "var(--bg-secondary)",
                border: "1px solid var(--border-color)",
                color: "var(--text-primary)",
              }}
              placeholder="receipt@example.com"
            />
          </div>
          <button
            onClick={saveSettings}
            disabled={saving}
            className="px-4 py-2 rounded-lg text-sm font-medium text-white transition-opacity disabled:opacity-50"
            style={{ backgroundColor: "var(--accent-blue)" }}
          >
            {saving ? "保存中..." : "保存设置"}
          </button>
        </div>
      </div>

      {/* System maintenance */}
      <div
        className="rounded-xl p-6"
        style={{
          backgroundColor: "var(--card-bg)",
          border: "1px solid var(--border-color)",
          boxShadow: "var(--card-shadow)",
        }}
      >
        <h2 className="text-sm font-semibold mb-1" style={{ color: "var(--text-primary)" }}>
          🔄 系统维护
        </h2>
        <p className="text-xs mb-4" style={{ color: "var(--text-tertiary)" }}>
          重启应用服务（群监控 / Web 前端 / API 后端，不含数据库）。用于配置变更后使服务重新加载。
        </p>
        <div className="flex items-center gap-3 flex-wrap">
          <button
            onClick={restartSystem}
            disabled={restarting}
            className="px-4 py-2 rounded-lg text-sm font-medium text-white transition-opacity disabled:opacity-50"
            style={{ backgroundColor: "var(--accent-red)" }}
          >
            {restarting ? "正在发送重启指令..." : "重启 Docker 服务"}
          </button>
          {restartMsg && (
            <span className="text-xs" style={{ color: "var(--accent-green)" }}>
              {restartMsg}
            </span>
          )}
        </div>
      </div>

      {/* App info */}
      <div
        className="rounded-xl p-6"
        style={{
          backgroundColor: "var(--card-bg)",
          border: "1px solid var(--border-color)",
          boxShadow: "var(--card-shadow)",
        }}
      >
        <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
          应用信息
        </h2>
        <dl className="space-y-2 text-sm">
          {[
            ["应用名称", "JXSpace采购管理系统"],
            ["版本", "V4.0.0"],
            ["开发人", "IT-钟"],
            ["联系电话", "18072740843"],
          ].map(([k, v]) => (
            <div key={k} className="flex gap-4">
              <dt className="w-20 shrink-0" style={{ color: "var(--text-secondary)" }}>
                {k}
              </dt>
              <dd style={{ color: "var(--text-primary)" }}>{v}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}
