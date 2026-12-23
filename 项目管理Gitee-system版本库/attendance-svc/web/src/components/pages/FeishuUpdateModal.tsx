"use client";

import { useEffect, useState } from "react";
import Modal from "@/components/Modal";
import {
  api,
  type Company,
  type ConnectorSyncStatus,
} from "@/lib/attendance-api";

interface UpdateResult {
  status: "running" | "success" | "error";
  message: string;
}

function summaryText(summary: Record<string, unknown>) {
  return `考勤组 ${Number(summary.groups || 0)} · 员工 ${Number(
    summary.employees || 0,
  )} · 班次 ${Number(summary.shifts || 0)}`;
}

export default function FeishuUpdateModal({
  open,
  companies,
  initialCompanyId,
  onClose,
  onCompleted,
}: {
  open: boolean;
  companies: Company[];
  initialCompanyId?: string;
  onClose: () => void;
  onCompleted?: () => void;
}) {
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [statuses, setStatuses] = useState<Record<string, ConnectorSyncStatus>>({});
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [results, setResults] = useState<Record<string, UpdateResult>>({});
  const [error, setError] = useState("");

  async function readStatuses() {
    const entries = await Promise.all(
      companies.map(async (company) => {
        try {
          return [
            company.company_id,
            await api.connectorSyncStatus(company.company_id),
          ] as const;
        } catch {
          return null;
        }
      }),
    );
    const next = Object.fromEntries(
      entries.filter((item): item is readonly [string, ConnectorSyncStatus] =>
        Boolean(item),
      ),
    );
    setStatuses(next);
    return next;
  }

  async function refreshStatuses() {
    setRefreshing(true);
    setError("");
    try {
      const next = await readStatuses();
      setSelectedIds((current) =>
        current.filter((companyId) => !next[companyId]?.running),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "同步状态读取失败");
    } finally {
      setRefreshing(false);
    }
  }

  useEffect(() => {
    if (!open) return;
    setSelectedIds(initialCompanyId ? [initialCompanyId] : []);
    setResults({});
    setBusy(false);
    setError("");
    setRefreshing(true);
    void readStatuses()
      .then((next) => {
        setSelectedIds((current) =>
          current.filter((companyId) => !next[companyId]?.running),
        );
      })
      .finally(() => setRefreshing(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialCompanyId, open]);

  async function runUpdate() {
    if (!selectedIds.length || busy || refreshing) return;
    setBusy(true);
    setError("");
    setResults({});
    const fresh = await readStatuses();
    const eligibleIds = selectedIds.filter(
      (companyId) => !fresh[companyId]?.running,
    );
    if (!eligibleIds.length) {
      setError("所选公司均在同步中，请点击刷新状态或稍后再试。");
      setBusy(false);
      return;
    }
    setSelectedIds(eligibleIds);
    setResults(
      Object.fromEntries(
        eligibleIds.map((companyId) => [
          companyId,
          { status: "running", message: "正在同步，其他窗口请勿重复提交…" },
        ]),
      ),
    );
    for (const companyId of eligibleIds) {
      try {
        const connectors = await api.connectors(companyId);
        const connector =
          connectors.find(
            (item) => item.is_default && item.status !== "DISABLED",
          ) || connectors.find((item) => item.status !== "DISABLED");
        if (!connector) throw new Error("当前公司没有可用的默认机器人");
        const response = await api.syncConnector(
          companyId,
          connector.connector_id,
        );
        setResults((current) => ({
          ...current,
          [companyId]: {
            status: "success",
            message: `机器人：${connector.connector_name} · ${summaryText(response)}`,
          },
        }));
      } catch (exc) {
        setResults((current) => ({
          ...current,
          [companyId]: {
            status: "error",
            message: exc instanceof Error ? exc.message : "飞书更新失败",
          },
        }));
      }
      await readStatuses();
    }
    setBusy(false);
    onCompleted?.();
  }

  const eligibleForSelectAll = companies.filter(
    (company) => !statuses[company.company_id]?.running,
  );
  const eligibleSelectedIds = selectedIds.filter(
    (companyId) => !statuses[companyId]?.running,
  );

  return (
    <Modal
      open={open}
      title="飞书更新"
      eyebrow="FEISHU READ-ONLY SYNC"
      description="选择公司后，使用各公司默认机器人同步考勤组、人员、班次和当前排班数据。同步状态由后端接口统一管理，关闭窗口后不会丢失。"
      size="lg"
      onClose={onClose}
    >
      <div className="modal-form">
        <div className="feishu-update-form">
          <div className="feishu-update-head">
            <strong>选择公司</strong>
            <div>
              <button
                type="button"
                className="text-button"
                onClick={() => void refreshStatuses()}
                disabled={refreshing || busy}
              >
                {refreshing ? "刷新中…" : "刷新状态"}
              </button>
              <button
                type="button"
                className="text-button"
                onClick={() =>
                  setSelectedIds(
                    eligibleForSelectAll.map((item) => item.company_id),
                  )
                }
                disabled={busy || refreshing}
              >
                全选
              </button>
              <button
                type="button"
                className="text-button"
                onClick={() => setSelectedIds([])}
                disabled={busy || refreshing}
              >
                清空
              </button>
            </div>
          </div>
          {error ? <div className="feishu-update-error">{error}</div> : null}
          <div className="feishu-update-companies">
            {companies.map((company) => {
              const result = results[company.company_id];
              const remote = statuses[company.company_id];
              const running = Boolean(result?.status === "running" || remote?.running);
              const status =
                result ||
                (remote?.status === "SUCCESS"
                  ? {
                      status: "success" as const,
                      message: `上次更新完成 · ${summaryText(remote.summary || {})}`,
                    }
                  : remote?.status === "FAILED"
                    ? {
                        status: "error" as const,
                        message: remote.error || "上次更新失败",
                      }
                    : null);
              return (
                <label
                  key={company.company_id}
                  className={[
                    selectedIds.includes(company.company_id) ? "is-selected" : "",
                    running ? "is-syncing" : "",
                  ]
                    .filter(Boolean)
                    .join(" ")}
                >
                  <input
                    type="checkbox"
                    checked={selectedIds.includes(company.company_id)}
                    onChange={() =>
                      setSelectedIds((current) =>
                        current.includes(company.company_id)
                          ? current.filter((id) => id !== company.company_id)
                          : [...current, company.company_id],
                      )
                    }
                    disabled={busy || refreshing || running}
                  />
                  <span>
                    <strong>{company.company_name}</strong>
                    <small className="mono">{company.company_id}</small>
                    {running ? (
                      <em className="is-running">正在同步，灰色不可选择</em>
                    ) : status ? (
                      <em
                        className={`is-${status.status === "success" ? "success" : "error"}`}
                      >
                        {status.message}
                      </em>
                    ) : remote?.status === "IDLE" ? (
                      <em>当前没有运行中的同步任务</em>
                    ) : null}
                  </span>
                </label>
              );
            })}
          </div>
          <div className="feishu-update-note">
            使用各公司默认机器人执行与“系统管理 → 飞书连接”相同的只读同步；同一公司同一时间只允许一个同步任务，重复提交会被后端拒绝。
          </div>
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
            onClick={() => void runUpdate()}
            disabled={busy || refreshing || !eligibleSelectedIds.length}
          >
            {busy ? "正在更新…" : "更新"}
          </button>
        </div>
      </div>
    </Modal>
  );
}
