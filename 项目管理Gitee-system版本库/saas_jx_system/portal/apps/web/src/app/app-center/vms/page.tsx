"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  BellRing,
  Clock3,
  Loader2,
  MapPin,
  Monitor,
  PlugZap,
  Power,
  RefreshCw,
  Search,
  Server,
  Star,
  User,
  X,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import SearchInput from "@/components/SearchInput";
import {
  CONNECTOR_VERSION,
  downloadDeployBat,
  fetchConnectorVersion,
  openVmRdp,
} from "@/lib/rdp";
import { formatDateTime, type VMConnectionStart, type VMInfo } from "@/lib/types";

function formatElapsed(start?: string | null): string {
  if (!start) return "—";
  const elapsed = Math.max(0, Date.now() - new Date(start).getTime());
  const totalMinutes = Math.floor(elapsed / 60_000);
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  return hours > 0 ? `${hours} 小时 ${minutes} 分钟` : `${minutes} 分钟`;
}

function formatConnectedAt(start?: string | null): string {
  return formatDateTime(start);
}

export default function VMListPage() {
  const [vms, setVms] = useState<VMInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [skipConfirm, setSkipConfirm] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [remindingId, setRemindingId] = useState<number | null>(null);
  const [checkingVersion, setCheckingVersion] = useState(false);
  const [q, setQ] = useState("");
  const [toast, setToast] = useState<{ type: "success" | "danger"; message: string } | null>(null);

  const selectedVM = vms.find((vm) => vm.id === selectedId) || null;
  const filteredVms = useMemo(() => {
    const keyword = q.trim().toLowerCase();
    if (!keyword) return vms;
    return vms.filter(
      (vm) =>
        vm.name.toLowerCase().includes(keyword) ||
        vm.ip.toLowerCase().includes(keyword) ||
        (vm.description || "").toLowerCase().includes(keyword) ||
        (vm.username || "").toLowerCase().includes(keyword) ||
        (vm.tenant_name || "").toLowerCase().includes(keyword)
    );
  }, [q, vms]);

  const showToast = (type: "success" | "danger", message: string) => {
    setToast({ type, message });
    window.setTimeout(() => setToast(null), 3200);
  };

  const reload = useCallback(async (silent = false) => {
    if (!silent) setRefreshing(true);
    try {
      const response = await api.get<VMInfo[]>("/api/vms");
      setVms(response);
      setErr(null);
    } catch (error: unknown) {
      if (!silent) {
        setErr(error instanceof Error ? error.message : "加载失败");
      }
    } finally {
      setLoading(false);
      if (!silent) setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void reload();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void reload(true);
    }, 60_000);
    const onVisibility = () => {
      if (document.visibilityState === "visible") void reload(true);
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [reload]);

  const toggleFavorite = async (vm: VMInfo) => {
    try {
      const result = await api.post<{ favorite: boolean }>(
        `/api/favorites/vm/${vm.id}/toggle`
      );
      setVms((current) =>
        current.map((item) =>
          item.id === vm.id ? { ...item, is_favorite: result.favorite } : item
        )
      );
    } catch (error: unknown) {
      showToast("danger", error instanceof Error ? error.message : "收藏操作失败");
    }
  };

  const connect = async (vm: VMInfo) => {
    if (vm.is_in_use && !vm.active_owned_by_me) {
      showToast("danger", `当前由 ${vm.current_user_name || "其他用户"} 使用`);
      return;
    }
    if (vm.is_pending && !vm.pending_owned_by_me) {
      showToast("danger", `${vm.pending_user_name || "其他用户"}正在准备连接`);
      return;
    }
    if (vm.active_owned_by_me) {
      setSelectedId(vm.id);
      return;
    }
    setConnecting(true);
    try {
      const session = await api.post<VMConnectionStart>(`/api/vms/${vm.id}/connect`);
      if (session.pending) {
        setVms((current) =>
          current.map((item) =>
            item.id === vm.id
              ? {
                  ...item,
                  is_pending: true,
                  pending_session_id: session.session_id,
                  pending_since: new Date().toISOString(),
                  pending_owned_by_me: true,
                }
              : item
          )
        );
      }
      openVmRdp(vm, { id: session.session_id, token: session.session_token });
      setSelectedId(null);
      showToast(
        "success",
        session.pending
          ? "连接票据已创建，请在浏览器确认 PowerShell；远程启动后才会占用"
          : "正在重新打开连接协议"
      );
      window.setTimeout(() => void reload(true), 1200);
    } catch (error: unknown) {
      const message =
        error instanceof HttpError
          ? error.message
          : error instanceof Error
            ? error.message
            : "连接失败";
      showToast("danger", message);
      void reload(true);
    } finally {
      setConnecting(false);
    }
  };

  const disconnect = async (vm: VMInfo) => {
    setConnecting(true);
    try {
      await api.post(`/api/vms/${vm.id}/disconnect`);
      setSelectedId(null);
      showToast("success", "使用状态已结束");
      await reload(true);
    } catch (error: unknown) {
      showToast("danger", error instanceof Error ? error.message : "结束使用失败");
    } finally {
      setConnecting(false);
    }
  };

  const remindUser = async (vm: VMInfo) => {
    if (!vm.is_in_use || vm.active_owned_by_me) return;
    setRemindingId(vm.id);
    try {
      const result = await api.post<{
        ok: boolean;
        target_user: string;
        feishu_sent: boolean;
        feishu_status: string;
      }>(`/api/vms/${vm.id}/remind`);
      if (result.feishu_sent) {
        showToast("success", `已通过站内通知和飞书提醒 ${result.target_user}`);
      } else {
        showToast(
          "success",
          `已向 ${result.target_user} 发送站内通知；对方未绑定飞书或飞书发送失败`
        );
      }
    } catch (error: unknown) {
      showToast("danger", error instanceof Error ? error.message : "发送提醒失败");
    } finally {
      setRemindingId(null);
    }
  };

  const checkScriptVersion = async () => {
    setCheckingVersion(true);
    try {
      const latest = await fetchConnectorVersion();
      showToast(
        "success",
        `门户最新脚本版本 v${latest.version}；连接启动时会自动检查并更新`
      );
    } catch (error: unknown) {
      showToast("danger", error instanceof Error ? error.message : "版本检查失败");
    } finally {
      setCheckingVersion(false);
    }
  };

  const handleCardClick = (vm: VMInfo) => {
    if (skipConfirm) {
      void connect(vm);
    } else {
      setSelectedId(vm.id);
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col xl:flex-row xl:items-end xl:justify-between gap-4">
        <div>
          <h1 className="page-title">虚拟机列表</h1>
          <div className="page-subtitle">
            实时显示当前使用人、来源 IP 和连接次数。退出远程桌面后，连接脚本会自动标记为结束。
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <SearchInput
            value={q}
            onValueChange={setQ}
            containerClassName="!w-64 max-w-full"
            placeholder="搜索虚拟机名称 / IP / 描述"
            aria-label="搜索虚拟机"
          />
          <button
            type="button"
            className="btn-ghost"
            onClick={() => void reload()}
            disabled={refreshing}
          >
            <RefreshCw className={`w-4 h-4 ${refreshing ? "animate-spin" : ""}`} />
            刷新状态
          </button>
          <button type="button" className="btn-ghost" onClick={downloadDeployBat}>
            <PlugZap className="w-4 h-4" /> 重新部署连接协议
          </button>
          <button
            type="button"
            className="btn-ghost"
            onClick={() => void checkScriptVersion()}
            disabled={checkingVersion}
            title={`当前门户脚本版本 v${CONNECTOR_VERSION}`}
          >
            <RefreshCw className={`w-4 h-4 ${checkingVersion ? "animate-spin" : ""}`} />
            检查脚本版本
          </button>
          <label className="flex items-center gap-2 text-sm cursor-pointer select-none" style={{ color: "var(--text-muted)" }}>
            <input
              type="checkbox"
              className="w-4 h-4"
              checked={skipConfirm}
              onChange={(event) => setSkipConfirm(event.target.checked)}
            />
            跳过二次确认
          </label>
        </div>
      </div>

      {err && (
        <div className="panel p-4" style={{ borderColor: "color-mix(in srgb, var(--accent-danger) 40%, transparent)", color: "var(--accent-danger)" }}>
          {err}
        </div>
      )}

      {loading ? (
        <div className="panel p-12 hud flex flex-col items-center gap-2" style={{ color: "var(--text-muted)" }}>
          <Loader2 className="w-6 h-6 animate-spin" /> 正在加载…
        </div>
      ) : vms.length === 0 ? (
        <div className="panel p-12 hud text-center" style={{ color: "var(--text-muted)" }}>
          <Monitor className="w-10 h-10 mx-auto mb-2 opacity-50" />
          <div>暂无可用虚拟机</div>
        </div>
      ) : filteredVms.length === 0 ? (
        <div className="panel p-12 hud text-center" style={{ color: "var(--text-muted)" }}>
          <Search className="w-10 h-10 mx-auto mb-2 opacity-50" />
          <div>没有匹配的虚拟机</div>
        </div>
      ) : (
        <div className="app-launcher-grid">
          {filteredVms.map((vm) => (
            <VMListCard
              key={vm.id}
              vm={vm}
              onOpen={() => handleCardClick(vm)}
              onFavorite={() => void toggleFavorite(vm)}
              onRemind={() => void remindUser(vm)}
              reminding={remindingId === vm.id}
            />
          ))}
        </div>
      )}

      {selectedVM && (
        <div className="modal-mask" onClick={() => !connecting && setSelectedId(null)}>
          <div className="modal-body !max-w-[500px]" onClick={(event) => event.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <div>
                <div className="text-xs uppercase tracking-[0.18em]" style={{ color: "var(--text-muted)" }}>
                  SECURE RDP ACCESS
                </div>
                <h3 className="text-lg font-semibold mt-0.5" style={{ color: "var(--text-primary)" }}>
                  确认连接
                </h3>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  className={`favorite-button is-static ${selectedVM.is_favorite ? "is-active" : ""}`}
                  onClick={() => void toggleFavorite(selectedVM)}
                  title={selectedVM.is_favorite ? "取消收藏" : "收藏虚拟机"}
                >
                  <Star className="w-4 h-4" fill={selectedVM.is_favorite ? "currentColor" : "none"} />
                </button>
                <button
                  type="button"
                  className="btn-ghost !p-2"
                  onClick={() => setSelectedId(null)}
                  disabled={connecting}
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div className="vm-confirm-hero">
              <div className="vm-confirm-icon">
                <Monitor className="w-7 h-7" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <strong className="text-base" style={{ color: "var(--text-primary)" }}>
                    {selectedVM.tenant_name
                      ? `${selectedVM.tenant_name}租户 · ${selectedVM.name}`
                      : selectedVM.name}
                  </strong>
                  <UsagePill vm={selectedVM} />
                </div>
                <div className="font-mono text-xs mt-1" style={{ color: "var(--accent-primary)" }}>
                  {selectedVM.ip}:{selectedVM.port}
                </div>
                {selectedVM.username && (
                  <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                    登录账户：{selectedVM.username}
                  </div>
                )}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 mt-4">
              <MetricBox label="连接总次数" value={selectedVM.total_connections || 0} icon={<Activity className="w-4 h-4" />} />
              <MetricBox label="今日连接次数" value={selectedVM.today_connections || 0} icon={<Clock3 className="w-4 h-4" />} />
            </div>

            {selectedVM.is_in_use && (
              <div className="vm-usage-panel mt-4">
                <div className="flex items-center justify-between gap-3 mb-3">
                  <span className="text-xs font-semibold tracking-wide" style={{ color: "var(--text-secondary)" }}>
                    当前使用状态
                  </span>
                  <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                    心跳保持中
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <UsageItem icon={<User className="w-3.5 h-3.5" />} label="使用人" value={selectedVM.current_user_name || "未知"} />
                  <UsageItem icon={<MapPin className="w-3.5 h-3.5" />} label="使用 IP" value={selectedVM.current_user_ip || "未知"} />
                  <UsageItem icon={<Clock3 className="w-3.5 h-3.5" />} label="开始时间" value={formatConnectedAt(selectedVM.connected_at)} />
                  <UsageItem icon={<Activity className="w-3.5 h-3.5" />} label="已使用" value={formatElapsed(selectedVM.connected_at)} />
                </div>
              </div>
            )}

                {selectedVM.is_pending && !selectedVM.is_in_use && (
                  <div
                    className="mt-4 rounded-lg px-3 py-2 text-xs leading-relaxed"
                    style={{
                      color: "var(--accent-warn)",
                      background: "color-mix(in srgb, var(--accent-warn) 8%, transparent)",
                      border: "1px solid color-mix(in srgb, var(--accent-warn) 28%, transparent)",
                    }}
                  >
                    {selectedVM.pending_owned_by_me
                      ? "连接票据已创建。请在浏览器提示中允许打开 Windows PowerShell；只有 mstsc 启动后才会切换为占用中。"
                      : `${selectedVM.pending_user_name || "其他用户"}正在准备连接。`}
                  </div>
                )}

            <div className="vm-command-preview mt-4">
              <div className="text-[11px] mb-1.5" style={{ color: "var(--text-muted)" }}>将自动执行：</div>
              {selectedVM.username && (
                <div>cmdkey /generic:TERMSRV/{selectedVM.ip} /user:{selectedVM.username} /pass:***</div>
              )}
              <div>mstsc /v:{selectedVM.ip} /f</div>
              <div className="mt-2 pt-2 border-t border-white/10 opacity-70">
                后台静默监测 · 连接期间自动心跳 · 远程桌面退出后标记结束
              </div>
            </div>

            <p className="text-xs mt-3 leading-relaxed" style={{ color: "var(--text-muted)" }}>
              connector-v2 同时检测远程桌面进程和目标端口 TCP 连接。若状态未结束，可点击页面右上角「重新部署连接协议」，
              并查看本机 <span className="font-mono">%LOCALAPPDATA%\hzx-rdp\connector.log</span>。
            </p>

            <div className="flex justify-between gap-2 mt-5">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => void toggleFavorite(selectedVM)}
                >
                  <Star className="w-4 h-4" fill={selectedVM.is_favorite ? "currentColor" : "none"} />
                  {selectedVM.is_favorite ? "已收藏" : "收藏"}
                </button>
                {selectedVM.is_in_use && !selectedVM.active_owned_by_me && (
                  <button
                    type="button"
                    className="btn-ghost"
                    onClick={() => void remindUser(selectedVM)}
                    disabled={remindingId === selectedVM.id}
                  >
                    {remindingId === selectedVM.id ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <BellRing className="w-4 h-4" />
                    )}
                    提醒使用人
                  </button>
                )}
              </div>
              <div className="flex gap-2">
                <button type="button" className="btn-ghost" onClick={() => setSelectedId(null)} disabled={connecting}>
                  取消
                </button>
                {selectedVM.active_owned_by_me ? (
                  <button type="button" className="btn-danger" onClick={() => void disconnect(selectedVM)} disabled={connecting}>
                    {connecting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Power className="w-4 h-4" />}
                    结束使用
                  </button>
                ) : (
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={() => void connect(selectedVM)}
                    disabled={
                      connecting ||
                      (selectedVM.is_in_use && !selectedVM.active_owned_by_me) ||
                      (selectedVM.is_pending && !selectedVM.pending_owned_by_me)
                    }
                  >
                    {connecting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Monitor className="w-4 h-4" />}
                    {selectedVM.is_in_use
                      ? "当前使用中"
                      : selectedVM.is_pending
                        ? selectedVM.pending_owned_by_me
                          ? "重新打开连接"
                          : "正在准备"
                        : "确认连接"}
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {toast && (
        <div className="toast-wrap">
          <div className={`toast ${toast.type}`}>{toast.message}</div>
        </div>
      )}
    </div>
  );
}

function VMListCard({
  vm,
  onOpen,
  onFavorite,
  onRemind,
  reminding,
}: {
  vm: VMInfo;
  onOpen: () => void;
  onFavorite: () => void;
  onRemind: () => void;
  reminding: boolean;
}) {
  return (
    <article
      role="button"
      tabIndex={0}
      onClick={onOpen}
      onKeyDown={(event) => {
        if (event.target !== event.currentTarget) return;
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onOpen();
        }
      }}
      className="app-card app-launcher-card vm-launcher-card no-select"
    >
      <div className="app-launcher-head">
        <div
          className="app-launcher-icon vm-launcher-icon"
          style={{
            background:
              "linear-gradient(135deg, color-mix(in srgb, var(--accent-green) 18%, var(--bg-surface)), var(--bg-surface))",
            color: "var(--accent-green)",
          }}
        >
          <Monitor className="w-5 h-5" />
        </div>
        <div className="app-launcher-title-block">
          <h3 title={vm.name}>{vm.name}</h3>
          <div className="app-launcher-meta">
            <span className="font-mono">{vm.ip}:{vm.port}</span>
            {vm.access_scope === "shared" && (
              <span
                title={`所属租户：${vm.owner_tenant_name || "其他租户"}`}
                style={{ color: "var(--accent-primary)" }}
              >
                共享自 {vm.owner_tenant_name || "其他租户"}
              </span>
            )}
          </div>
        </div>
        <button
          type="button"
          className={`app-launcher-favorite ${vm.is_favorite ? "is-active" : ""}`}
          onClick={(event) => {
            event.stopPropagation();
            onFavorite();
          }}
          aria-label={vm.is_favorite ? "取消收藏" : "收藏虚拟机"}
          title={vm.is_favorite ? "取消收藏" : "收藏虚拟机"}
        >
          <Star fill={vm.is_favorite ? "currentColor" : "none"} />
        </button>
      </div>

      <p className="app-launcher-description" title={vm.description || undefined}>
        {vm.description || `${vm.tenant_name ? `${vm.tenant_name} · ` : ""}远程桌面虚拟机`}
      </p>

      <div className="app-launcher-footer vm-launcher-footer">
        <div className="flex min-w-0 items-center gap-2">
          <UsagePill vm={vm} compact />
          <span className="whitespace-nowrap text-[10px] font-mono" style={{ color: "var(--text-muted)" }}>
            今日 {vm.today_connections || 0}
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          {vm.is_in_use && !vm.active_owned_by_me && (
            <button
              type="button"
              className="vm-remind-button"
              disabled={reminding}
              onClick={(event) => {
                event.stopPropagation();
                onRemind();
              }}
              title="向当前使用人发送站内和飞书提醒"
            >
              {reminding ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <BellRing className="w-3.5 h-3.5" />
              )}
              提醒
            </button>
          )}
          <span className="app-launcher-open">
            <Server className="w-3 h-3" />
            连接
          </span>
        </div>
      </div>
    </article>
  );
}

function UsagePill({ vm, compact = false }: { vm: VMInfo; compact?: boolean }) {
  if (vm.is_in_use) {
    return (
      <span className={`vm-usage-pill is-busy ${compact ? "is-compact" : ""}`}>
        <i className="status-dot is-busy" />
        {vm.current_user_name || "账户使用中"}
      </span>
    );
  }
  if (vm.is_pending) {
    const label = vm.pending_owned_by_me
      ? compact
        ? "待启动"
        : "待启动 · 请在浏览器确认"
      : `${vm.pending_user_name || "其他用户"}正在准备`;
    return (
      <span className={`vm-usage-pill is-pending ${compact ? "is-compact" : ""}`}>
        <i className="status-dot is-pending" />
        {label}
      </span>
    );
  }
  return (
    <span className={`vm-usage-pill is-idle ${compact ? "is-compact" : ""}`}>
      <i className="status-dot is-idle" />
      当前无人使用
    </span>
  );
}

function MetricBox({
  label,
  value,
  icon,
}: {
  label: string;
  value: number;
  icon: React.ReactNode;
}) {
  return (
    <div className="vm-metric-box">
      <div className="flex items-center gap-2 text-xs" style={{ color: "var(--text-muted)" }}>
        {icon}
        {label}
      </div>
      <div className="text-2xl font-bold mt-1" style={{ color: "var(--text-primary)" }}>{value}</div>
    </div>
  );
}

function UsageItem({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
}) {
  return (
    <div className="min-w-0">
      <div className="flex items-center gap-1.5" style={{ color: "var(--text-muted)" }}>
        {icon}
        {label}
      </div>
      <div className="mt-1 truncate font-medium" style={{ color: "var(--text-primary)" }} title={value}>
        {value}
      </div>
    </div>
  );
}
