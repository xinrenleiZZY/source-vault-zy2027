"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import type {
  ProductConfigResponse,
  ProductModuleConfig,
} from "@/lib/product-api";
import {
  getProductConfig,
  updateProductConfig,
} from "@/lib/product-api";

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "请求失败，请稍后重试";
}

export default function ProductConfigPage() {
  const [source, setSource] = useState<ProductConfigResponse | null>(null);
  const [draft, setDraft] = useState<ProductModuleConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [isError, setIsError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getProductConfig()
      .then((result) => {
        if (cancelled) return;
        setSource(result);
        setDraft(result.config);
      })
      .catch((error) => {
        if (cancelled) return;
        setMessage(errorText(error));
        setIsError(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const dirty = useMemo(
    () => Boolean(source && draft && JSON.stringify(source.config) !== JSON.stringify(draft)),
    [draft, source],
  );

  function updateDraft<K extends keyof ProductModuleConfig>(
    key: K,
    value: ProductModuleConfig[K],
  ) {
    setDraft((current) => current ? { ...current, [key]: value } : current);
    setMessage("");
    setIsError(false);
  }

  async function save() {
    if (!draft || saving) return;
    setSaving(true);
    setMessage("");
    setIsError(false);
    try {
      const result = await updateProductConfig(draft);
      setSource(result);
      setDraft(result.config);
      setMessage(result.message || "配置已保存");
    } catch (error) {
      setMessage(errorText(error));
      setIsError(true);
    } finally {
      setSaving(false);
    }
  }

  function restoreDefaults() {
    if (!source || !dirty) {
      if (source) setDraft(source.defaults);
      return;
    }
    if (window.confirm("恢复默认值会覆盖当前未保存的修改，确定继续吗？")) {
      setDraft(source.defaults);
    }
  }

  const selectStyle = {
    color: "var(--text-primary)",
    backgroundColor: "var(--bg-secondary)",
    border: "1px solid var(--border-color)",
  };

  if (loading) {
    return (
      <div className="text-center py-12" style={{ color: "var(--text-secondary)" }}>
        正在读取配置...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-sm mb-1" style={{ color: "var(--text-tertiary)" }}>
            <Link href="/product" className="hover:underline">产品部设计跟进提醒</Link>
            <span>/</span>
            <span>配置中心</span>
          </div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            ⚙️ 配置中心
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            配置默认机器人及设计跟进表对应的 Wiki 节点，保存后下一次任务立即使用。
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={restoreDefaults}
            disabled={!source || saving}
            className="px-3 py-2 rounded-lg text-sm disabled:opacity-40"
            style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}
          >
            恢复默认值
          </button>
          <button
            onClick={save}
            disabled={!dirty || saving}
            className="px-4 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-40"
            style={{ backgroundColor: "var(--accent-blue)" }}
          >
            {saving ? "保存中..." : "保存配置"}
          </button>
        </div>
      </div>

      {message && (
        <div
          className="rounded-lg px-4 py-3 text-sm"
          style={{
            color: isError ? "var(--accent-red)" : "var(--accent-green)",
            backgroundColor: isError ? "rgba(248,81,73,0.12)" : "rgba(63,185,80,0.12)",
          }}
        >
          {message}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="jxspace-card">
          <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>配置状态</p>
          <p
            className="text-lg font-semibold mt-2"
            style={{ color: dirty ? "var(--accent-orange)" : "var(--accent-green)" }}
          >
            {dirty ? "有未保存修改" : "已同步"}
          </p>
        </div>
        <div className="jxspace-card">
          <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>可用机器人</p>
          <p className="text-2xl font-semibold mt-1" style={{ color: "var(--text-primary)" }}>
            {source?.bots.length || 0}
          </p>
        </div>
        <div className="jxspace-card">
          <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>最后保存</p>
          <p className="text-sm font-medium mt-2" style={{ color: "var(--text-secondary)" }}>
            {source?.updated_at?.replace("T", " ").slice(0, 19) || "尚未在页面保存"}
          </p>
        </div>
      </div>

      <div className="jxspace-card space-y-6">
        <div>
          <label className="block text-sm font-semibold mb-1" style={{ color: "var(--text-primary)" }}>
            设计跟进默认机器人
          </label>
          <p className="text-xs mb-3 leading-5" style={{ color: "var(--text-tertiary)" }}>
            用于读取设计跟进表、发送逐人提醒和异常清单。群聊管理中的单独绑定仍可覆盖群汇总发送机器人。
          </p>
          <select
            value={draft?.design_followup_bot_app_id || ""}
            onChange={(event) => updateDraft("design_followup_bot_app_id", event.target.value)}
            className="w-full max-w-xl px-3 py-2.5 rounded-lg text-sm outline-none"
            style={selectStyle}
          >
            {source?.bots.map((bot) => (
              <option key={bot.app_id} value={bot.app_id}>
                {bot.name}（{bot.app_id}）{bot.configured ? "" : " · 未配置密钥"}
              </option>
            ))}
          </select>
        </div>

        <div className="pt-5" style={{ borderTop: "1px solid var(--border-color)" }}>
          <label className="block text-sm font-semibold mb-1" style={{ color: "var(--text-primary)" }}>
            设计确认默认机器人
          </label>
          <p className="text-xs mb-3 leading-5" style={{ color: "var(--text-tertiary)" }}>
            当确认群没有绑定机器人时使用。群聊管理中存在绑定时，仍优先使用该群绑定的机器人。
          </p>
          <select
            value={draft?.design_check_bot_app_id || ""}
            onChange={(event) => updateDraft("design_check_bot_app_id", event.target.value)}
            className="w-full max-w-xl px-3 py-2.5 rounded-lg text-sm outline-none"
            style={selectStyle}
          >
            {source?.bots.map((bot) => (
              <option key={bot.app_id} value={bot.app_id}>
                {bot.name}（{bot.app_id}）{bot.configured ? "" : " · 未配置密钥"}
              </option>
            ))}
          </select>
        </div>

        <div className="pt-5" style={{ borderTop: "1px solid var(--border-color)" }}>
          <label className="block text-sm font-semibold mb-1" style={{ color: "var(--text-primary)" }}>
            Wiki 节点 Token
          </label>
          <p className="text-xs mb-3 leading-5" style={{ color: "var(--text-tertiary)" }}>
            设计跟进表的数据读取、数据预览和异常任务检查都会使用此 Token。修改后不需要重启服务。
          </p>
          <input
            type="text"
            value={draft?.wiki_node_token || ""}
            onChange={(event) => updateDraft("wiki_node_token", event.target.value.trim())}
            className="w-full max-w-xl px-3 py-2.5 rounded-lg text-sm font-mono outline-none"
            style={selectStyle}
            placeholder="Wiki 节点 Token"
            spellCheck={false}
          />
          <p className="text-xs mt-2 font-mono" style={{ color: "var(--text-tertiary)" }}>
            当前值：{source?.config.wiki_node_token || "-"}
          </p>
        </div>
      </div>

      <div
        className="rounded-lg px-4 py-3 text-sm leading-6"
        style={{ color: "var(--accent-orange)", backgroundColor: "rgba(210,153,34,0.12)" }}
      >
        注意：设计确认的按钮回复由独立的飞书长连接监听服务接收。若把确认群切换到另一个机器人，
        还需要同步调整监听服务的应用和群范围，否则回复可能无法回写。
      </div>
    </div>
  );
}
