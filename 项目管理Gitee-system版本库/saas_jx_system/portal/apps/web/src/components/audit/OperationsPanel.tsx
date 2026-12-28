"use client";

import { useEffect, useState } from "react";
import { FileClock, Loader2, RefreshCw } from "lucide-react";
import { api, HttpError } from "@/lib/api";
import {
  auditActionDescription,
  auditModuleLabel,
  auditResourceLabel,
  auditResultLabel,
} from "@/lib/audit-labels";
import { formatDateTime } from "@/lib/types";

interface AuditItem {
  id: number;
  created_at: string;
  module: string;
  action: string;
  resource_type?: string | null;
  resource_id?: string | null;
  result: string;
  username?: string | null;
  http_status?: number | null;
  error_msg?: string | null;
  before_data?: Record<string, unknown> | null;
  after_data?: Record<string, unknown> | null;
  extra?: Record<string, unknown> | null;
}

interface AuditResponse {
  items: AuditItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

const AUDIT_FIELD_LABELS: Record<string, string> = {
  real_name: "姓名",
  department_name: "部门",
  job_title: "岗位",
  employee_no: "工号",
  employee_status: "员工状态",
  attendance_employee_id: "考勤员工 ID",
  attendance_group_id: "考勤组",
  shift_id: "班次",
  open_id_app_id: "飞书应用",
  open_id_configured: "飞书 Open ID",
};

function employeeAuditDetail(item: AuditItem): string | null {
  const after = item.after_data || {};
  const before = item.before_data || {};
  if (item.action === "employee_profile_refresh") {
    if (item.error_msg) {
      return `失败原因：${item.error_msg}`;
    }
    const changed = Array.isArray(after.changed_fields)
      ? after.changed_fields.map(String)
      : [];
    const source = String(after.refresh_source || "");
    const sourceText =
      source === "employee_query_token" ? "员工详情 Token" : "门户登录凭据";
    if (changed.length) {
      return `已更新：${changed
        .map((key) => AUDIT_FIELD_LABELS[key] || key)
        .join("、")}；刷新来源：${sourceText}`;
    }
    return `已回查人事系统，档案字段无变化；刷新来源：${sourceText}`;
  }
  if (item.action === "employee_profile_confirm") {
    const name = String(after.real_name || before.real_name || "");
    const department = String(after.department_name || before.department_name || "");
    return `确认员工：${name || "—"}${department ? ` · ${department}` : ""}`;
  }
  return null;
}

export default function OperationsPanel({ embedded = false }: { embedded?: boolean }) {
  const [data, setData] = useState<AuditResponse | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async (nextPage = page) => {
    setLoading(true);
    setError(null);
    try {
      setData(
        await api.get<AuditResponse>(
          `/api/v1/iam/audit-logs?page=${nextPage}&page_size=50`
        )
      );
      setPage(nextPage);
    } catch (e) {
      setError(e instanceof HttpError ? e.message : "审计日志加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex items-end justify-between gap-3">
        <div>
          {embedded ? (
            <div className="flex items-center gap-2 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              <FileClock className="w-4 h-4" style={{ color: "var(--accent-primary)" }} />
              IAM 操作记录
            </div>
          ) : (
            <h1 className="page-title">操作审计</h1>
          )}
          <div className="page-subtitle">IAM 用户、角色、授权和敏感操作的完成记录</div>
        </div>
        <button className="btn-ghost" onClick={() => load(page)} disabled={loading}>
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
          刷新
        </button>
      </div>

      <div className="panel hud overflow-hidden">
        <div className="audit-scope-note">
          <i />
          <span>
            列表包含成功操作及本版本开始补充的拒绝、失败事件；历史数据以成功操作为主。
          </span>
        </div>
        <table className="table">
          <thead>
            <tr>
              <th style={{ width: 170 }}>时间</th>
              <th>操作人</th>
              <th>模块 / 动作</th>
              <th>操作说明</th>
              <th>资源</th>
              <th style={{ width: 84 }}>结果</th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan={6} className="text-center py-10" style={{ color: "var(--text-muted)" }}>
                  <Loader2 className="w-5 h-5 animate-spin inline mr-2" /> 正在加载…
                </td>
              </tr>
            )}
            {!loading && error && (
              <tr>
                <td colSpan={6} className="text-center py-10" style={{ color: "var(--accent-danger)" }}>
                  {error}
                </td>
              </tr>
            )}
            {!loading && !error && data?.items.length === 0 && (
              <tr>
                <td colSpan={6} className="text-center py-10" style={{ color: "var(--text-muted)" }}>
                  <FileClock className="w-8 h-8 mx-auto mb-2 opacity-60" /> 暂无审计记录
                </td>
              </tr>
            )}
            {!loading && !error && data?.items.map((item) => (
              <tr key={item.id}>
                <td style={{ color: "var(--text-muted)", fontSize: 13 }}>
                  {formatDateTime(item.created_at, { seconds: true })}
                </td>
                <td>{item.username || "系统"}</td>
                <td className="audit-code-cell">
                  <span className="badge primary mr-2">{item.module}</span>
                  <code>{item.action}</code>
                </td>
                <td className="audit-description-cell">
                  {auditActionDescription(item.module, item.action)}
                  <small>{auditModuleLabel(item.module)}</small>
                  {employeeAuditDetail(item) ? (
                    <small
                      style={{
                        color: item.error_msg
                          ? "var(--accent-danger)"
                          : "var(--text-secondary)",
                      }}
                    >
                      {employeeAuditDetail(item)}
                    </small>
                  ) : null}
                </td>
                <td style={{ color: "var(--text-secondary)" }}>
                  {auditResourceLabel(item.resource_type)}
                  {item.resource_id ? ` #${item.resource_id}` : ""}
                </td>
                <td>
                  <span className={`badge ${item.result === "success" ? "success" : "danger"}`}>
                    {auditResultLabel(item.result)}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {data && data.total_pages > 1 && (
        <div className="flex items-center justify-end gap-2 text-sm">
          <button className="btn-ghost" disabled={page <= 1 || loading} onClick={() => load(page - 1)}>
            上一页
          </button>
          <span style={{ color: "var(--text-muted)" }}>
            {page} / {data.total_pages}
          </span>
          <button
            className="btn-ghost"
            disabled={page >= data.total_pages || loading}
            onClick={() => load(page + 1)}
          >
            下一页
          </button>
        </div>
      )}
    </div>
  );
}
