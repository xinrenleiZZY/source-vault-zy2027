"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  BadgeCheck,
  BellRing,
  Building2,
  Check,
  CheckCircle2,
  Clock3,
  FileClock,
  Inbox,
  Loader2,
  Send,
  Settings2,
  Upload,
  X,
  XCircle,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import { hasPermission } from "@/lib/auth";
import { formatDateTime } from "@/lib/types";
import { usePortalAuth } from "@/components/PortalAuthProvider";

export type ApprovalTab =
  | "pending"
  | "initiated"
  | "completed"
  | "cc"
  | "config";
type Tab = ApprovalTab;

interface ApprovalItem {
  key: string;
  kind:
    | "account_upgrade"
    | "org_join"
    | "tenant_join"
    | "permission_import"
    | "flow"
    | "flow_instance";
  id: string | number;
  task_id?: string;
  title: string;
  applicant_name?: string | null;
  approver_name?: string | null;
  decided_by_name?: string | null;
  is_proxy?: boolean;
  requested_membership_type?: "employee" | "supplier" | null;
  status?: string | null;
  summary?: string | null;
  reason?: string | null;
  requested_at?: string | null;
  can_decide?: boolean;
  can_remind?: boolean;
}

interface ApprovalResponse {
  items: ApprovalItem[];
  total: number;
  warning?: string | null;
  warnings?: string[];
  notice?: string | null;
  templates?: Array<{
    id: string;
    code: string;
    name: string;
    description?: string | null;
    version?: number;
  }>;
}

interface AccountOptions {
  membership_type?: string | null;
  can_request: boolean;
  requested_types: Array<{ value: "employee" | "supplier"; label: string }>;
  approver_count: number;
}

const TAB_META: Record<
  Exclude<Tab, "config">,
  { label: string; icon: React.ReactNode }
> = {
  pending: { label: "待我审批", icon: <Inbox className="w-4 h-4" /> },
  initiated: { label: "我发起的", icon: <Send className="w-4 h-4" /> },
  completed: { label: "已办事项", icon: <CheckCircle2 className="w-4 h-4" /> },
  cc: { label: "抄送我的", icon: <FileClock className="w-4 h-4" /> },
};

export default function ApprovalCenterView({
  initialTab,
}: {
  initialTab: Tab;
}) {
  const router = useRouter();
  const { me } = usePortalAuth();
  const [options, setOptions] = useState<AccountOptions | null>(null);
  const [tab, setTab] = useState<Tab>(initialTab);
  const [data, setData] = useState<ApprovalResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [accountOpen, setAccountOpen] = useState(false);
  const [decision, setDecision] = useState<{
    item: ApprovalItem;
    approved: boolean;
  } | null>(null);
  const [comment, setComment] = useState("");
  const [saving, setSaving] = useState(false);
  const [remindingKey, setRemindingKey] = useState<string | null>(null);

  const canConfig = Boolean(me?.roles?.includes("admin"));
  const tabs = useMemo(
    () =>
      [
        ...Object.entries(TAB_META).map(([value, meta]) => ({
          value: value as Exclude<Tab, "config">,
          ...meta,
        })),
        ...(canConfig
          ? [
              {
                value: "config" as const,
                label: "流程配置",
                icon: <Settings2 className="w-4 h-4" />,
              },
            ]
          : []),
      ] as Array<{ value: Tab; label: string; icon: React.ReactNode }>,
    [canConfig]
  );

  const load = async (nextTab = tab) => {
    setLoading(true);
    setError(null);
    try {
      if (!options) {
        const optionResponse = await api.get<AccountOptions>(
          "/api/v1/iam/account-upgrade/options"
        );
        setOptions(optionResponse);
      }
      const result = await api.get<ApprovalResponse>(
        `/api/v1/approval-center/items?tab=${nextTab}`
      );
      setData(result);
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "审批数据加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setTab(initialTab);
    void load(initialTab);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialTab]);

  const switchTab = (next: Tab) => {
    router.push(`/approval/${next}`);
  };

  const remind = async (item: ApprovalItem) => {
    if (!item.can_remind || remindingKey) return;
    setRemindingKey(item.key);
    setMessage(null);
    try {
      const result = await api.post<{ message?: string }>(
        `/api/v1/approval-center/items/${item.kind}/${item.id}/remind`
      );
      setMessage(result.message || "已发送审批提醒");
    } catch (err) {
      setMessage(err instanceof HttpError ? err.message : "提醒发送失败");
    } finally {
      setRemindingKey(null);
    }
  };

  const decide = async () => {
    if (!decision) return;
    setSaving(true);
    setMessage(null);
    try {
      if (decision.item.kind === "account_upgrade") {
        await api.post(
          `/api/v1/iam/account-upgrade/requests/${decision.item.id}/decision`,
          {
            approved: decision.approved,
            comment: comment.trim() || undefined,
          }
        );
      } else if (decision.item.kind === "org_join") {
        await api.post(
          `/api/v1/approval-center/organizations/requests/${decision.item.id}/decision`,
          {
            approved: decision.approved,
            comment: comment.trim() || undefined,
          }
        );
      } else if (decision.item.kind === "tenant_join") {
        await api.post(
          `/api/v1/approval-center/tenants/requests/${decision.item.id}/decision`,
          {
            approved: decision.approved,
            comment: comment.trim() || undefined,
          }
        );
      } else if (decision.item.kind === "permission_import") {
        await api.post(
          `/api/v1/iam/permissions/import-requests/${decision.item.task_id}/decision`,
          {
            approved: decision.approved,
            comment: comment.trim() || undefined,
          }
        );
      } else if (decision.item.kind === "flow") {
        await api.post(
          `/api/v1/approval-center/flow/tasks/${decision.item.task_id}/actions`,
          {
            action: decision.approved ? "approve" : "reject",
            comment: comment.trim() || undefined,
          }
        );
      }
      setDecision(null);
      setComment("");
      setMessage(decision.approved ? "审批已通过" : "申请已驳回");
      await load(tab);
    } catch (err) {
      setMessage(err instanceof HttpError ? err.message : "审批失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
        <div>
          <h1 className="page-title">审批中心</h1>
          <div className="page-subtitle">
            账户认证、组织加入和流程审批的统一入口。
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {options?.can_request ? (
            <button className="btn-primary" onClick={() => setAccountOpen(true)}>
              <BadgeCheck className="w-4 h-4" /> 账户认证
            </button>
          ) : null}
        </div>
      </div>

      {message ? (
        <div className="panel p-3 text-sm" style={{ color: "var(--text-secondary)" }}>
          {message}
        </div>
      ) : null}

      <div className="panel p-2 flex flex-wrap gap-1">
        {tabs.map((item) => (
          <button
            key={item.value}
            className={tab === item.value ? "btn-primary" : "btn-ghost"}
            onClick={() => switchTab(item.value)}
          >
            {item.icon}
            {item.label}
          </button>
        ))}
      </div>

      {error ? (
        <div className="panel p-4" style={{ color: "var(--accent-danger)" }}>
          {error}
        </div>
      ) : null}
      {data?.warning || data?.warnings?.length ? (
        <div className="panel p-3 text-xs" style={{ color: "var(--accent-warn)" }}>
          {data.warning || data.warnings?.join("；")}
        </div>
      ) : null}

      {loading ? (
        <div className="panel p-10 text-center" style={{ color: "var(--text-muted)" }}>
          <Loader2 className="w-5 h-5 inline mr-2 animate-spin" />
          正在加载审批事项…
        </div>
      ) : tab === "config" ? (
        <ConfigPanel templates={data?.templates || []} />
      ) : tab === "cc" ? (
        <div className="panel p-10 text-center" style={{ color: "var(--text-muted)" }}>
          {data?.notice || "暂无抄送事项"}
        </div>
      ) : (data?.items || []).length === 0 ? (
        <div className="panel p-10 text-center" style={{ color: "var(--text-muted)" }}>
          暂无审批事项
        </div>
      ) : (
        <div className="space-y-3">
          {(data?.items || []).map((item) => (
            <ApprovalCard
              key={item.key}
              item={item}
              onDecision={(approved) => {
                setDecision({ item, approved });
                setComment("");
              }}
              onRemind={() => void remind(item)}
              reminding={remindingKey === item.key}
            />
          ))}
        </div>
      )}

      {accountOpen && options ? (
        <AccountApplyModal
          options={options}
          onClose={() => setAccountOpen(false)}
          onSaved={async () => {
            setAccountOpen(false);
            setMessage("账户认证申请已提交");
            router.push("/approval/initiated");
          }}
        />
      ) : null}

      {decision ? (
        <div className="modal-mask" onClick={() => !saving && setDecision(null)}>
          <div className="modal-body !max-w-[520px]" onClick={(event) => event.stopPropagation()}>
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-lg font-semibold">
                {decision.approved ? "通过申请" : "驳回申请"}
              </h3>
              <button className="btn-ghost !p-2" onClick={() => setDecision(null)} disabled={saving}>
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="text-sm mb-3" style={{ color: "var(--text-secondary)" }}>
              {decision.item.title}
            </div>
            <textarea
              className="textarea"
              rows={3}
              maxLength={500}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
              placeholder="审批意见（选填）"
            />
            <div className="flex justify-end gap-2 mt-4">
              <button className="btn-ghost" onClick={() => setDecision(null)} disabled={saving}>
                取消
              </button>
              <button
                className={decision.approved ? "btn-primary" : "btn-danger"}
                onClick={() => void decide()}
                disabled={saving}
              >
                {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                {decision.approved ? "确认通过" : "确认驳回"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function ApprovalCard({
  item,
  onDecision,
  onRemind,
  reminding,
}: {
  item: ApprovalItem;
  onDecision: (approved: boolean) => void;
  onRemind: () => void;
  reminding: boolean;
}) {
  return (
    <div className="panel hud p-4">
      <div className="flex flex-col md:flex-row md:items-center gap-3">
        <div className="w-10 h-10 rounded-xl flex items-center justify-center" style={{ background: "var(--bg-surface-2)" }}>
          {item.kind === "org_join" || item.kind === "tenant_join" ? (
            <Building2 className="w-5 h-5" />
          ) : item.kind === "permission_import" ? (
            <Upload className="w-5 h-5" />
          ) : item.kind === "account_upgrade" ? (
            <BadgeCheck className="w-5 h-5" />
          ) : (
            <Clock3 className="w-5 h-5" />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <div className="font-semibold">{item.title}</div>
            {item.kind === "account_upgrade" ? (
              <span
                className={`badge ${
                  item.requested_membership_type === "supplier"
                    ? "warn"
                    : "primary"
                }`}
              >
                {item.requested_membership_type === "supplier"
                  ? "供应商认证"
                  : "员工认证"}
              </span>
            ) : null}
          </div>
          <div className="text-xs mt-1 flex flex-wrap gap-x-4 gap-y-1" style={{ color: "var(--text-muted)" }}>
            <span>申请人：{item.applicant_name || "—"}</span>
            <span>状态：{statusLabel(item.status)}</span>
            <span>时间：{item.requested_at ? formatDateTime(item.requested_at) : "—"}</span>
            {item.approver_name || item.decided_by_name ? (
              <span>
                审批人：{item.approver_name || item.decided_by_name}
                {item.is_proxy && item.decided_by_name
                  ? `（代：${item.decided_by_name}）`
                  : ""}
              </span>
            ) : null}
          </div>
          {item.reason ? <div className="text-sm mt-2">{item.reason}</div> : null}
        </div>
        {item.can_decide ? (
          <div className="flex gap-2">
            <button className="btn-ghost" onClick={() => onDecision(false)}>
              <XCircle className="w-4 h-4" /> 驳回
            </button>
            <button className="btn-primary" onClick={() => onDecision(true)}>
              <Check className="w-4 h-4" /> 通过
            </button>
          </div>
        ) : null}
        {item.can_remind ? (
          <button
            type="button"
            className="btn-ghost"
            onClick={onRemind}
            disabled={reminding}
          >
            {reminding ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <BellRing className="w-4 h-4" />
            )}
            提醒审核
          </button>
        ) : null}
      </div>
    </div>
  );
}

function ConfigPanel({
  templates,
}: {
  templates: NonNullable<ApprovalResponse["templates"]>;
}) {
  return (
    <div className="panel hud overflow-hidden">
      <div className="p-4 border-b" style={{ borderColor: "var(--border-color)" }}>
        <div className="font-semibold">流程模板</div>
        <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
          当前展示 flow-svc 已启用的流程模板，仅 admin 可见。
        </div>
      </div>
      {templates.length === 0 ? (
        <div className="p-8 text-center text-sm" style={{ color: "var(--text-muted)" }}>
          暂无流程模板或审批服务暂不可用
        </div>
      ) : (
        <div className="divide-y">
          {templates.map((template) => (
            <div key={template.id} className="p-4 flex items-center justify-between gap-3">
              <div>
                <div className="font-medium">{template.name}</div>
                <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                  {template.code} · v{template.version || 1}
                </div>
                {template.description ? <div className="text-sm mt-2">{template.description}</div> : null}
              </div>
              <span className="badge success">启用</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function AccountApplyModal({
  options,
  onClose,
  onSaved,
}: {
  options: AccountOptions;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [type, setType] = useState<"employee" | "supplier">("employee");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await api.post("/api/v1/iam/account-upgrade/requests", {
        requested_membership_type: type,
        reason: reason.trim() || undefined,
      });
      await onSaved();
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "提交失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal-body !max-w-[560px]" onClick={(event) => event.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">账户认证申请</h3>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={saving}>
            <X className="w-4 h-4" />
          </button>
        </div>
        <form className="space-y-3" onSubmit={(event) => void submit(event)}>
          <div className="grid grid-cols-2 gap-2">
            {options.requested_types.map((item) => (
              <button
                key={item.value}
                type="button"
                className={type === item.value ? "btn-primary" : "btn-ghost"}
                onClick={() => setType(item.value)}
              >
                {item.label}
              </button>
            ))}
          </div>
          <textarea
            className="textarea"
            rows={3}
            maxLength={500}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="申请说明（选填）"
          />
          {error ? <div className="text-sm" style={{ color: "var(--accent-danger)" }}>{error}</div> : null}
          <div className="flex justify-end gap-2">
            <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>
              取消
            </button>
            <button type="submit" className="btn-primary" disabled={saving || options.approver_count === 0}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              提交审批
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function statusLabel(status?: string | null) {
  return {
    pending: "待处理",
    approved: "已通过",
    rejected: "已驳回",
    running: "进行中",
    cancelled: "已取消",
    transferred: "已转办",
  }[String(status || "")] || status || "—";
}
