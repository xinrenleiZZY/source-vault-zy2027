"use client";

import { useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import Modal from "@/components/Modal";
import {
  api,
  type AttendanceGroup,
  type Employee,
  type GroupShiftOption,
  type Shift,
} from "@/lib/attendance-api";

interface EditState {
  employeeId: string;
  groupId: string;
  shiftId: string;
  personnelGroup: string;
}

export default function Employees({
  embedded = false,
  sharedCompanyId,
  onSharedCompanyChange,
}: {
  embedded?: boolean;
  sharedCompanyId?: string;
  onSharedCompanyChange?: (companyId: string) => void;
} = {}) {
  const companyState = useCompanies();
  const { companies, loading: companyLoading } = companyState;
  const companyId = sharedCompanyId || companyState.companyId;
  const setCompanyId = onSharedCompanyChange || companyState.setCompanyId;
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [groups, setGroups] = useState<AttendanceGroup[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [groupShifts, setGroupShifts] = useState<GroupShiftOption[]>([]);
  const [query, setQuery] = useState("");
  const [groupFilter, setGroupFilter] = useState("");
  const [edit, setEdit] = useState<EditState | null>(null);
  const [removeTarget, setRemoveTarget] = useState<Employee | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      const [employeeItems, groupItems, shiftItems, groupShiftItems] =
        await Promise.all([
        api.employees(companyId),
        api.groups(companyId),
        api.shifts(companyId),
        api.groupShifts(companyId),
      ]);
      setEmployees(employeeItems);
      setGroups(groupItems);
      setShifts(shiftItems);
      setGroupShifts(groupShiftItems);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "人员数据加载失败");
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
    }),
    [groups, shifts],
  );

  const editRuleGroupCodes = useMemo(() => {
    if (!edit) return [];
    return (
      groupShifts
        .find(
          (item) => item.attendance_group_id === edit.groupId,
        )
        ?.shifts.find((item) => item.shift_id === edit.shiftId)
        ?.personnel_group_codes || []
    );
  }, [edit, groupShifts]);

  const filtered = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    return employees.filter((item) => {
      if (groupFilter === "__OUTSIDE__" && item.in_attendance) return false;
      if (
        groupFilter &&
        groupFilter !== "__OUTSIDE__" &&
        item.attendance_group_id !== groupFilter
      ) {
        return false;
      }
      if (!keyword) return true;
      return [
        item.employee_name,
        item.attendance_employee_id,
        item.department_name,
        item.employee_no,
        item.personnel_group_code,
      ]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(keyword));
    });
  }, [employees, groupFilter, query]);

  const beginEdit = (employee: Employee) => {
    setEdit({
      employeeId: employee.attendance_employee_id,
      groupId: employee.attendance_group_id || "",
      shiftId: employee.shift_id,
      personnelGroup: employee.personnel_group_code,
    });
    setMessage("");
    setError("");
  };

  const save = async () => {
    if (!companyId || !edit) return;
    if (!edit.groupId) {
      setError("请选择考勤组；未参与考勤人员可使用“移除分配”保持空考勤组。");
      return;
    }
    if (!edit.personnelGroup.trim()) {
      setError("请选择已有规则分组；如列表为空，请先在规则绑定中创建有效绑定。");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.updateEmployeeAssignment(
        companyId,
        edit.employeeId,
        {
          attendance_group_id: edit.groupId,
          shift_id: edit.shiftId,
          personnel_group_code: edit.personnelGroup.trim(),
        },
      );
      setMessage("人员的考勤组、班次和本地组别已更新。请重新生成相关月份排班。");
      setEdit(null);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "规则分组更新失败");
    } finally {
      setBusy(false);
    }
  };

  const removeAssignment = async () => {
    if (!companyId || !removeTarget) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.removeEmployeeAssignment(
        companyId,
        removeTarget.attendance_employee_id,
      );
      setMessage(
        `${removeTarget.employee_name} 已移出考勤分配，不再进入排班中心。`,
      );
      setRemoveTarget(null);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "移除分配失败");
    } finally {
      setBusy(false);
    }
  };

  const attendanceMembers = employees.filter(
    (item) => item.status === "ACTIVE" && item.in_attendance,
  ).length;
  const outsideAttendance = employees.filter(
    (item) => item.status === "ACTIVE" && !item.in_attendance,
  ).length;
  const missing = employees.filter(
    (item) =>
      item.status === "ACTIVE" &&
      item.in_attendance &&
      (item.shift_id === "UNASSIGNED" ||
        item.personnel_group_code === "UNASSIGNED"),
  ).length;

  return (
    <div className={embedded ? "employee-embedded" : "page"}>
      {!embedded ? (
        <section className="page-hero">
          <p className="eyebrow">EMPLOYEE ASSIGNMENT</p>
          <h1>人员与组别</h1>
          <p>
            姓名、部门、考勤组和成员关系来自飞书只读快照；班次与规则分组是本地配置，必须形成可匹配规则的唯一组合。
          </p>
        </section>
      ) : null}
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
        <input
          className="input search-input"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="搜索姓名、UID、部门、组别"
        />
        <select
          className="select"
          value={groupFilter}
          onChange={(event) => setGroupFilter(event.target.value)}
        >
          <option value="">全部考勤组</option>
          <option value="__OUTSIDE__">未参与考勤</option>
          {groups.map((group) => (
            <option key={group.attendance_group_id} value={group.attendance_group_id}>
              {group.group_name}
            </option>
          ))}
        </select>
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
          <span>公司人员台账</span>
          <strong>{employees.length}</strong>
          <small>含未参与考勤人员</small>
        </article>
        <article className="metric">
          <span>参与考勤</span>
          <strong>{attendanceMembers}</strong>
          <small>飞书考勤组成员</small>
        </article>
        <article className="metric">
          <span>未参与考勤</span>
          <strong>{outsideAttendance}</strong>
          <small>考勤组为空</small>
        </article>
        <article className="metric">
          <span>待补配置</span>
          <strong>{missing}</strong>
          <small>班次或组别未分配</small>
        </article>
        <article className="metric">
          <span>规则分组</span>
          <strong>
            {new Set(employees.map((item) => item.personnel_group_code)).size}
          </strong>
          <small>不同编码</small>
        </article>
      </div>
      <section className="card">
        <div className="card-head">
          <h2>人员分配清单</h2>
          <span className="badge">{filtered.length} / {employees.length}</span>
        </div>
        {!filtered.length ? (
          <div className="empty-state">没有符合条件的人员。</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>姓名</th>
                  <th>人员 UID</th>
                  <th>部门</th>
                  <th>工号</th>
                  <th>考勤组</th>
                  <th>班次</th>
                  <th>规则分组</th>
                  <th>账号状态</th>
                  <th>考勤状态</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((employee) => (
                  <tr key={employee.attendance_employee_id}>
                    <td>
                      <strong>{employee.employee_name}</strong>
                    </td>
                    <td className="mono">{employee.attendance_employee_id}</td>
                    <td>{employee.department_name || employee.department_id || "—"}</td>
                    <td className="mono">{employee.employee_no || "—"}</td>
                    <td>
                      {employee.attendance_group_id
                        ? names.groups[employee.attendance_group_id] ||
                          employee.attendance_group_id
                        : "—"}
                    </td>
                    <td>
                      {names.shifts[employee.shift_id] || employee.shift_id}
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          employee.personnel_group_code === "UNASSIGNED"
                            ? "warn"
                            : ""
                        }`}
                      >
                        {employee.personnel_group_code}
                      </span>
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          employee.status === "ACTIVE" ? "ok" : ""
                        }`}
                      >
                        {employee.status}
                      </span>
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          employee.in_attendance ? "ok" : "warn"
                        }`}
                      >
                        {employee.in_attendance ? "参与考勤" : "未参与"}
                      </span>
                    </td>
                    <td>
                      <div className="row-actions">
                        <button
                          className="text-button"
                          onClick={() => beginEdit(employee)}
                        >
                          {employee.in_attendance ? "编辑分配" : "分配考勤组"}
                        </button>
                        {employee.in_attendance && (
                          <button
                            className="text-button danger"
                            onClick={() => {
                              setRemoveTarget(employee);
                              setMessage("");
                              setError("");
                            }}
                          >
                            移除分配
                          </button>
                        )}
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
        open={Boolean(edit)}
        title={`编辑分配：${
          employees.find(
            (item) => item.attendance_employee_id === edit?.employeeId,
          )?.employee_name || edit?.employeeId || ""
        }`}
        eyebrow="EMPLOYEE ASSIGNMENT"
        description="修改人员的本地考勤组、班次与规则分组，不会覆盖入职和离职有效期。"
        onClose={() => setEdit(null)}
      >
        {edit && (
          <div className="modal-form">
            <div className="form-grid">
              <div className="field">
                <label>考勤组</label>
                <select
                  className="select"
                  value={edit.groupId}
                  onChange={(event) =>
                    setEdit({ ...edit, groupId: event.target.value })
                  }
                >
                  <option value="">未分配 / 不参与考勤</option>
                  {!groups.some(
                    (group) => group.attendance_group_id === edit.groupId,
                  ) &&
                    edit.groupId && (
                    <option value={edit.groupId}>
                      {edit.groupId}（待同步或待分配）
                    </option>
                    )}
                  {groups.map((group) => (
                    <option
                      key={group.attendance_group_id}
                      value={group.attendance_group_id}
                    >
                      {group.group_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>班次</label>
                <select
                  className="select"
                  value={edit.shiftId}
                  onChange={(event) =>
                    setEdit({ ...edit, shiftId: event.target.value })
                  }
                >
                  {!shifts.some((shift) => shift.shift_id === edit.shiftId) && (
                    <option value={edit.shiftId}>
                      {edit.shiftId}（待同步或待分配）
                    </option>
                  )}
                  {shifts.map((shift) => (
                    <option key={shift.shift_id} value={shift.shift_id}>
                      {shift.shift_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field span-2">
                <label>规则分组编码</label>
                <select
                  className="select mono"
                  value={edit.personnelGroup}
                  onChange={(event) =>
                    setEdit({ ...edit, personnelGroup: event.target.value })
                  }
                  disabled={!edit.groupId || !edit.shiftId}
                >
                  <option value="">
                    {editRuleGroupCodes.length
                      ? "请选择已有规则分组"
                      : "当前考勤组和班次暂无可用规则分组"}
                  </option>
                  {edit.personnelGroup &&
                    !editRuleGroupCodes.includes(edit.personnelGroup) && (
                      <option value={edit.personnelGroup}>
                        {edit.personnelGroup}（当前值）
                      </option>
                    )}
                  {editRuleGroupCodes.map((code) => (
                    <option key={code} value={code}>
                      {code}
                    </option>
                  ))}
                </select>
                <small className="field-hint">
                  这里只显示当前考勤组和班次已配置的规则分组。
                </small>
              </div>
            </div>
            {error && <div className="modal-message error">{error}</div>}
            <div className="modal-note">
              保存后请重新生成相关月份排班，使新的规则匹配结果生效。
            </div>
            <div className="modal-footer">
              <button
                className="btn-secondary"
                onClick={() => setEdit(null)}
                disabled={busy}
              >
                取消
              </button>
              <button
                className="btn"
                onClick={save}
                disabled={busy || !edit.personnelGroup.trim()}
              >
                {busy ? "保存中…" : "保存分配"}
              </button>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(removeTarget)}
        title={`移除分配：${removeTarget?.employee_name || ""}`}
        eyebrow="REMOVE ATTENDANCE ASSIGNMENT"
        description="移除后该人员仍保留在公司人员台账中，但考勤组为空，并且不会进入排班中心。飞书后续同步到新的考勤组成员时，可重新恢复。"
        onClose={() => setRemoveTarget(null)}
      >
        {removeTarget && (
          <div className="modal-form">
            <div className="modal-note">
              当前考勤组：
              {names.groups[removeTarget.attendance_group_id || ""] ||
                removeTarget.attendance_group_id ||
                "—"}
            </div>
            <div className="modal-footer">
              <button
                className="btn-secondary"
                onClick={() => setRemoveTarget(null)}
                disabled={busy}
              >
                取消
              </button>
              <button
                className="btn-danger"
                onClick={removeAssignment}
                disabled={busy}
              >
                {busy ? "处理中…" : "确认移除分配"}
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
