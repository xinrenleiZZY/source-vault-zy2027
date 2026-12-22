"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import type { KfwConfig } from "@/lib/kfw-api";
import { getKfwConfig, restartKfwService, updateKfwConfig } from "@/lib/kfw-api";

const KEY_PATTERN = /^[A-Za-z_][A-Za-z0-9_]*$/;
const SECRET_PATTERN = /(SECRET|TOKEN|PASSWORD|PRIVATE_KEY|API_KEY)/;

function errorText(exc: unknown): string {
  return exc instanceof Error ? exc.message : "请求失败";
}

export default function ConfigClient() {
  const [config, setConfig] = useState<KfwConfig | null>(null);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const [message, setMessage] = useState("");
  const [isError, setIsError] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setMessage("");
    setIsError(false);
    try {
      const response = await getKfwConfig();
      setConfig(response.data);
      setDraft(response.data.content);
    } catch (exc) {
      setMessage(errorText(exc));
      setIsError(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const variables = useMemo(() => {
    return draft.split(/\r?\n/).flatMap((line, index) => {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#") || !trimmed.includes("=")) return [];
      const key = trimmed.slice(0, trimmed.indexOf("=")).trim();
      if (!KEY_PATTERN.test(key)) return [];
      return [{
        key,
        line: index + 1,
        isSecret: SECRET_PATTERN.test(key.toUpperCase()),
      }];
    });
  }, [draft]);

  const secretCount = variables.filter((item) => item.isSecret).length;
  const dirty = Boolean(config && draft !== config.content);

  const refresh = useCallback(() => {
    if (dirty && !window.confirm("刷新会丢弃当前未保存的修改，确定继续吗？")) return;
    void load();
  }, [dirty, load]);

  const save = useCallback(async () => {
    if (!config || saving) return;
    setSaving(true);
    setMessage("");
    setIsError(false);
    try {
      const response = await updateKfwConfig(draft, config.revision);
      setConfig(response.data);
      setDraft(response.data.content);
      setMessage(response.message || "配置已保存");
    } catch (exc) {
      setMessage(errorText(exc));
      setIsError(true);
    } finally {
      setSaving(false);
    }
  }, [config, draft, saving]);

  const restartService = useCallback(async () => {
    if (dirty) {
      setMessage("请先保存当前配置，再重启 kfw-service。");
      setIsError(true);
      return;
    }
    if (!window.confirm(
      "确定要重启 kfw-service 吗？\n\n重启通常需要数秒，正在执行的开发部任务会中断。",
    )) {
      return;
    }

    setRestarting(true);
    setMessage("正在发送重启指令...");
    setIsError(false);
    try {
      const response = await restartKfwService();
      setMessage(response.message || "重启指令已发送，正在等待服务恢复...");

      await new Promise((resolve) => window.setTimeout(resolve, 2000));
      let recovered = false;
      for (let attempt = 0; attempt < 30; attempt += 1) {
        try {
          const latest = await getKfwConfig();
          setConfig(latest.data);
          setDraft(latest.data.content);
          recovered = true;
          break;
        } catch {
          await new Promise((resolve) => window.setTimeout(resolve, 1000));
        }
      }
      if (recovered) {
        setMessage("kfw-service 已重启并恢复，配置已重新读取。");
        setIsError(false);
      } else {
        setMessage("重启指令已发送，但 30 秒内未检测到服务恢复，请查看容器日志。");
        setIsError(true);
      }
    } catch (exc) {
      setMessage(errorText(exc));
      setIsError(true);
    } finally {
      setRestarting(false);
    }
  }, [dirty]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-sm mb-1" style={{ color: "var(--text-tertiary)" }}>
            <Link href="/development" className="hover:underline">开发部日常问题记录</Link>
            <span>/</span>
            <span>配置中心</span>
          </div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            ⚙️ 配置中心
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            在页面上编辑完整 `.env`，保存后下一次任务立即使用新配置。
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/development" className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
            ← 返回任务面板
          </Link>
          <button onClick={refresh} disabled={loading || saving}
            className="px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
            style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
            {loading ? "加载中" : "重新读取"}
          </button>
          <button onClick={save} disabled={!dirty || loading || saving}
            className="px-4 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-40"
            style={{ backgroundColor: "var(--accent-blue)" }}>
            {saving ? "保存中..." : "保存配置"}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="jxspace-card">
          <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>配置项</p>
          <p className="text-2xl font-bold mt-1" style={{ color: "var(--text-primary)" }}>{variables.length}</p>
        </div>
        <div className="jxspace-card">
          <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>敏感参数</p>
          <p className="text-2xl font-bold mt-1" style={{ color: secretCount ? "var(--accent-orange)" : "var(--text-primary)" }}>
            {secretCount}
          </p>
        </div>
        <div className="jxspace-card">
          <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>保存状态</p>
          <p className="text-lg font-semibold mt-1"
            style={{ color: dirty ? "var(--accent-orange)" : "var(--accent-green)" }}>
            {dirty ? "有未保存修改" : "已同步"}
          </p>
        </div>
        <div className="jxspace-card">
          <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>最后修改</p>
          <p className="text-sm font-medium mt-2" style={{ color: "var(--text-secondary)" }}>
            {config?.updated_at || "-"}
          </p>
        </div>
      </div>

      <div className="rounded-lg px-4 py-3 text-sm leading-6"
        style={{ color: "var(--accent-orange)", backgroundColor: "rgba(210,153,34,0.12)" }}>
        此页面包含飞书密钥等敏感信息，仅限内部使用。修改 `KFW_*` 服务级参数后仍需重启 `kfw-service`；
        `FEISHU_*`、`RUN_*`、`HTTP_*` 等业务参数会在下一次任务运行时生效。
      </div>

      <div className="jxspace-card">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              🔄 服务维护
            </h2>
            <p className="text-xs mt-1 leading-5" style={{ color: "var(--text-tertiary)" }}>
              保存 `KFW_*` 参数后，可一键重启 `kfw-service` 容器并使用新配置。
              前端和主系统接口不会重启。
            </p>
          </div>
          <button onClick={restartService} disabled={restarting || loading || saving || dirty}
            className="px-4 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-40"
            style={{ backgroundColor: "var(--accent-red)" }}>
            {restarting ? "重启并检测中..." : "一键重启 kfw-service"}
          </button>
        </div>
        {dirty && (
          <p className="text-xs mt-3" style={{ color: "var(--accent-orange)" }}>
            当前有未保存修改，请先保存配置；重启按钮已暂时禁用。
          </p>
        )}
      </div>

      {message && (
        <div className="rounded-lg px-4 py-3 text-sm"
          style={{
            color: isError ? "var(--accent-red)" : "var(--accent-green)",
            backgroundColor: isError ? "rgba(248,81,73,0.12)" : "rgba(63,185,80,0.12)",
          }}>
          {message}
        </div>
      )}

      <div className="jxspace-card p-0 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
          style={{ borderBottom: "1px solid var(--border-color)", backgroundColor: "var(--bg-tertiary)" }}>
          <div>
            <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              {config?.file_name || ".env"}
            </p>
            <p className="text-[11px] font-mono mt-1" style={{ color: "var(--text-tertiary)" }}>
              {config?.path || "正在读取配置文件..."}
            </p>
          </div>
          <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>
            {draft.split(/\r?\n/).length} 行 · {draft.length} 字符
          </p>
        </div>
        <textarea
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          disabled={loading || saving}
          spellCheck={false}
          autoCapitalize="off"
          autoCorrect="off"
          aria-label="完整 .env 配置"
          className="w-full resize-y p-4 outline-none disabled:opacity-60"
          style={{
            minHeight: "58vh",
            color: "var(--text-primary)",
            backgroundColor: "var(--bg-primary)",
            fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
            fontSize: "13px",
            lineHeight: "1.65",
            tabSize: 2,
          }}
        />
      </div>

      <div className="jxspace-card">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>当前变量清单</h2>
          {config?.restart_required && config.restart_required.length > 0 && (
            <p className="text-xs" style={{ color: "var(--accent-orange)" }}>
              需重启服务生效：{config.restart_required.join("、")}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2 mt-3">
          {variables.map((item) => (
            <span key={`${item.line}-${item.key}`}
              className="px-2.5 py-1 rounded-md text-xs font-mono"
              title={`第 ${item.line} 行`}
              style={{
                color: item.isSecret ? "var(--accent-orange)" : "var(--text-secondary)",
                backgroundColor: "var(--bg-tertiary)",
                border: "1px solid var(--border-color)",
              }}>
              {item.isSecret ? "🔑 " : ""}{item.key}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
