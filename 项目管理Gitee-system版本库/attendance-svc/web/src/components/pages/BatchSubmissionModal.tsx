"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Modal from "@/components/Modal";
import {
  MonthRangePicker,
  type MonthRangeValue,
} from "@/components/CalendarControls";
import {
  api,
  type Company,
  type ScheduleSubmission,
} from "@/lib/attendance-api";

interface BatchRow {
  key: string;
  companyId: string;
  month: string;
  status: "WAITING" | "PREVIEWING" | "READY" | "SUBMITTING" | "DONE" | "ERROR";
  submission?: ScheduleSubmission;
  error?: string;
}

interface BatchSubmissionModalProps {
  open: boolean;
  companies: Company[];
  initialCompanyId: string;
  initialMonth: string;
  writeEnabled: boolean;
  onClose: () => void;
  onCompleted: () => Promise<void> | void;
}

function monthsBetween(start: string, end: string) {
  const [startYear, startMonth] = start.split("-").map(Number);
  const [endYear, endMonth] = end.split("-").map(Number);
  const first = startYear * 12 + startMonth - 1;
  const last = endYear * 12 + endMonth - 1;
  const from = Math.min(first, last);
  const to = Math.max(first, last);
  return Array.from({ length: to - from + 1 }, (_, index) => {
    const serial = from + index;
    return `${Math.floor(serial / 12)}-${String((serial % 12) + 1).padStart(
      2,
      "0",
    )}`;
  });
}

const statusLabels: Record<BatchRow["status"], string> = {
  WAITING: "待预演",
  PREVIEWING: "预演中",
  READY: "预演完成",
  SUBMITTING: "提交中",
  DONE: "已处理",
  ERROR: "失败",
};

export default function BatchSubmissionModal({
  open,
  companies,
  initialCompanyId,
  initialMonth,
  writeEnabled,
  onClose,
  onCompleted,
}: BatchSubmissionModalProps) {
  const [selectedCompanyIds, setSelectedCompanyIds] = useState<string[]>([]);
  const companySelectorRef = useRef<HTMLDivElement>(null);
  const [companySelectorOpen, setCompanySelectorOpen] = useState(false);
  const [monthRange, setMonthRange] = useState<MonthRangeValue>({
    start: initialMonth,
    end: initialMonth,
  });
  const [rows, setRows] = useState<BatchRow[]>([]);
  const [selectedKey, setSelectedKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setSelectedCompanyIds(initialCompanyId ? [initialCompanyId] : []);
    setMonthRange({ start: initialMonth, end: initialMonth });
    setRows([]);
    setSelectedKey("");
    setError("");
    setCompanySelectorOpen(false);
  }, [initialCompanyId, initialMonth, open]);

  useEffect(() => {
    if (!companySelectorOpen) return;
    const closeOutside = (event: PointerEvent) => {
      const target = event.target as Node;
      if (!companySelectorRef.current?.contains(target)) {
        setCompanySelectorOpen(false);
      }
    };
    const closeEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setCompanySelectorOpen(false);
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeEscape);
    };
  }, [companySelectorOpen]);

  const companyNames = useMemo(
    () =>
      Object.fromEntries(
        companies.map((company) => [
          company.company_id,
          company.company_name,
        ]),
      ),
    [companies],
  );
  const companySummary = useMemo(() => {
    if (!selectedCompanyIds.length) return "请选择公司";
    if (selectedCompanyIds.length === 1) {
      return companyNames[selectedCompanyIds[0]] || selectedCompanyIds[0];
    }
    if (selectedCompanyIds.length === companies.length) {
      return `全部 ${companies.length} 家公司`;
    }
    return `已选 ${selectedCompanyIds.length} 家公司`;
  }, [companies.length, companyNames, selectedCompanyIds]);
  const months = useMemo(
    () => monthsBetween(monthRange.start, monthRange.end),
    [monthRange.end, monthRange.start],
  );
  const selected = rows.find((row) => row.key === selectedKey) || null;
  const previewReady =
    rows.length > 0 &&
    rows.every(
      (row) =>
        row.submission?.status === "PREVIEW_PASSED" && row.status === "READY",
    );
  const summary = {
    add: rows.reduce(
      (sum, row) => sum + (row.submission?.preview.add_count || 0),
      0,
    ),
    skipped: rows.reduce(
      (sum, row) => sum + (row.submission?.preview.skip_count || 0),
      0,
    ),
    blocked: rows.reduce(
      (sum, row) => sum + (row.submission?.preview.blocked_count || 0),
      0,
    ),
    failed: rows.filter((row) => row.status === "ERROR").length,
  };

  const toggleCompany = (companyId: string) => {
    setRows([]);
    setSelectedKey("");
    setSelectedCompanyIds((current) =>
      current.includes(companyId)
        ? current.filter((item) => item !== companyId)
        : [...current, companyId],
    );
  };

  const runPreview = async () => {
    setError("");
    if (!selectedCompanyIds.length) {
      setError("请至少选择一家公司。");
      return;
    }
    if (!monthRange.start || !monthRange.end) {
      setError("请选择完整的月份区间。");
      return;
    }
    const initialRows = selectedCompanyIds.flatMap((companyId) =>
      months.map((month) => ({
        key: `${companyId}:${month}`,
        companyId,
        month,
        status: "WAITING" as const,
      })),
    );
    setRows(initialRows);
    setBusy(true);
    for (const initial of initialRows) {
      setRows((current) =>
        current.map((row) =>
          row.key === initial.key ? { ...row, status: "PREVIEWING" } : row,
        ),
      );
      try {
        const submission = await api.previewScheduleSubmission(
          initial.companyId,
          initial.month,
          [],
        );
        setRows((current) =>
          current.map((row) =>
            row.key === initial.key
              ? { ...row, status: "READY", submission }
              : row,
          ),
        );
        setSelectedKey((current) => current || initial.key);
      } catch (exc) {
        setRows((current) =>
          current.map((row) =>
            row.key === initial.key
              ? {
                  ...row,
                  status: "ERROR",
                  error:
                    exc instanceof Error ? exc.message : "预演失败",
                }
              : row,
          ),
        );
      }
    }
    setBusy(false);
    await onCompleted();
  };

  const submitBatch = async () => {
    if (!previewReady) return;
    setBusy(true);
    setError("");
    for (const row of rows) {
      if (!row.submission) continue;
      setRows((current) =>
        current.map((item) =>
          item.key === row.key ? { ...item, status: "SUBMITTING" } : item,
        ),
      );
      try {
        const result = await api.submitScheduleSubmission(
          row.companyId,
          row.month,
          row.submission.submission_id,
          [],
        );
        setRows((current) =>
          current.map((item) =>
            item.key === row.key
              ? { ...item, status: "DONE", submission: result }
              : item,
          ),
        );
      } catch (exc) {
        setRows((current) =>
          current.map((item) =>
            item.key === row.key
              ? {
                  ...item,
                  status: "ERROR",
                  error:
                    exc instanceof Error ? exc.message : "提交失败",
                }
              : item,
          ),
        );
      }
    }
    setBusy(false);
    await onCompleted();
  };

  return (
    <Modal
      open={open}
      title="创建飞书排班"
      eyebrow="BATCH FEISHU SCHEDULE"
      description="选择公司和月份区间后按“公司×月份”逐项预演，全部通过后可批量提交。"
      size="xl"
      onClose={onClose}
    >
      <div className="batch-submission-modal">
        <section className="batch-submission-config">
          <div className="batch-config-field batch-config-company">
            <label>公司</label>
            <div className="batch-company-select" ref={companySelectorRef}>
              <button
                type="button"
                className="select batch-company-trigger"
                aria-expanded={companySelectorOpen}
                onClick={() =>
                  setCompanySelectorOpen((current) => !current)
                }
              >
                <span>{companySummary}</span>
                <i>⌄</i>
              </button>
              {companySelectorOpen && (
                <div className="batch-company-panel">
                  <div className="batch-company-panel-head">
                    <strong>选择公司</strong>
                    <div>
                      <button
                        type="button"
                        className="text-button"
                        onClick={() =>
                          setSelectedCompanyIds(
                            companies.map((company) => company.company_id),
                          )
                        }
                      >
                        全选
                      </button>
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => setSelectedCompanyIds([])}
                      >
                        清空
                      </button>
                    </div>
                  </div>
                  <div className="batch-company-panel-list">
                    {companies.map((company) => (
                      <label
                        key={company.company_id}
                        className={
                          selectedCompanyIds.includes(company.company_id)
                            ? "selected"
                            : ""
                        }
                      >
                        <input
                          type="checkbox"
                          checked={selectedCompanyIds.includes(
                            company.company_id,
                          )}
                          onChange={() => toggleCompany(company.company_id)}
                        />
                        <span>{company.company_name}</span>
                      </label>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
          <div className="batch-config-field batch-config-months">
            <label>月份区间</label>
            <MonthRangePicker
              value={monthRange}
              onChange={(value) => {
                setMonthRange(value);
                setRows([]);
                setSelectedKey("");
              }}
              ariaLabel="创建飞书排班月份区间"
              maxMonths={13}
            />
          </div>
          <span className="batch-config-count">
            {selectedCompanyIds.length} 公司 · {months.length} 个月 ·{" "}
            {selectedCompanyIds.length * months.length} 项
          </span>
          <button
            type="button"
            className="btn batch-config-preview"
            onClick={runPreview}
            disabled={busy}
          >
            {busy && rows.some((row) => row.status === "PREVIEWING")
              ? "批量预演中…"
              : "批量预演"}
          </button>
        </section>

        {error && <div className="modal-message error">{error}</div>}

        <div className="submission-preview-metrics">
          <article>
            <span>预计新增</span>
            <strong>{summary.add}</strong>
          </article>
          <article>
            <span>跳过</span>
            <strong>{summary.skipped}</strong>
          </article>
          <article>
            <span>阻断</span>
            <strong>{summary.blocked}</strong>
          </article>
          <article>
            <span>失败项</span>
            <strong>{summary.failed}</strong>
          </article>
        </div>

        {!rows.length ? (
          <div className="empty-state">
            选择范围和月份后点击“批量预演”。
          </div>
        ) : (
          <div className="table-wrap batch-submission-table">
            <table className="table">
              <thead>
                <tr>
                  <th>公司</th>
                  <th>月份</th>
                  <th>状态</th>
                  <th>飞书操作人</th>
                  <th>新增 / 跳过 / 阻断</th>
                  <th>说明</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.key}>
                    <td>{companyNames[row.companyId] || row.companyId}</td>
                    <td className="mono">{row.month}</td>
                    <td>
                      <span
                        className={`badge ${
                          row.submission?.status === "SUBMITTED"
                            ? "ok"
                            : row.status === "ERROR"
                              ? "error"
                              : row.submission?.status === "BLOCKED"
                                ? "warn"
                                : ""
                        }`}
                      >
                        {row.submission?.status === "SUBMITTED"
                          ? "已提交"
                          : row.submission?.status === "BLOCKED"
                            ? "存在阻断"
                            : statusLabels[row.status]}
                      </span>
                    </td>
                    <td>
                      {row.submission?.operator_name ||
                        row.submission?.preview.operator_name ||
                        "—"}
                    </td>
                    <td>
                      {row.submission
                        ? `${row.submission.preview.add_count} / ${row.submission.preview.skip_count} / ${row.submission.preview.blocked_count}`
                        : "—"}
                    </td>
                    <td className="reason-cell">
                      {row.error ||
                        row.submission?.errors?.[0]?.reason ||
                        row.submission?.checks.find(
                          (check) => check.status === "BLOCK",
                        )?.message ||
                        "—"}
                    </td>
                    <td>
                      {row.submission ? (
                        <button
                          type="button"
                          className="text-button"
                          onClick={() => setSelectedKey(row.key)}
                        >
                          查看详情
                        </button>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {selected?.submission && (
          <section className="batch-submission-detail">
            <div className="batch-submission-detail-head">
              <strong>
                {companyNames[selected.companyId] || selected.companyId} ·{" "}
                {selected.month}
              </strong>
              <span>{selected.submission.submission_id}</span>
            </div>
            <div className="submission-checks">
              {selected.submission.checks.map((check) => (
                <div
                  key={check.code}
                  className={`submission-check is-${check.status.toLowerCase()}`}
                >
                  <span>{check.status === "PASS" ? "✓" : "!"}</span>
                  <div>
                    <strong>{check.label}</strong>
                    <small>{check.message}</small>
                  </div>
                  <b>{check.count}</b>
                </div>
              ))}
            </div>
            {selected.submission.errors?.length ? (
              <div className="submission-error-list">
                {selected.submission.errors.map((item, index) => (
                  <article key={`${item.code}-${index}`}>
                    <p>{item.reason}</p>
                  </article>
                ))}
              </div>
            ) : null}
          </section>
        )}

        <div className="submission-writer-note">
          <strong>
            {writeEnabled ? "飞书排班创建已启用" : "飞书排班创建接口尚未开放"}
          </strong>
          <span>
            批量提交前必须让所有公司和月份均显示“预演通过”。本操作只创建排班，不修改考勤组、班次和成员。
          </span>
        </div>
        <div className="modal-footer">
          <button
            type="button"
            className="btn-secondary"
            onClick={onClose}
            disabled={busy}
          >
            关闭
          </button>
          <button
            type="button"
            className="btn"
            onClick={submitBatch}
            disabled={busy || !writeEnabled || !previewReady}
          >
            {busy && rows.some((row) => row.status === "SUBMITTING")
              ? "批量提交中…"
              : writeEnabled
                ? "确认批量提交到飞书"
                : "确认提交到飞书（未开放）"}
          </button>
        </div>
      </div>
    </Modal>
  );
}
