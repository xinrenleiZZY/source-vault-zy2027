"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import { MonthPicker } from "@/components/CalendarControls";
import {
  api,
  type AttendanceGroup,
  type Employee,
  type ScheduleRun,
  type Shift,
} from "@/lib/attendance-api";

function currentMonth() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

const codeLabels: Record<string, string> = {
  BINDING_NOT_FOUND: "规则绑定缺失",
  BINDING_CONFLICT: "规则绑定冲突",
  RULE_NOT_EFFECTIVE: "规则未生效",
  RULE_CALCULATION_ERROR: "规则计算失败",
};

interface Anomaly {
  employee_id: string;
  employee_name?: string;
  date: string;
  end_date?: string;
  date_count?: number;
  code: string;
  message: string;
  attendance_group_id?: string;
  attendance_group_name?: string;
  shift_id?: string;
  shift_name?: string;
  personnel_group_code?: string;
  technical_detail?: string;
}

function mergeAnomalies(items: Anomaly[]) {
  const merged = new Map<string, Anomaly>();
  items.forEach((item) => {
    const key = [
      item.code,
      item.employee_id,
      item.attendance_group_id || "",
      item.shift_id || "",
      item.personnel_group_code || "",
      item.technical_detail || "",
      item.code === "RULE_CALCULATION_ERROR" ? item.message : "",
    ].join("|");
    const current = merged.get(key);
    if (!current) {
      merged.set(key, {
        ...item,
        end_date: item.end_date || item.date,
        date_count: item.date_count || 1,
      });
      return;
    }
    const dates = [current.date, current.end_date || current.date, item.date, item.end_date || item.date]
      .filter(Boolean)
      .sort();
    current.date = dates[0];
    current.end_date = dates[dates.length - 1];
    current.date_count = (current.date_count || 1) + (item.date_count || 1);
  });
  return [...merged.values()];
}

export default function Anomalies({
  embedded = false,
}: {
  embedded?: boolean;
} = {}) {
  const { companies, companyId, setCompanyId, loading: companyLoading } =
    useCompanies();
  const [month, setMonth] = useState(currentMonth);
  const [runs, setRuns] = useState<ScheduleRun[]>([]);
  const [selectedRunId, setSelectedRunId] = useState("");
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [groups, setGroups] = useState<AttendanceGroup[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      const [runItems, employeeItems, groupItems, shiftItems] = await Promise.all([
        api.runs(companyId, month),
        api.employees(companyId, true),
        api.groups(companyId),
        api.shifts(companyId),
      ]);
      setRuns(runItems);
      setEmployees(employeeItems);
      setGroups(groupItems);
      setShifts(shiftItems);
      setSelectedRunId((current) =>
        runItems.some((item) => item.run_id === current)
          ? current
          : runItems[0]?.run_id || "",
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "排班异常加载失败");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId, month]);

  const selected = runs.find((item) => item.run_id === selectedRunId) || runs[0];
  const anomalies = useMemo(
    () =>
      mergeAnomalies(
        (selected?.anomalies || []) as unknown as Anomaly[],
      ),
    [selected],
  );
  const employeeNames = useMemo(
    () =>
      Object.fromEntries(
        employees.map((item) => [
          item.attendance_employee_id,
          item.employee_name,
        ]),
      ),
    [employees],
  );
  const groupNames = useMemo(
    () =>
      Object.fromEntries(
        groups.map((item) => [
          item.attendance_group_id,
          item.group_name,
        ]),
      ),
    [groups],
  );
  const shiftNames = useMemo(
    () =>
      Object.fromEntries(
        shifts.map((item) => [item.shift_id, item.shift_name]),
      ),
    [shifts],
  );

  const readableMessage = (item: Anomaly) => {
    if (item.code === "BINDING_NOT_FOUND") {
      const legacy = item.message.split("/");
      if (legacy.length === 3) {
        const [groupId, personnelGroup, shiftId] = legacy;
        const employeeName =
          item.employee_name ||
          employeeNames[item.employee_id] ||
          item.employee_id;
        return (
          `员工「${employeeName}」未找到匹配的规则绑定：` +
          `考勤组「${groupNames[groupId] || groupId}」 + ` +
          `班次「${shiftNames[shiftId] || shiftId}」 + ` +
          `规则分组「${personnelGroup}」。请到“规则绑定”创建或启用对应绑定后重新生成排班。`
        );
      }
    }
    return item.message;
  };
  const grouped = useMemo(() => {
    const counts = new Map<string, number>();
    anomalies.forEach((item) => {
      counts.set(item.code, (counts.get(item.code) || 0) + 1);
    });
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  }, [anomalies]);

  return (
    <div className={embedded ? "anomalies-embedded" : "page"}>
      {!embedded ? <section className="page-hero">
        <p className="eyebrow">SCHEDULE ANOMALY</p>
        <h1>排班异常</h1>
        <p>
          异常会阻断对应人员当天的排班生成，常见原因包括规则缺失、重复绑定、规则过期和人工调整违反节假日约束。
        </p>
      </section> : null}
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
        <MonthPicker value={month} onChange={setMonth} ariaLabel="异常月份" />
        <select
          className="select"
          value={selected?.run_id || ""}
          onChange={(event) => setSelectedRunId(event.target.value)}
          disabled={!runs.length}
        >
          {!runs.length && <option value="">无生成任务</option>}
          {runs.map((run) => (
            <option key={run.run_id} value={run.run_id}>
              {new Date(run.created_at).toLocaleString("zh-CN")} ·{" "}
              {run.status}
            </option>
          ))}
        </select>
        <button className="btn-secondary" onClick={load} disabled={busy}>
          刷新
        </button>
        <Link className="btn" href="/hr/attendance/scheduling/calendar?generate=1">
          去一键生成排班
        </Link>
      </div>
      {error && <div className="card error">{error}</div>}
      <div className="metrics">
        <article className="metric">
          <span>本次异常</span>
          <strong>{anomalies.length}</strong>
          <small>阻断的日期单元格</small>
        </article>
        <article className="metric">
          <span>生成人员</span>
          <strong>{selected?.employee_count ?? "—"}</strong>
          <small>本次任务</small>
        </article>
        <article className="metric">
          <span>生成记录</span>
          <strong>{selected?.schedule_count ?? "—"}</strong>
          <small>成功写入本地</small>
        </article>
        <article className="metric">
          <span>任务状态</span>
          <strong className="metric-text">{selected?.status || "未生成"}</strong>
          <small>{month}</small>
        </article>
      </div>
      {anomalies.length === 0 ? (
        <section className="card clean-state">
          <div className="clean-icon">✓</div>
          <h2>{runs.length ? "本次排班没有异常" : "该月份尚未生成排班"}</h2>
          <p>
            {runs.length
              ? "所有参与人员均匹配到有效规则并成功计算。"
              : "请先在排班日历中点击“一键生成排班”。"}
          </p>
        </section>
      ) : (
        <>
          <section className="card">
            <div className="card-head">
              <h2>异常分类</h2>
              <span className="badge error">{anomalies.length} 条</span>
            </div>
            <div className="list">
              {grouped.map(([code, count]) => (
                <div className="list-row" key={code}>
                  <div>
                    <strong>{codeLabels[code] || code}</strong>
                    <small className="block-muted mono">{code}</small>
                  </div>
                  <span className="badge error">{count} 条</span>
                </div>
              ))}
            </div>
          </section>
          <section className="card">
            <div className="card-head">
              <h2>异常明细</h2>
              <span className="badge">{selected?.run_id.slice(0, 8)}</span>
            </div>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>日期</th>
                    <th>人员</th>
                    <th>异常类型</th>
                    <th>说明</th>
                    <th>建议处理</th>
                  </tr>
                </thead>
                <tbody>
                  {anomalies.map((item, index) => (
                    <tr key={`${item.employee_id}-${item.date}-${item.code}-${index}`}>
                      <td className="mono">
                        {item.date}
                        {item.date_count && item.date_count > 1
                          ? ` 至 ${item.end_date || item.date}（${item.date_count} 天）`
                          : ""}
                      </td>
                      <td>
                        <strong>
                          {item.employee_name ||
                            employeeNames[item.employee_id] ||
                            item.employee_id}
                        </strong>
                        <br />
                        <small className="mono">{item.employee_id}</small>
                      </td>
                      <td>{codeLabels[item.code] || item.code}</td>
                      <td className="reason-cell anomaly-reason">
                        {readableMessage(item)}
                      </td>
                      <td>
                        {item.code === "BINDING_NOT_FOUND" ? (
                          <Link className="text-link" href="/rules/bindings">
                            检查规则绑定
                          </Link>
                        ) : item.code === "BINDING_CONFLICT" ? (
                          <Link className="text-link" href="/rules/bindings">
                            调整优先级
                          </Link>
                        ) : (
                          <Link className="text-link" href="/rules">
                            检查规则有效期
                          </Link>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
      <section className="card">
        <div className="card-head">
          <h2>生成历史</h2>
          <span className="badge">{runs.length} 次</span>
        </div>
        {!runs.length ? (
          <div className="empty-state">暂无任务记录。</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>生成时间</th>
                  <th>月份</th>
                  <th>人员</th>
                  <th>排班数</th>
                  <th>异常数</th>
                  <th>状态</th>
                  <th>操作人</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.run_id}>
                    <td>{new Date(run.created_at).toLocaleString("zh-CN")}</td>
                    <td className="mono">{run.month}</td>
                    <td>{run.employee_count}</td>
                    <td>{run.schedule_count}</td>
                    <td>{run.anomaly_count}</td>
                    <td>
                      <span
                        className={`badge ${
                          run.anomaly_count ? "warn" : "ok"
                        }`}
                      >
                        {run.status}
                      </span>
                    </td>
                    <td className="mono">{run.generated_by}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
