"use client";

import { useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import { api, type AttendanceGroup, type Employee } from "@/lib/attendance-api";

export default function AttendanceGroups({
  embedded = false,
  sharedCompanyId,
  onSharedCompanyChange,
}: {
  embedded?: boolean;
  sharedCompanyId?: string;
  onSharedCompanyChange?: (companyId: string) => void;
} = {}) {
  const companyState = useCompanies();
  const { companies, loading } = companyState;
  const companyId = sharedCompanyId || companyState.companyId;
  const setCompanyId = onSharedCompanyChange || companyState.setCompanyId;
  const [groups, setGroups] = useState<AttendanceGroup[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      const [groupItems, employeeItems] = await Promise.all([
        api.groups(companyId),
        api.employees(companyId),
      ]);
      setGroups(groupItems);
      setEmployees(employeeItems);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "考勤组加载失败");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId]);

  const membersByGroup = useMemo(() => {
    const map = new Map<string, Employee[]>();
    employees.forEach((employee) => {
      if (!employee.in_attendance || !employee.attendance_group_id) return;
      const current = map.get(employee.attendance_group_id) || [];
      current.push(employee);
      map.set(employee.attendance_group_id, current);
    });
    return map;
  }, [employees]);

  return (
    <div className={embedded ? "attendance-groups-page" : "page attendance-groups-page"}>
      {!embedded ? (
        <section className="page-hero">
          <p className="eyebrow">ATTENDANCE GROUPS</p>
          <h1>考勤组</h1>
          <p>展示当前公司在飞书中存在的考勤组及成员归属，本系统不新增、修改或删除飞书考勤组。</p>
        </section>
      ) : null}
      <div className="toolbar">
        <select className="select" value={companyId} onChange={(event) => setCompanyId(event.target.value)} disabled={loading}>
          {companies.map((company) => <option key={company.company_id} value={company.company_id}>{company.company_name}</option>)}
        </select>
        <button type="button" className="btn-secondary" onClick={() => void load()} disabled={busy}>刷新</button>
      </div>
      {error ? <div className="card error">{error}</div> : null}
      <div className="metrics">
        <article className="metric"><span>考勤组</span><strong>{groups.length}</strong><small>飞书来源</small></article>
        <article className="metric"><span>参与考勤</span><strong>{employees.filter((item) => item.in_attendance).length}</strong><small>已归属考勤组</small></article>
        <article className="metric"><span>未参加考勤</span><strong>{employees.filter((item) => !item.in_attendance).length}</strong><small>不进入排班范围</small></article>
      </div>
      <div className="attendance-group-grid">
        {groups.map((group) => {
          const members = membersByGroup.get(group.attendance_group_id) || [];
          return (
            <section className="card attendance-group-card" key={group.attendance_group_id}>
              <div className="card-head">
                <div><h2>{group.group_name}</h2><small className="mono">{group.attendance_group_id}</small></div>
                <span className="badge ok">{members.length} 人</span>
              </div>
              <div className="attendance-group-meta">
                <span>来源更新时间</span>
                <strong>{group.source_updated_at ? new Date(group.source_updated_at).toLocaleString("zh-CN") : "—"}</strong>
              </div>
              <div className="attendance-group-members">
                {members.length ? members.map((employee) => (
                  <span key={employee.attendance_employee_id}>
                    <strong>{employee.employee_name}</strong>
                    <small>{employee.department_name || "未分部门"}</small>
                  </span>
                )) : <div className="empty-state">该考勤组暂无成员。</div>}
              </div>
            </section>
          );
        })}
        {!groups.length && !busy ? <div className="card empty-state">当前公司暂无考勤组快照。</div> : null}
      </div>
    </div>
  );
}
