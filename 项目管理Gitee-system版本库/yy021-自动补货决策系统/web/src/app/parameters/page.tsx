"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  getConfigOperator,
  setConfigOperator,
  type ConfigParamItem,
} from "@/lib/api";
import ConfirmButton from "@/components/ConfirmButton";
import { ToastStack, useToasts } from "@/components/Toast";
import { useAuth } from "@/lib/auth";

export default function ParametersPage() {
  const { user, can } = useAuth();
  const canEdit = can("func.parameters.edit");
  const [params, setParams] = useState<ConfigParamItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<Record<string, string>>({});
  const [operator, setOperator] = useState("");
  const [lastRefreshed, setLastRefreshed] = useState<Date | null>(null);
  const { items: toasts, push: pushToast, close: closeToast } = useToasts(6000);

  useEffect(() => {
    setOperator(getConfigOperator() || user?.username || "");
  }, [user?.username]);

  const load = useCallback((notify = false) => {
    setLoading(true);
    api.config
      .list()
      .then(list => {
        setParams(list);
        setEditing(Object.fromEntries(list.map(p => [p.key, String(p.value)])));
        setLastRefreshed(new Date());
        if (notify) {
          pushToast("已刷新为服务端当前参数值", "success");
        }
      })
      .catch((e: Error) => pushToast(e.message, "error", 10000))
      .finally(() => setLoading(false));
  }, [pushToast]);

  useEffect(() => { load(); }, [load]);

  // 与数据来源核验一致的状态判定：编辑值 ≠ 服务端基准值即为「修改中」
  const isDirty = (p: ConfigParamItem) => (editing[p.key] ?? "") !== String(p.value);
  const hasDirtyRef = useRef(false);
  useEffect(() => {
    hasDirtyRef.current = params.some(p => (editing[p.key] ?? "") !== String(p.value));
  }, [editing, params]);

  const refreshFromServer = useCallback((notify = true) => {
    if (hasDirtyRef.current) {
      if (!notify) return;
      if (!window.confirm("当前有未保存的修改，刷新会丢弃这些修改。确定刷新吗？")) return;
    }
    load(notify);
  }, [load]);

  useEffect(() => {
    // 从浏览器前进/后退缓存恢复页面时重新读取，避免展示旧参数
    const onPageShow = (event: PageTransitionEvent) => {
      if (event.persisted) refreshFromServer(false);
    };
    // 从其他标签页/应用切回时，无未保存修改则自动同步服务端当前值
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") refreshFromServer(false);
    };
    window.addEventListener("pageshow", onPageShow);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      window.removeEventListener("pageshow", onPageShow);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [refreshFromServer]);

  const feeKeys = new Set([
    "sea_slow_fee", "sea_peak_fee", "air_slow_fee", "air_peak_fee",
    "express_slow_fee", "express_peak_fee", "purchase_detail_price_discard_threshold",
  ]);

  const LIFECYCLE_OPTIONS = ["启动期", "增长期", "热卖期", "成熟期", "下降期", "未知"];

  const toggleLifecycle = (key: string, value: string) => {
    setEditing(prev => {
      const current = (prev[key] ?? "").split(",").map(s => s.trim()).filter(Boolean);
      const next = current.includes(value)
        ? current.filter(v => v !== value)
        : [...current, value];
      return { ...prev, [key]: next.join(",") };
    });
  };

  const save = async (key: string) => {
    try {
      const base = params.find(p => p.key === key);
      if (!base) throw new Error(`未找到参数 ${key} 的服务端基准值`);
      if (!operator.trim()) throw new Error("请先填写本次修改人");
      setConfigOperator(operator);
      const res = await api.config.update(key, editing[key] ?? "", String(base.value));
      pushToast(`${key} 已更新为 ${res.value}`, "success");
      // 只同步刚保存的这一行，保留其他行尚未保存的编辑内容
      setParams(prev => prev.map(p => (
        p.key === key ? { ...p, value: res.value, is_override: true } : p
      )));
      setEditing(prev => ({ ...prev, [key]: String(res.value) }));
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "保存失败", "error", 10000);
    }
  };

  return (
    <div>
      <ToastStack items={toasts} onClose={closeToast} />
      <h1 className="text-2xl font-bold mb-2">自定义参数</h1>
      <p className="text-sm mb-4" style={{ color: "var(--text-tertiary)" }}>
        参数修改后<b style={{ color: "var(--text-primary)" }}>实时写入数据库，无需重启容器服务</b>；每次计算/同步时都会读取最新值，下次计算/同步即生效。
      </p>
      {!canEdit && (
        <div className="card mb-4 text-sm" style={{ color: "var(--accent-red)" }}>
          当前账号只有参数查看权限，没有参数修改权限。
        </div>
      )}
      <div className="card mb-4 flex flex-wrap items-center gap-2 text-sm">
        <label htmlFor="config-operator" style={{ color: "var(--text-secondary)" }}>
          本次修改人
        </label>
        <input
          id="config-operator"
          type="text"
          value={operator}
          disabled={!canEdit}
          onChange={e => {
            setOperator(e.target.value);
            setConfigOperator(e.target.value);
          }}
          placeholder="保存时必填，将写入审计"
          className="text-sm px-2 py-1 rounded border w-56"
          style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}
        />
        <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
          保存请求会校验服务端旧值；旧页面无法覆盖别人的新修改。
        </span>
        <button
          type="button"
          onClick={() => refreshFromServer(true)}
          disabled={loading}
          className="px-3 py-1 rounded-md text-xs font-medium"
          style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}
        >
          {loading ? "刷新中…" : "刷新当前值"}
        </button>
        <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
          {lastRefreshed ? `最近刷新 ${lastRefreshed.toLocaleTimeString("zh-CN", { hour12: false })}` : "尚未刷新"}
        </span>
      </div>
      {loading && <p>加载中...</p>}
      {!loading && (
        <div className="card overflow-x-auto">
          <table className="data-table">
            <thead><tr>
              <th className="text-center">操作</th>
              <th className="text-left">状态</th>
              <th className="text-left">参数</th>
              <th className="text-left">说明</th>
              <th className="text-left">当前值</th>
              <th className="text-left">默认值</th>
            </tr></thead>
            <tbody>
              {params.map(p => {
                const dirty = isDirty(p);
                return (
                <tr key={p.key} style={dirty ? { backgroundColor: "rgba(46,204,113,0.08)" } : undefined}>
                  <td className="py-2 pr-3 text-center">
                    <ConfirmButton
                      onConfirm={() => save(p.key)}
                      disabled={!canEdit}
                      confirmText="确认保存该参数？"
                      className="px-3 py-1 rounded-md text-xs font-medium text-white"
                      style={{ backgroundColor: "var(--accent-green)" }}
                    >
                      保存
                    </ConfirmButton>
                  </td>
                  <td className="py-2 pr-3 whitespace-nowrap">
                    {dirty ? <span style={{ color: "var(--accent-green)" }}>● 修改中</span> : <span style={{ color: "var(--text-tertiary)" }}>已保存</span>}
                  </td>
                  <td className="py-2 pr-3 font-mono text-xs">
                    <div style={{ maxWidth: 400, whiteSpace: "normal", overflowWrap: "anywhere" }}>
                      {p.key}
                      {p.is_override && (
                        <span className="ml-1 px-1 py-0.5 rounded text-[10px]" style={{ backgroundColor: "#fef3c7", color: "#92400e" }}>已覆盖</span>
                      )}
                    </div>
                  </td>
                  <td className="py-2 pr-3 text-xs">
                    <div style={{ maxWidth: 400, whiteSpace: "normal", overflowWrap: "anywhere" }}>{p.description}</div>
                  </td>
                  <td className="py-2 pr-3">
                    {p.key === "purchase_detail_name_exclude_keywords" ? (
                      <textarea
                        value={editing[p.key] ?? ""}
                        disabled={!canEdit}
                        onChange={e => setEditing(prev => ({ ...prev, [p.key]: e.target.value }))}
                        rows={3}
                        placeholder="说明书,背卡,opp袋"
                        className="text-sm px-2 py-1 rounded border"
                        style={{
                          width: 320,
                          backgroundColor: "var(--bg-secondary)",
                          borderColor: "var(--border-color)",
                          color: "var(--text-primary)",
                        }}
                      />
                    ) : p.key === "report_lifecycles" ? (
                      <div className="flex flex-wrap gap-x-3 gap-y-1" style={{ maxWidth: 400 }}>
                        {LIFECYCLE_OPTIONS.map(lc => {
                          const selected = (editing[p.key] ?? "").split(",").map(s => s.trim()).includes(lc);
                          return (
                            <label key={lc} className="inline-flex items-center gap-1 text-xs cursor-pointer">
                              <input
                                type="checkbox"
                                checked={selected}
                                disabled={!canEdit}
                                onChange={() => toggleLifecycle(p.key, lc)}
                              />
                              {lc}
                            </label>
                          );
                        })}
                        <span className="text-[10px]" style={{ color: "var(--text-tertiary)" }}>
                          （全不勾选=全部生命周期）
                        </span>
                      </div>
                    ) : (
                    <span className="inline-flex items-center gap-1">
                      {feeKeys.has(p.key) && <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>￥</span>}
                      <input
                        type="text"
                        value={editing[p.key] ?? ""}
                        disabled={!canEdit}
                        onChange={e => setEditing(prev => ({ ...prev, [p.key]: e.target.value }))}
                        className="text-sm px-2 py-1 rounded border w-44"
                        style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}
                      />
                    </span>
                    )}
                  </td>
                  <td className="py-2 pr-3 font-mono text-xs">
                    <div style={{ maxWidth: 400, whiteSpace: "normal", overflowWrap: "anywhere" }}>
                      {feeKeys.has(p.key) ? `￥${String(p.default)}` : String(p.default)}
                    </div>
                  </td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
