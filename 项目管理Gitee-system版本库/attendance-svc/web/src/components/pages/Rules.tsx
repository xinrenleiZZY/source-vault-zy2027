"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import { DatePicker } from "@/components/CalendarControls";
import Modal from "@/components/Modal";
import { createClientId } from "@/lib/client-id";
import { api, type Rule, type RuleDetail } from "@/lib/attendance-api";

const weekdays = [
  ["MONDAY", "周一"],
  ["TUESDAY", "周二"],
  ["WEDNESDAY", "周三"],
  ["THURSDAY", "周四"],
  ["FRIDAY", "周五"],
  ["SATURDAY", "周六"],
  ["SUNDAY", "周日"],
];

const modeLabels: Record<string, string> = {
  WEEKLY_PATTERN: "每周固定规则",
  CYCLE_PATTERN: "任意 N 天循环",
  DEFAULT_WORKDAY: "默认工作日",
  EXPLICIT_DATES: "指定日期",
};

const changeActionLabels: Record<string, string> = {
  "rule.create": "创建规则",
  "rule.update": "编辑规则",
  "rule.delete": "删除规则",
};

function formatDateTime(value?: string | null) {
  if (!value) return "—";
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

function today() {
  const value = new Date();
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(
    2,
    "0",
  )}-${String(value.getDate()).padStart(2, "0")}`;
}

function currentMonday() {
  const value = new Date();
  const offset = (value.getDay() + 6) % 7;
  value.setDate(value.getDate() - offset);
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(
    2,
    "0",
  )}-${String(value.getDate()).padStart(2, "0")}`;
}

export default function Rules({
  embedded = false,
  sharedCompanyId,
  onSharedCompanyChange,
  createSignal = 0,
}: {
  embedded?: boolean;
  sharedCompanyId?: string;
  onSharedCompanyChange?: (companyId: string) => void;
  createSignal?: number;
} = {}) {
  const router = useRouter();
  const companyState = useCompanies();
  const { companies, loading: companyLoading } = companyState;
  const companyId = sharedCompanyId || companyState.companyId;
  const setCompanyId = onSharedCompanyChange || companyState.setCompanyId;
  const [items, setItems] = useState<Rule[]>([]);
  const [busy, setBusy] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [editingRuleId, setEditingRuleId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Rule | null>(null);
  const [detail, setDetail] = useState<RuleDetail | null>(null);
  const [detailBusy, setDetailBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [mode, setMode] = useState("CYCLE_PATTERN");
  const [restWeekdays, setRestWeekdays] = useState<string[]>([
    "SATURDAY",
    "SUNDAY",
  ]);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [effectiveFrom, setEffectiveFrom] = useState(today);
  const [effectiveTo, setEffectiveTo] = useState("");
  const [status, setStatus] = useState("ACTIVE");
  const [note, setNote] = useState("");
  const [anchor, setAnchor] = useState(currentMonday);
  const [cycleText, setCycleText] = useState(
    "WWWWWRRWWWWWWR",
  );
  const continueAfterBinding = useRef(false);

  const load = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      setItems(await api.rules(companyId));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "规则加载失败");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId]);

  const stats = useMemo(
    () => ({
      active: items.filter((item) => item.status === "ACTIVE").length,
      cycles: items.filter((item) => item.definition.mode === "CYCLE_PATTERN")
        .length,
      versions: items.reduce((sum, item) => sum + item.version, 0),
    }),
    [items],
  );

  const openCreate = () => {
    continueAfterBinding.current = false;
    setEditingRuleId(null);
    setMode("CYCLE_PATTERN");
    setRestWeekdays(["SATURDAY", "SUNDAY"]);
    setCode("");
    setName("");
    setEffectiveFrom(today());
    setEffectiveTo("");
    setStatus("ACTIVE");
    setNote("");
    setAnchor(currentMonday());
    setCycleText("WWWWWRRWWWWWWR");
    setError("");
    setMessage("");
    setCreateOpen(true);
  };

  useEffect(() => {
    if (createSignal > 0) openCreate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [createSignal]);

  const openEdit = (item: Rule) => {
    const definition = item.definition;
    const definitionMode = String(definition.mode || "CYCLE_PATTERN");
    setEditingRuleId(item.rule_id);
    setMode(definitionMode);
    setCode(item.rule_code);
    setName(item.rule_name);
    setEffectiveFrom(item.effective_from);
    setEffectiveTo(item.effective_to || "");
    setStatus(item.status);
    setNote(item.note || "");
    setRestWeekdays(
      Array.isArray(definition.rest_weekdays)
        ? definition.rest_weekdays.map(String)
        : [],
    );
    setAnchor(
      String(definition.cycle_anchor_date || currentMonday()),
    );
    setCycleText(
      Array.isArray(definition.cycle_days)
        ? definition.cycle_days
            .map((value) => (value === "WORK" ? "W" : "R"))
            .join("")
        : "",
    );
    setError("");
    setMessage("");
    setCreateOpen(true);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const normalizedName = name.trim();
      const duplicate = items.find(
        (item) =>
          item.rule_id !== editingRuleId &&
          item.rule_name.trim() === normalizedName,
      );
      if (duplicate) {
        throw new Error(`同一公司内规则名称已存在：${normalizedName}`);
      }
      const definition: Record<string, unknown> = { mode };
      if (mode === "WEEKLY_PATTERN") {
        definition.rest_weekdays = restWeekdays;
      }
      if (mode === "CYCLE_PATTERN") {
        const normalized = cycleText.trim().toUpperCase();
        if (!/^[WR]{2,}$/.test(normalized)) {
          throw new Error("循环表达式只能使用 W（上班）和 R（休息）");
        }
        definition.cycle_anchor_date = anchor;
        definition.cycle_days = [...normalized].map((value) =>
          value === "W" ? "WORK" : "REST",
        );
      }
      const id = editingRuleId || createClientId("rule");
      const payload = {
        rule_code: code || id,
        rule_name: normalizedName || code || "未命名规则",
        definition,
        effective_from: effectiveFrom,
        effective_to: effectiveTo || null,
        status,
        note: note.trim(),
      };
      if (editingRuleId) {
        await api.updateRule(companyId, editingRuleId, payload);
        setMessage("排班规则已更新，版本号已递增。");
      } else {
        await api.createRule(companyId, { rule_id: id, ...payload });
        setMessage("排班规则已创建。");
        if (continueAfterBinding.current) {
          router.push(
            `/hr/attendance/settings/schedule?tab=bindings&create=1&rule_id=${encodeURIComponent(id)}`,
          );
          return;
        }
      }
      setCode("");
      setName("");
      await load();
      setCreateOpen(false);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "规则创建失败");
    } finally {
      setBusy(false);
    }
  };

  const removeRule = async () => {
    if (!companyId || !deleteTarget) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.deleteRule(companyId, deleteTarget.rule_id);
      setDeleteTarget(null);
      setMessage("排班规则已删除。");
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "规则删除失败");
    } finally {
      setBusy(false);
    }
  };

  const openDetail = async (item: Rule) => {
    if (!companyId) return;
    setDetailBusy(true);
    setError("");
    setDetail({ ...item, change_log: [] });
    try {
      setDetail(await api.ruleDetail(companyId, item.rule_id));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "规则详情加载失败");
    } finally {
      setDetailBusy(false);
    }
  };

  const toggleWeekday = (value: string) => {
    setRestWeekdays((current) =>
      current.includes(value)
        ? current.filter((item) => item !== value)
        : [...current, value],
    );
  };

  return (
    <div className={embedded ? "rules-embedded" : "page"}>
      {!embedded ? <section className="page-hero">
        <p className="eyebrow">RULE CENTER</p>
        <h1>排班规则</h1>
        <p>
          规则只描述“哪一天上班、哪一天休息”，班次时间由飞书班次负责。规则通过后续绑定与考勤组、班次和规则分组编码组合。
        </p>
      </section> : null}
      {!embedded ? <div className="toolbar">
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
        <button
          className="btn"
          onClick={openCreate}
          disabled={!companyId}
        >
          ＋ 新建规则
        </button>
        <button className="btn-secondary" onClick={load} disabled={busy}>
          刷新
        </button>
      </div> : null}
      {(error || message) && (
        <div className={error ? "card error" : "card success-note"}>
          {error || message}
        </div>
      )}
      <div className="metrics">
        <article className="metric">
          <span>规则总数</span>
          <strong>{items.length}</strong>
          <small>当前公司</small>
        </article>
        <article className="metric">
          <span>生效规则</span>
          <strong>{stats.active}</strong>
          <small>可用于绑定</small>
        </article>
        <article className="metric">
          <span>循环规则</span>
          <strong>{stats.cycles}</strong>
          <small>大小周 / N 天轮休</small>
        </article>
        <article className="metric">
          <span>累计版本</span>
          <strong>{stats.versions}</strong>
          <small>规则变更可追踪</small>
        </article>
      </div>

      <section className="card">
        <div className="card-head">
          <h2>规则列表</h2>
          <span className="badge">{items.length} 条</span>
        </div>
        {!items.length ? (
          <div className="empty-state">当前公司还没有排班规则。</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>规则编码</th>
                  <th>规则名称</th>
                  <th>类型</th>
                  <th>规则定义</th>
                  <th>生效期间</th>
                  <th>版本</th>
                  <th>状态</th>
                  <th>备注</th>
                  <th>最后编辑人</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.rule_id}>
                    <td className="mono">{item.rule_code}</td>
                    <td>
                      <strong>{item.rule_name}</strong>
                    </td>
                    <td>
                      {modeLabels[String(item.definition.mode)] ||
                        String(item.definition.mode || "—")}
                    </td>
                    <td className="rule-summary">
                      {Array.isArray(item.definition.cycle_days)
                        ? (
                            <>
                              {item.definition.cycle_days
                                .map((value) => (value === "WORK" ? "W" : "R"))
                                .join("")}
                              <small className="table-subline">
                                锚点：
                                {String(
                                  item.definition.cycle_anchor_date || "—",
                                )}
                              </small>
                            </>
                          )
                        : Array.isArray(item.definition.rest_weekdays)
                          ? `休息：${(item.definition.rest_weekdays as string[])
                              .map(
                                (value) =>
                                  weekdays.find(([code]) => code === value)?.[1] ||
                                  value,
                              )
                              .join("、")}`
                          : "全部日期按工作日"}
                    </td>
                    <td>
                      {item.effective_from}
                      <br />
                      <small>{item.effective_to || "长期"}</small>
                    </td>
                    <td>V{item.version}</td>
                    <td>
                      <span
                        className={`badge ${
                          item.status === "ACTIVE" ? "ok" : ""
                        }`}
                      >
                        {item.status}
                      </span>
                    </td>
                    <td className="rule-summary">{item.note || "—"}</td>
                    <td>{item.updated_by || item.created_by || "—"}</td>
                    <td>
                      <div className="row-actions">
                        <button
                          type="button"
                          className="text-button"
                          onClick={() => openDetail(item)}
                          disabled={detailBusy}
                        >
                          查看
                        </button>
                        <button
                          type="button"
                          className="text-button"
                          onClick={() => openEdit(item)}
                        >
                          编辑
                        </button>
                        <button
                          type="button"
                          className="text-button danger"
                          onClick={() => setDeleteTarget(item)}
                        >
                          删除
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <Modal
        open={createOpen}
        title={editingRuleId ? "编辑排班规则" : "新建排班规则"}
        eyebrow={editingRuleId ? "EDIT RULE" : "NEW RULE"}
        description="规则只决定工作日与休息日，班次时间由飞书班次维护。修改后版本号会自动递增。"
        size="lg"
        onClose={() => setCreateOpen(false)}
      >
        <form className="modal-form" onSubmit={submit}>
          <div className="form-grid">
            <div className="field">
              <label>规则编码</label>
              <input
                className="input"
                value={code}
                onChange={(event) => setCode(event.target.value)}
                placeholder="例如 OFFICE_AB_14D"
                required
              />
            </div>
            <div className="field">
              <label>规则名称</label>
              <input
                className="input"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="例如 办公室14天AB大小周"
                required
              />
              <small className="field-hint">
                规则名称会显示在规则绑定选择器中，同一公司内必须唯一。
              </small>
            </div>
            <div className="field">
              <label>规则类型</label>
              <select
                className="select"
                value={mode}
                onChange={(event) => setMode(event.target.value)}
              >
                <option value="CYCLE_PATTERN">任意 N 天循环</option>
                <option value="WEEKLY_PATTERN">每周固定休息日</option>
                <option value="DEFAULT_WORKDAY">默认工作日</option>
              </select>
            </div>
            <div className="field">
              <label>生效日期</label>
              <DatePicker
                value={effectiveFrom}
                onChange={setEffectiveFrom}
                ariaLabel="规则生效日期"
              />
            </div>
            <div className="field">
              <label>结束日期</label>
              <DatePicker
                value={effectiveTo}
                onChange={setEffectiveTo}
                ariaLabel="规则结束日期"
              />
              {effectiveTo && (
                <button
                  type="button"
                  className="text-button"
                  onClick={() => setEffectiveTo("")}
                >
                  清除，设为长期
                </button>
              )}
            </div>
            <div className="field">
              <label>状态</label>
              <select
                className="select"
                value={status}
                onChange={(event) => setStatus(event.target.value)}
              >
                <option value="ACTIVE">ACTIVE</option>
                <option value="DRAFT">DRAFT</option>
                <option value="INACTIVE">INACTIVE</option>
              </select>
            </div>
            <div className="field span-2">
              <label>备注</label>
              <textarea
                className="input"
                rows={3}
                value={note}
                onChange={(event) => setNote(event.target.value)}
                placeholder="填写规则用途、适用人员或业务说明"
              />
            </div>
            {mode === "CYCLE_PATTERN" && (
              <>
                <div className="field">
                  <label>循环锚点日期（表达式第 1 天对应日期）</label>
                  <DatePicker
                    value={anchor}
                    onChange={setAnchor}
                    ariaLabel="循环锚点日期"
                  />
                </div>
                <div className="field span-2">
                  <label>循环表达式（W 上班 / R 休息）</label>
                  <input
                    className="input mono"
                    value={cycleText}
                    onChange={(event) => setCycleText(event.target.value)}
                    required
                  />
                </div>
              </>
            )}
            {mode === "WEEKLY_PATTERN" && (
              <div className="field span-2">
                <label>每周休息日</label>
                <div className="choice-row">
                  {weekdays.map(([value, label]) => (
                    <label
                      key={value}
                      className={`choice ${
                        restWeekdays.includes(value) ? "selected" : ""
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={restWeekdays.includes(value)}
                        onChange={() => toggleWeekday(value)}
                      />
                      {label}
                    </label>
                  ))}
                </div>
              </div>
            )}
          </div>
          {error && <div className="modal-message error">{error}</div>}
          <div className="modal-note">
            锚点日期不是“每月 1 日自动重置”。系统按
            <code>（当前日期 - 锚点日期）% 周期长度</code>
            连续计算；修改锚点会整体平移大小周相位。
            <br />
            示例：14 天 AB 大小周使用 <code>WWWWWRRWWWWWWR</code>；相反相位使用
            <code>WWWWWWRWWWWWRR</code>；仓库单休使用
            <code>WWWWWWR</code>。
          </div>
          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setCreateOpen(false)}
            >
              取消
            </button>
            {!editingRuleId && (
              <button
                type="submit"
                className="btn-secondary"
                disabled={busy || !companyId}
                onClick={() => {
                  continueAfterBinding.current = true;
                }}
              >
                {busy ? "保存中…" : "创建并继续绑定"}
              </button>
            )}
            <button
              type="submit"
              className="btn"
              disabled={busy || !companyId}
              onClick={() => {
                continueAfterBinding.current = false;
              }}
            >
              {busy ? "保存中…" : editingRuleId ? "保存修改" : "创建规则"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(detail)}
        title="排班规则详情"
        eyebrow="SCHEDULE RULE DETAIL"
        description="查看规则配置、审计信息和历史变更。"
        size="xl"
        onClose={() => setDetail(null)}
      >
        {detail ? (
          <div className="rule-detail-modal">
            <div className="rule-detail-grid">
              <div>
                <span>规则编码</span>
                <strong className="mono">{detail.rule_code}</strong>
              </div>
              <div>
                <span>规则名称</span>
                <strong>{detail.rule_name}</strong>
              </div>
              <div>
                <span>规则类型</span>
                <strong>
                  {modeLabels[String(detail.definition.mode)] ||
                    String(detail.definition.mode || "—")}
                </strong>
              </div>
              <div>
                <span>版本</span>
                <strong>V{detail.version}</strong>
              </div>
              <div>
                <span>生效期间</span>
                <strong>
                  {detail.effective_from} 至 {detail.effective_to || "长期"}
                </strong>
              </div>
              <div>
                <span>状态</span>
                <strong>{detail.status}</strong>
              </div>
              <div className="span-2">
                <span>规则定义</span>
                <strong className="mono">
                  {Array.isArray(detail.definition.cycle_days)
                    ? detail.definition.cycle_days
                        .map((value) => (value === "WORK" ? "W" : "R"))
                        .join("")
                    : Array.isArray(detail.definition.rest_weekdays)
                      ? `每周休息：${(
                          detail.definition.rest_weekdays as string[]
                        ).join("、")}`
                      : "全部日期按工作日"}
                </strong>
              </div>
              <div className="span-2">
                <span>备注</span>
                <strong>{detail.note || "—"}</strong>
              </div>
              <div>
                <span>创建人</span>
                <strong>{detail.created_by || "—"}</strong>
              </div>
              <div>
                <span>创建时间</span>
                <strong>{formatDateTime(detail.created_at)}</strong>
              </div>
              <div>
                <span>最后编辑人</span>
                <strong>{detail.updated_by || "—"}</strong>
              </div>
              <div>
                <span>最后编辑时间</span>
                <strong>{formatDateTime(detail.updated_at)}</strong>
              </div>
            </div>
            <section className="rule-change-log">
              <div className="rule-change-log-head">
                <strong>变更日志</strong>
                <span>{detail.change_log.length} 条</span>
              </div>
              {!detail.change_log.length ? (
                <div className="empty-state">
                  {detailBusy ? "正在加载变更日志…" : "暂无结构化变更日志。"}
                </div>
              ) : (
                <div className="rule-change-log-list">
                  {detail.change_log.map((entry, index) => (
                    <article key={`${entry.created_at}-${index}`}>
                      <div>
                        <strong>
                          {changeActionLabels[entry.action] || entry.action}
                        </strong>
                        <span>{formatDateTime(entry.created_at)}</span>
                      </div>
                      <p>{entry.operator_name || entry.operator_uid || "—"}</p>
                      {Object.keys(entry.detail || {}).length > 0 && (
                        <code>{JSON.stringify(entry.detail, null, 2)}</code>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </section>
            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setDetail(null)}
              >
                关闭
              </button>
            </div>
          </div>
        ) : (
          <div className="empty-state">
            {detailBusy ? "正在加载规则详情…" : "暂无详情。"}
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(deleteTarget)}
        title="删除排班规则"
        eyebrow="DELETE RULE"
        description="已绑定到规则绑定的规则不能直接删除。"
        size="sm"
        onClose={() => setDeleteTarget(null)}
      >
        {deleteTarget && (
          <div className="modal-form">
            <div className="calendar-delete-summary">
              <strong>{deleteTarget.rule_name}</strong>
              <span className="mono">{deleteTarget.rule_code}</span>
              <small>版本 V{deleteTarget.version}</small>
            </div>
            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setDeleteTarget(null)}
              >
                取消
              </button>
              <button
                type="button"
                className="btn-danger"
                onClick={removeRule}
                disabled={busy}
              >
                {busy ? "删除中…" : "确认删除"}
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
