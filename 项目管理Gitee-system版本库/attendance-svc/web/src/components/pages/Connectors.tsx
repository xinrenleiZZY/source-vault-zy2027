"use client";

import { useEffect, useState } from "react";
import Modal from "@/components/Modal";
import { useCompanies } from "@/components/useCompanies";
import { api, type Connector } from "@/lib/attendance-api";

export default function Connectors() {
  const { companies, companyId, setCompanyId, loading: companyLoading } =
    useCompanies();
  const [items, setItems] = useState<Connector[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [editTarget, setEditTarget] = useState<Connector | null>(null);
  const [editName, setEditName] = useState("");
  const [editAppId, setEditAppId] = useState("");
  const [editSecret, setEditSecret] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<Connector | null>(null);

  async function load() {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      setItems(await api.connectors(companyId));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "机器人列表加载失败");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId]);

  async function selectDefault(connector: Connector) {
    if (!companyId || connector.is_default) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.updateConnector(companyId, connector.connector_id, {
        is_default: true,
      });
      setMessage(`${connector.connector_name} 已选择为当前飞书连接机器人。`);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "机器人选择失败");
    } finally {
      setBusy(false);
    }
  }

  function openEdit(connector: Connector) {
    setEditTarget(connector);
    setEditName(connector.connector_name);
    setEditAppId(connector.app_id);
    setEditSecret("");
    setError("");
    setMessage("");
  }

  async function saveEdit() {
    if (!companyId || !editTarget) return;
    if (!editName.trim() || !editAppId.trim()) {
      setError("机器人名称和 App ID 不能为空。");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.updateConnector(companyId, editTarget.connector_id, {
        connector_name: editName.trim(),
        app_id: editAppId.trim(),
        ...(editSecret.trim() ? { secret: editSecret.trim() } : {}),
      });
      setEditTarget(null);
      setEditSecret("");
      setMessage(
        editSecret.trim()
          ? "机器人配置已保存，Secret 已注入环境变量，页面不会回显。"
          : "机器人配置已保存。",
      );
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "机器人配置保存失败");
    } finally {
      setBusy(false);
    }
  }

  async function removeConnector() {
    if (!companyId || !deleteTarget) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.deleteConnector(companyId, deleteTarget.connector_id);
      setMessage(`${deleteTarget.connector_name} 已删除。`);
      setDeleteTarget(null);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "机器人删除失败");
    } finally {
      setBusy(false);
    }
  }

  async function sync(connector: Connector) {
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api.syncConnector(companyId, connector.connector_id);
      setMessage(
        `同步完成：考勤组 ${String(result.groups ?? 0)}，人员 ${String(
          result.employees ?? 0,
        )}，班次 ${String(result.shifts ?? 0)}。`,
      );
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "飞书同步失败");
    } finally {
      setBusy(false);
    }
  }

  const current = items.find((item) => item.is_default);

  return (
    <div className="page connectors-page">
      <section className="page-hero">
        <p className="eyebrow">FEISHU CONNECTOR</p>
        <h1>飞书连接</h1>
        <p>
          在当前公司机器人中选择飞书连接，可编辑名称、App ID 和 Secret。
          Secret 只写不读，保存后注入运行环境，任何接口和页面都不返回明文。
        </p>
      </section>
      <div className="toolbar">
        <select
          className="select"
          value={companyId}
          onChange={(event) => setCompanyId(event.target.value)}
          disabled={companyLoading || !companies.length}
        >
          {!companies.length && <option value="">暂无公司</option>}
          {companies.map((company) => (
            <option key={company.company_id} value={company.company_id}>
              {company.company_name}
            </option>
          ))}
        </select>
        <button type="button" className="btn-secondary" onClick={() => void load()} disabled={busy}>
          刷新
        </button>
      </div>
      {(error || message) && (
        <div className={error ? "card error" : "card success-note"}>
          {error || message}
        </div>
      )}
      <div className="metrics">
        <article className="metric"><span>机器人数量</span><strong>{items.length}</strong><small>当前公司</small></article>
        <article className="metric"><span>当前飞书连接</span><strong className="metric-text">{current?.connector_name || "未选择"}</strong><small>{current?.app_id || "请选择机器人"}</small></article>
        <article className="metric"><span>Secret 状态</span><strong>{current?.secret_available ? "已注入" : "待配置"}</strong><small>不可页面查询</small></article>
        <article className="metric"><span>连接状态</span><strong>{current?.status || "未连接"}</strong><small>{current?.last_sync_at ? new Date(current.last_sync_at).toLocaleString("zh-CN") : "尚未同步"}</small></article>
      </div>
      <section className="card">
        <div className="card-head"><h2>机器人选择</h2><span className="badge">{items.length} 个机器人</span></div>
        {!items.length ? (
          <div className="empty-state">当前公司还没有机器人。</div>
        ) : (
          <div className="list">
            {items.map((item) => (
              <div className="connector-row" key={item.connector_id}>
                <div className="connector-icon">{item.is_default ? "✓" : "FS"}</div>
                <div className="connector-main">
                  <div>
                    <strong>{item.connector_name}</strong>
                    {item.is_default && <span className="badge ok">当前机器人</span>}
                    <span className={`badge ${item.status === "ACTIVE" ? "ok" : "error"}`}>{item.status}</span>
                  </div>
                  <small className="mono">{item.app_id}</small>
                  <div className="connector-meta">
                    <span>Secret：{item.secret_available ? "已注入" : "未注入"}</span>
                    <span>最近同步：{item.last_sync_at ? new Date(item.last_sync_at).toLocaleString("zh-CN") : "尚未同步"}</span>
                  </div>
                  {item.last_error && <div className="inline-error">{item.last_error}</div>}
                </div>
                <div className="connector-actions">
                  <button
                    type="button"
                    className={item.is_default ? "btn-secondary is-selected-connector" : "btn"}
                    onClick={() => void selectDefault(item)}
                    disabled={busy || item.is_default || item.status === "DISABLED"}
                  >
                    {item.is_default ? "已选择" : "选择"}
                  </button>
                  <button type="button" className="btn-secondary" onClick={() => openEdit(item)} disabled={busy}>编辑</button>
                  <button
                    type="button"
                    className="btn-danger"
                    onClick={() => { setDeleteTarget(item); setError(""); setMessage(""); }}
                    disabled={busy || item.is_default}
                    title={item.is_default ? "正在被选择的机器人不可删除" : "删除机器人"}
                  >
                    删除
                  </button>
                  <button type="button" className="btn-secondary" onClick={() => void sync(item)} disabled={busy || !item.secret_available}>只读同步</button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
      <section className="card">
        <div className="card-head"><h2>同步内容</h2><span className="badge">API 来源</span></div>
        <div className="sync-flow"><div><strong>01</strong><span>考勤组</span></div><i>→</i><div><strong>02</strong><span>组内人员</span></div><i>→</i><div><strong>03</strong><span>班次规则</span></div><i>→</i><div><strong>04</strong><span>本地快照</span></div></div>
      </section>

      <Modal
        open={Boolean(editTarget)}
        title={`编辑机器人 · ${editTarget?.connector_name || ""}`}
        eyebrow="EDIT FEISHU CONNECTOR"
        description="可修改机器人名称、App ID 和 Secret。Secret 保存后只进入后端环境，不可再次查询。"
        onClose={() => setEditTarget(null)}
      >
        <div className="modal-form">
          <div className="form-grid">
            <div className="field">
              <label>机器人名称</label>
              <input className="input" value={editName} onChange={(event) => setEditName(event.target.value)} />
            </div>
            <div className="field">
              <label>App ID</label>
              <input className="input mono" value={editAppId} onChange={(event) => setEditAppId(event.target.value)} />
            </div>
            <div className="field span-2">
              <label>Secret</label>
              <input
                className="input"
                type="password"
                autoComplete="new-password"
                value={editSecret}
                onChange={(event) => setEditSecret(event.target.value)}
                placeholder={editTarget?.secret_available ? "已注入，不修改请留空" : "请输入飞书 App Secret"}
              />
              <small className="field-hint">只写字段：提交后自动注入环境变量，页面和查询接口均不返回 Secret 明文。</small>
            </div>
          </div>
          {error && <div className="modal-message error">{error}</div>}
          <div className="modal-footer">
            <button type="button" className="btn-secondary" onClick={() => setEditTarget(null)} disabled={busy}>取消</button>
            <button type="button" className="btn" onClick={() => void saveEdit()} disabled={busy || !editName.trim() || !editAppId.trim()}>{busy ? "保存中…" : "保存"}</button>
          </div>
        </div>
      </Modal>

      <Modal
        open={Boolean(deleteTarget)}
        title={`删除机器人 · ${deleteTarget?.connector_name || ""}`}
        eyebrow="DELETE FEISHU CONNECTOR"
        description="删除后页面中将不再显示该机器人，不能删除当前正在使用的机器人。"
        size="sm"
        onClose={() => setDeleteTarget(null)}
      >
        <div className="modal-form">
          <div className="modal-note">确认删除机器人“{deleteTarget?.connector_name}”及其本地连接配置？飞书端的机器人应用不会因此被删除。</div>
          <div className="modal-footer">
            <button type="button" className="btn-secondary" onClick={() => setDeleteTarget(null)} disabled={busy}>取消</button>
            <button type="button" className="btn-danger" onClick={() => void removeConnector()} disabled={busy || Boolean(deleteTarget?.is_default)}>{busy ? "删除中…" : "确认删除"}</button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
