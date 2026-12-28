"use client";

import { Fragment, useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import { api, type AuditEvent } from "@/lib/attendance-api";

const actionLabels: Record<string, string> = {
  "api.read": "查询",
  "api.create": "新增",
  "api.update": "修改",
  "api.delete": "删除",
  "api.failed": "请求失败",
  "api.request": "接口请求",
  "company.create": "创建公司",
  "connector.create": "创建飞书连接",
  "connector.update": "更新机器人配置",
  "connector.delete": "删除机器人配置",
  "connector.sync": "同步飞书数据",
  "connector.auto_sync": "自动同步飞书数据",
  "rule.create": "创建排班规则",
  "rule.publish": "发布排班规则",
  "rule.update": "编辑排班规则",
  "rule.delete": "删除排班规则",
  "binding.create": "创建规则绑定",
  "binding.update": "编辑规则绑定",
  "binding.delete": "删除规则绑定",
  "calendar.create": "新增日历覆盖",
  "calendar.update": "修改日历覆盖",
  "calendar.delete": "删除日历覆盖",
  "calendar.sync": "同步日历覆盖",
  "calendar.holiday.update": "更新法定节假日",
  "adjustment.create": "创建人工调整",
  "adjustment.approve": "审批人工调整",
  "adjustment.reject": "驳回人工调整",
  "adjustment.cancel": "撤销人工调整",
  "employee.assignment.update": "调整人员分配",
  "employee.assignment.remove": "移除人员分配",
  "employee.profile.query": "Token 查询员工资料",
  "schedule.generate": "生成排班",
  "schedule.export": "导出排班",
  "schedule.submission.preview": "飞书排班预演",
  "schedule.submission.blocked": "飞书排班提交阻断",
  "schedule.task.create": "创建排班任务",
  "schedule.task.cancel": "取消排班任务",
  "schedule.task.retry_failed": "重试排班失败项",
  "schedule.task.completed": "排班任务完成",
  "schedule.approver.sync": "同步审核人候选",
  "schedule.approver.select": "选择固定审核人",
  "worktime.calculate": "计算月度工时",
  "worktime.export": "导出月度工时",
  "worktime.scheduler.complete": "执行工时定时计算",
};

const sinceOptions = [
  { value: "", label: "全部时间" },
  { value: "1h", label: "最近 1 小时" },
  { value: "24h", label: "最近 24 小时" },
  { value: "7d", label: "最近 7 天" },
  { value: "30d", label: "最近 30 天" },
];

function sinceIso(value: string) {
  if (!value) return undefined;
  const hours = value === "1h" ? 1 : value === "24h" ? 24 : value === "7d" ? 168 : 720;
  return new Date(Date.now() - hours * 3_600_000).toISOString();
}

function formatTime(value: string) {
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

function actionTone(action: string, status?: number | null) {
  if ((status || 0) >= 400 || action === "api.failed") return "error";
  if (action.includes("delete") || action.includes("remove")) return "error";
  if (action.includes("update") || action.includes("approve")) return "warn";
  if (
    action.includes("create") ||
    action.includes("generate") ||
    action.includes("preview")
  ) {
    return "ok";
  }
  return "";
}

function DetailValue({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === "") return <>—</>;
  if (typeof value === "object") {
    return <code>{JSON.stringify(value, null, 2)}</code>;
  }
  return <>{String(value)}</>;
}

export default function AuditLogs() {
  const {
    companies,
    companyId,
    setCompanyId,
    loading: companyLoading,
    error: companyError,
    setError,
  } = useCompanies();
  const [items, setItems] = useState<AuditEvent[]>([]);
  const [action, setAction] = useState("");
  const [eventKind, setEventKind] = useState("");
  const [operator, setOperator] = useState("");
  const [search, setSearch] = useState("");
  const [since, setSince] = useState("24h");
  const [busy, setBusy] = useState(false);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  const load = async () => {
    setBusy(true);
    setError("");
    try {
      setItems(
        await api.auditEvents({
          companyId: companyId || undefined,
          action: action || undefined,
          operator: operator.trim() || undefined,
          q: search.trim() || undefined,
          since: sinceIso(since),
          limit: 300,
        }),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "审计日志加载失败");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!companyLoading) void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyLoading, companyId, action, since]);

  const filtered = useMemo(
    () =>
      eventKind
        ? items.filter((item) => item.event_kind === eventKind)
        : items,
    [eventKind, items],
  );

  const metrics = useMemo(
    () => ({
      total: filtered.length,
      business: filtered.filter((item) => item.event_kind === "BUSINESS").length,
      failed: filtered.filter((item) => (item.status_code || 0) >= 400).length,
      operators: new Set(filtered.map((item) => item.portal_uid)).size,
    }),
    [filtered],
  );

  const actionOptions = useMemo(() => {
    const values = new Set([
      ...Object.keys(actionLabels),
      ...items.map((item) => item.action),
    ]);
    return [...values].sort();
  }, [items]);

  const toggle = (id: string) => {
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  return (
    <div className="page audit-page">
      <section className="page-hero">
        <p className="eyebrow">SECURITY & COMPLIANCE</p>
        <h1>审计日志</h1>
        <p>
          记录所有业务 API 访问及关键管理动作，包含操作人、时间、请求路径、状态码和客户端 IP。
        </p>
      </section>

      <div className="audit-note">
        <span>i</span>
        <div>
          <strong>IP 来源说明</strong>
          <p>
            优先读取网关转发的 <code>X-Forwarded-For</code> 或{" "}
            <code>X-Real-IP</code>；直连 Docker 时可能记录为 NAT
            网关地址。操作人来自企业门户 JWT 校验后注入的可信身份头。
            修复前历史日志中的 <code>192.168.112.4</code>{" "}
            为 Web 容器地址，不会回写修改。
          </p>
        </div>
      </div>

      <div className="toolbar audit-toolbar">
        <select
          className="select"
          value={companyId}
          onChange={(event) => setCompanyId(event.target.value)}
          disabled={companyLoading || !companies.length}
          aria-label="审计公司"
        >
          {!companies.length && <option value="">暂无公司</option>}
          {companies.map((company) => (
            <option key={company.company_id} value={company.company_id}>
              {company.company_name}
            </option>
          ))}
        </select>
        <select
          className="select"
          value={action}
          onChange={(event) => setAction(event.target.value)}
          aria-label="动作筛选"
        >
          <option value="">全部动作</option>
          {actionOptions.map((item) => (
            <option key={item} value={item}>
              {actionLabels[item] || item}
            </option>
          ))}
        </select>
        <select
          className="select"
          value={eventKind}
          onChange={(event) => setEventKind(event.target.value)}
          aria-label="日志类型"
        >
          <option value="">全部日志</option>
          <option value="REQUEST">API 请求</option>
          <option value="BUSINESS">业务动作</option>
        </select>
        <input
          className="input audit-operator-input"
          value={operator}
          onChange={(event) => setOperator(event.target.value)}
          placeholder="操作人姓名或 UID"
          aria-label="操作人"
        />
        <input
          className="input audit-search-input"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") void load();
          }}
          placeholder="搜索动作、路径、IP、对象"
          aria-label="搜索审计日志"
        />
        <select
          className="select"
          value={since}
          onChange={(event) => setSince(event.target.value)}
          aria-label="时间范围"
        >
          {sinceOptions.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <button className="btn-secondary" onClick={load} disabled={busy}>
          查询
        </button>
      </div>

      {companyError && <div className="card error">{companyError}</div>}

      <div className="metrics">
        <article className="metric">
          <span>当前日志</span>
          <strong>{metrics.total}</strong>
          <small>筛选结果</small>
        </article>
        <article className="metric">
          <span>业务动作</span>
          <strong>{metrics.business}</strong>
          <small>结构化变更记录</small>
        </article>
        <article className="metric">
          <span>失败请求</span>
          <strong>{metrics.failed}</strong>
          <small>HTTP 4xx / 5xx</small>
        </article>
        <article className="metric">
          <span>操作人员</span>
          <strong>{metrics.operators}</strong>
          <small>当前结果</small>
        </article>
      </div>

      <section className="card">
        <div className="card-head">
          <div>
            <p className="eyebrow">AUDIT TRAIL</p>
            <h2>操作记录</h2>
          </div>
          <span className="badge">{busy ? "加载中…" : `${filtered.length} 条`}</span>
        </div>
        {!filtered.length && !busy ? (
          <div className="empty-state">当前筛选范围暂无审计记录。</div>
        ) : (
          <div className="table-wrap audit-table-wrap">
            <table className="table audit-table">
              <thead>
                <tr>
                  <th>时间</th>
                  <th>操作人</th>
                  <th>动作</th>
                  <th>请求 / 对象</th>
                  <th>状态</th>
                  <th>IP</th>
                  <th>耗时</th>
                  <th>详情</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((item) => {
                  const open = expanded.has(item.audit_id);
                  return (
                    <Fragment key={item.audit_id}>
                      <tr>
                        <td className="mono audit-time">
                          {formatTime(item.created_at)}
                        </td>
                        <td>
                          <strong>{item.operator_name || item.portal_uid}</strong>
                          <small className="mono table-subline">
                            {item.portal_uid}
                          </small>
                        </td>
                        <td>
                          <span
                            className={`badge ${actionTone(
                              item.action,
                              item.status_code,
                            )}`}
                          >
                            {actionLabels[item.action] || item.action}
                          </span>
                          <small className="mono table-subline">
                            {item.action}
                          </small>
                        </td>
                        <td>
                          <span className="audit-request">
                            {item.http_method ? (
                              <b>{item.http_method}</b>
                            ) : null}
                            {item.request_path || item.object_id}
                          </span>
                          <small>{item.object_type}</small>
                        </td>
                        <td>
                          <span
                            className={`badge ${
                              (item.status_code || 0) >= 400 ? "error" : "ok"
                            }`}
                          >
                            {item.status_code || "记录"}
                          </span>
                        </td>
                        <td className="mono">{item.ip_address || "—"}</td>
                        <td className="mono">
                          {item.duration_ms == null ? "—" : `${item.duration_ms} ms`}
                        </td>
                        <td>
                          <button
                            type="button"
                            className="text-button"
                            onClick={() => toggle(item.audit_id)}
                            aria-expanded={open}
                          >
                            {open ? "收起" : "展开"}
                          </button>
                        </td>
                      </tr>
                      {open && (
                        <tr className="audit-detail-row">
                          <td colSpan={8}>
                            <div className="audit-detail">
                              <div>
                                <span>审计 ID</span>
                                <code>{item.audit_id}</code>
                              </div>
                              <div>
                                <span>请求 ID</span>
                                <code>{item.request_id || "—"}</code>
                              </div>
                              <div>
                                <span>公司</span>
                                <code>{item.company_id}</code>
                              </div>
                              <div>
                                <span>对象</span>
                                <code>{item.object_type} / {item.object_id}</code>
                              </div>
                              <div className="span-2">
                                <span>结构化详情</span>
                                <div className="audit-detail-grid">
                                  {Object.entries(item.detail || {}).map(
                                    ([key, value]) => (
                                      <div key={key}>
                                        <small>{key}</small>
                                        <DetailValue value={value} />
                                      </div>
                                    ),
                                  )}
                                </div>
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
