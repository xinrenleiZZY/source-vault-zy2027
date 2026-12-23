"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import { DateRangePicker } from "@/components/CalendarControls";
import Modal from "@/components/Modal";
import { createClientId } from "@/lib/client-id";
import {
  api,
  type Adjustment,
  type Employee,
  type Shift,
} from "@/lib/attendance-api";

function today() {
  return new Date().toISOString().slice(0, 10);
}

const statusLabels: Record<string, string> = {
  DRAFT: "待审批",
  APPROVED: "已通过",
  REJECTED: "已驳回",
  CANCELLED: "已撤销",
};

export default function Adjustments({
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
  const [items, setItems] = useState<Adjustment[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [employeeId, setEmployeeId] = useState("");
  const [dateFrom, setDateFrom] = useState(today);
  const [dateTo, setDateTo] = useState(today);
  const [targetShift, setTargetShift] = useState("0");
  const [reason, setReason] = useState("");
  const [allowHoliday, setAllowHoliday] = useState(false);
  const [busy, setBusy] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [cancelTarget, setCancelTarget] = useState<Adjustment | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      const [adjustmentItems, employeeItems, shiftItems] = await Promise.all([
        api.adjustments(companyId),
        api.employees(companyId, true),
        api.shifts(companyId),
      ]);
      setItems(adjustmentItems);
      setEmployees(employeeItems.filter((item) => item.status === "ACTIVE"));
      setShifts(shiftItems);
      setEmployeeId((current) =>
        current ||
        employeeItems.find((item) => item.status === "ACTIVE")
          ?.attendance_employee_id ||
        "",
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "人工调整加载失败");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId]);

  useEffect(() => {
    if (createSignal > 0) {
      setError("");
      setMessage("");
      setCreateOpen(true);
    }
  }, [createSignal]);

  const names = useMemo(
    () => ({
      employees: Object.fromEntries(
        employees.map((item) => [
          item.attendance_employee_id,
          item.employee_name,
        ]),
      ),
      shifts: Object.fromEntries(
        shifts.map((item) => [item.shift_id, item.shift_name]),
      ),
    }),
    [employees, shifts],
  );

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.createAdjustment(companyId, {
        override_id: createClientId("adjust"),
        attendance_employee_id: employeeId,
        date_from: dateFrom,
        date_to: dateTo,
        target_shift_id: targetShift,
        reason: reason.trim(),
        status: "DRAFT",
        allow_holiday_work: allowHoliday,
      });
      setReason("");
      setMessage("人工调整草稿已提交，审批通过后重新生成排班即可生效。");
      await load();
      setCreateOpen(false);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "人工调整提交失败");
    } finally {
      setBusy(false);
    }
  };

  const approve = async (item: Adjustment) => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.approveAdjustment(companyId, item.override_id);
      setMessage("人工调整已审批通过，重新生成排班后生效。");
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "审批失败");
    } finally {
      setBusy(false);
    }
  };

  const reject = async (item: Adjustment) => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.rejectAdjustment(companyId, item.override_id);
      setMessage("人工调整已驳回。");
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "驳回失败");
    } finally {
      setBusy(false);
    }
  };

  const cancelApproved = async () => {
    if (!companyId || !cancelTarget) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.cancelAdjustment(companyId, cancelTarget.override_id);
      setMessage(
        `${names.employees[cancelTarget.attendance_employee_id] || cancelTarget.attendance_employee_id} 的人工调整已撤销，请重新生成相关月份排班。`,
      );
      setCancelTarget(null);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "撤销人工调整失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={embedded ? "adjustments-embedded" : "page"}>
      {!embedded ? <section className="page-hero">
        <p className="eyebrow">MANUAL OVERRIDE</p>
        <h1>人工调整</h1>
        <p>
          人工调整是单人或指定日期范围内的临时例外，优先级最高。它不会修改长期周期规则，也不会打乱后续大小周。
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
        <button
          className="btn"
          onClick={() => {
            setError("");
            setMessage("");
            setCreateOpen(true);
          }}
          disabled={!companyId || !employees.length}
        >
          ＋ 发起临时调整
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
          <h2>调整记录</h2>
          <span className="badge">{items.length} 条</span>
        </div>
        {!items.length ? (
          <div className="empty-state">当前公司没有人工调整记录。</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>人员</th>
                  <th>日期范围</th>
                  <th>调整后</th>
                  <th>原因</th>
                  <th>节假日上班</th>
                  <th>状态</th>
                  <th>发起 / 审批</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.override_id}>
                    <td>
                      <strong>
                        {names.employees[item.attendance_employee_id] ||
                          item.attendance_employee_id}
                      </strong>
                    </td>
                    <td className="mono">
                      {item.date_from}
                      {item.date_from !== item.date_to && ` → ${item.date_to}`}
                    </td>
                    <td>
                      {item.target_shift_id === "0"
                        ? "休息"
                        : names.shifts[item.target_shift_id] ||
                          item.target_shift_id}
                    </td>
                    <td className="reason-cell">{item.reason}</td>
                    <td>{item.allow_holiday_work ? "允许" : "禁止"}</td>
                    <td>
                      <span
                        className={`badge ${
                          item.status === "APPROVED"
                            ? "ok"
                            : item.status === "DRAFT"
                              ? "warn"
                              : ""
                        }`}
                      >
                        {statusLabels[item.status] || item.status}
                      </span>
                    </td>
                    <td>
                      <small>
                        {item.created_by} / {item.approved_by || "待审批"}
                      </small>
                    </td>
                    <td>
                      {item.status === "DRAFT" ? (
                        <div className="row-actions">
                          <button
                            className="text-button"
                            onClick={() => approve(item)}
                            disabled={busy}
                          >
                            审批通过
                          </button>
                          <button
                            className="text-button danger"
                            onClick={() => reject(item)}
                            disabled={busy}
                          >
                            驳回
                          </button>
                        </div>
                      ) : item.status === "APPROVED" ? (
                        <button
                          className="text-button danger"
                          onClick={() => setCancelTarget(item)}
                          disabled={busy}
                        >
                          撤销
                        </button>
                      ) : (
                        <span className="muted">—</span>
                      )}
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
        title="发起临时调整"
        eyebrow="MANUAL OVERRIDE"
        description="为单人指定一段临时日期范围，优先级最高；审批通过并重新生成排班后生效。"
        size="lg"
        onClose={() => setCreateOpen(false)}
      >
        <form className="modal-form" onSubmit={submit}>
          <div className="form-grid">
            <div className="field span-2">
              <label>人员</label>
              <select
                className="select"
                value={employeeId}
                onChange={(event) => setEmployeeId(event.target.value)}
                required
              >
                {!employees.length && <option value="">暂无在岗人员</option>}
                {employees.map((employee) => (
                  <option
                    key={employee.attendance_employee_id}
                    value={employee.attendance_employee_id}
                  >
                    {employee.employee_name} · {employee.department_name || "未分部门"} ·{" "}
                    {employee.personnel_group_code}
                  </option>
                ))}
              </select>
            </div>
            <div className="field span-2">
              <label>调整日期区间</label>
              <DateRangePicker
                value={{ start: dateFrom, end: dateTo }}
                onChange={({ start, end }) => {
                  setDateFrom(start);
                  setDateTo(end || start);
                }}
                ariaLabel="人工调整日期"
              />
            </div>
            <div className="field">
              <label>调整后状态</label>
              <select
                className="select"
                value={targetShift}
                onChange={(event) => setTargetShift(event.target.value)}
              >
                <option value="0">休息 / 调休</option>
                {shifts.map((shift) => (
                  <option key={shift.shift_id} value={shift.shift_id}>
                    上班 · {shift.shift_name}
                  </option>
                ))}
              </select>
            </div>
            <div className="field span-2">
              <label>调整原因</label>
              <input
                className="input"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="填写业务原因，审批和审计会保留"
                required
              />
            </div>
          </div>
          <label className="check-line modal-check">
            <input
              type="checkbox"
              checked={allowHoliday}
              onChange={(event) => setAllowHoliday(event.target.checked)}
            />
            如命中法定或公司假日，明确允许安排上班
          </label>
          {error && <div className="modal-message error">{error}</div>}
          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setCreateOpen(false)}
            >
              取消
            </button>
            <button className="btn" disabled={busy || !companyId || !employeeId}>
              {busy ? "提交中…" : "提交草稿"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(cancelTarget)}
        title="撤销已通过的人工调整"
        eyebrow="CANCEL MANUAL ADJUSTMENT"
        description="撤销后保留审批记录，但该调整不再参与排班计算；需要重新生成相关月份排班才能生效。"
        size="sm"
        onClose={() => setCancelTarget(null)}
      >
        {cancelTarget && (
          <div className="modal-form">
            <div className="calendar-delete-summary">
              <strong>
                {names.employees[cancelTarget.attendance_employee_id] ||
                  cancelTarget.attendance_employee_id}
              </strong>
              <span className="mono">
                {cancelTarget.date_from}
                {cancelTarget.date_from !== cancelTarget.date_to
                  ? ` → ${cancelTarget.date_to}`
                  : ""}
              </span>
              <small>{cancelTarget.reason}</small>
            </div>
            <div className="modal-note">
              撤销操作会写入审计日志，原发起人、审批人和审批时间仍可追溯。
            </div>
            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setCancelTarget(null)}
                disabled={busy}
              >
                取消
              </button>
              <button
                type="button"
                className="btn-danger"
                onClick={cancelApproved}
                disabled={busy}
              >
                {busy ? "撤销中…" : "确认撤销"}
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
