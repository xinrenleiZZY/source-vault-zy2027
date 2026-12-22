"use client";

import { useEffect, useMemo, useState } from "react";
import { Loader2, Plus, Trash2 } from "lucide-react";

export type DataScopeType =
  | "self"
  | "department"
  | "department_tree"
  | "custom"
  | "tenant"
  | "all";

export interface DataScopeRule {
  id?: number;
  resource_code: string;
  scope_type: DataScopeType;
  org_ids: number[];
  include_self: boolean;
  effect: "allow" | "deny";
  effective_from?: string | null;
  effective_to?: string | null;
  field_mask: Record<string, unknown>;
}

export interface DataScopeOrg {
  id: number;
  name: string;
  path: string;
}

const SCOPE_LABELS: Record<DataScopeType, string> = {
  self: "仅本人",
  department: "本部门",
  department_tree: "本部门及下级部门",
  custom: "指定组织",
  tenant: "当前租户全部组织",
  all: "全部范围（仍限当前租户）",
};

function newRule(): DataScopeRule {
  return {
    resource_code: "",
    scope_type: "self",
    org_ids: [],
    include_self: true,
    effect: "allow",
    effective_from: null,
    effective_to: null,
    field_mask: {},
  };
}

function toLocalDateTime(value?: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

function toIso(value: string): string | null {
  return value ? new Date(value).toISOString() : null;
}

export default function DataScopeEditor({
  initial,
  orgs = [],
  canAssign,
  saving,
  allowCustom = true,
  allowEffect = true,
  allowTime = true,
  allowIncludeSelf = true,
  onSave,
}: {
  initial: DataScopeRule[];
  orgs?: DataScopeOrg[];
  canAssign: boolean;
  saving: boolean;
  allowCustom?: boolean;
  allowEffect?: boolean;
  allowTime?: boolean;
  allowIncludeSelf?: boolean;
  onSave: (rules: DataScopeRule[]) => Promise<void>;
}) {
  const [rows, setRows] = useState<DataScopeRule[]>(initial);
  const initialKey = useMemo(() => JSON.stringify(initial), [initial]);

  useEffect(() => {
    setRows(initial);
    // initialKey changes only when the persisted rule set is reloaded.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialKey]);

  const update = <K extends keyof DataScopeRule>(
    index: number,
    key: K,
    value: DataScopeRule[K]
  ) => {
    setRows((current) =>
      current.map((row, rowIndex) =>
        rowIndex === index ? { ...row, [key]: value } : row
      )
    );
  };

  const duplicateKey =
    new Set(rows.map((row) => `${row.resource_code.trim()}:${row.effect}`)).size !==
    rows.length;
  const invalid =
    duplicateKey ||
    rows.some(
      (row) =>
        !row.resource_code.trim() ||
        (row.scope_type === "custom" && row.org_ids.length === 0)
    );

  const save = () =>
    onSave(
      rows.map((row) => ({
        ...row,
        resource_code: row.resource_code.trim(),
        org_ids: row.scope_type === "custom" ? row.org_ids : [],
        include_self:
          allowIncludeSelf && (row.include_self || row.scope_type === "self"),
        effective_from: row.effective_from || null,
        effective_to: row.effective_to || null,
      }))
    );

  return (
    <div className="space-y-4">
      <div className="rounded-xl border p-4" style={{ borderColor: "var(--border-color)" }}>
        <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
          <div>
            <div className="text-sm font-semibold">资源数据范围</div>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              精确资源规则优先于 <code>*</code> 默认规则；第三方仍需在自身查询中执行过滤。
            </div>
          </div>
          <button
            type="button"
            className="btn-ghost !py-1.5 !px-3 text-xs"
            disabled={!canAssign || saving}
            onClick={() => setRows((current) => [...current, newRule()])}
          >
            <Plus className="w-3.5 h-3.5" /> 新增规则
          </button>
        </div>

        <div className="space-y-3 mt-4">
          {rows.length === 0 ? (
            <div
              className="rounded-lg p-4 text-sm"
              style={{
                border: "1px dashed var(--border-color)",
                color: "var(--text-muted)",
              }}
            >
              暂无单独范围。第三方资源未配置时默认仅本人可见。
            </div>
          ) : null}
          {rows.map((row, index) => (
            <div
              key={`${row.id ?? "new"}-${index}`}
              className="rounded-lg border p-3 space-y-3"
              style={{ borderColor: "var(--border-color)", background: "var(--bg-surface-2)" }}
            >
              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                <label>
                  <span className="label">资源编码</span>
                  <input
                    className="input"
                    value={row.resource_code}
                    disabled={!canAssign || saving}
                    onChange={(event) =>
                      update(index, "resource_code", event.target.value)
                    }
                    placeholder="task_center:task"
                  />
                </label>
                <label>
                  <span className="label">范围类型</span>
                  <select
                    className="select"
                    value={row.scope_type}
                    disabled={!canAssign || saving}
                    onChange={(event) =>
                      update(index, "scope_type", event.target.value as DataScopeType)
                    }
                  >
                    {(Object.keys(SCOPE_LABELS) as DataScopeType[])
                      .filter((value) => allowCustom || value !== "custom")
                      .map((value) => (
                        <option key={value} value={value}>
                          {SCOPE_LABELS[value]}
                        </option>
                      ))}
                  </select>
                </label>
                {allowEffect ? (
                  <label>
                    <span className="label">效果</span>
                    <select
                      className="select"
                      value={row.effect}
                      disabled={!canAssign || saving}
                      onChange={(event) =>
                        update(
                          index,
                          "effect",
                          event.target.value as "allow" | "deny"
                        )
                      }
                    >
                      <option value="allow">允许</option>
                      <option value="deny">排除</option>
                    </select>
                  </label>
                ) : null}
                <label className="flex items-end gap-2 pb-2 text-sm cursor-pointer">
                  <input
                    type="checkbox"
                    className="w-4 h-4"
                    checked={row.include_self}
                    disabled={
                      !canAssign || saving || !allowIncludeSelf
                    }
                    onChange={(event) =>
                      update(index, "include_self", event.target.checked)
                    }
                  />
                  同时包含本人数据
                </label>
              </div>

              {row.scope_type === "custom" ? (
                <label>
                  <span className="label">指定组织</span>
                  <select
                    multiple
                    className="select min-h-28"
                    value={row.org_ids.map(String)}
                    disabled={!canAssign || saving}
                    onChange={(event) =>
                      update(
                        index,
                        "org_ids",
                        Array.from(event.target.selectedOptions).map((option) =>
                          Number(option.value)
                        )
                      )
                    }
                  >
                    {orgs.map((org) => (
                      <option key={org.id} value={org.id}>
                        {org.name} · {org.path}
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}

              {allowTime ? (
                <div className="grid gap-3 md:grid-cols-2">
                  <label>
                    <span className="label">生效时间</span>
                    <input
                      type="datetime-local"
                      className="input"
                      value={toLocalDateTime(row.effective_from)}
                      disabled={!canAssign || saving}
                      onChange={(event) =>
                        update(index, "effective_from", toIso(event.target.value))
                      }
                    />
                  </label>
                  <label>
                    <span className="label">失效时间</span>
                    <input
                      type="datetime-local"
                      className="input"
                      value={toLocalDateTime(row.effective_to)}
                      disabled={!canAssign || saving}
                      onChange={(event) =>
                        update(index, "effective_to", toIso(event.target.value))
                      }
                    />
                  </label>
                </div>
              ) : null}

              <div className="flex justify-between items-center gap-3">
                <label className="flex items-center gap-2 text-sm cursor-pointer">
                  <input
                    type="checkbox"
                    className="w-4 h-4"
                    checked={Boolean(row.field_mask?.email)}
                    disabled={!canAssign || saving}
                    onChange={(event) =>
                      update(index, "field_mask", {
                        ...row.field_mask,
                        email: event.target.checked,
                      })
                    }
                  />
                  邮箱字段脱敏
                </label>
                <button
                  type="button"
                  className="btn-ghost !py-1.5 !px-3 text-xs"
                  disabled={!canAssign || saving}
                  style={{ color: "var(--accent-danger)" }}
                  onClick={() =>
                    setRows((current) =>
                      current.filter((_, rowIndex) => rowIndex !== index)
                    )
                  }
                >
                  <Trash2 className="w-3.5 h-3.5" /> 删除
                </button>
              </div>
            </div>
          ))}
        </div>

        {duplicateKey ? (
          <div className="text-xs mt-3" style={{ color: "var(--accent-danger)" }}>
            同一资源的允许/排除规则只能各有一条。
          </div>
        ) : null}

        {canAssign ? (
          <div className="flex justify-end mt-4">
            <button
              type="button"
              className="btn-primary"
              disabled={saving || invalid}
              onClick={() => void save()}
            >
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
              保存数据范围
            </button>
          </div>
        ) : (
          <div className="text-xs mt-4" style={{ color: "var(--text-muted)" }}>
            当前账号没有 <code>iam:data-scope:assign</code>，只能查看。
          </div>
        )}
      </div>
    </div>
  );
}
