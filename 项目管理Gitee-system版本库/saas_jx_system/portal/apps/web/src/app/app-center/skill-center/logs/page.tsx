"use client";

// Keep all Skill center pages under the application-center route.
import { Suspense, useCallback, useEffect, useState } from "react";
import {
  FileClock,
  FileText,
  Loader2,
  RefreshCw,
} from "lucide-react";
import { useSearchParams } from "next/navigation";

import {
  changeTypeLabel,
  entityTypeLabel,
  formatDuration,
  profileDisplay,
  runStatus,
  skillCenterApi,
  stringifyValue,
  triggerOperator,
  triggerSource,
  type SkillCenterChange,
  type SkillCenterRun,
} from "@/lib/skill-center";
import { formatDateTime } from "@/lib/types";
import SkillCenterModal from "@/components/skill-center/SkillCenterModal";
import SearchInput from "@/components/SearchInput";

type LogTab = "runs" | "changes";

export default function SkillLogsPage() {
  return (
    <Suspense
      fallback={
        <div className="skill-center-page">
          <div className="skill-center-empty">
            <span className="inline-flex items-center gap-2">
              <Loader2 className="h-4 w-4 animate-spin" />
              正在加载日志…
            </span>
          </div>
        </div>
      }
    >
      <SkillLogsContent />
    </Suspense>
  );
}

function SkillLogsContent() {
  const searchParams = useSearchParams();
  const [tab, setTab] = useState<LogTab>(
    searchParams.get("tab") === "changes" ? "changes" : "runs"
  );

  useEffect(() => {
    setTab(searchParams.get("tab") === "changes" ? "changes" : "runs");
  }, [searchParams]);

  return (
    <div className="skill-center-page">
      <div className="skill-center-heading">
        <div>
          <div className="skill-center-eyebrow">Audit &amp; History</div>
          <h1>日志</h1>
          <p>只读查看 Skill 的运行记录和修改记录。</p>
        </div>
        <div className="skill-center-tabs" role="tablist" aria-label="日志类型">
          <TabButton
            active={tab === "runs"}
            icon={<FileText className="h-4 w-4" />}
            label="运行记录"
            onClick={() => setTab("runs")}
          />
          <TabButton
            active={tab === "changes"}
            icon={<FileClock className="h-4 w-4" />}
            label="修改记录"
            onClick={() => setTab("changes")}
          />
        </div>
      </div>
      {tab === "runs" ? (
        <RunsPanel initialRunId={searchParams.get("run") || ""} />
      ) : (
        <ChangesPanel />
      )}
    </div>
  );
}

function TabButton({
  active,
  icon,
  label,
  onClick,
}: {
  active: boolean;
  icon: React.ReactNode;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      className={`skill-center-tab ${active ? "active" : ""}`}
      onClick={onClick}
    >
      {icon}
      {label}
    </button>
  );
}

function RunsPanel({ initialRunId }: { initialRunId: string }) {
  const [items, setItems] = useState<SkillCenterRun[]>([]);
  const [total, setTotal] = useState(0);
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<SkillCenterRun | null>(null);
  const pageSize = 50;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        limit: String(pageSize),
        offset: String(offset),
      });
      if (status) params.set("status", status);
      if (query.trim()) params.set("query", query.trim());
      const result = await skillCenterApi.runs(params);
      setItems(result.runs);
      setTotal(result.total);
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "运行记录加载失败");
    } finally {
      setLoading(false);
    }
  }, [offset, query, status]);

  useEffect(() => {
    void load();
  }, [load]);

  const openRun = async (run: SkillCenterRun) => {
    setSelected(run);
    try {
      const detail = await skillCenterApi.run(run.id);
      setSelected(detail);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "运行详情加载失败");
    }
  };

  useEffect(() => {
    const runId = Number(initialRunId);
    if (!Number.isInteger(runId) || runId <= 0) return;
    let alive = true;
    void skillCenterApi.run(runId).then((run) => {
      if (alive) setSelected(run);
    }).catch((reason: unknown) => {
      if (alive) {
        setError(reason instanceof Error ? reason.message : "运行详情加载失败");
      }
    });
    return () => {
      alive = false;
    };
  }, [initialRunId]);

  return (
    <>
      <div className="skill-center-toolbar">
        <label className="skill-center-field">
          <span>运行状态</span>
          <select
            className="select"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setOffset(0);
            }}
          >
            <option value="">全部</option>
            <option value="queued">排队中</option>
            <option value="running">运行中</option>
            <option value="success">成功</option>
            <option value="failed">失败</option>
            <option value="lost">失联</option>
            <option value="timeout">超时</option>
            <option value="cancelled">已取消</option>
          </select>
        </label>
        <label className="skill-center-field grow">
          <span>搜索</span>
          <SearchInput
            value={query}
            onValueChange={setQuery}
            onSubmit={() => {
              setOffset(0);
              void load();
            }}
            placeholder="Skill、终端或运行编号"
            aria-label="搜索运行记录"
          />
        </label>
        <button
          type="button"
          className="btn-ghost"
          onClick={() => void load()}
          disabled={loading}
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          刷新
        </button>
      </div>

      {error ? <div className="skill-center-alert">{error}</div> : null}

      <div className="skill-center-table-wrap">
        <table className="skill-center-table">
          <thead>
            <tr>
              <th>开始时间</th>
              <th>Skill / 运行编号</th>
              <th>部门 / 终端</th>
              <th>状态</th>
              <th>触发来源</th>
              <th>结果码</th>
              <th>退出码</th>
              <th>耗时</th>
              <th className="text-right">详情</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={9}>
                  <div className="skill-center-empty">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" />
                      正在加载运行记录…
                    </span>
                  </div>
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={9}>
                  <div className="skill-center-empty">暂无运行记录</div>
                </td>
              </tr>
            ) : (
              items.map((run) => {
                const meta = runStatus(run.status);
                const scheme = profileDisplay(run);
                return (
                  <tr key={run.id}>
                    <td className="whitespace-nowrap">
                      {formatDateTime(run.started_at || run.created_at, {
                        seconds: true,
                      })}
                    </td>
                    <td>
                      <div className="skill-center-primary-cell">
                        {scheme.name || run.skill_name || "未命名 Skill"}
                      </div>
                      <div className="skill-center-muted mt-1 font-mono">
                        {run.run_no}
                      </div>
                    </td>
                    <td>
                      <div>{run.endpoint_name || "—"}</div>
                      <div className="skill-center-muted mt-1">
                        {run.department_name || "—"}
                      </div>
                    </td>
                    <td>
                      <span
                        className={`skill-center-status-pill ${meta.className}`}
                      >
                        {meta.label}
                      </span>
                    </td>
                    <td>{triggerSource(run)}</td>
                    <td className="font-mono">{run.code || "—"}</td>
                    <td className="font-mono">
                      {run.exit_code == null ? "—" : run.exit_code}
                    </td>
                    <td>{formatDuration(run.duration_ms)}</td>
                    <td className="text-right">
                      <button
                        type="button"
                        className="text-xs font-semibold text-[color:var(--accent-primary)]"
                        onClick={() => void openRun(run)}
                      >
                        查看
                      </button>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
      <Pagination
        total={total}
        offset={offset}
        pageSize={pageSize}
        loading={loading}
        onChange={setOffset}
      />
      {selected ? (
        <RunDetailModal run={selected} onClose={() => setSelected(null)} />
      ) : null}
    </>
  );
}

function RunDetailModal({
  run,
  onClose,
}: {
  run: SkillCenterRun;
  onClose: () => void;
}) {
  const status = runStatus(run.status);
  const scheme = profileDisplay(run);
  return (
    <SkillCenterModal
      title={`运行记录 · ${run.run_no}`}
      onClose={onClose}
      wide
    >
      <div className="skill-center-detail-grid">
        <DetailItem label="Skill" value={run.skill_name || scheme.name || "—"} />
        <DetailItem label="状态" value={status.label} />
        <DetailItem label="触发人" value={triggerOperator(run)} />
        <DetailItem label="触发来源" value={triggerSource(run)} />
        <DetailItem label="参数方案" value={scheme.name || "未匹配方案"} />
        <DetailItem label="结果码" value={run.code || "—"} />
        <DetailItem
          label="开始时间"
          value={formatDateTime(run.started_at || run.created_at, {
            seconds: true,
          })}
        />
        <DetailItem
          label="结束时间"
          value={formatDateTime(run.finished_at, { seconds: true })}
        />
        <DetailItem label="耗时" value={formatDuration(run.duration_ms)} />
        <DetailItem
          label="退出码"
          value={run.exit_code == null ? "—" : String(run.exit_code)}
        />
      </div>
      <div className="grid gap-3 px-5 pb-5">
        <JsonBlock title="输入参数" value={run.input_params} />
        <JsonBlock title="触发快照" value={run.trigger_snapshot} />
      </div>
    </SkillCenterModal>
  );
}

function ChangesPanel() {
  const [items, setItems] = useState<SkillCenterChange[]>([]);
  const [total, setTotal] = useState(0);
  const [entityType, setEntityType] = useState("");
  const [changeType, setChangeType] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<SkillCenterChange | null>(null);
  const pageSize = 50;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        limit: String(pageSize),
        offset: String(offset),
      });
      if (entityType) params.set("entity_type", entityType);
      if (changeType) params.set("change_type", changeType);
      if (query.trim()) params.set("query", query.trim());
      const result = await skillCenterApi.changes(params);
      setItems(result.changes);
      setTotal(result.total);
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "修改记录加载失败");
    } finally {
      setLoading(false);
    }
  }, [changeType, entityType, offset, query]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <>
      <div className="skill-center-toolbar">
        <label className="skill-center-field">
          <span>对象类型</span>
          <select
            className="select"
            value={entityType}
            onChange={(event) => {
              setEntityType(event.target.value);
              setOffset(0);
            }}
          >
            <option value="">全部</option>
            <option value="skill">Skill</option>
            <option value="skill_config">Skill 配置</option>
            <option value="endpoint">终端</option>
            <option value="department">部门</option>
            <option value="run_profile">参数方案</option>
            <option value="retry_config">重试与通知</option>
            <option value="offline_package">Skill 离线包</option>
            <option value="offline_package_install">离线包安装记录</option>
          </select>
        </label>
        <label className="skill-center-field">
          <span>修改类型</span>
          <select
            className="select"
            value={changeType}
            onChange={(event) => {
              setChangeType(event.target.value);
              setOffset(0);
            }}
          >
            <option value="">全部</option>
            <option value="create">新增</option>
            <option value="update">修改</option>
            <option value="delete">删除</option>
            <option value="config_update">配置修改</option>
          </select>
        </label>
        <label className="skill-center-field grow">
          <span>搜索</span>
          <SearchInput
            value={query}
            onValueChange={setQuery}
            onSubmit={() => {
              setOffset(0);
              void load();
            }}
            placeholder="对象名称、ID、修改人或变更字段"
            aria-label="搜索审计记录"
          />
        </label>
        <button
          type="button"
          className="btn-ghost"
          onClick={() => void load()}
          disabled={loading}
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          刷新
        </button>
      </div>

      {error ? <div className="skill-center-alert">{error}</div> : null}

      <div className="skill-center-table-wrap">
        <table className="skill-center-table">
          <thead>
            <tr>
              <th>时间</th>
              <th>对象</th>
              <th>类型</th>
              <th>修改人</th>
              <th>变更字段</th>
              <th>来源</th>
              <th className="text-right">详情</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={7}>
                  <div className="skill-center-empty">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" />
                      正在加载修改记录…
                    </span>
                  </div>
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={7}>
                  <div className="skill-center-empty">暂无修改记录</div>
                </td>
              </tr>
            ) : (
              items.map((change) => (
                <tr key={change.id}>
                  <td className="whitespace-nowrap">
                    {formatDateTime(change.changed_at, { seconds: true })}
                  </td>
                  <td>
                    <div className="skill-center-primary-cell">
                      {change.entity_name || "—"}
                    </div>
                    <div className="skill-center-muted mt-1 font-mono">
                      {entityTypeLabel(change.entity_type)} · {change.entity_id}
                    </div>
                  </td>
                  <td>{changeTypeLabel(change.change_type)}</td>
                  <td>{change.changed_by_name || "—"}</td>
                  <td>
                    {(change.changed_fields || []).slice(0, 3).join("、") ||
                      "—"}
                    {(change.changed_fields || []).length > 3
                      ? ` 等 ${change.changed_fields.length} 项`
                      : ""}
                  </td>
                  <td>{change.change_source || "—"}</td>
                  <td className="text-right">
                    <button
                      type="button"
                      className="text-xs font-semibold text-[color:var(--accent-primary)]"
                      onClick={() => setSelected(change)}
                    >
                      查看
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <Pagination
        total={total}
        offset={offset}
        pageSize={pageSize}
        loading={loading}
        onChange={setOffset}
      />
      {selected ? (
        <ChangeDetailModal
          change={selected}
          onClose={() => setSelected(null)}
        />
      ) : null}
    </>
  );
}

function ChangeDetailModal({
  change,
  onClose,
}: {
  change: SkillCenterChange;
  onClose: () => void;
}) {
  const changed = change.changed_fields || [];
  const beforeEntries = changed
    .filter((field) => Object.prototype.hasOwnProperty.call(change.before_data || {}, field))
    .map((field) => [field, change.before_data?.[field]] as const);
  const afterEntries = changed
    .filter((field) => Object.prototype.hasOwnProperty.call(change.after_data || {}, field))
    .map((field) => [field, change.after_data?.[field]] as const);

  return (
    <SkillCenterModal
      title={`修改详情 · ${change.entity_name}`}
      onClose={onClose}
      wide
    >
      <div className="skill-center-detail-grid">
        <DetailItem
          label="对象类型"
          value={entityTypeLabel(change.entity_type)}
        />
        <DetailItem
          label="修改类型"
          value={changeTypeLabel(change.change_type)}
        />
        <DetailItem label="修改人" value={change.changed_by_name || "—"} />
        <DetailItem
          label="修改时间"
          value={formatDateTime(change.changed_at, { seconds: true })}
        />
      </div>
      <div className="skill-center-split">
        <ValueList title="修改前" entries={beforeEntries} />
        <ValueList title="修改后" entries={afterEntries} />
      </div>
    </SkillCenterModal>
  );
}

function ValueList({
  title,
  entries,
}: {
  title: string;
  entries: ReadonlyArray<readonly [string, unknown]>;
}) {
  return (
    <section className="overflow-hidden rounded-xl border border-[color:var(--border-color)]">
      <h3 className="border-b border-[color:var(--border-color)] bg-[color:var(--bg-surface-2)] px-4 py-2 text-xs font-semibold text-[color:var(--text-secondary)]">
        {title}
      </h3>
      <div className="max-h-[45vh] divide-y divide-[color:var(--border-color)] overflow-auto">
        {entries.length ? (
          entries.map(([key, value]) => (
            <div
              key={key}
              className="grid grid-cols-[120px_minmax(0,1fr)] gap-3 px-4 py-2.5"
            >
              <span className="break-all font-mono text-[10px] font-semibold text-[color:var(--text-muted)]">
                {key}
              </span>
              <span className="whitespace-pre-wrap break-all font-mono text-[11px] text-[color:var(--text-secondary)]">
                {stringifyValue(value)}
              </span>
            </div>
          ))
        ) : (
          <div className="px-4 py-8 text-center text-xs text-[color:var(--text-muted)]">
            无
          </div>
        )}
      </div>
    </section>
  );
}

function JsonBlock({ title, value }: { title: string; value: unknown }) {
  return (
    <section>
      <h3 className="mb-2 text-xs font-semibold text-[color:var(--text-secondary)]">
        {title}
      </h3>
      <pre className="skill-center-json">{stringifyValue(value)}</pre>
    </section>
  );
}

function DetailItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="skill-center-detail-item">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function Pagination({
  total,
  offset,
  pageSize,
  loading,
  onChange,
}: {
  total: number;
  offset: number;
  pageSize: number;
  loading: boolean;
  onChange: (offset: number) => void;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[color:var(--border-color)] bg-[color:var(--bg-surface)] px-4 py-3">
      <span className="text-xs text-[color:var(--text-muted)]">
        共 {total} 条，当前 {total ? offset + 1 : 0}-
        {Math.min(offset + pageSize, total)}
      </span>
      <div className="flex gap-2">
        <button
          type="button"
          className="btn-ghost !px-3 !py-1.5 text-xs"
          disabled={offset <= 0 || loading}
          onClick={() => onChange(Math.max(0, offset - pageSize))}
        >
          上一页
        </button>
        <button
          type="button"
          className="btn-ghost !px-3 !py-1.5 text-xs"
          disabled={offset + pageSize >= total || loading}
          onClick={() => onChange(offset + pageSize)}
        >
          下一页
        </button>
      </div>
    </div>
  );
}
