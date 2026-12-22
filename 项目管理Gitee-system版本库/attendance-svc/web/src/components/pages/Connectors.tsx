"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import { api, type Connector } from "@/lib/attendance-api";

export default function Connectors() {
  const { companies, companyId, setCompanyId, loading: companyLoading } =
    useCompanies();
  const [items, setItems] = useState<Connector[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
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
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId]);

  const selectDefault = async (connector: Connector) => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.updateConnector(companyId, connector.connector_id, {
        is_default: true,
      });
      setMessage(`${connector.connector_name} 已设为飞书连接机器人。`);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "机器人选择失败");
    } finally {
      setBusy(false);
    }
  };

  const sync = async (connector: Connector) => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api.syncConnector(
        companyId,
        connector.connector_id,
      );
      setMessage(
        `同步完成：考勤组 ${String(
          result.groups ?? 0,
        )}，人员 ${String(result.employees ?? 0)}，班次 ${String(
          result.shifts ?? 0,
        )}。`,
      );
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "飞书同步失败");
    } finally {
      setBusy(false);
    }
  };

  const current = items.find((item) => item.is_default);

  return (
    <div className="page">
      <section className="page-hero">
        <p className="eyebrow">FEISHU CONNECTOR</p>
        <h1>飞书连接</h1>
        <p>
          飞书连接从“系统配置”的机器人库中选择当前机器人。机器人 Secret
          只通过环境变量注入，不在页面保存或展示明文。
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
        <Link className="btn" href="/system/config">
          配置机器人
        </Link>
        <button className="btn-secondary" onClick={load} disabled={busy}>
          刷新
        </button>
      </div>
      {(error || message) && (
        <div className={error ? "card error" : "card success-note"}>
          {error || message}
        </div>
      )}
      <div className="metrics">
        <article className="metric">
          <span>机器人数量</span>
          <strong>{items.length}</strong>
          <small>当前公司</small>
        </article>
        <article className="metric">
          <span>当前飞书连接</span>
          <strong className="metric-text">
            {current?.connector_name || "未选择"}
          </strong>
          <small>{current?.app_id || "请前往系统配置选择"}</small>
        </article>
        <article className="metric">
          <span>Secret 状态</span>
          <strong>{current?.secret_available ? "已注入" : "待配置"}</strong>
          <small>{current?.secret_env || "—"}</small>
        </article>
        <article className="metric">
          <span>连接状态</span>
          <strong>{current?.status || "未连接"}</strong>
          <small>
            {current?.last_sync_at
              ? new Date(current.last_sync_at).toLocaleString("zh-CN")
              : "尚未同步"}
          </small>
        </article>
      </div>
      <section className="card">
        <div className="card-head">
          <h2>机器人选择</h2>
          <span className="badge">{items.length} 个机器人</span>
        </div>
        {!items.length ? (
          <div className="empty-state">
            当前公司还没有机器人，请先在系统配置中新增。
          </div>
        ) : (
          <div className="list">
            {items.map((item) => (
              <div className="connector-row" key={item.connector_id}>
                <div className="connector-icon">
                  {item.is_default ? "✓" : "FS"}
                </div>
                <div className="connector-main">
                  <div>
                    <strong>{item.connector_name}</strong>
                    {item.is_default && <span className="badge ok">当前机器人</span>}
                    <span
                      className={`badge ${
                        item.status === "ACTIVE" ? "ok" : "error"
                      }`}
                    >
                      {item.status}
                    </span>
                  </div>
                  <small className="mono">{item.app_id}</small>
                  <div className="connector-meta">
                    <span>Secret：{item.secret_env}</span>
                    <span>{item.secret_available ? "环境变量已注入" : "环境变量缺失"}</span>
                    <span>
                      最近同步：
                      {item.last_sync_at
                        ? new Date(item.last_sync_at).toLocaleString("zh-CN")
                        : "尚未同步"}
                    </span>
                  </div>
                  {item.last_error && (
                    <div className="inline-error">{item.last_error}</div>
                  )}
                </div>
                <div className="connector-actions">
                  {!item.is_default && (
                    <button
                      className="btn-secondary"
                      onClick={() => selectDefault(item)}
                      disabled={busy || item.status !== "ACTIVE"}
                    >
                      设为当前机器人
                    </button>
                  )}
                  <button
                    className="btn-secondary"
                    onClick={() => sync(item)}
                    disabled={busy || !item.secret_available}
                  >
                    只读同步
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
      <section className="card">
        <div className="card-head">
          <h2>同步内容</h2>
          <span className="badge">API 来源</span>
        </div>
        <div className="sync-flow">
          <div>
            <strong>01</strong>
            <span>考勤组</span>
          </div>
          <i>→</i>
          <div>
            <strong>02</strong>
            <span>组内人员</span>
          </div>
          <i>→</i>
          <div>
            <strong>03</strong>
            <span>班次规则</span>
          </div>
          <i>→</i>
          <div>
            <strong>04</strong>
            <span>本地快照</span>
          </div>
        </div>
      </section>
    </div>
  );
}
