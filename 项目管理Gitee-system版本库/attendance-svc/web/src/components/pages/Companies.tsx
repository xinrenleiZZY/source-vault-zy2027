"use client";

import { FormEvent, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import Modal from "@/components/Modal";
import { api } from "@/lib/attendance-api";

export default function Companies() {
  const { companies, reload, loading, error, setError } = useCompanies();
  const [companyId, setCompanyId] = useState("");
  const [companyCode, setCompanyCode] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [tenantKey, setTenantKey] = useState("");
  const [timezone, setTimezone] = useState("Asia/Shanghai");
  const [busy, setBusy] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [message, setMessage] = useState("");

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.createCompany({
        company_id: companyId.trim(),
        company_code: companyCode.trim(),
        company_name: companyName.trim(),
        feishu_tenant_key: tenantKey.trim() || null,
        timezone,
      });
      setMessage("公司数据域已创建。");
      setCompanyId("");
      setCompanyCode("");
      setCompanyName("");
      setTenantKey("");
      await reload();
      setCreateOpen(false);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "公司创建失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <section className="page-hero">
        <p className="eyebrow">COMPANY TENANT</p>
        <h1>公司租户</h1>
        <p>
          这里的公司是人事考勤系统自己的数据边界，不等同于 40.194 门户租户。后续每新增一家公司，再为其绑定独立飞书机器人。
        </p>
      </section>
      <div className="toolbar">
        <button
          className="btn"
          onClick={() => {
            setError("");
            setMessage("");
            setCreateOpen(true);
          }}
        >
          ＋ 新建公司
        </button>
        <button className="btn-secondary" onClick={reload} disabled={loading}>
          刷新
        </button>
      </div>
      {(error || message) && (
        <div className={error ? "card error" : "card success-note"}>
          {error || message}
        </div>
      )}
      <section className="card">
        <div className="card-head">
          <h2>授权公司列表</h2>
          <button
            className="btn-secondary"
            onClick={reload}
            disabled={loading}
          >
            刷新
          </button>
        </div>
        {!companies.length ? (
          <div className="empty-state">当前账号没有可访问公司。</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>公司 ID</th>
                  <th>代码</th>
                  <th>公司名称</th>
                  <th>飞书 tenant_key</th>
                  <th>时区</th>
                  <th>状态</th>
                </tr>
              </thead>
              <tbody>
                {companies.map((company) => (
                  <tr key={company.company_id}>
                    <td className="mono">{company.company_id}</td>
                    <td>{company.company_code}</td>
                    <td>
                      <strong>{company.company_name}</strong>
                    </td>
                    <td className="mono">{company.feishu_tenant_key || "—"}</td>
                    <td>{company.timezone}</td>
                    <td>
                      <span className="badge ok">{company.status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <Modal
        open={createOpen}
        title="新增公司数据域"
        eyebrow="NEW COMPANY"
        description="公司是人事考勤系统的数据边界，创建后还需登记独立飞书连接。"
        size="lg"
        onClose={() => setCreateOpen(false)}
      >
        <form className="modal-form" onSubmit={submit}>
          <div className="form-grid">
            <div className="field">
              <label>内部公司 ID</label>
              <input
                className="input mono"
                value={companyId}
                onChange={(event) => setCompanyId(event.target.value)}
                placeholder="C_HUANRONG"
                required
              />
            </div>
            <div className="field">
              <label>公司代码</label>
              <input
                className="input"
                value={companyCode}
                onChange={(event) => setCompanyCode(event.target.value)}
                placeholder="huanrong"
                required
              />
            </div>
            <div className="field">
              <label>公司名称</label>
              <input
                className="input"
                value={companyName}
                onChange={(event) => setCompanyName(event.target.value)}
                placeholder="广州桓荣科技有限公司"
                required
              />
            </div>
            <div className="field">
              <label>飞书 tenant_key</label>
              <input
                className="input mono"
                value={tenantKey}
                onChange={(event) => setTenantKey(event.target.value)}
                placeholder="可选，后续可由连接器校验"
              />
            </div>
            <div className="field">
              <label>时区</label>
              <select
                className="select"
                value={timezone}
                onChange={(event) => setTimezone(event.target.value)}
              >
                <option value="Asia/Shanghai">Asia/Shanghai</option>
                <option value="Asia/Hong_Kong">Asia/Hong_Kong</option>
                <option value="UTC">UTC</option>
              </select>
            </div>
          </div>
          {error && <div className="modal-message error">{error}</div>}
          <div className="modal-note">
            当前账号只能创建其数据范围允许的公司，服务端会再次校验。
          </div>
          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setCreateOpen(false)}
            >
              取消
            </button>
            <button className="btn" disabled={busy}>
              {busy ? "保存中…" : "创建公司"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
