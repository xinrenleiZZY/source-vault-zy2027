"use client";

import { useState, useEffect } from "react";
import { BotAccount, getBotAccounts } from "@/lib/product-api";

interface GroupChat {
  id: number;
  name: string;
  chat_id: string;
  enabled: boolean;
  mode1: boolean;
  mode2: boolean;
  mode3: boolean;
  mode4: boolean;
  design_check: boolean;
  bot_app_id?: string | null;
}

export default function GroupChatsPage() {
  const [chats, setChats] = useState<GroupChat[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [chatId, setChatId] = useState("");
  const [botAppId, setBotAppId] = useState("");
  const [bots, setBots] = useState<BotAccount[]>([]);
  const [saving, setSaving] = useState(false);

  const fetchChats = async () => {
    try {
      const res = await fetch("/api/product/group-chats");
      const data = await res.json();
      setChats(Array.isArray(data) ? data : []);
    } catch {}
    setLoading(false);
  };

  useEffect(() => {
    fetchChats();
    getBotAccounts().then(items => {
      setBots(items);
      const defaultBot = items.find(item => item.is_default);
      if (defaultBot) setBotAppId(defaultBot.app_id);
    }).catch(() => setBots([]));
  }, []);

  const handleToggle = async (chat: GroupChat, field: "enabled" | "mode1" | "mode2" | "mode3" | "mode4") => {
    const newVal = !chat[field];
    await fetch(`/api/product/group-chats/${chat.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ [field]: newVal }),
    });
    setChats(chats.map(c => c.id === chat.id ? { ...c, [field]: newVal } : c));
  };

  const handleDelete = async (id: number) => {
    if (!confirm("确定删除此群聊？")) return;
    await fetch(`/api/product/group-chats/${id}`, { method: "DELETE" });
    setChats(chats.filter(c => c.id !== id));
  };

  const handleDesignCheck = async (chat: GroupChat) => {
    if (chat.design_check) return;
    const res = await fetch(`/api/product/group-chats/${chat.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ design_check: true }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      alert(data.detail || "设计确认群设置失败");
      return;
    }
    await fetchChats();
  };

  const handleBotChange = async (chat: GroupChat, nextBotAppId: string) => {
    const res = await fetch(`/api/product/group-chats/${chat.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ bot_app_id: nextBotAppId || null }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      alert(data.detail || "机器人绑定失败");
      return;
    }
    setChats(current => current.map(item =>
      item.id === chat.id ? { ...item, bot_app_id: nextBotAppId || null } : item
    ));
  };

  const handleAdd = async () => {
    if (!name.trim() || !chatId.trim()) return alert("请填写群名称和群ID");
    setSaving(true);
    try {
      const res = await fetch("/api/product/group-chats", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          chat_id: chatId.trim(),
          bot_app_id: botAppId || null,
        }),
      });
      if (res.ok) {
        await fetchChats();
        setShowForm(false);
        setName("");
        setChatId("");
        const defaultBot = bots.find(item => item.is_default);
        setBotAppId(defaultBot?.app_id || "");
      } else {
        const d = await res.json();
        alert(d.detail || "创建失败");
      }
    } catch {}
    setSaving(false);
  };

  const modes = [
    { key: "mode1" as const, label: "模式1", desc: "明天截止" },
    { key: "mode2" as const, label: "模式2", desc: "今天截止" },
    { key: "mode3" as const, label: "模式3", desc: "初稿为空" },
    { key: "mode4" as const, label: "模式4", desc: "原因为空" },
  ];

  if (loading) return <div className="text-center py-12" style={{ color: "var(--text-secondary)" }}>加载中...</div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>💬 群聊管理</h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            管理设计跟进提醒群聊；设计确认只能勾选一个群
          </p>
        </div>
      </div>

      {!showForm && (
        <button onClick={() => setShowForm(true)}
          className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium text-white bg-green-500 hover:opacity-90 transition-opacity">
          ➕ 新增群聊
        </button>
      )}

      {showForm && (
        <div className="jxspace-card">
          <h3 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>新增群聊</h3>
          <div className="flex flex-wrap items-end gap-4">
            <div>
              <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>群名称</label>
              <input type="text" value={name} onChange={e => setName(e.target.value)}
                className="w-40 px-3 py-2 rounded-lg text-sm outline-none"
                style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
                placeholder="如：测试群" />
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>群 chat_id</label>
              <input type="text" value={chatId} onChange={e => setChatId(e.target.value)}
                className="w-56 px-3 py-2 rounded-lg text-sm outline-none font-mono"
                style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
                placeholder="oc_xxx" />
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>发送机器人</label>
              <select value={botAppId} onChange={e => setBotAppId(e.target.value)}
                className="w-56 px-3 py-2 rounded-lg text-sm outline-none"
                style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}>
                <option value="">默认机器人</option>
                {bots.map(bot => (
                  <option key={bot.app_id} value={bot.app_id}>{bot.name}（{bot.app_id}）</option>
                ))}
              </select>
            </div>
            <div className="flex gap-2">
              <button onClick={handleAdd} disabled={saving}
                className="px-4 py-2 rounded-lg text-sm font-medium text-white bg-blue-500 hover:opacity-90 disabled:opacity-50">
                {saving ? "保存中..." : "保存"}
              </button>
              <button onClick={() => setShowForm(false)}
                className="px-4 py-2 rounded-lg text-sm font-medium"
                style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}>
                取消
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="jxspace-card">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>群名称</th>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>chat_id</th>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>发送机器人</th>
                <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>启用</th>
                {modes.map(m => (
                  <th key={m.key} className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>
                    <span className="text-xs">{m.label}</span>
                  </th>
                ))}
                <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>设计确认</th>
                <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {chats.length === 0 ? (
                  <tr><td colSpan={10} className="text-center py-8" style={{ color: "var(--text-tertiary)" }}>暂无群聊，点击上方按钮添加</td></tr>
              ) : (
                chats.map(chat => (
                  <tr key={chat.id} className="border-t transition-colors hover:bg-[var(--hover-bg)]" style={{ borderColor: "var(--border-color)" }}>
                    <td className="px-4 py-3 font-medium" style={{ color: "var(--text-primary)" }}>{chat.name}</td>
                    <td className="px-4 py-3 text-xs font-mono" style={{ color: "var(--text-secondary)" }}>{chat.chat_id}</td>
                    <td className="px-4 py-3">
                      <select value={chat.bot_app_id || ""}
                        onChange={e => handleBotChange(chat, e.target.value)}
                        className="w-44 px-2 py-1.5 rounded text-xs outline-none"
                        style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}>
                        <option value="">默认机器人</option>
                        {bots.map(bot => (
                          <option key={bot.app_id} value={bot.app_id}>{bot.name}</option>
                        ))}
                      </select>
                      <div className="text-[10px] font-mono mt-1" style={{ color: "var(--text-tertiary)" }}>
                        {chat.bot_app_id || bots.find(bot => bot.is_default)?.app_id || ""}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-center">
                      <button onClick={() => handleToggle(chat, "enabled")}
                        className="text-xs px-2 py-1 rounded"
                        style={{ color: chat.enabled ? "var(--accent-green)" : "var(--text-tertiary)", backgroundColor: chat.enabled ? "rgba(63,185,80,0.15)" : "var(--bg-tertiary)" }}>
                        {chat.enabled ? "✅" : "❌"}
                      </button>
                    </td>
                    {modes.map(m => (
                      <td key={m.key} className="px-4 py-3 text-center">
                        <button onClick={() => handleToggle(chat, m.key)} disabled={!chat.enabled}
                          className="text-xs px-2 py-1 rounded"
                          style={{ color: chat[m.key] && chat.enabled ? "var(--accent-green)" : "var(--text-tertiary)", backgroundColor: chat[m.key] && chat.enabled ? "rgba(63,185,80,0.15)" : "var(--bg-tertiary)", opacity: chat.enabled ? 1 : 0.5 }}>
                          {chat[m.key] && chat.enabled ? "✔" : "—"}
                        </button>
                      </td>
                    ))}
                    <td className="px-4 py-3 text-center">
                      <button
                        onClick={() => handleDesignCheck(chat)}
                        title="设计确认全系统只能选择一个群"
                        className="text-xs px-2 py-1 rounded"
                        style={{
                          color: chat.design_check ? "var(--accent-green)" : "var(--text-tertiary)",
                          backgroundColor: chat.design_check ? "rgba(63,185,80,0.15)" : "var(--bg-tertiary)",
                        }}
                      >
                        {chat.design_check ? "✔" : "—"}
                      </button>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button onClick={() => handleDelete(chat.id)}
                        className="text-xs px-2 py-1 rounded hover:bg-red-100"
                        style={{ color: "var(--accent-red)" }}>删除</button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
