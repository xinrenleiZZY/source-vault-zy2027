"use client";

import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import {
  api,
  type ManagedAccount,
  type PermissionCatalog,
  type PermissionDefinition,
  type PermissionTemplate,
} from "@/lib/api";

type Tab = "accounts" | "visitors" | "denied" | "mappings";

const LEVEL_LABELS: Record<string, string> = {
  admin: "管理员",
  viewer: "管理层只读",
  data_ops: "数据运维",
  operator: "运营",
  guest: "访客",
  denied: "无访问许可",
};

export default function PermissionsPage() {
  const [tab, setTab] = useState<Tab>("accounts");
  const [catalog, setCatalog] = useState<PermissionCatalog | null>(null);
  const [templates, setTemplates] = useState<PermissionTemplate[]>([]);
  const [accounts, setAccounts] = useState<ManagedAccount[]>([]);
  const [visitors, setVisitors] = useState<ManagedAccount[]>([]);
  const [deniedAccounts, setDeniedAccounts] = useState<ManagedAccount[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [selectedVisitorId, setSelectedVisitorId] = useState<number | null>(null);
  const [selectedDeniedId, setSelectedDeniedId] = useState<number | null>(null);
  const [keyword, setKeyword] = useState("");
  const [draftPermissions, setDraftPermissions] = useState<Set<string>>(new Set());
  const [templateLevel, setTemplateLevel] = useState("operator");
  const [templateDraft, setTemplateDraft] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAccounts = useCallback(async (preferredId?: number | null) => {
    const response = await api.permissions.accounts();
    setAccounts(response.items);
    setSelectedId((current) => {
      const wanted = preferredId ?? current;
      return response.items.some((item) => item.portal_user_id === wanted)
        ? wanted
        : response.items[0]?.portal_user_id ?? null;
    });
  }, []);

  const loadTemplates = useCallback(async () => {
    const response = await api.permissions.templates();
    setTemplates(response.items);
  }, []);

  const loadVisitors = useCallback(async (preferredId?: number | null) => {
    const response = await api.permissions.visitors();
    setVisitors(response.items);
    setSelectedVisitorId((current) => {
      const wanted = preferredId ?? current;
      return response.items.some((item) => item.portal_user_id === wanted)
        ? wanted
        : response.items[0]?.portal_user_id ?? null;
    });
  }, []);

  const loadDenied = useCallback(async (preferredId?: number | null) => {
    const response = await api.permissions.denied();
    setDeniedAccounts(response.items);
    setSelectedDeniedId((current) => {
      const wanted = preferredId ?? current;
      return response.items.some((item) => item.portal_user_id === wanted)
        ? wanted
        : response.items[0]?.portal_user_id ?? null;
    });
  }, []);

  const syncPortalAccounts = async () => {
    setSyncing(true);
    setError(null);
    try {
      const result = await api.permissions.syncFromPortal();
      await Promise.all([
        loadAccounts(selectedId),
        loadVisitors(selectedVisitorId),
        loadDenied(selectedDeniedId),
      ]);
      setMessage(result.message);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "门户账号刷新失败");
    } finally {
      setSyncing(false);
    }
  };

  useEffect(() => {
    let active = true;
    api.permissions
      .syncFromPortal()
      .catch(() => null)
      .then(() => Promise.all([
        api.permissions.catalog(),
        api.permissions.templates(),
        api.permissions.accounts(),
        api.permissions.visitors(),
        api.permissions.denied(),
      ]))
      .then(([nextCatalog, nextTemplates, nextAccounts, nextVisitors, nextDenied]) => {
        if (!active) return;
        setCatalog(nextCatalog);
        setTemplates(nextTemplates.items);
        setAccounts(nextAccounts.items);
        setVisitors(nextVisitors.items);
        setDeniedAccounts(nextDenied.items);
        setSelectedId(nextAccounts.items[0]?.portal_user_id ?? null);
        setSelectedVisitorId(nextVisitors.items[0]?.portal_user_id ?? null);
        setSelectedDeniedId(nextDenied.items[0]?.portal_user_id ?? null);
      })
      .catch((reason) => {
        if (active) setError(reason instanceof Error ? reason.message : "权限数据加载失败");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const selected = useMemo(
    () => accounts.find((account) => account.portal_user_id === selectedId) ?? null,
    [accounts, selectedId],
  );
  const selectedVisitor = useMemo(
    () => visitors.find((account) => account.portal_user_id === selectedVisitorId) ?? null,
    [selectedVisitorId, visitors],
  );
  const selectedDenied = useMemo(
    () => deniedAccounts.find((account) => account.portal_user_id === selectedDeniedId) ?? null,
    [deniedAccounts, selectedDeniedId],
  );

  useEffect(() => {
    const account = tab === "visitors" ? selectedVisitor : selected;
    setDraftPermissions(new Set(account?.permissions ?? []));
    setMessage(null);
  }, [selected, selectedVisitor, tab]);

  const activeTemplate = useMemo(
    () => templates.find((item) => item.level === templateLevel) ?? null,
    [templateLevel, templates],
  );

  useEffect(() => {
    setTemplateDraft(new Set(activeTemplate?.permissions ?? []));
    setMessage(null);
  }, [activeTemplate]);

  const visibleAccounts = useMemo(() => {
    const value = keyword.trim().toLowerCase();
    if (!value) return accounts;
    return accounts.filter((account) =>
      `${account.username} ${account.display_name ?? ""} ${account.portal_roles.join(" ")}`
        .toLowerCase()
        .includes(value),
    );
  }, [accounts, keyword]);
  const visibleVisitors = useMemo(() => {
    const value = keyword.trim().toLowerCase();
    if (!value) return visitors;
    return visitors.filter((account) =>
      `${account.username} ${account.display_name ?? ""} ${account.portal_roles.join(" ")}`
        .toLowerCase()
        .includes(value),
    );
  }, [keyword, visitors]);
  const visibleDenied = useMemo(() => {
    const value = keyword.trim().toLowerCase();
    if (!value) return deniedAccounts;
    return deniedAccounts.filter((account) =>
      `${account.username} ${account.display_name ?? ""} ${account.portal_roles.join(" ")}`
        .toLowerCase()
        .includes(value),
    );
  }, [deniedAccounts, keyword]);

  const saveCustomPermissions = async () => {
    if (!selected) return;
    setSaving(true);
    setError(null);
    try {
      await api.permissions.saveAccount(selected.portal_user_id, {
        permissions: [...draftPermissions],
      });
      await loadAccounts(selected.portal_user_id);
      setMessage("账号自定义权限已保存");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "权限保存失败");
    } finally {
      setSaving(false);
    }
  };

  const saveVisitorPermissions = async () => {
    if (!selectedVisitor) return;
    setSaving(true);
    setError(null);
    try {
      await api.permissions.saveAccount(selectedVisitor.portal_user_id, {
        permissions: [...draftPermissions],
      });
      await loadVisitors(selectedVisitor.portal_user_id);
      setMessage("访客账号级权限已保存");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "访客权限保存失败");
    } finally {
      setSaving(false);
    }
  };

  if (loading || !catalog) {
    return <div className="card p-8 text-sm text-center">正在加载权限配置...</div>;
  }
  const portalIam = catalog.permission_source === "portal_iam";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">权限管理</h1>
          <p className="mt-1 text-sm" style={{ color: "var(--text-tertiary)" }}>
            {portalIam
              ? "当前已切换完整门户 IAM：角色和权限点由门户管理，本系统仅展示身份映射和有效结果。"
              : "账号来源为已登录过本系统的门户账号；基础身份由门户角色锁定。"}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={syncing}
            onClick={() => void syncPortalAccounts()}
            className="rounded-lg px-3 py-2 text-sm font-medium disabled:opacity-45"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}
          >
            {syncing ? "同步中..." : "刷新门户账号"}
          </button>
        <div className="flex rounded-lg p-1" style={{ backgroundColor: "var(--bg-tertiary)" }}>
          <TabButton active={tab === "accounts"} onClick={() => setTab("accounts")}>
            账号权限<span className="ml-1.5 text-[10px] font-normal opacity-65">{accounts.length}</span>
          </TabButton>
          <TabButton active={tab === "visitors"} onClick={() => setTab("visitors")}>
            访客<span className="ml-1.5 text-[10px] font-normal opacity-65">{visitors.length}</span>
          </TabButton>
          <TabButton active={tab === "denied"} onClick={() => setTab("denied")}>
            无权限<span className="ml-1.5 text-[10px] font-normal opacity-65">{deniedAccounts.length}</span>
          </TabButton>
          <TabButton active={tab === "mappings"} onClick={() => setTab("mappings")}>门户映射</TabButton>
        </div>
        </div>
      </div>

      {error && <Notice text={error} tone="error" />}
      {message && <Notice text={message} tone="success" />}

      {tab === "accounts" ? (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-[320px_minmax(0,1fr)]">
          <section className="card overflow-hidden">
            <div className="border-b p-4" style={{ borderColor: "var(--border-color)" }}>
              <label className="mb-2 block text-xs" style={{ color: "var(--text-tertiary)" }}>
                搜索账号
              </label>
              <input
                value={keyword}
                onChange={(event) => setKeyword(event.target.value)}
                placeholder="门户账号、姓名或门户角色"
                className="w-full rounded-lg border px-3 py-2 text-sm"
                style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-primary)" }}
              />
            </div>
            <div className="max-h-[640px] overflow-y-auto">
              {visibleAccounts.map((account) => (
                <button
                  key={account.portal_user_id}
                  type="button"
                  onClick={() => setSelectedId(account.portal_user_id)}
                  className="flex w-full items-center gap-3 border-b px-4 py-3 text-left"
                  style={{
                    borderColor: "var(--border-color)",
                    backgroundColor: account.portal_user_id === selectedId ? "var(--bg-tertiary)" : "transparent",
                  }}
                >
                  {account.avatar_url ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={account.avatar_url} alt="" className="h-9 w-9 rounded-full object-cover" />
                  ) : (
                    <span className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-600 text-sm font-semibold text-white">
                      {account.username.slice(0, 1).toUpperCase()}
                    </span>
                  )}
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium">{account.display_name || account.username}</span>
                    <span className="block truncate text-xs" style={{ color: "var(--text-tertiary)" }}>
                      {account.username} · {account.system_level_label}
                    </span>
                  </span>
                  <LevelBadge level={account.system_level} label={account.system_level_label} />
                </button>
              ))}
              {!visibleAccounts.length && (
                <p className="p-6 text-center text-sm" style={{ color: "var(--text-tertiary)" }}>
                  暂无已分配身份的账号，访客请到“访客”页处理
                </p>
              )}
            </div>
          </section>

          <section className="card p-5">
            {!selected ? (
              <p className="py-16 text-center text-sm" style={{ color: "var(--text-tertiary)" }}>
                请选择一个已登录账号
              </p>
            ) : (
              <>
                <AccountHeader account={selected} />
                <div className="mt-5 rounded-xl p-4" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                  <h3 className="text-sm font-semibold">门户身份映射</h3>
                  <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
                    基础身份由门户 role_code 锁定。这里只允许管理员为本账号增加允许项或拒绝项。
                  </p>
                  <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
                    <span className="rounded-md px-2 py-1" style={{ backgroundColor: "var(--card-bg)" }}>
                      门户角色：{selected.portal_roles.join(" / ") || "无"}
                    </span>
                    <span className="rounded-md px-2 py-1 text-white" style={{ backgroundColor: "var(--accent-blue)" }}>
                      系统身份：{selected.system_level_label}
                    </span>
                    <span className="rounded-md px-2 py-1" style={{ backgroundColor: "var(--card-bg)" }}>
                      允许例外 {selected.allowed_permissions.length} 项
                    </span>
                    <span className="rounded-md px-2 py-1" style={{ backgroundColor: "var(--card-bg)" }}>
                      拒绝例外 {selected.denied_permissions.length} 项
                    </span>
                  </div>
                  {selected.portal_is_admin && (
                    <p className="mt-3 text-xs text-amber-600">
                      此账号由 admin 或 department_manager 映射，固定拥有本系统全部权限。
                    </p>
                  )}
                </div>

                {portalIam ? (
                  <div className="mt-5 rounded-xl px-4 py-3 text-sm" style={{ backgroundColor: "#ecfdf5", color: "#047857" }}>
                    该账号的页面和功能权限由门户角色权限点管理。请到门户角色管理中调整。
                  </div>
                ) : (
                  <>
                    <div className="mt-5">
                      <AccessPreview
                        catalog={catalog}
                        selected={draftPermissions}
                        dirty={draftPermissions.size !== selected.permissions.length
                          || selected.permissions.some((permission) => !draftPermissions.has(permission))}
                      />
                    </div>

                    <div className="mt-5">
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <h3 className="text-sm font-semibold">页面与功能权限</h3>
                          <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
                            当前已选 {draftPermissions.size} / {catalog.pages.length + catalog.functions.length} 项。
                          </p>
                        </div>
                        <button
                          type="button"
                          disabled={saving || selected.portal_is_admin}
                          onClick={() => void saveCustomPermissions()}
                          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500 disabled:opacity-45"
                        >
                          保存账号级权限
                        </button>
                      </div>
                      <PermissionEditor
                        catalog={catalog}
                        selected={draftPermissions}
                        disabled={saving || selected.portal_is_admin}
                        disabledKeys={new Set(["page.permissions", "func.permissions.manage"])}
                        onChange={setDraftPermissions}
                      />
                    </div>
                  </>
                )}
              </>
            )}
          </section>
        </div>
      ) : tab === "visitors" ? (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-[320px_minmax(0,1fr)]">
          <section className="card overflow-hidden">
            <div className="border-b p-4" style={{ borderColor: "var(--border-color)" }}>
              <div className="mb-3 flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold">员工访客</h2>
                  <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
                    employee 角色默认映射为访客
                  </p>
                </div>
                <span className="rounded-full px-2 py-1 text-[11px] font-semibold" style={{ backgroundColor: "rgba(14,165,233,.1)", color: "#0284c7" }}>
                  {visitors.length}
                </span>
              </div>
              <input
                value={keyword}
                onChange={(event) => setKeyword(event.target.value)}
                placeholder="门户账号、姓名或门户角色"
                className="w-full rounded-lg border px-3 py-2 text-sm"
                style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-primary)" }}
              />
            </div>
            <div className="max-h-[640px] overflow-y-auto">
              {visibleVisitors.map((account) => (
                <button
                  key={account.portal_user_id}
                  type="button"
                  onClick={() => setSelectedVisitorId(account.portal_user_id)}
                  className="flex w-full items-center gap-3 border-b px-4 py-3 text-left"
                  style={{
                    borderColor: "var(--border-color)",
                    backgroundColor: account.portal_user_id === selectedVisitorId ? "var(--bg-tertiary)" : "transparent",
                  }}
                >
                  <span className="flex h-9 w-9 items-center justify-center rounded-full bg-sky-600 text-sm font-semibold text-white">
                    {account.username.slice(0, 1).toUpperCase()}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium">{account.display_name || account.username}</span>
                    <span className="block truncate text-xs" style={{ color: "var(--text-tertiary)" }}>
                      {account.username} · employee 访客
                    </span>
                  </span>
                  <span className="rounded-full bg-sky-50 px-2 py-1 text-[11px] font-semibold text-sky-700">访客</span>
                </button>
              ))}
              {!visibleVisitors.length && (
                <div className="p-8 text-center">
                  <p className="text-sm font-medium">暂无待分配访客</p>
                  <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
                    未登录过的门户账号不会提前出现在列表中
                  </p>
                </div>
              )}
            </div>
          </section>

          <section className="card p-5">
            {!selectedVisitor ? (
              <div className="flex min-h-[360px] items-center justify-center text-center">
                <div>
                  <p className="text-3xl">👋</p>
                  <p className="mt-3 text-sm font-semibold">选择一位访客分配身份</p>
                  <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
                    分配后会自动移入“账号权限”，并按对应身份开放功能
                  </p>
                </div>
              </div>
            ) : (
              <>
                <AccountHeader account={selectedVisitor} />
                <div className="mt-5 rounded-xl px-4 py-3 text-sm" style={{ backgroundColor: "#ecfdf5", color: "#047857" }}>
                  {portalIam
                    ? "访客权限由门户 employee 角色权限点管理。"
                    : "员工由 employee 角色默认映射为访客，管理员可为具体账号增加允许项或拒绝默认权限。"}
                </div>
                {!portalIam && (
                  <div className="mt-5 rounded-xl border p-4" style={{ borderColor: "rgba(14,165,233,.18)", backgroundColor: "rgba(14,165,233,.045)" }}>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="text-sm font-semibold">访客账号级权限</h3>
                    </div>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => void saveVisitorPermissions()}
                      className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500 disabled:opacity-45"
                    >
                      保存访客权限
                    </button>
                  </div>
                  <div className="mt-4">
                    <PermissionEditor
                      catalog={catalog}
                      selected={draftPermissions}
                      disabled={saving}
                      disabledKeys={new Set(["page.permissions", "func.permissions.manage"])}
                      onChange={setDraftPermissions}
                    />
                  </div>
                </div>
                )}
              </>
            )}
          </section>
        </div>
      ) : tab === "denied" ? (
        <section className="card p-5">
          <h2 className="text-lg font-semibold">无访问许可账号</h2>
          <p className="mt-1 text-sm" style={{ color: "var(--text-tertiary)" }}>
            这些账号没有匹配的门户角色。请在门户调整角色，本系统不能本地授予身份。
          </p>
          <div className="mt-5 grid grid-cols-1 gap-3 lg:grid-cols-2">
            {visibleDenied.map((account) => (
              <button
                key={account.portal_user_id}
                type="button"
                onClick={() => setSelectedDeniedId(account.portal_user_id)}
                className="rounded-xl border p-4 text-left"
                style={{
                  borderColor: account.portal_user_id === selectedDeniedId ? "var(--accent-blue)" : "var(--border-color)",
                  backgroundColor: "var(--bg-primary)",
                }}
              >
                <strong className="block text-sm">{account.display_name || account.username}</strong>
                <span className="mt-1 block text-xs" style={{ color: "var(--text-tertiary)" }}>
                  {account.username} · 门户角色：{account.portal_roles.join(" / ") || "无"}
                </span>
              </button>
            ))}
            {!visibleDenied.length && (
              <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>当前没有无访问许可账号。</p>
            )}
          </div>
          {selectedDenied && (
            <div className="mt-5 rounded-xl p-4" style={{ backgroundColor: "var(--bg-tertiary)" }}>
              <p className="text-sm font-semibold">{selectedDenied.display_name || selectedDenied.username}</p>
              <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
                请门户管理员为该用户配置 admin、department_manager、executive、gm、it、position_amazon_operations 或 employee 角色。
              </p>
            </div>
          )}
        </section>
      ) : (
        <section className="card p-5">
          <h2 className="text-lg font-semibold">门户角色映射</h2>
          <p className="mt-1 text-sm" style={{ color: "var(--text-tertiary)" }}>
            映射由门户 role_code 锁定，调整门户角色后账号会在下一次校验时自动切换基础身份。
          </p>
          {portalIam && (
            <div className="mt-4 rounded-lg px-4 py-3 text-sm" style={{ backgroundColor: "#ecfdf5", color: "#047857" }}>
              完整门户 IAM 已启用：页面和功能权限以门户
              `/api/v1/iam/auth/me/permissions` 返回的 `aiar:*` 权限点为准。
            </div>
          )}
          <div className="mt-5 overflow-hidden rounded-xl border" style={{ borderColor: "var(--border-color)" }}>
            <table className="data-table">
              <thead>
                <tr><th>优先级</th><th>门户 role_code</th><th>本系统身份</th><th>说明</th></tr>
              </thead>
              <tbody>
                {[
                  ["1", "admin / department_manager", "管理员", "全部权限；department_manager 仅管理普通业务账号"],
                  ["2", "executive / gm", "管理层只读", "查询、分析、导出"],
                  ["3", "it", "数据运维", "同步、数据源、运维、导出"],
                  ["4", "position_amazon_operations", "运营", "日常补货业务"],
                  ["5", "employee", "访客", "仪表盘、数据大屏"],
                  ["6", "其他 / 无角色", "无访问许可", "拒绝进入业务页面"],
                ].map((row) => (
                  <tr key={row[1]}>
                    {row.map((cell, index) => (
                      <td key={index} className={index === 1 ? "font-mono text-xs" : "text-sm"}>{cell}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-5 grid grid-cols-1 gap-3 lg:grid-cols-2">
            {templates.map((template) => (
              <div key={template.level} className="rounded-xl border p-4" style={{ borderColor: "var(--border-color)" }}>
                <div className="flex items-center justify-between">
                  <strong className="text-sm">{template.label}</strong>
                  <span className="rounded-full px-2 py-1 text-[11px]" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                    锁定 · {template.permissions.length} 项
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function TabButton({ active, onClick, children }: {
  active: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded-md px-4 py-2 text-sm font-medium"
      style={{
        backgroundColor: active ? "var(--card-bg)" : "transparent",
        color: active ? "var(--text-primary)" : "var(--text-tertiary)",
        boxShadow: active ? "var(--card-shadow)" : "none",
      }}
    >
      {children}
    </button>
  );
}

function Notice({ text, tone }: { text: string; tone: "success" | "error" }) {
  return (
    <div
      className="rounded-lg px-4 py-3 text-sm"
      style={{
        backgroundColor: tone === "success" ? "#ecfdf5" : "#fef2f2",
        color: tone === "success" ? "#047857" : "#b91c1c",
      }}
    >
      {text}
    </div>
  );
}

function AccountHeader({ account }: { account: ManagedAccount }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div className="flex items-center gap-3">
        {account.avatar_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={account.avatar_url} alt="" className="h-12 w-12 rounded-full object-cover" />
        ) : (
          <span className="flex h-12 w-12 items-center justify-center rounded-full bg-blue-600 text-lg font-semibold text-white">
            {account.username.slice(0, 1).toUpperCase()}
          </span>
        )}
        <div>
          <h2 className="text-lg font-semibold">{account.display_name || account.username}</h2>
          <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>
            {account.username} · 门户角色：{account.portal_roles.join(" / ") || "无"}
          </p>
        </div>
      </div>
      <div className="text-right text-xs" style={{ color: "var(--text-tertiary)" }}>
        <LevelBadge level={account.system_level} label={account.system_level_label} />
        <p className="mt-2">最近登录：{formatTime(account.last_login_at)}</p>
      </div>
    </div>
  );
}

function LevelBadge({ level, label }: { level: string; label: string }) {
  const colors: Record<string, [string, string]> = {
    admin: ["#fef3c7", "#92400e"],
    viewer: ["#ede9fe", "#6d28d9"],
    data_ops: ["#ffedd5", "#9a3412"],
    operator: ["#dbeafe", "#1d4ed8"],
    guest: ["#e0f2fe", "#0369a1"],
    denied: ["#fee2e2", "#b91c1c"],
  };
  const [background, color] = colors[level] ?? colors.denied;
  return (
    <span className="rounded-full px-2 py-1 text-[11px] font-semibold" style={{ background, color }}>
      {label}
    </span>
  );
}

function AccessPreview({
  catalog,
  selected,
  dirty,
}: {
  catalog: PermissionCatalog;
  selected: Set<string>;
  dirty: boolean;
}) {
  const pages = catalog.pages.filter((item) => selected.has(item.key));
  const functions = catalog.functions.filter((item) => selected.has(item.key));
  const pageGroups = groupPermissions(pages);

  return (
    <div className="rounded-xl border p-4" style={{ borderColor: "var(--border-color)" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold">权限生效预览</h3>
          <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
            按当前勾选展示保存后的导航入口和可执行操作。
          </p>
        </div>
        <span className="rounded-full px-2 py-1 text-[11px]" style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>
          {dirty ? "有未保存修改" : "与当前生效权限一致"}
        </span>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div>
          <p className="mb-2 text-xs font-semibold">
            导航入口 <span style={{ color: "var(--text-tertiary)" }}>{pages.length} 个页面</span>
          </p>
          <div className="space-y-2">
            {[...pageGroups.entries()].map(([group, items]) => (
              <div key={group} className="rounded-lg p-2.5" style={{ backgroundColor: "var(--bg-primary)" }}>
                <div className="text-[11px] font-semibold" style={{ color: "var(--text-secondary)" }}>{group}</div>
                <div className="mt-1 flex flex-wrap gap-1">
                  {items.map((item) => (
                    <span key={item.key} className="rounded-md px-1.5 py-0.5 text-[10px]" style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>
                      {item.label}
                    </span>
                  ))}
                </div>
              </div>
            ))}
            {!pages.length && <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>未选择页面，账号登录后没有可用入口。</p>}
          </div>
        </div>
        <div>
          <p className="mb-2 text-xs font-semibold">
            可执行操作 <span style={{ color: "var(--text-tertiary)" }}>{functions.length} 项</span>
          </p>
          <div className="flex flex-wrap gap-1.5">
            {functions.map((item) => (
              <span key={item.key} className="rounded-md px-2 py-1 text-[10px]" style={{ backgroundColor: "rgba(37,99,235,.09)", color: "var(--accent-blue)" }}>
                {item.label}
              </span>
            ))}
            {!functions.length && <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>仅可查看，没有写操作权限。</p>}
          </div>
        </div>
      </div>
    </div>
  );
}

function PermissionEditor({
  catalog,
  selected,
  disabled,
  onChange,
  disabledKeys = new Set<string>(),
}: {
  catalog: PermissionCatalog;
  selected: Set<string>;
  disabled: boolean;
  onChange: (next: Set<string>) => void;
  disabledKeys?: Set<string>;
}) {
  const toggle = (key: string) => {
    if (disabledKeys.has(key)) return;
    const next = new Set(selected);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    onChange(next);
  };

  const toggleGroup = (items: PermissionDefinition[]) => {
    const keys = items.filter((item) => !disabledKeys.has(item.key)).map((item) => item.key);
    const allSelected = keys.every((key) => selected.has(key));
    const next = new Set(selected);
    for (const key of keys) {
      if (allSelected) next.delete(key);
      else next.add(key);
    }
    onChange(next);
  };

  return (
    <div className="grid grid-cols-1 gap-5 2xl:grid-cols-2">
      <PermissionSection
        title="页面导航"
        subtitle="控制页面能否打开，未授权页面显示 404。"
        items={catalog.pages}
        selected={selected}
        disabled={disabled}
        disabledKeys={disabledKeys}
        onToggle={toggle}
        onToggleGroup={toggleGroup}
      />
      <PermissionSection
        title="功能操作"
        subtitle="控制参数修改、计算、同步、导出等关键动作。"
        items={catalog.functions}
        selected={selected}
        disabled={disabled}
        disabledKeys={disabledKeys}
        onToggle={toggle}
        onToggleGroup={toggleGroup}
      />
    </div>
  );
}

function PermissionSection({
  title,
  subtitle,
  items,
  selected,
  disabled,
  onToggle,
  onToggleGroup,
  disabledKeys,
}: {
  title: string;
  subtitle: string;
  items: PermissionDefinition[];
  selected: Set<string>;
  disabled: boolean;
  onToggle: (key: string) => void;
  onToggleGroup: (items: PermissionDefinition[]) => void;
  disabledKeys: Set<string>;
}) {
  const groups = useMemo(() => groupPermissions(items), [items]);
  return (
    <div className="rounded-xl border p-4" style={{ borderColor: "var(--border-color)" }}>
      <div className="mb-3">
        <h3 className="text-sm font-semibold">{title}</h3>
        <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>{subtitle}</p>
      </div>
      <div className="space-y-3">
        {[...groups.entries()].map(([group, groupItems]) => {
          const enabledItems = groupItems.filter((item) => !disabledKeys.has(item.key));
          const allSelected = enabledItems.length > 0 && enabledItems.every((item) => selected.has(item.key));
          return (
            <div key={group} className="rounded-lg p-3" style={{ backgroundColor: "var(--bg-primary)" }}>
              <div className="mb-2 flex items-center justify-between gap-3">
                <span className="text-xs font-semibold" style={{ color: "var(--text-secondary)" }}>{group}</span>
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => onToggleGroup(groupItems)}
                  className="text-[11px] text-blue-600 disabled:opacity-40"
                >
                  {allSelected ? "取消全组" : "全选本组"}
                </button>
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {groupItems.map((item) => (
                  <label key={item.key} className="flex cursor-pointer items-start gap-2 text-xs">
                    <input
                      type="checkbox"
                      className="mt-0.5"
                      checked={selected.has(item.key)}
                      disabled={disabled || disabledKeys.has(item.key)}
                      onChange={() => onToggle(item.key)}
                    />
                    <span>
                      <span className="block" style={{ color: "var(--text-primary)" }}>{item.label}</span>
                      {item.description && (
                        <span className="block text-[10px]" style={{ color: "var(--text-tertiary)" }}>
                          {item.description}
                        </span>
                      )}
                    </span>
                  </label>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function groupPermissions(items: PermissionDefinition[]): Map<string, PermissionDefinition[]> {
  const groups = new Map<string, PermissionDefinition[]>();
  for (const item of items) {
    const values = groups.get(item.group) ?? [];
    values.push(item);
    groups.set(item.group, values);
  }
  return groups;
}

function formatTime(value: string | null): string {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN", { hour12: false });
}
