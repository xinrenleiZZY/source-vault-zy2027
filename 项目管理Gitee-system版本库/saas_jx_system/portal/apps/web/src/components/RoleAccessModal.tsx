"use client";

import { useMemo, useState } from "react";
import { Check, Loader2, ShieldCheck, X } from "lucide-react";

import { HttpError } from "@/lib/api";
import type { Role } from "@/lib/types";

export default function RoleAccessModal({
  title,
  resourceName,
  description,
  note,
  roles,
  initialRoleIds,
  onClose,
  onSave,
}: {
  title: string;
  resourceName: string;
  description?: string;
  note?: string;
  roles: Role[];
  initialRoleIds: number[];
  onClose: () => void;
  onSave: (roleIds: number[]) => Promise<void>;
}) {
  const [selected, setSelected] = useState<number[]>(
    Array.from(new Set(initialRoleIds || [])),
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const selectedSet = useMemo(() => new Set(selected), [selected]);

  const submit = async () => {
    setSaving(true);
    setError("");
    try {
      await onSave(selected);
    } catch (reason) {
      setError(reason instanceof HttpError ? reason.message : "角色配置失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-mask" onClick={() => !saving && onClose()}>
      <div className="modal-body role-access-modal" onClick={(e) => e.stopPropagation()}>
        <div className="role-access-head">
          <div className="role-access-icon">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div className="min-w-0 flex-1">
            <h3>{title}</h3>
            <p>
              {resourceName}
              {description ? ` · ${description}` : ""}
            </p>
          </div>
          <button
            type="button"
            className="btn-ghost !p-2"
            onClick={onClose}
            disabled={saving}
            aria-label="关闭"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="role-access-toolbar">
          <span>已选择 {selected.length} 个角色</span>
          <button
            type="button"
            onClick={() =>
              setSelected(
                selected.length === roles.length ? [] : roles.map((role) => role.id),
              )
            }
          >
            {selected.length === roles.length ? "取消全选" : "全选"}
          </button>
        </div>

        <div className="sharing-role-grid role-access-grid">
          {roles.length === 0 ? (
            <span className="role-access-empty">当前租户暂无可用角色</span>
          ) : (
            roles.map((role) => {
              const checked = selectedSet.has(role.id);
              return (
                <label
                  key={role.id}
                  className={`sharing-role-option ${checked ? "checked" : ""}`}
                >
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{role.name}</span>
                    <span
                      className="block truncate text-[11px]"
                      style={{ color: "var(--text-muted)" }}
                    >
                      {role.role_code}
                    </span>
                  </span>
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() =>
                      setSelected((current) =>
                        current.includes(role.id)
                          ? current.filter((id) => id !== role.id)
                          : [...current, role.id],
                      )
                    }
                  />
                </label>
              );
            })
          )}
        </div>

        {note && <div className="role-access-note">{note}</div>}
        {error && (
          <div className="text-sm mt-3" style={{ color: "var(--accent-danger)" }}>
            {error}
          </div>
        )}

        <div className="role-access-actions">
          <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>
            取消
          </button>
          <button
            type="button"
            className="btn-primary"
            onClick={submit}
            disabled={saving}
          >
            {saving ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Check className="w-4 h-4" />
            )}
            {saving ? "保存中…" : "保存角色配置"}
          </button>
        </div>
      </div>
    </div>
  );
}
