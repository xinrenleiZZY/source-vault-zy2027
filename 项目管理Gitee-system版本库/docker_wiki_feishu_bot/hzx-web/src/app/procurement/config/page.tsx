"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

interface BotOption {
  app_id: string;
  name: string;
  open_id: string;
}

interface MonitorConfig {
  bot_app_id: string;
  bot_user_id: string;
  clpm_user_id: string;
  receiver_is_sender: boolean;
  wiki_node_token: string;
  headers: string[];
  allowed_chat_ids: string[];
  bot_options: BotOption[];
}

const DEFAULT_BOTS: BotOption[] = [
  {
    app_id: "cli_aa63224f03381d0f",
    name: "定时任务触发(新)",
    open_id: "ou_2b85c964e6689224c2c4973d758a8ab7",
  },
  {
    app_id: "cli_aab7b0e63078dbe8",
    name: "定时任务触发",
    open_id: "ou_e74a526ec3d8eca74236a24b1b5ef396",
  },
];

const EMPTY: MonitorConfig = {
  bot_app_id: DEFAULT_BOTS[0].app_id,
  bot_user_id: "",
  clpm_user_id: "",
  receiver_is_sender: false,
  wiki_node_token: "",
  headers: [],
  allowed_chat_ids: [],
  bot_options: DEFAULT_BOTS,
};

/** 一行一项转数组（忽略空行） */
function parseLines(text: string): string[] {
  return text
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l.length > 0);
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div
      className="rounded-xl p-6"
      style={{
        backgroundColor: "var(--card-bg)",
        border: "1px solid var(--border-color)",
        boxShadow: "var(--card-shadow)",
      }}
    >
      <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
        {title}
      </h2>
      <div className="space-y-4">{children}</div>
    </div>
  );
}

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <label className="block text-sm mb-1" style={{ color: "var(--text-secondary)" }}>
        {label}
      </label>
      {children}
      {hint && (
        <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
          {hint}
        </p>
      )}
    </div>
  );
}

const inputStyle: React.CSSProperties = {
  backgroundColor: "var(--bg-secondary)",
  border: "1px solid var(--border-color)",
  color: "var(--text-primary)",
};

export default function ProcurementConfigPage() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [cfg, setCfg] = useState<MonitorConfig>(EMPTY);
  // 列表字段的文本态（一行一项）
  const [headersText, setHeadersText] = useState("");
  const [chatsText, setChatsText] = useState("");

  useEffect(() => {
    fetch("/api/settings/monitor")
      .then((r) => r.json())
      .then((data: Partial<MonitorConfig>) => {
        const next: MonitorConfig = {
          bot_app_id: data.bot_app_id || DEFAULT_BOTS[0].app_id,
          bot_user_id: data.bot_user_id || "",
          clpm_user_id: data.clpm_user_id || "",
          receiver_is_sender: !!data.receiver_is_sender,
          wiki_node_token: data.wiki_node_token || "",
          headers: data.headers || [],
          allowed_chat_ids: data.allowed_chat_ids || [],
          bot_options:
            data.bot_options && data.bot_options.length > 0
              ? data.bot_options
              : DEFAULT_BOTS,
        };
        setCfg(next);
        setHeadersText(next.headers.join("\n"));
        setChatsText(next.allowed_chat_ids.join("\n"));
      })
      .catch(() => setMessage("加载配置失败"))
      .finally(() => setLoading(false));
  }, []);

  const save = useCallback(async () => {
    setSaving(true);
    setMessage("");
    try {
      const res = await fetch("/api/settings/monitor", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          bot_app_id: cfg.bot_app_id,
          bot_user_id: cfg.bot_user_id,
          clpm_user_id: cfg.clpm_user_id,
          receiver_is_sender: cfg.receiver_is_sender,
          wiki_node_token: cfg.wiki_node_token,
          headers: parseLines(headersText),
          allowed_chat_ids: parseLines(chatsText),
        }),
      });
      const data = await res.json();
      if (res.ok) {
        setMessage("采购部配置已保存，重启监控服务后生效");
      } else {
        setMessage(data.message || "保存失败");
      }
    } catch {
      setMessage("网络错误");
    } finally {
      setSaving(false);
    }
  }, [cfg, headersText, chatsText]);

  if (loading) {
    return (
      <div className="text-center py-12" style={{ color: "var(--text-secondary)" }}>
        加载中...
      </div>
    );
  }

  const ok = message.includes("已保存");
  const selectedBot = cfg.bot_options.find(
    (bot) => bot.app_id === cfg.bot_app_id,
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
          🏭 采购部配置
        </h1>
        <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
          群监控发送人、Wiki 表格与群白名单设置
        </p>
      </div>

      {message && (
        <div
          className="rounded-lg px-4 py-2 text-sm"
          style={{
            backgroundColor: ok ? "rgba(63,185,80,0.15)" : "rgba(248,81,73,0.15)",
            color: ok ? "var(--accent-green)" : "var(--accent-red)",
          }}
        >
          {message}
        </div>
      )}

      {/* 群监控发送人配置 */}
      <Card title="📡 群监控发送人配置">
        <Field label="机器人" hint="采购品名监听和文件发送使用所选飞书应用">
          <select
            value={cfg.bot_app_id}
            onChange={(e) => {
              const appId = e.target.value;
              const bot = cfg.bot_options.find((item) => item.app_id === appId);
              setCfg({
                ...cfg,
                bot_app_id: appId,
                bot_user_id: bot?.open_id || "",
              });
            }}
            className="w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors focus:ring-2"
            style={inputStyle}
          >
            {cfg.bot_options.map((bot) => (
              <option key={bot.app_id} value={bot.app_id}>
                {bot.name} · {bot.app_id}
              </option>
            ))}
          </select>
        </Field>
        <Field label="机器人 open_id" hint="选择机器人后自动关联，用于识别 @机器人 消息">
          <input
            type="text"
            value={cfg.bot_user_id || selectedBot?.open_id || ""}
            readOnly
            className="w-full px-3 py-2 rounded-lg text-sm outline-none font-mono text-xs"
            style={inputStyle}
          />
        </Field>
        <Field
          label="接收人 open_id (CLPM_USER_ID)"
          hint="群监控处理完成后，将 xlsx 文件私聊发送给此用户（open_id）；留空则不发送文件"
        >
          <input
            type="text"
            value={cfg.clpm_user_id}
            onChange={(e) => setCfg({ ...cfg, clpm_user_id: e.target.value })}
            className="w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors focus:ring-2 font-mono text-xs"
            style={inputStyle}
            placeholder="空则不发送文件"
          />
        </Field>
        <div className="flex items-start gap-2 pt-1">
          <input
            id="receiver_is_sender"
            type="checkbox"
            checked={cfg.receiver_is_sender}
            onChange={(e) => setCfg({ ...cfg, receiver_is_sender: e.target.checked })}
            className="mt-0.5 w-4 h-4 cursor-pointer"
            style={{ accentColor: "var(--accent-green)" }}
          />
          <label
            htmlFor="receiver_is_sender"
            className="text-sm cursor-pointer select-none"
            style={{ color: "var(--text-secondary)" }}
          >
            接收人为任务发起人
            <span className="block text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              勾选后，接收人改为发送「记录品名：」消息的人（任务发起人），处理完成后将 xlsx 私发给该发起人；此时上方「接收人 open_id」不生效
            </span>
          </label>
        </div>
      </Card>

      {/* 采购业务配置 */}
      <Card title="📄 采购业务配置">
        <Field
          label="Wiki 节点 Token (WIKI_NODE_TOKEN)"
          hint="云文档 Wiki 节点 node_token，群消息写入的目标表格"
        >
          <input
            type="text"
            value={cfg.wiki_node_token}
            onChange={(e) => setCfg({ ...cfg, wiki_node_token: e.target.value })}
            className="w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors focus:ring-2 font-mono text-xs"
            style={inputStyle}
            placeholder="BV54workDiC1ivkoUCXcTj1Jnkd"
          />
        </Field>
        <Field label="表头 (HEADERS)" hint="一行一项，顺序即表格列顺序，带 * 表示必填">
          <textarea
            value={headersText}
            onChange={(e) => setHeadersText(e.target.value)}
            rows={4}
            className="w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors focus:ring-2 font-mono text-xs resize-y"
            style={inputStyle}
            placeholder={"*SKU\n品名\n产品类型\n单位加工费"}
          />
        </Field>
        <Field
          label="群白名单 (ALLOWED_CHAT_IDS)"
          hint="一行一个 chat_id，仅处理白名单内群的消息"
        >
          <textarea
            value={chatsText}
            onChange={(e) => setChatsText(e.target.value)}
            rows={4}
            className="w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors focus:ring-2 font-mono text-xs resize-y"
            style={inputStyle}
            placeholder={"oc_f57489fe7119d84bcb45567432bb8ae7\noc_3a541bc4d7dad80f7834195eb4c7b19d"}
          />
        </Field>
      </Card>

      <div className="flex items-center gap-3">
        <button
          onClick={save}
          disabled={saving}
          className="px-4 py-2 rounded-lg text-sm font-medium text-white transition-opacity disabled:opacity-50"
          style={{ backgroundColor: "var(--accent-green)" }}
        >
          {saving ? "保存中..." : "保存配置"}
        </button>
        <Link
          href="/monitor"
          className="text-sm underline"
          style={{ color: "var(--text-secondary)" }}
        >
          前往群监控面板重启服务
        </Link>
      </div>
    </div>
  );
}
