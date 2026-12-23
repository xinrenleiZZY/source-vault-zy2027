"use client";

import { useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import {
  DateRangePicker,
  type DateRangeValue,
} from "@/components/CalendarControls";
import Modal from "@/components/Modal";
import { api, type ScheduleSubmission } from "@/lib/attendance-api";

const statusLabels: Record<string, string> = {
  PREVIEW_PASSED: "预演通过",
  BLOCKED: "存在阻断",
  SUBMITTING: "提交中",
  SUBMITTED: "已提交",
  PARTIAL_FAILED: "部分失败",
  FAILED: "失败",
};

function statusTone(status: string) {
  if (["PREVIEW_PASSED", "SUBMITTED"].includes(status)) return "ok";
  if (["BLOCKED", "FAILED", "PARTIAL_FAILED"].includes(status)) return "error";
  return "warn";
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

export default function ScheduleSubmissions({
  embedded = false,
}: {
  embedded?: boolean;
} = {}) {
  const {
    companies,
    companyId,
    setCompanyId,
    loading: companyLoading,
    error: companyError,
    setError,
  } = useCompanies();
  const [dateRange, setDateRange] = useState<DateRangeValue>({
    start: "",
    end: "",
  });
  const [status, setStatus] = useState("");
  const [items, setItems] = useState<ScheduleSubmission[]>([]);
  const [selected, setSelected] = useState<ScheduleSubmission | null>(null);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      setItems(
        await api.scheduleSubmissions(companyId, {
          dateFrom: dateRange.start || undefined,
          dateTo: dateRange.end || undefined,
          status: status || undefined,
          limit: 300,
        }),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "提交记录加载失败");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (companyId) void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId, dateRange.start, dateRange.end, status]);

  const metrics = useMemo(
    () => ({
      total: items.length,
      passed: items.filter((item) => item.status === "PREVIEW_PASSED").length,
      blocked: items.filter((item) => item.status === "BLOCKED").length,
      latest: items[0]?.created_at,
    }),
    [items],
  );
  const dateRangeLabel =
    dateRange.start && dateRange.end
      ? `${dateRange.start} 至 ${dateRange.end}`
      : "全部日期";

  return (
    <div className={embedded ? "schedule-submissions-embedded" : "page"}>
      {!embedded ? (
        <section className="page-hero">
          <p className="eyebrow">FEISHU PUBLISH AUDIT</p>
          <h1>排班提交记录</h1>
          <p>
            记录每次提交前检查、飞书写入结果、成功与失败数量及可读错误原因；
            写入权限关闭时仅保存预演记录。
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
        <div className="submission-date-filter">
          <DateRangePicker
            value={dateRange}
            onChange={setDateRange}
            ariaLabel="提交记录日期区间"
            className="submission-date-range"
          />
          {(dateRange.start || dateRange.end) && (
            <button
              type="button"
              className="text-button"
              onClick={() => setDateRange({ start: "", end: "" })}
            >
              全部日期
            </button>
          )}
        </div>
        <select
          className="select"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          aria-label="提交状态"
        >
          <option value="">全部状态</option>
          <option value="PREVIEW_PASSED">预演通过</option>
          <option value="BLOCKED">存在阻断</option>
          <option value="SUBMITTED">已提交</option>
          <option value="PARTIAL_FAILED">部分失败</option>
          <option value="FAILED">失败</option>
        </select>
        <button className="btn-secondary" onClick={load} disabled={busy}>
          刷新
        </button>
      </div>

      {companyError && <div className="card error">{companyError}</div>}

      <div className="metrics">
        <article className="metric">
          <span>提交记录</span>
          <strong>{metrics.total}</strong>
          <small>{dateRangeLabel}</small>
        </article>
        <article className="metric">
          <span>预演通过</span>
          <strong>{metrics.passed}</strong>
          <small>可作为正式提交候选</small>
        </article>
        <article className="metric">
          <span>存在阻断</span>
          <strong>{metrics.blocked}</strong>
          <small>需重新生成或处理异常</small>
        </article>
        <article className="metric">
          <span>最近提交</span>
          <strong className="metric-text">
            {metrics.latest ? formatTime(metrics.latest) : "暂无记录"}
          </strong>
          <small>操作与结果全程留痕</small>
        </article>
      </div>

      <section className="card">
        <div className="card-head">
          <div>
            <p className="eyebrow">SUBMISSION HISTORY</p>
            <h2>飞书排班提交历史</h2>
          </div>
          <span className="badge">{items.length} 条</span>
        </div>
        {!items.length ? (
          <div className="empty-state">
            当前日期区间暂无提交记录。请在月度排班中点击“创建飞书排班”执行预演。
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>提交时间</th>
                  <th>月份</th>
                  <th>状态</th>
                  <th>人员 / 排班</th>
                  <th>预计新增</th>
                  <th>预计修改</th>
                  <th>跳过</th>
                  <th>阻断</th>
                  <th>错误</th>
                  <th>操作人</th>
                  <th>飞书操作人</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.submission_id}>
                    <td className="mono">{formatTime(item.created_at)}</td>
                    <td className="mono">{item.month}</td>
                    <td>
                      <span className={`badge ${statusTone(item.status)}`}>
                        {statusLabels[item.status] || item.status}
                      </span>
                    </td>
                    <td>
                      {item.employee_count} 人 / {item.schedule_count} 条
                    </td>
                    <td>{item.preview.add_count || 0}</td>
                    <td>{item.preview.update_count || 0}</td>
                    <td>{item.preview.skip_count || 0}</td>
                    <td>{item.preview.blocked_count || 0}</td>
                    <td>
                      {item.errors?.length ? (
                        <span className="badge error">
                          {item.errors.length} 项
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td>
                      <strong>{item.created_by_name || item.created_by}</strong>
                      <small className="mono table-subline">{item.created_by}</small>
                    </td>
                    <td>
                      <strong>{item.operator_name || "未选择"}</strong>
                      <small className="mono table-subline">
                        {item.operator_user_id || "—"}
                      </small>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => setSelected(item)}
                      >
                        查看详情
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <Modal
        open={Boolean(selected)}
        title={`排班提交详情 · ${selected?.month || ""}`}
        eyebrow="SUBMISSION DETAIL"
        description="展示提交前检查、飞书写入结果和结构化错误原因。"
        size="xl"
        onClose={() => setSelected(null)}
      >
        {selected && (
          <div className="submission-detail">
            <div className="submission-detail-meta">
              <div>
                <span>提交 ID</span>
                <strong className="mono">{selected.submission_id}</strong>
              </div>
              <div>
                <span>操作人</span>
                <strong>{selected.created_by_name || selected.created_by}</strong>
              </div>
              <div>
                <span>提交时间</span>
                <strong>{formatTime(selected.created_at)}</strong>
              </div>
              <div>
                <span>状态</span>
                <strong>
                  {statusLabels[selected.status] || selected.status}
                </strong>
              </div>
            </div>
            <div className="submission-checks">
              {selected.checks.map((check) => (
                <div
                  key={check.code}
                  className={`submission-check is-${check.status.toLowerCase()}`}
                >
                  <span>{check.status === "PASS" ? "✓" : "!"}</span>
                  <div>
                    <strong>{check.label}</strong>
                    <small>{check.message}</small>
                    {check.examples?.length ? (
                      <ul>
                        {check.examples.map((example) => (
                          <li key={`${example.employee_id}-${example.dates}`}>
                            {example.employee_name}：{example.dates}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                  <b>{check.count}</b>
                </div>
              ))}
            </div>
            <div className="submission-preview-metrics">
              <article>
                <span>预计新增</span>
                <strong>{selected.preview.add_count || 0}</strong>
              </article>
              <article>
                <span>预计修改</span>
                <strong>{selected.preview.update_count || 0}</strong>
              </article>
              <article>
                <span>跳过</span>
                <strong>{selected.preview.skip_count || 0}</strong>
              </article>
              <article>
                <span>阻断</span>
                <strong>{selected.preview.blocked_count || 0}</strong>
              </article>
            </div>
            {selected.errors?.length ? (
              <div className="submission-error-list">
                <div className="submission-error-head">
                  <strong>错误原因</strong>
                  <span>{selected.errors.length} 项</span>
                </div>
                {selected.errors.map((item, index) => (
                  <article key={`${item.code}-${item.user_id || index}`}>
                    <div>
                      <strong>
                        {item.employee_name || item.user_id || "飞书接口错误"}
                      </strong>
                      <span>{item.code}</span>
                    </div>
                    <p>{item.reason}</p>
                    {item.dates?.length ? (
                      <small>影响日期：{item.dates.join("、")}</small>
                    ) : null}
                    {item.raw_message ? <code>{item.raw_message}</code> : null}
                  </article>
                ))}
              </div>
            ) : null}
          </div>
        )}
      </Modal>
    </div>
  );
}
