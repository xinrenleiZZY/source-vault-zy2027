"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import {
  api,
  type AttendanceGroup,
  type Binding,
  type Employee,
  type Rule,
  type Shift,
} from "@/lib/attendance-api";

type SearchKind = "人员" | "规则" | "绑定" | "班次";

interface SearchResult {
  kind: SearchKind;
  title: string;
  detail: string;
  meta: string;
  href: string;
}

export default function SearchCenter() {
  const { companies, companyId, setCompanyId, loading: companyLoading } =
    useCompanies();
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState<"全部" | SearchKind>("全部");
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [rules, setRules] = useState<Rule[]>([]);
  const [bindings, setBindings] = useState<Binding[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [groups, setGroups] = useState<AttendanceGroup[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!companyId) return;
    let cancelled = false;
    setLoading(true);
    setError("");
    Promise.all([
      api.employees(companyId),
      api.rules(companyId),
      api.bindings(companyId),
      api.shifts(companyId),
      api.groups(companyId),
    ])
      .then(([employeeItems, ruleItems, bindingItems, shiftItems, groupItems]) => {
        if (cancelled) return;
        setEmployees(employeeItems);
        setRules(ruleItems);
        setBindings(bindingItems);
        setShifts(shiftItems);
        setGroups(groupItems);
      })
      .catch((exc) => {
        if (!cancelled) {
          setError(exc instanceof Error ? exc.message : "搜索索引加载失败");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [companyId]);

  const groupNames = useMemo(
    () =>
      Object.fromEntries(
        groups.map((item) => [item.attendance_group_id, item.group_name]),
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
  const ruleNames = useMemo(
    () =>
      Object.fromEntries(
        rules.map((item) => [item.rule_id, item.rule_name]),
      ),
    [rules],
  );

  const results = useMemo<SearchResult[]>(() => {
    const all: SearchResult[] = [
      ...employees.map((item) => ({
        kind: "人员" as const,
        title: item.employee_name,
        detail: `${item.department_name || "未分部门"} · ${
          item.attendance_group_id
            ? groupNames[item.attendance_group_id] ||
              item.attendance_group_id
            : "未参与考勤"
        }`,
        meta: `${item.attendance_employee_id} · ${item.personnel_group_code}`,
        href: "/organization/employees",
      })),
      ...rules.map((item) => ({
        kind: "规则" as const,
        title: item.rule_name,
        detail: `${item.rule_code} · ${String(
          item.definition.mode || "未定义类型",
        )}`,
        meta: `V${item.version} · ${item.status} · ${item.effective_from} 起`,
        href: "/rules",
      })),
      ...bindings.map((item) => ({
        kind: "绑定" as const,
        title: `${groupNames[item.attendance_group_id] || item.attendance_group_id} / ${
          item.personnel_group_code
        }`,
        detail: `${
          shiftNames[item.shift_id] || item.shift_id
        } · ${ruleNames[item.rule_id] || item.rule_id}`,
        meta: `优先级 ${item.priority} · ${item.effective_from} 起`,
        href: "/rules/bindings",
      })),
      ...shifts.map((item) => ({
        kind: "班次" as const,
        title: item.shift_name,
        detail: `${Object.keys(item.rules || {}).length} 项飞书规则字段`,
        meta: item.shift_id,
        href: "/organization/shifts",
      })),
    ];
    const keyword = query.trim().toLowerCase();
    return all.filter((item) => {
      if (kind !== "全部" && item.kind !== kind) return false;
      if (!keyword) return false;
      return [item.title, item.detail, item.meta].some((value) =>
        value.toLowerCase().includes(keyword),
      );
    });
  }, [bindings, employees, groupNames, kind, query, ruleNames, rules, shiftNames, shifts]);

  return (
    <div className="page search-center-page">
      <section className="page-hero search-hero">
        <p className="eyebrow">OVERVIEW / SEARCH CENTER</p>
        <h1>搜索中心</h1>
        <p>跨人员、排班规则、规则绑定和班次快速定位，后续模块也可以在这里扩展统一检索。</p>
        <div className="search-command">
          <span aria-hidden="true">⌕</span>
          <input
            data-autofocus
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="输入姓名、人员 UID、规则、组别或班次"
            aria-label="全局搜索"
          />
          {query && (
            <button type="button" aria-label="清空搜索" onClick={() => setQuery("")}>
              ×
            </button>
          )}
        </div>
      </section>

      <div className="toolbar search-toolbar">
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
        <div className="search-kind-tabs" role="group" aria-label="搜索类型">
          {(["全部", "人员", "规则", "绑定", "班次"] as const).map((item) => (
            <button
              type="button"
              key={item}
              className={kind === item ? "is-active" : ""}
              onClick={() => setKind(item)}
            >
              {item}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="card error">{error}</div>}
      {loading && <div className="card search-loading">正在建立搜索索引…</div>}

      {!query.trim() ? (
        <section className="card search-empty-state">
          <span className="search-empty-icon">⌕</span>
          <h2>从一个关键词开始</h2>
          <p>
            当前索引包含 {employees.length} 位人员、{rules.length} 条规则、
            {bindings.length} 条绑定和 {shifts.length} 个班次。
          </p>
          <div className="search-suggestions">
            {["UNASSIGNED", "CYCLE_PATTERN", "仓库", "大小周"].map((item) => (
              <button type="button" key={item} onClick={() => setQuery(item)}>
                {item}
              </button>
            ))}
          </div>
        </section>
      ) : (
        <section className="card">
          <div className="card-head">
            <div>
              <p className="eyebrow">RESULTS</p>
              <h2>搜索结果</h2>
            </div>
            <span className="badge">{results.length} 条</span>
          </div>
          {!results.length ? (
            <div className="empty-state">没有匹配“{query}”的记录。</div>
          ) : (
            <div className="search-results">
              {results.slice(0, 100).map((item, index) => (
                <Link
                  className="search-result"
                  href={item.href}
                  key={`${item.kind}-${item.meta}-${index}`}
                >
                  <span className={`search-result-kind kind-${item.kind}`}>
                    {item.kind}
                  </span>
                  <span className="search-result-copy">
                    <strong>{item.title}</strong>
                    <span>{item.detail}</span>
                    <small>{item.meta}</small>
                  </span>
                  <span className="search-result-arrow">→</span>
                </Link>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
