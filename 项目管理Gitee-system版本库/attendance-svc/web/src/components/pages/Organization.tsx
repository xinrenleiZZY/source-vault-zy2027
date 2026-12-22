"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import {
  api,
  type AttendanceGroup,
  type Connector,
  type Employee,
  type Shift,
} from "@/lib/attendance-api";

export default function Organization() {
  const { companies, companyId, setCompanyId, loading: companyLoading } =
    useCompanies();
  const [groups, setGroups] = useState<AttendanceGroup[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      const [groupItems, employeeItems, shiftItems, connectorItems] =
        await Promise.all([
          api.groups(companyId),
          api.employees(companyId),
          api.shifts(companyId),
          api.connectors(companyId),
        ]);
      setGroups(groupItems);
      setEmployees(employeeItems);
      setShifts(shiftItems);
      setConnectors(connectorItems);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "组织数据加载失败");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId]);

  const groupCounts = useMemo(() => {
    const map = new Map<string, number>();
    employees.forEach((employee) => {
      if (employee.status !== "ACTIVE" || !employee.in_attendance) return;
      const groupId = employee.attendance_group_id;
      if (!groupId) return;
      map.set(
        groupId,
        (map.get(groupId) || 0) + 1,
      );
    });
    return map;
  }, [employees]);

  const unassigned = employees.filter(
    (item) =>
      item.status === "ACTIVE" &&
      item.in_attendance &&
      (item.shift_id === "UNASSIGNED" ||
        item.personnel_group_code === "UNASSIGNED"),
  ).length;

  return (
    <div className="page">
      <section className="page-hero">
        <p className="eyebrow">ORGANIZATION & FEISHU</p>
        <h1>组织与考勤</h1>
        <p>
          飞书负责考勤组、人员来源和班次时间；本系统补充规则分组与排班规则。每家公司的连接器和数据域相互隔离。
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
        <button className="btn-secondary" onClick={load} disabled={busy}>
          刷新
        </button>
        <Link className="btn" href="/organization/connectors">
          同步飞书来源
        </Link>
      </div>
      {error && <div className="card error">{error}</div>}
      <div className="metrics">
        <article className="metric">
          <span>考勤组</span>
          <strong>{groups.length}</strong>
          <small>飞书来源快照</small>
        </article>
        <article className="metric">
          <span>参与考勤人员</span>
          <strong>{employees.filter((item) => item.status === "ACTIVE" && item.in_attendance).length}</strong>
          <small>当前公司</small>
        </article>
        <article className="metric">
          <span>班次</span>
          <strong>{shifts.length}</strong>
          <small>可绑定规则</small>
        </article>
        <article className="metric">
          <span>待补组别</span>
          <strong>{unassigned}</strong>
          <small>尚未形成规则三元组</small>
        </article>
      </div>
      <div className="organization-grid">
        <section className="card">
          <div className="card-head">
            <h2>考勤组分布</h2>
            <Link href="/organization/employees">查看人员</Link>
          </div>
          <div className="list">
            {!groups.length ? (
              <div className="empty-state">暂无考勤组快照。</div>
            ) : (
              groups.map((group) => (
                <div className="list-row" key={group.attendance_group_id}>
                  <div>
                    <strong>{group.group_name}</strong>
                    <small className="block-muted mono">
                      {group.attendance_group_id}
                    </small>
                  </div>
                  <span className="badge ok">
                    {groupCounts.get(group.attendance_group_id) || 0} 人
                  </span>
                </div>
              ))
            )}
          </div>
        </section>
        <section className="card">
          <div className="card-head">
            <h2>飞书连接</h2>
            <Link href="/organization/connectors">连接管理</Link>
          </div>
          <div className="list">
            {!connectors.length ? (
              <div className="empty-state">尚未登记机器人连接。</div>
            ) : (
              connectors.map((connector) => (
                <div className="list-row" key={connector.connector_id}>
                  <div>
                    <strong>{connector.connector_name}</strong>
                    <small className="block-muted">
                      {connector.last_sync_at
                        ? `最近同步 ${new Date(
                            connector.last_sync_at,
                          ).toLocaleString("zh-CN")}`
                        : "尚未同步"}
                    </small>
                  </div>
                  <span
                    className={`badge ${
                      connector.status === "ACTIVE" ? "ok" : "error"
                    }`}
                  >
                    {connector.status}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
      <section className="card">
        <div className="card-head">
          <h2>组织维护入口</h2>
          <span className="badge">独立数据域</span>
        </div>
        <div className="shortcut-grid">
          <Link href="/organization/companies" className="shortcut-card">
            <strong>公司租户</strong>
            <span>新增公司、维护飞书租户标识和时区</span>
          </Link>
          <Link href="/organization/connectors" className="shortcut-card">
            <strong>飞书连接</strong>
            <span>配置机器人、查看只读能力与同步状态</span>
          </Link>
          <Link href="/organization/employees" className="shortcut-card">
            <strong>人员与组别</strong>
            <span>核对人员、考勤组、班次，并修正本地组别</span>
          </Link>
          <Link href="/organization/shifts" className="shortcut-card">
            <strong>班次</strong>
            <span>查看飞书班次工作时间和午后规则</span>
          </Link>
        </div>
      </section>
    </div>
  );
}
