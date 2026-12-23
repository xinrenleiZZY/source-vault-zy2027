"use client";

import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import { DatePicker } from "@/components/CalendarControls";
import CodeCombobox from "@/components/CodeCombobox";
import Modal from "@/components/Modal";
import { createClientId } from "@/lib/client-id";
import {
  api,
  type AttendanceGroup,
  type Binding,
  type BindingDetail,
  type GroupShiftOption,
  type Rule,
  type Shift,
} from "@/lib/attendance-api";

function today() {
  const value = new Date();
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(
    2,
    "0",
  )}-${String(value.getDate()).padStart(2, "0")}`;
}

function formatDateTime(value?: string | null) {
  if (!value) return "—";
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

const changeActionLabels: Record<string, string> = {
  "binding.create": "创建绑定",
  "binding.update": "编辑绑定",
  "binding.delete": "删除绑定",
};

export default function Bindings({
  embedded = false,
  sharedCompanyId,
  onSharedCompanyChange,
  createSignal = 0,
}: {
  embedded?: boolean;
  sharedCompanyId?: string;
  onSharedCompanyChange?: (companyId: string) => void;
  createSignal?: number;
} = {}) {
  const companyState = useCompanies();
  const { companies, loading: companyLoading } = companyState;
  const companyId = sharedCompanyId || companyState.companyId;
  const setCompanyId = onSharedCompanyChange || companyState.setCompanyId;
  const [bindings, setBindings] = useState<Binding[]>([]);
  const [groups, setGroups] = useState<AttendanceGroup[]>([]);
  const [groupShifts, setGroupShifts] = useState<GroupShiftOption[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [rules, setRules] = useState<Rule[]>([]);
  const [group, setGroup] = useState("");
  const [personnelGroup, setPersonnelGroup] = useState("");
  const [shift, setShift] = useState("");
  const [rule, setRule] = useState("");
  const [effectiveFrom, setEffectiveFrom] = useState(today);
  const [effectiveTo, setEffectiveTo] = useState("");
  const [priority, setPriority] = useState("100");
  const [note, setNote] = useState("");
  const [status, setStatus] = useState("ACTIVE");
  const [busy, setBusy] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [editingBindingId, setEditingBindingId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Binding | null>(null);
  const [detail, setDetail] = useState<BindingDetail | null>(null);
  const [detailBusy, setDetailBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const autoOpenedFromRule = useRef(false);

  const load = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      const [bindingItems, groupItems, shiftItems, ruleItems, groupShiftItems] =
        await Promise.all([
          api.bindings(companyId),
          api.groups(companyId),
          api.shifts(companyId),
          api.rules(companyId),
          api.groupShifts(companyId),
        ]);
      setBindings(bindingItems);
      setGroups(groupItems);
      setShifts(shiftItems);
      setGroupShifts(groupShiftItems);
      setRules(ruleItems.filter((item) => item.status === "ACTIVE"));
      const params = new URLSearchParams(window.location.search);
      const requestedRule = params.get("rule_id") || "";
      const firstGroup = groupItems[0]?.attendance_group_id || "";
      const firstShift =
        groupShiftItems.find(
          (item) => item.attendance_group_id === firstGroup,
        )?.shifts[0] || null;
      setGroup((current) => current || firstGroup);
      setShift((current) => current || firstShift?.shift_id || "");
      setPersonnelGroup((current) =>
        current ||
        (firstShift?.personnel_group_codes.length === 1
          ? firstShift.personnel_group_codes[0]
          : ""),
      );
      setRule((current) =>
        requestedRule &&
        ruleItems.some(
          (item) =>
            item.rule_id === requestedRule && item.status === "ACTIVE",
        )
          ? requestedRule
          : current ||
            ruleItems.find((item) => item.status === "ACTIVE")?.rule_id ||
            "",
      );
      if (
        params.get("create") === "1" &&
        !autoOpenedFromRule.current
      ) {
        autoOpenedFromRule.current = true;
        setEditingBindingId(null);
        setFormOpen(true);
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "绑定数据加载失败");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId]);

  const names = useMemo(
    () => ({
      groups: Object.fromEntries(
        groups.map((item) => [item.attendance_group_id, item.group_name]),
      ),
      shifts: Object.fromEntries(
        shifts.map((item) => [item.shift_id, item.shift_name]),
      ),
      rules: Object.fromEntries(
        rules.map((item) => [item.rule_id, item.rule_name]),
      ),
    }),
    [groups, rules, shifts],
  );

  const selectedGroupShifts = useMemo(
    () =>
      groupShifts.find(
        (item) => item.attendance_group_id === group,
      )?.shifts || [],
    [group, groupShifts],
  );
  const selectedShiftOption = selectedGroupShifts.find(
    (item) => item.shift_id === shift,
  );
  const personnelCodes = selectedShiftOption?.personnel_group_codes || [];

  const resetForm = () => {
    const firstGroup =
      group || groups[0]?.attendance_group_id || "";
    const firstGroupShifts =
      groupShifts.find(
        (item) => item.attendance_group_id === firstGroup,
      )?.shifts || [];
    setEditingBindingId(null);
    setGroup(firstGroup);
    setShift(firstGroupShifts[0]?.shift_id || "");
    setPersonnelGroup("");
    setRule(
      rules.find((item) => item.status === "ACTIVE")?.rule_id || "",
    );
    setEffectiveFrom(today());
    setEffectiveTo("");
    setPriority("100");
    setNote("");
    setStatus("ACTIVE");
    setError("");
    setMessage("");
  };

  const openCreate = () => {
    resetForm();
    setFormOpen(true);
  };

  useEffect(() => {
    if (createSignal > 0) openCreate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [createSignal]);

  const openEdit = (item: Binding) => {
    setEditingBindingId(item.binding_id);
    setGroup(item.attendance_group_id);
    setShift(item.shift_id);
    setPersonnelGroup(item.personnel_group_code);
    setRule(item.rule_id);
    setEffectiveFrom(item.effective_from);
    setEffectiveTo(item.effective_to || "");
    setPriority(String(item.priority));
    setNote(item.note || "");
    setStatus(item.status);
    setError("");
    setMessage("");
    setFormOpen(true);
  };

  const changeGroup = (nextGroup: string) => {
    setGroup(nextGroup);
    const nextShifts =
      groupShifts.find(
        (item) => item.attendance_group_id === nextGroup,
      )?.shifts || [];
    setShift(nextShifts[0]?.shift_id || "");
    setPersonnelGroup("");
  };

  const changeShift = (nextShift: string) => {
    setShift(nextShift);
    const option = selectedGroupShifts.find(
      (item) => item.shift_id === nextShift,
    );
    const codes = option?.personnel_group_codes || [];
    if (codes.length === 1) {
      setPersonnelGroup(codes[0]);
    } else if (
      !personnelGroup ||
      personnelGroup === "UNASSIGNED" ||
      personnelGroup.startsWith("AUTO_")
    ) {
      setPersonnelGroup("");
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const payload = {
        attendance_group_id: group,
        personnel_group_code: personnelGroup.trim(),
        shift_id: shift,
        rule_id: rule,
        effective_from: effectiveFrom,
        effective_to: effectiveTo || null,
        priority: Number(priority),
        note: note.trim(),
      };
      const response = editingBindingId
        ? await api.updateBinding(companyId, editingBindingId, {
            ...payload,
            status,
          })
        : await api.createBinding(companyId, {
            binding_id: createClientId("binding"),
            ...payload,
          });
      const assignedCount = Number(
        (response as Binding & { assigned_employee_count?: number })
          .assigned_employee_count || 0,
      );
      setMessage(
        editingBindingId
          ? `规则绑定已更新，自动配对 ${assignedCount} 名原 UNASSIGNED/AUTO 人员。`
          : `规则绑定已创建，自动配对 ${assignedCount} 名原 UNASSIGNED/AUTO 人员。`,
      );
      await load();
      setFormOpen(false);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "规则绑定失败");
    } finally {
      setBusy(false);
    }
  };

  const removeBinding = async () => {
    if (!companyId || !deleteTarget) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.deleteBinding(companyId, deleteTarget.binding_id);
      setDeleteTarget(null);
      setMessage("规则绑定已删除。已匹配人员仍保留当前规则分组，可手动调整。");
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "绑定删除失败");
    } finally {
      setBusy(false);
    }
  };

  const openDetail = async (item: Binding) => {
    if (!companyId) return;
    setDetailBusy(true);
    setError("");
    setDetail({ ...item, change_log: [] });
    try {
      setDetail(await api.bindingDetail(companyId, item.binding_id));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "绑定详情加载失败");
    } finally {
      setDetailBusy(false);
    }
  };

  return (
    <div className={embedded ? "bindings-embedded" : "page"}>
      {!embedded ? <section className="page-hero">
        <p className="eyebrow">RULE BINDING</p>
        <h1>规则绑定</h1>
        <p>
          绑定采用“考勤组 + 班次 + 规则分组编码”三元组。选择考勤组后，班次会按飞书同步结果过滤；新增绑定会自动配对匹配该考勤组和班次的 UNASSIGNED/AUTO 人员。
        </p>
      </section> : null}
      {!embedded ? <div className="toolbar">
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
          ＋ 新增绑定
        </button>
        <button className="btn-secondary" onClick={load} disabled={busy}>
          刷新
        </button>
      </div> : null}
      {(error || message) && (
        <div className={error ? "card error" : "card success-note"}>
          {error || message}
        </div>
      )}
      <section className="card">
        <div className="card-head">
          <h2>当前绑定矩阵</h2>
          <span className="badge">{bindings.length} 条</span>
        </div>
        {!bindings.length ? (
          <div className="empty-state">尚未配置规则绑定。</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>考勤组</th>
                  <th>班次</th>
                  <th>规则分组</th>
                  <th>规则</th>
                  <th>生效期间</th>
                  <th>优先级</th>
                  <th>状态</th>
                  <th>备注</th>
                  <th>最后编辑人</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {bindings.map((item) => (
                  <tr key={item.binding_id}>
                    <td>
                      {names.groups[item.attendance_group_id] ||
                        item.attendance_group_id}
                    </td>
                    <td>{names.shifts[item.shift_id] || item.shift_id}</td>
                    <td className="mono">{item.personnel_group_code}</td>
                    <td>{names.rules[item.rule_id] || item.rule_id}</td>
                    <td>
                      {item.effective_from}
                      <br />
                      <small>{item.effective_to || "长期"}</small>
                    </td>
                    <td>{item.priority}</td>
                    <td>
                      <span
                        className={`badge ${
                          item.status === "ACTIVE" ? "ok" : ""
                        }`}
                      >
                        {item.status}
                      </span>
                    </td>
                    <td className="rule-summary">{item.note || "—"}</td>
                    <td>{item.updated_by || item.created_by || "—"}</td>
                    <td>
                      <div className="row-actions">
                        <button
                          type="button"
                          className="text-button"
                          onClick={() => openDetail(item)}
                          disabled={detailBusy}
                        >
                          查看
                        </button>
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
      </section>

      <Modal
        open={formOpen}
        title={editingBindingId ? "编辑规则绑定" : "新增规则绑定"}
        eyebrow={editingBindingId ? "EDIT BINDING" : "NEW BINDING"}
        description="考勤组决定可选班次；保存后会自动配对原 UNASSIGNED/AUTO 人员。"
        size="lg"
        onClose={() => setFormOpen(false)}
      >
        <form className="modal-form" onSubmit={submit}>
          <div className="form-grid">
            <div className="field">
              <label>考勤组</label>
              <select
                className="select"
                value={group}
                onChange={(event) => changeGroup(event.target.value)}
                required
              >
                {!groups.length && <option value="">请先同步考勤组</option>}
                {groups.map((item) => (
                  <option
                    key={item.attendance_group_id}
                    value={item.attendance_group_id}
                  >
                    {item.group_name}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label>班次（已按考勤组过滤）</label>
              <select
                className="select"
                value={shift}
                onChange={(event) => changeShift(event.target.value)}
                required
                disabled={!selectedGroupShifts.length}
              >
                {!selectedGroupShifts.length && (
                  <option value="">当前考勤组暂无已同步班次</option>
                )}
                {selectedGroupShifts.map((item) => (
                  <option key={item.shift_id} value={item.shift_id}>
                    {item.shift_name}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label>规则分组编码</label>
              <CodeCombobox
                value={personnelGroup}
                options={personnelCodes}
                onChange={setPersonnelGroup}
                placeholder="例如 OFFICE_A / AUTO_WAREHOUSE_A"
                ariaLabel="规则分组编码"
              />
            </div>
            <div className="field">
              <label>排班规则</label>
              <select
                className="select"
                value={rule}
                onChange={(event) => setRule(event.target.value)}
                required
              >
                {!rules.length && <option value="">请先创建生效规则</option>}
                {rules.map((item) => (
                  <option key={item.rule_id} value={item.rule_id}>
                    {item.rule_name}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label>规则匹配生效日期</label>
              <DatePicker
                value={effectiveFrom}
                onChange={setEffectiveFrom}
                ariaLabel="规则匹配生效日期"
              />
            </div>
            <div className="field">
              <label>规则匹配结束日期</label>
              <DatePicker
                value={effectiveTo}
                onChange={setEffectiveTo}
                ariaLabel="规则匹配结束日期"
              />
              {effectiveTo && (
                <button
                  type="button"
                  className="text-button"
                  onClick={() => setEffectiveTo("")}
                >
                  清除，设为长期
                </button>
              )}
            </div>
            <div className="field">
              <label>优先级</label>
              <input
                className="input"
                type="number"
                value={priority}
                onChange={(event) => setPriority(event.target.value)}
                required
              />
            </div>
            <div className="field">
              <label>状态</label>
              <select
                className="select"
                value={status}
                onChange={(event) => setStatus(event.target.value)}
              >
                <option value="ACTIVE">ACTIVE</option>
                <option value="INACTIVE">INACTIVE</option>
              </select>
            </div>
            <div className="field span-2">
              <label>备注</label>
              <textarea
                className="input"
                rows={3}
                value={note}
                onChange={(event) => setNote(event.target.value)}
                placeholder="填写该规则分组的业务说明"
              />
            </div>
          </div>
          {error && <div className="modal-message error">{error}</div>}
          <div className="modal-note">
            这里的日期只决定该绑定参与排班规则匹配的区间，不会修改飞书班次本身或班次时间。同一人员组合在一天内不能命中两条同优先级的有效绑定；结束日期留空默认长期有效。
          </div>
          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setFormOpen(false)}
            >
              取消
            </button>
            <button
              className="btn"
              disabled={
                busy ||
                !companyId ||
                !group ||
                !shift ||
                !personnelGroup.trim() ||
                !rule
              }
            >
              {busy
                ? "保存中…"
                : editingBindingId
                  ? "保存修改"
                  : "创建绑定"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(detail)}
        title="规则绑定详情"
        eyebrow="RULE BINDING DETAIL"
        description="查看绑定配置、审计信息和历史变更。"
        size="xl"
        onClose={() => setDetail(null)}
      >
        {detail ? (
          <div className="rule-detail-modal">
            <div className="rule-detail-grid">
              <div>
                <span>考勤组</span>
                <strong>
                  {names.groups[detail.attendance_group_id] ||
                    detail.attendance_group_id}
                </strong>
              </div>
              <div>
                <span>班次</span>
                <strong>
                  {names.shifts[detail.shift_id] || detail.shift_id}
                </strong>
              </div>
              <div>
                <span>规则分组</span>
                <strong className="mono">{detail.personnel_group_code}</strong>
              </div>
              <div>
                <span>规则</span>
                <strong>{names.rules[detail.rule_id] || detail.rule_id}</strong>
              </div>
              <div>
                <span>生效期间</span>
                <strong>
                  {detail.effective_from} 至 {detail.effective_to || "长期"}
                </strong>
              </div>
              <div>
                <span>优先级</span>
                <strong>{detail.priority}</strong>
              </div>
              <div>
                <span>状态</span>
                <strong>{detail.status}</strong>
              </div>
              <div>
                <span>备注</span>
                <strong>{detail.note || "—"}</strong>
              </div>
              <div>
                <span>创建人</span>
                <strong>{detail.created_by || "—"}</strong>
              </div>
              <div>
                <span>创建时间</span>
                <strong>{formatDateTime(detail.created_at)}</strong>
              </div>
              <div>
                <span>最后编辑人</span>
                <strong>{detail.updated_by || "—"}</strong>
              </div>
              <div>
                <span>最后编辑时间</span>
                <strong>{formatDateTime(detail.updated_at)}</strong>
              </div>
            </div>
            <section className="rule-change-log">
              <div className="rule-change-log-head">
                <strong>变更日志</strong>
                <span>{detail.change_log.length} 条</span>
              </div>
              {!detail.change_log.length ? (
                <div className="empty-state">
                  {detailBusy ? "正在加载变更日志…" : "暂无结构化变更日志。"}
                </div>
              ) : (
                <div className="rule-change-log-list">
                  {detail.change_log.map((entry, index) => (
                    <article key={`${entry.created_at}-${index}`}>
                      <div>
                        <strong>
                          {changeActionLabels[entry.action] || entry.action}
                        </strong>
                        <span>{formatDateTime(entry.created_at)}</span>
                      </div>
                      <p>{entry.operator_name || entry.operator_uid || "—"}</p>
                      {Object.keys(entry.detail || {}).length > 0 && (
                        <code>{JSON.stringify(entry.detail, null, 2)}</code>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </section>
            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setDetail(null)}
              >
                关闭
              </button>
            </div>
          </div>
        ) : (
          <div className="empty-state">
            {detailBusy ? "正在加载绑定详情…" : "暂无详情。"}
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(deleteTarget)}
        title="删除规则绑定"
        eyebrow="DELETE BINDING"
        description="删除绑定不会清空人员当前已有的规则分组。"
        size="sm"
        onClose={() => setDeleteTarget(null)}
      >
        {deleteTarget && (
          <div className="modal-form">
            <div className="calendar-delete-summary">
              <strong>
                {names.groups[deleteTarget.attendance_group_id] ||
                  deleteTarget.attendance_group_id}
              </strong>
              <span className="mono">
                {deleteTarget.personnel_group_code} /{" "}
                {names.shifts[deleteTarget.shift_id] ||
                  deleteTarget.shift_id}
              </span>
              <small>
                {names.rules[deleteTarget.rule_id] || deleteTarget.rule_id}
              </small>
            </div>
            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setDeleteTarget(null)}
              >
                取消
              </button>
              <button
                type="button"
                className="btn-danger"
                onClick={removeBinding}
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
