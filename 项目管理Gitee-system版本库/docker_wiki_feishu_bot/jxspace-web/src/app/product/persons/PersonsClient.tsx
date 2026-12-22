"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import {
  BotAccount,
  DesignPerson,
  PersonSetting,
  deletePerson,
  getBotAccounts,
  getDesignPersons,
  getPersons,
  updateDesignPerson,
  updatePerson,
} from "@/lib/product-api";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "";
const POLL_INTERVAL = 10_000; // 自动刷新间隔：10 秒

function normalizePersonName(name: string): string {
  return name
    .replace(/^开发设计[A-B]班-/, "")
    .replace(/^设计[A-B]班-/, "")
    .replace(/^开发助理[A-B]班-/, "")
    .replace(/^开发[A-B]班-/, "")
    .replace(/^开发-/, "");
}

interface Props {
  persons: PersonSetting[];
}

export default function PersonsClient({ persons: initial }: Props) {
  const [persons, setPersons] = useState(initial);
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [role, setRole] = useState("跟进负责人");
  const [newOpenIds, setNewOpenIds] = useState<Record<string, string>>({});
  const [bots, setBots] = useState<BotAccount[]>([]);
  const [designPersons, setDesignPersons] = useState<DesignPerson[]>([]);
  const [identityPerson, setIdentityPerson] = useState<PersonSetting | null>(null);
  const [identityDraft, setIdentityDraft] = useState<Record<string, string>>({});
  const [identitySaving, setIdentitySaving] = useState(false);
  const [saving, setSaving] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importMsg, setImportMsg] = useState<string | null>(null);
  // 行级操作状态：id -> "adding" | "deleting" | "saving"
  const [pending, setPending] = useState<Record<number, string>>({});
  // 自动刷新提示：显示剩余秒数
  const [pollHint, setPollHint] = useState<string>("");
  const [refreshing, setRefreshing] = useState(false);
  const personsRef = useRef(persons);
  personsRef.current = persons;

  useEffect(() => {
    getBotAccounts().then(setBots).catch(() => setBots([]));
    getDesignPersons().then(setDesignPersons).catch(() => setDesignPersons([]));
  }, []);

  const setPendingRow = (id: number, op: string | null) => {
    setPending(prev => {
      const next = { ...prev };
      if (op) next[id] = op; else delete next[id];
      return next;
    });
  };

  // 静默拉取最新列表（自动刷新 / 完成校准）
  const syncList = useCallback(async (quiet = true) => {
    try {
      const [latest, latestDesignPersons] = await Promise.all([
        getPersons(),
        getDesignPersons(),
      ]);
      // 合并：保留本地仍在操作中的临时行（负 id）
      const localTemp = personsRef.current.filter(p => p.id < 0);
      setPersons([...latest, ...localTemp]);
      setDesignPersons(latestDesignPersons);
      if (!quiet) setImportMsg("✅ 已刷新列表");
    } catch (e: any) {
      if (!quiet) setImportMsg(`❌ 刷新失败: ${e.message}`);
    }
  }, []);

  // 自动轮询：每 10 秒静默刷新 + 倒计时提示
  useEffect(() => {
    let secondsLeft = POLL_INTERVAL / 1000;
    setPollHint(`${secondsLeft} 秒后自动刷新`);
    const tick = setInterval(() => {
      secondsLeft -= 1;
      if (secondsLeft <= 0) {
        setRefreshing(true);
        syncList(true).finally(() => {
          secondsLeft = POLL_INTERVAL / 1000;
          setRefreshing(false);
          setPollHint(`${secondsLeft} 秒后自动刷新`);
        });
      } else {
        setPollHint(`${secondsLeft} 秒后自动刷新`);
      }
    }, 1000);
    return () => clearInterval(tick);
  }, [syncList]);

  const handleToggle = async (person: PersonSetting, field: "enabled" | "mode1" | "mode2" | "mode3" | "mode4") => {
    const oldVal = person[field];
    const newVal = !oldVal;
    // 乐观更新：立即切换，后台异步同步
    setPersons(persons.map(p => p.id === person.id ? { ...p, [field]: newVal } : p));
    setPendingRow(person.id, "saving");
    try {
      await updatePerson(person.id, { [field]: newVal });
    } catch {
      setPersons(persons.map(p => p.id === person.id ? { ...p, [field]: oldVal } : p));
    }
    setPendingRow(person.id, null);
    // 完成校准：与后端对齐
    syncList(true);
  };

  const handleDeletePerson = async (id: number) => {
    if (!confirm("确定删除此人员？")) return;
    const backup = persons;
    setPendingRow(id, "deleting");
    // 短暂延迟让删除动画可见，再移出行
    setTimeout(async () => {
      setPersons(persons.filter(p => p.id !== id));
      try {
        await deletePerson(id);
        setImportMsg("✅ 删除成功");
      } catch {
        setPersons(backup);
        setImportMsg("❌ 删除失败，已恢复");
      }
      setPendingRow(id, null);
      // 完成校准：与后端对齐
      syncList(true);
    }, 250);
  };

  const handleDesignToggle = async (person: DesignPerson) => {
    const nextEnabled = !person.enabled;
    setDesignPersons(current => current.map(item =>
      item.id === person.id ? { ...item, enabled: nextEnabled } : item
    ));
    try {
      await updateDesignPerson(person.id, { enabled: nextEnabled });
      setImportMsg(`✅ ${person.name} 设计确认已${nextEnabled ? "开启" : "关闭"}`);
    } catch {
      setDesignPersons(current => current.map(item =>
        item.id === person.id ? { ...item, enabled: person.enabled } : item
      ));
      setImportMsg("❌ 设计确认开关保存失败");
    }
  };

  const handleImport = async () => {
    setImporting(true);
    setImportMsg(null);
    try {
      const res = await fetch(`${API_BASE}/api/product/reminders/import-from-settings`, { method: "POST" });
      const data = await res.json();
      setImportMsg(`✅ ${data.msg || data.detail || "导入完成"}`);
      // 重新加载
      const { getPersons } = await import("@/lib/product-api");
      const newPersons = await getPersons();
      setPersons(newPersons);
    } catch (e: any) {
      setImportMsg(`❌ 导入失败: ${e.message}`);
    }
    setImporting(false);
  };

  const handleAdd = async () => {
    if (!name.trim()) return alert("请输入姓名");
    setSaving(true);
    const tempId = -Date.now(); // 临时负 id
    const optimistic: PersonSetting = {
      id: tempId, name: name.trim(), role, open_id: "",
      open_ids: newOpenIds,
      enabled: true, mode1: true, mode2: true, mode3: true, mode4: true,
    };
    // 乐观插入：立即显示新行（淡入动画），后台异步创建
    setPersons([...persons, optimistic]);
    setPendingRow(tempId, "adding");
    setShowForm(false);
    setName("");
    setRole("跟进负责人");
    setNewOpenIds({});
    try {
      const { createPerson } = await import("@/lib/product-api");
      const res = await createPerson({
        name: optimistic.name,
        role,
        open_ids: newOpenIds,
        enabled: true,
        mode1: true,
        mode2: true,
        mode3: true,
        mode4: true,
      });
      // 用真实 id 替换临时行
      setPersons(ps => ps.map(p => p.id === tempId ? { ...p, id: res.id } : p));
      setImportMsg("✅ 新增成功");
    } catch {
      setPersons(persons.filter(p => p.id !== tempId));
      setImportMsg("❌ 新增失败，请重试");
    }
    setPendingRow(tempId, null);
    setSaving(false);
    // 完成校准：与后端对齐
    syncList(true);
  };

  const startIdentityEdit = (person: PersonSetting) => {
    setIdentityPerson(person);
    setIdentityDraft({ ...(person.open_ids || {}) });
  };

  const handleIdentitySave = async () => {
    if (!identityPerson) return;
    setIdentitySaving(true);
    try {
      await updatePerson(identityPerson.id, { open_ids: identityDraft });
      setImportMsg(`✅ 已更新 ${identityPerson.name} 的机器人身份`);
      setIdentityPerson(null);
      await syncList(true);
    } catch (error: any) {
      setImportMsg(`❌ 身份保存失败: ${error.message}`);
    } finally {
      setIdentitySaving(false);
    }
  };

  const modes = [
    { key: "mode1" as const, label: "模式1", desc: "明天截止" },
    { key: "mode2" as const, label: "模式2", desc: "今天截止" },
    { key: "mode3" as const, label: "模式3", desc: "初稿为空" },
    { key: "mode4" as const, label: "模式4", desc: "原因为空" },
  ];

  // 按角色分组
  const roleGroups = [...new Set(persons.map(p => p.role))];
  const groups: Record<string, PersonSetting[]> = {};
  for (const r of roleGroups) {
    groups[r] = persons.filter(p => p.role === r);
  }
  const designByName = new Map(
    designPersons.map(person => [normalizePersonName(person.name), person])
  );

  return (
    <div className="space-y-4">
      {/* 操作按钮组 */}
      <div className="flex flex-wrap gap-3">
        {!showForm && (
          <button onClick={() => setShowForm(true)}
            className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium text-white bg-green-500 hover:opacity-90 transition-opacity">
            ➕ 新增人员
          </button>
        )}
        <button onClick={handleImport} disabled={importing}
          className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium transition-opacity"
          style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-tertiary)" }}>
          {importing ? "⏳ 导入中..." : "📥 批量导入"}
        </button>
      </div>
      {/* 自动刷新提示条 */}
      <div className="flex items-center gap-2 text-xs rounded-lg px-3 py-2"
        style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}>
        <span className={refreshing ? "animate-spin inline-block" : ""} style={{ fontSize: "1rem" }}>🔄</span>
        <span>{refreshing ? "正在自动刷新..." : `${pollHint}，请耐心等待`}</span>
        <span className="ml-auto">操作完成后将自动校准</span>
      </div>
      {importMsg && (
        <div className="rounded-lg px-4 py-2 text-sm"
          style={{
            backgroundColor: importMsg.includes("❌") ? "rgba(248,81,73,0.15)" : "rgba(63,185,80,0.15)",
            color: importMsg.includes("❌") ? "var(--accent-red)" : "var(--accent-green)",
          }}>
          {importMsg}
        </div>
      )}

      {/* 新增人员表单 */}
      {showForm && (
        <div className="jxspace-card">
          <h3 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>新增人员</h3>
          <div className="flex flex-wrap items-end gap-4">
            <div>
              <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>姓名</label>
              <input
                type="text" value={name} onChange={e => setName(e.target.value)}
                className="w-40 px-3 py-2 rounded-lg text-sm outline-none"
                style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
                placeholder="输入姓名"
              />
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>角色</label>
              <select
                value={role} onChange={e => setRole(e.target.value)}
                className="w-40 px-3 py-2 rounded-lg text-sm outline-none"
                style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
              >
                <option value="跟进负责人">跟进负责人</option>
                <option value="负责人（开发）">负责人（开发）</option>
              </select>
            </div>
            <div className="w-full">
              <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>
                飞书 open_id（按机器人分别填写）
              </label>
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                {bots.map(bot => (
                  <label key={bot.app_id} className="block">
                    <span className="block text-[11px] mb-1" style={{ color: "var(--text-tertiary)" }}>
                      {bot.name}{bot.is_default ? "（默认）" : ""} · {bot.app_id}
                    </span>
                    <input
                      type="text"
                      value={newOpenIds[bot.app_id] || ""}
                      onChange={e => setNewOpenIds({
                        ...newOpenIds,
                        [bot.app_id]: e.target.value,
                      })}
                      className="w-full px-3 py-2 rounded-lg text-sm outline-none font-mono text-xs"
                      style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
                      placeholder="ou_xxx"
                    />
                  </label>
                ))}
              </div>
              {bots.length === 0 && (
                <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                  未读取到机器人配置，请先在 settings.json 中增加 bot_accounts。
                </p>
              )}
            </div>
            <div className="flex gap-2">
              <button onClick={handleAdd} disabled={saving}
                className="px-4 py-2 rounded-lg text-sm font-medium text-white bg-blue-500 hover:opacity-90 disabled:opacity-50"
              >
                {saving ? "保存中..." : "保存"}
              </button>
              <button onClick={() => setShowForm(false)}
                className="px-4 py-2 rounded-lg text-sm font-medium"
                style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}
              >
                取消
              </button>
            </div>
          </div>
        </div>
      )}

      {identityPerson && (
        <div className="jxspace-card">
          <div className="flex items-center justify-between gap-4 mb-3">
            <div>
              <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                机器人身份 · {identityPerson.name}
              </h3>
              <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                open_id 随飞书应用变化；每个机器人需使用该应用返回的 open_id。
              </p>
            </div>
            <button onClick={() => setIdentityPerson(null)}
              className="text-xs px-3 py-1.5 rounded"
              style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}>
              取消
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {bots.map(bot => (
              <label key={bot.app_id} className="block">
                <span className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>
                  {bot.name}{bot.is_default ? "（默认）" : ""}
                </span>
                <span className="block text-[10px] font-mono mb-1" style={{ color: "var(--text-tertiary)" }}>
                  {bot.app_id}
                </span>
                <input
                  type="text"
                  value={identityDraft[bot.app_id] || ""}
                  onChange={e => setIdentityDraft({
                    ...identityDraft,
                    [bot.app_id]: e.target.value,
                  })}
                  className="w-full px-3 py-2 rounded-lg text-sm outline-none font-mono text-xs"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
                  placeholder="该机器人下未配置"
                />
              </label>
            ))}
          </div>
          <div className="flex justify-end mt-4">
            <button onClick={handleIdentitySave} disabled={identitySaving}
              className="px-4 py-2 rounded-lg text-sm font-medium text-white bg-blue-500 hover:opacity-90 disabled:opacity-50">
              {identitySaving ? "保存中..." : "保存身份"}
            </button>
          </div>
        </div>
      )}

      {/* 人员列表 */}
      {Object.entries(groups).map(([role, items]) => (
        <div key={role} className="jxspace-card">
          <h3 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>
            {role}（{items.length} 人）
          </h3>

          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
                  <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>姓名</th>
                  <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>机器人身份</th>
                  <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>接收提醒</th>
                  <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>
                    <span className="text-xs">设计确认</span>
                    <br /><span className="text-[10px]">参与每日统计</span>
                  </th>
                  {modes.map(m => (
                    <th key={m.key} className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>
                      <span className="text-xs">{m.label}</span>
                      <br /><span className="text-[10px]">{m.desc}</span>
                    </th>
                  ))}
                  <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {items.length === 0 ? (
                  <tr><td colSpan={9} className="text-center py-4" style={{ color: "var(--text-tertiary)" }}>暂无人员，点击上方按钮添加</td></tr>
                ) : (
                  items.map(person => {
                    const op = pending[person.id];
                    const deleting = op === "deleting";
                    const adding = op === "adding";
                    return (
                    <tr key={person.id}
                      className="border-t transition-all duration-300"
                      style={{
                        borderColor: "var(--border-color)",
                        opacity: deleting ? 0 : 1,
                        backgroundColor: adding ? "rgba(63,185,80,0.08)" : undefined,
                        animation: adding ? "fadeInRow 0.4s ease" : undefined,
                      }}>
                      <td className="px-4 py-3 font-medium" style={{ color: "var(--text-primary)" }}>
                        <span className="inline-flex items-center gap-1.5">
                          {op && (op === "adding" ? "✨" : op === "saving" ? "⏳" : "🗑️")}
                          {person.name}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <button onClick={() => startIdentityEdit(person)}
                          className="text-xs px-2 py-1 rounded"
                          style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}>
                          配置（{bots.filter(bot => (person.open_ids || {})[bot.app_id]).length}/{bots.length}）
                        </button>
                      </td>
                      <td className="px-4 py-3 text-center">
                        <button onClick={() => handleToggle(person, "enabled")}
                          className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded"
                          style={{ color: person.enabled ? "var(--accent-green)" : "var(--text-tertiary)", backgroundColor: person.enabled ? "rgba(63,185,80,0.15)" : "var(--bg-tertiary)" }}>
                          {person.enabled ? "✅ 开启" : "❌ 关闭"}
                        </button>
                      </td>
                      <td className="px-4 py-3 text-center">
                        {role === "跟进负责人" && designByName.get(normalizePersonName(person.name)) ? (
                          (() => {
                            const designPerson = designByName.get(normalizePersonName(person.name))!;
                            return (
                              <button onClick={() => handleDesignToggle(designPerson)}
                                className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded"
                                style={{
                                  color: designPerson.enabled ? "var(--accent-green)" : "var(--text-tertiary)",
                                  backgroundColor: designPerson.enabled ? "rgba(63,185,80,0.15)" : "var(--bg-tertiary)",
                                }}>
                                {designPerson.enabled ? "✅ 参与" : "❌ 不参与"}
                              </button>
                            );
                          })()
                        ) : (
                          <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>—</span>
                        )}
                      </td>
                      {modes.map(m => (
                        <td key={m.key} className="px-4 py-3 text-center">
                          <button onClick={() => handleToggle(person, m.key)}
                            disabled={!person.enabled}
                            className="text-xs px-2 py-1 rounded"
                            style={{
                              color: person[m.key] && person.enabled ? "var(--accent-green)" : "var(--text-tertiary)",
                              backgroundColor: person[m.key] && person.enabled ? "rgba(63,185,80,0.15)" : "var(--bg-tertiary)",
                              opacity: person.enabled ? 1 : 0.5,
                            }}>
                            {person[m.key] && person.enabled ? "✔" : "—"}
                          </button>
                        </td>
                      ))}
                      <td className="px-4 py-3 text-right">
                        <button onClick={() => handleDeletePerson(person.id)}
                          disabled={!!op}
                          className="text-xs px-2 py-1 rounded hover:bg-red-100 disabled:opacity-50"
                          style={{ color: "var(--accent-red)" }}>删除</button>
                      </td>
                    </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  );
}
