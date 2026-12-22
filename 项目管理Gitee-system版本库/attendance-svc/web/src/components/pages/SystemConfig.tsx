"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import Modal from "@/components/Modal";
import {
  api,
  type Connector,
  type ScheduleApprover,
} from "@/lib/attendance-api";

interface RobotForm {
  connectorId: string;
  connectorName: string;
  appId: string;
  secretEnv: string;
  capabilities: string[];
  status: string;
  isDefault: boolean;
}

function emptyRobot(): RobotForm {
  return {
    connectorId: "",
    connectorName: "",
    appId: "",
    secretEnv: "",
    capabilities: ["attendance_read", "contact_read"],
    status: "ACTIVE",
    isDefault: false,
  };
}

function formatTime(value?: string | null) {
  if (!value) return "尚未同步";
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(new Date(value));
}

export default function SystemConfig() {
  const {
    companies,
    companyId,
    setCompanyId,
    loading: companyLoading,
    error: companyError,
    setError,
  } = useCompanies();
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [approvers, setApprovers] = useState<ScheduleApprover[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [robotOpen, setRobotOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [robotForm, setRobotForm] = useState<RobotForm>(emptyRobot);
  const [deleteTarget, setDeleteTarget] = useState<Connector | null>(null);

  const load = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      const [connectorItems, approverItems] = await Promise.all([
        api.connectors(companyId),
        api.scheduleApprovers(companyId),
      ]);
      setConnectors(connectorItems);
      setApprovers(approverItems);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "系统配置加载失败");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (companyId) void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId]);

  const selectedApprover = approvers.find(
    (item) => item.is_selected && item.status === "ACTIVE",
  );
  const activeApprovers = useMemo(
    () => approvers.filter((item) => item.status === "ACTIVE"),
    [approvers],
  );

  const openCreate = () => {
    setEditingId(null);
    setRobotForm(emptyRobot());
    setRobotOpen(true);
    setMessage("");
    setError("");
  };

  const openEdit = (item: Connector) => {
    setEditingId(item.connector_id);
    setRobotForm({
      connectorId: item.connector_id,
      connectorName: item.connector_name,
      appId: item.app_id,
      secretEnv: item.secret_env,
      capabilities: item.capabilities,
      status: item.status,
      isDefault: item.is_default,
    });
    setRobotOpen(true);
    setMessage("");
    setError("");
  };

  const submitRobot = async (event: FormEvent) => {
    event.preventDefault();
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const payload = {
        connector_name: robotForm.connectorName.trim(),
        app_id: robotForm.appId.trim(),
        secret_env: robotForm.secretEnv.trim(),
        capabilities: robotForm.capabilities,
        status: robotForm.status,
        is_default: robotForm.isDefault,
      };
      if (editingId) {
        await api.updateConnector(companyId, editingId, payload);
        setMessage("机器人配置已更新。");
      } else {
        await api.createConnector(companyId, {
          connector_id: robotForm.connectorId.trim(),
          ...payload,
        });
        setMessage("机器人已新增。Secret 仍需在容器环境中注入。");
      }
      setRobotOpen(false);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "机器人保存失败");
    } finally {
      setBusy(false);
    }
  };

  const chooseDefault = async (item: Connector) => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.updateConnector(companyId, item.connector_id, {
        is_default: true,
      });
      setMessage(`${item.connector_name} 已设为飞书连接机器人。`);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "机器人选择失败");
    } finally {
      setBusy(false);
    }
  };

  const removeRobot = async () => {
    if (!companyId || !deleteTarget) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.deleteConnector(companyId, deleteTarget.connector_id);
      setDeleteTarget(null);
      setMessage("机器人配置已删除。");
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "机器人删除失败");
    } finally {
      setBusy(false);
    }
  };

  const syncApprovers = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api.syncScheduleApprovers(companyId);
      setMessage(`审核人同步完成，共 ${String(result.approver_count ?? 0)} 人。`);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "审核人同步失败");
    } finally {
      setBusy(false);
    }
  };

  const selectApprover = async (item: ScheduleApprover) => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.selectScheduleApprover(companyId, item.user_id);
      setMessage(`${item.user_name} 已设为固定审核人兼飞书操作人。`);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "审核人设置失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page system-config-page">
      <section className="page-hero">
        <p className="eyebrow">SYSTEM CONFIGURATION</p>
        <h1>系统配置</h1>
        <p>
          统一管理各公司机器人配置、飞书连接机器人选择，以及固定审核人兼飞书排班操作人。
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
        <button className="btn" onClick={openCreate} disabled={!companyId}>
          ＋ 新增机器人
        </button>
        <button className="btn-secondary" onClick={load} disabled={busy}>
          刷新
        </button>
      </div>

      {(companyError || message) && (
        <div className={companyError ? "card error" : "card success-note"}>
          {companyError || message}
        </div>
      )}

      <div className="metrics">
        <article className="metric">
          <span>机器人</span>
          <strong>{connectors.length}</strong>
          <small>当前公司机器人配置</small>
        </article>
        <article className="metric">
          <span>飞书连接</span>
          <strong className="metric-text">
            {connectors.find((item) => item.is_default)?.connector_name ||
              "未选择"}
          </strong>
          <small>当前默认机器人</small>
        </article>
        <article className="metric">
          <span>可选负责人</span>
          <strong>{activeApprovers.length}</strong>
          <small>飞书考勤组负责人</small>
        </article>
        <article className="metric">
          <span>固定审核人</span>
          <strong className="metric-text">
            {selectedApprover?.user_name || "未选择"}
          </strong>
          <small>{selectedApprover?.user_id || "请在下方选择"}</small>
        </article>
      </div>

      <section className="card">
        <div className="card-head">
          <div>
            <p className="eyebrow">FEISHU ROBOTS</p>
            <h2>机器人配置</h2>
          </div>
          <span className="badge">{connectors.length} 个</span>
        </div>
        {!connectors.length ? (
          <div className="empty-state">当前公司还没有机器人配置。</div>
        ) : (
          <div className="table-wrap">
            <table className="table system-config-table">
              <thead>
                <tr>
                  <th>机器人</th>
                  <th>App ID</th>
                  <th>Secret</th>
                  <th>能力</th>
                  <th>状态</th>
                  <th>飞书连接</th>
                  <th>最近同步</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {connectors.map((item) => (
                  <tr key={item.connector_id}>
                    <td>
                      <strong>{item.connector_name}</strong>
                      <small className="mono table-subline">
                        {item.connector_id}
                      </small>
                    </td>
                    <td className="mono">{item.app_id}</td>
                    <td>
                      <span
                        className={`badge ${
                          item.secret_available ? "ok" : "error"
                        }`}
                      >
                        {item.secret_available ? "已注入" : "缺失"}
                      </span>
                      <small className="mono table-subline">{item.secret_env}</small>
                    </td>
                    <td>{item.capabilities.join(" / ")}</td>
                    <td>
                      <span
                        className={`badge ${
                          item.status === "ACTIVE" ? "ok" : "warn"
                        }`}
                      >
                        {item.status}
                      </span>
                    </td>
                    <td>
                      {item.is_default ? (
                        <span className="badge ok">当前机器人</span>
                      ) : (
                        <button
                          type="button"
                          className="text-button"
                          onClick={() => chooseDefault(item)}
                          disabled={busy || item.status !== "ACTIVE"}
                        >
                          设为当前
                        </button>
                      )}
                    </td>
                    <td>{formatTime(item.last_sync_at)}</td>
                    <td>
                      <div className="row-actions">
                        <button
                          type="button"
                          className="text-button"
                          onClick={() => openEdit(item)}
                        >
                          编辑
                        </button>
                        <button
                          type="button"
                          className="text-button danger"
                          onClick={() => setDeleteTarget(item)}
                        >
                          删除
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="config-footnote">
          页面只保存 App ID 和 Secret 环境变量名，不保存明文 Secret。能力变更后需重新验证机器人权限。
        </div>
      </section>

      <section className="card">
        <div className="card-head">
          <div>
            <p className="eyebrow">SCHEDULE APPROVER</p>
            <h2>审核人 / 飞书操作人</h2>
          </div>
          <button
            type="button"
            className="btn-secondary"
            onClick={syncApprovers}
            disabled={busy || !connectors.length}
          >
            {busy ? "同步中…" : "同步有权限负责人"}
          </button>
        </div>
        <div className="approver-selected-banner">
          <span>当前固定审核人</span>
          <strong>{selectedApprover?.user_name || "尚未选择"}</strong>
          <small>
            {selectedApprover
              ? `${selectedApprover.user_id} · ${selectedApprover.group_names.join("、")}`
              : "创建飞书排班时将阻断，直到选择审核人"}
          </small>
        </div>
        {!approvers.length ? (
          <div className="empty-state">
            点击“同步有权限负责人”，从飞书考勤组负责人中建立候选列表。
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table system-config-table">
              <thead>
                <tr>
                  <th>负责人</th>
                  <th>飞书 user_id</th>
                  <th>负责考勤组</th>
                  <th>同步时间</th>
                  <th>状态</th>
                  <th>固定审核人</th>
                </tr>
              </thead>
              <tbody>
                {approvers.map((item) => (
                  <tr key={item.user_id}>
                    <td>
                      <strong>{item.user_name}</strong>
                    </td>
                    <td className="mono">{item.user_id}</td>
                    <td>{item.group_names.join("、")}</td>
                    <td>{formatTime(item.synced_at)}</td>
                    <td>
                      <span
                        className={`badge ${
                          item.status === "ACTIVE" ? "ok" : "warn"
                        }`}
                      >
                        {item.status === "ACTIVE" ? "可管理" : "已失效"}
                      </span>
                    </td>
                    <td>
                      {item.is_selected ? (
                        <span className="badge ok">已选择</span>
                      ) : (
                        <button
                          type="button"
                          className="text-button"
                          onClick={() => selectApprover(item)}
                          disabled={busy || item.status !== "ACTIVE"}
                        >
                          设为固定审核人
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="config-footnote">
          候选名单来自飞书考勤组 `group_leader_ids`。飞书未提供企业级考勤管理员完整名单时，需要在飞书管理后台核对全局管理员。
        </div>
      </section>

      <Modal
        open={robotOpen}
        title={editingId ? "编辑机器人配置" : "新增机器人配置"}
        eyebrow="FEISHU ROBOT"
        description="Secret 以环境变量名引用，明文 Secret 由部署环境注入。"
        onClose={() => setRobotOpen(false)}
      >
        <form className="modal-form" onSubmit={submitRobot}>
          <div className="form-grid">
            <div className="field">
              <label>连接器 ID</label>
              <input
                className="input mono"
                value={robotForm.connectorId}
                onChange={(event) =>
                  setRobotForm((current) => ({
                    ...current,
                    connectorId: event.target.value,
                  }))
                }
                disabled={Boolean(editingId)}
                required
              />
            </div>
            <div className="field">
              <label>机器人名称</label>
              <input
                className="input"
                value={robotForm.connectorName}
                onChange={(event) =>
                  setRobotForm((current) => ({
                    ...current,
                    connectorName: event.target.value,
                  }))
                }
                placeholder="例如 人事年假合同提醒"
                required
              />
            </div>
            <div className="field">
              <label>飞书 App ID</label>
              <input
                className="input mono"
                value={robotForm.appId}
                onChange={(event) =>
                  setRobotForm((current) => ({
                    ...current,
                    appId: event.target.value,
                  }))
                }
                required
              />
            </div>
            <div className="field">
              <label>Secret 环境变量名</label>
              <input
                className="input mono"
                value={robotForm.secretEnv}
                onChange={(event) =>
                  setRobotForm((current) => ({
                    ...current,
                    secretEnv: event.target.value,
                  }))
                }
                placeholder="FEISHU_XXX_APP_SECRET"
                required
              />
            </div>
            <div className="field">
              <label>状态</label>
              <select
                className="select"
                value={robotForm.status}
                onChange={(event) =>
                  setRobotForm((current) => ({
                    ...current,
                    status: event.target.value,
                  }))
                }
              >
                <option value="ACTIVE">ACTIVE</option>
                <option value="DISABLED">DISABLED</option>
                <option value="ERROR">ERROR</option>
              </select>
            </div>
            <div className="field">
              <label>飞书连接</label>
              <label className="check-line">
                <input
                  type="checkbox"
                  checked={robotForm.isDefault}
                  onChange={(event) =>
                    setRobotForm((current) => ({
                      ...current,
                      isDefault: event.target.checked,
                    }))
                  }
                />
                保存后设为当前飞书连接机器人
              </label>
            </div>
            <div className="field span-2">
              <label>能力</label>
              <div className="config-capability-options">
                {[
                  ["attendance_read", "考勤读取"],
                  ["contact_read", "通讯录读取"],
                  ["attendance_write", "排班写入"],
                  ["approval_read", "审批读取"],
                ].map(([value, label]) => (
                  <label key={value}>
                    <input
                      type="checkbox"
                      checked={robotForm.capabilities.includes(value)}
                      onChange={() =>
                        setRobotForm((current) => ({
                          ...current,
                          capabilities: current.capabilities.includes(value)
                            ? current.capabilities.filter(
                                (item) => item !== value,
                              )
                            : [...current.capabilities, value],
                        }))
                      }
                    />
                    {label}
                  </label>
                ))}
              </div>
            </div>
          </div>
          {companyError && <div className="modal-message error">{companyError}</div>}
          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setRobotOpen(false)}
            >
              取消
            </button>
            <button className="btn" disabled={busy || !companyId}>
              {busy ? "保存中…" : editingId ? "保存修改" : "新增机器人"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(deleteTarget)}
        title="删除机器人配置"
        eyebrow="DELETE FEISHU ROBOT"
        description="删除不会移除部署环境中的 Secret，但会移除本系统中的机器人配置。"
        size="sm"
        onClose={() => setDeleteTarget(null)}
      >
        {deleteTarget && (
          <div className="modal-form">
            <div className="calendar-delete-summary">
              <strong>{deleteTarget.connector_name}</strong>
              <span className="mono">{deleteTarget.app_id}</span>
              <small>{deleteTarget.secret_env}</small>
            </div>
            <div className="modal-footer">
              <button
                className="btn-secondary"
                onClick={() => setDeleteTarget(null)}
              >
                取消
              </button>
              <button
                className="btn-danger"
                onClick={removeRobot}
                disabled={busy}
              >
                {busy ? "删除中…" : "确认删除"}
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
