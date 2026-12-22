"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import {
  PurchasePerson,
  getPurchasePersons, createPurchasePerson, updatePurchasePerson, deletePurchasePerson,
} from "@/lib/product-api";

const POLL_INTERVAL = 10_000; // 自动刷新间隔：10 秒

interface Props {
  persons: PurchasePerson[];
}

export default function PurchasePersonsClient({ persons: initial }: Props) {
  const [persons, setPersons] = useState<PurchasePerson[]>(initial);
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [role, setRole] = useState("采购");
  const [openId, setOpenId] = useState("");
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [pending, setPending] = useState<Record<number, string>>({});
  const [pollHint, setPollHint] = useState<string>("");
  const [refreshing, setRefreshing] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [editing, setEditing] = useState<PurchasePerson | null>(null);
  const [editName, setEditName] = useState("");
  const [editRole, setEditRole] = useState("采购");
  const [editOpenId, setEditOpenId] = useState("");
  const personsRef = useRef(persons);
  personsRef.current = persons;

  const setPendingRow = (id: number, op: string | null) => {
    setPending(prev => {
      const next = { ...prev };
      if (op) next[id] = op; else delete next[id];
      return next;
    });
  };

  const syncList = useCallback(async (quiet = true) => {
    try {
      const latest = await getPurchasePersons();
      const localTemp = personsRef.current.filter(p => p.id < 0);
      setPersons([...latest, ...localTemp]);
      if (!quiet) setMsg("✅ 已刷新列表");
    } catch (e: any) {
      if (!quiet) setMsg(`❌ 刷新失败: ${e.message}`);
    }
  }, []);

  // 自动轮询：每 10 秒静默刷新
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

  const handleToggle = async (person: PurchasePerson) => {
    const oldVal = person.enabled;
    const newVal = !oldVal;
    setPersons(persons.map(p => p.id === person.id ? { ...p, enabled: newVal } : p));
    setPendingRow(person.id, "saving");
    try {
      await updatePurchasePerson(person.id, { enabled: newVal });
    } catch (error) {
      setPersons(persons.map(p => p.id === person.id ? { ...p, enabled: oldVal } : p));
      setMsg(`❌ 状态更新失败：${error instanceof Error ? error.message : "请稍后重试"}`);
    }
    setPendingRow(person.id, null);
    syncList(true);
  };

  const handleDelete = async (id: number) => {
    if (!confirm("确定删除此人员？")) return;
    const backup = persons;
    setPendingRow(id, "deleting");
    setTimeout(async () => {
      setPersons(persons.filter(p => p.id !== id));
      try {
        await deletePurchasePerson(id);
        setMsg("✅ 删除成功");
      } catch {
        setPersons(backup);
        setMsg("❌ 删除失败，已恢复");
      }
      setPendingRow(id, null);
      syncList(true);
    }, 250);
  };

  const handleAdd = async () => {
    if (!name.trim()) return alert("请输入姓名");
    setSaving(true);
    const tempId = -Date.now();
    const optimistic: PurchasePerson = {
      id: tempId, name: name.trim(), role, open_id: openId, enabled: true,
    };
    setPersons([...persons, optimistic]);
    setPendingRow(tempId, "adding");
    setShowForm(false);
    setName("");
    setRole("采购");
    setOpenId("");
    try {
      const res = await createPurchasePerson({ name: optimistic.name, role, open_id: openId, enabled: true });
      setPersons(ps => ps.map(p => p.id === tempId ? { ...p, id: res.id } : p));
      setMsg("✅ 新增成功");
    } catch {
      setPersons(persons.filter(p => p.id !== tempId));
      setMsg("❌ 新增失败，请重试");
    }
    setPendingRow(tempId, null);
    setSaving(false);
    syncList(true);
  };

  const startEdit = (person: PurchasePerson) => {
    setEditing(person);
    setEditName(person.name);
    setEditRole(person.role);
    setEditOpenId(person.open_id);
  };

  const saveEdit = async () => {
    if (!editing) return;
    if (!editName.trim()) {
      setMsg("❌ 姓名不能为空");
      return;
    }
    setPendingRow(editing.id, "editing");
    try {
      await updatePurchasePerson(editing.id, {
        name: editName.trim(),
        role: editRole,
        open_id: editOpenId.trim(),
      });
      setEditing(null);
      setMsg("✅ 人员信息已更新");
      await syncList(true);
    } catch (error) {
      setMsg(`❌ 更新失败：${error instanceof Error ? error.message : "请稍后重试"}`);
    } finally {
      setPendingRow(editing.id, null);
    }
  };

  const normalizedKeyword = keyword.trim().toLowerCase();
  const filteredPersons = persons.filter((person) =>
    !normalizedKeyword ||
    person.name.toLowerCase().includes(normalizedKeyword) ||
    person.role.toLowerCase().includes(normalizedKeyword) ||
    person.open_id.toLowerCase().includes(normalizedKeyword)
  );

  // 按角色分组
  const roleGroups = [...new Set(filteredPersons.map(p => p.role))];
  const groups: Record<string, PurchasePerson[]> = {};
  for (const r of roleGroups) {
    groups[r] = filteredPersons.filter(p => p.role === r);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        {!showForm && (
          <button onClick={() => setShowForm(true)}
            className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium text-white bg-green-500 hover:opacity-90 transition-opacity">
            ➕ 新增人员
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <input
          value={keyword}
          onChange={(event) => setKeyword(event.target.value)}
          placeholder="搜索姓名、角色或 open_id"
          className="w-full sm:w-72 px-3 py-2 rounded-lg text-sm outline-none"
          style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
        />
        <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
          启用 {persons.filter((person) => person.enabled).length} / {persons.length} 人
        </span>
        {keyword && (
          <button onClick={() => setKeyword("")} className="text-xs hover:underline" style={{ color: "var(--accent-blue)" }}>
            清除筛选
          </button>
        )}
      </div>

      {/* 自动刷新提示条 */}
      <div className="flex items-center gap-2 text-xs rounded-lg px-3 py-2"
        style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}>
        <span className={refreshing ? "animate-spin inline-block" : ""} style={{ fontSize: "1rem" }}>🔄</span>
        <span>{refreshing ? "正在自动刷新..." : `${pollHint}，请耐心等待`}</span>
        <span className="ml-auto">操作完成后将自动校准</span>
      </div>

      {msg && (
        <div className="rounded-lg px-4 py-2 text-sm"
          style={{
            backgroundColor: msg.includes("❌") ? "rgba(248,81,73,0.15)" : "rgba(63,185,80,0.15)",
            color: msg.includes("❌") ? "var(--accent-red)" : "var(--accent-green)",
          }}>
          {msg}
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
                className="w-32 px-3 py-2 rounded-lg text-sm outline-none"
                style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
              >
                <option value="采购">采购</option>
                <option value="负责人">负责人</option>
                <option value="金萍">金萍</option>
              </select>
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: "var(--text-secondary)" }}>飞书 open_id</label>
              <input
                type="text" value={openId} onChange={e => setOpenId(e.target.value)}
                className="w-56 px-3 py-2 rounded-lg text-sm outline-none font-mono text-xs"
                style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
                placeholder="ou_xxx（留空则按姓名匹配）"
              />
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

      {/* 人员列表 */}
      {Object.entries(groups).length === 0 ? (
        <div className="jxspace-card text-center py-8" style={{ color: "var(--text-tertiary)" }}>
          暂无人员，点击「新增人员」添加采购人员
        </div>
      ) : Object.entries(groups).map(([role, items]) => (
        <div key={role} className="jxspace-card">
          <h3 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>
            {role}（{items.length} 人）
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
                  <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>姓名</th>
                  <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>飞书 open_id</th>
                  <th className="text-center px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>接收提醒</th>
                  <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {items.map(person => {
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
                      <td className="px-4 py-3 font-mono text-xs" style={{ color: "var(--text-secondary)" }}>
                        {person.open_id || "-"}
                      </td>
                      <td className="px-4 py-3 text-center">
                        <button onClick={() => handleToggle(person)}
                          className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded"
                          style={{ color: person.enabled ? "var(--accent-green)" : "var(--text-tertiary)", backgroundColor: person.enabled ? "rgba(63,185,80,0.15)" : "var(--bg-tertiary)" }}>
                          {person.enabled ? "✅ 开启" : "❌ 关闭"}
                        </button>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="flex justify-end gap-2">
                          <button onClick={() => startEdit(person)}
                            disabled={!!op}
                            className="text-xs px-2 py-1 rounded disabled:opacity-50"
                            style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
                            编辑
                          </button>
                          <button onClick={() => handleDelete(person.id)}
                            disabled={!!op}
                            className="text-xs px-2 py-1 rounded hover:bg-red-100 disabled:opacity-50"
                            style={{ color: "var(--accent-red)" }}>删除</button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      ))}

      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setEditing(null)}>
          <div
            className="w-full max-w-lg rounded-xl p-6 space-y-4"
            style={{ backgroundColor: "var(--bg-primary)", border: "1px solid var(--border-color)" }}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
                编辑采购人员
              </h3>
              <button onClick={() => setEditing(null)} className="text-lg" style={{ color: "var(--text-tertiary)" }}>✕</button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="text-xs" style={{ color: "var(--text-secondary)" }}>
                姓名
                <input value={editName} onChange={(event) => setEditName(event.target.value)}
                  className="block w-full mt-1 px-3 py-2 rounded-lg text-sm outline-none"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
              </label>
              <label className="text-xs" style={{ color: "var(--text-secondary)" }}>
                角色
                <select value={editRole} onChange={(event) => setEditRole(event.target.value)}
                  className="block w-full mt-1 px-3 py-2 rounded-lg text-sm outline-none"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}>
                  <option value="采购">采购</option>
                  <option value="负责人">负责人</option>
                  <option value="金萍">金萍</option>
                </select>
              </label>
              <label className="sm:col-span-2 text-xs" style={{ color: "var(--text-secondary)" }}>
                飞书 open_id
                <input value={editOpenId} onChange={(event) => setEditOpenId(event.target.value)}
                  placeholder="ou_xxx（留空则按姓名匹配）"
                  className="block w-full mt-1 px-3 py-2 rounded-lg text-sm font-mono outline-none"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button onClick={() => setEditing(null)}
                className="px-4 py-2 rounded-lg text-sm"
                style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}>
                取消
              </button>
              <button onClick={saveEdit} disabled={pending[editing.id] === "editing"}
                className="px-4 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-50"
                style={{ backgroundColor: "var(--accent-blue)" }}>
                {pending[editing.id] === "editing" ? "保存中..." : "保存修改"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
