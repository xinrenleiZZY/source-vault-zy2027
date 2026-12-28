"use client";

/**
 * 个人设置页（所有登录用户可用）：
 *   - 展示当前用户信息
 *   - 修改显示名 / 邮箱
 *   - 修改密码（原密码 + 新密码 + 确认新密码）
 */
import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  AtSign,
  Briefcase,
  Building2,
  Camera,
  ExternalLink,
  Eye,
  KeyRound,
  Link2,
  Loader2,
  MessageCircle,
  RefreshCw,
  Save,
  ShieldCheck,
  Unlink,
  UserCheck,
  User as UserIcon,
  UserCog,
  X,
} from "lucide-react";
import { api, HttpError } from "@/lib/api";
import { removeToken } from "@/lib/auth";
import type {
  EmployeeBindingStatus,
  EmployeeInformationDetails,
  FeishuBindingStatus,
} from "@/lib/types";
import {
  IMAGE_UPLOAD_LIMIT_BYTES,
  prepareImageForUpload,
} from "@/lib/image-upload";
import { PASSWORD_RULE, validatePassword } from "@/lib/validation";
import { usePortalAuth } from "@/components/PortalAuthProvider";

const EMPLOYEE_DETAIL_LABELS: Record<string, string> = {
  employee_id: "员工 ID",
  attendance_employee_id: "考勤员工 ID",
  employee_no: "工号",
  employee_name: "姓名",
  department_id: "部门 ID",
  department_name: "部门",
  job_title: "岗位",
  gender: "性别",
  status: "状态",
  in_attendance: "参与考勤",
  company_id: "公司 ID",
  company_name: "公司",
  employment_type: "用工类型",
  hire_date: "入职日期",
  onboard_date: "到岗日期",
  effective_from: "生效日期",
  effective_to: "失效日期",
  attendance_group_id: "考勤组",
  attendance_user_id: "考勤用户 ID",
  shift_id: "班次",
  personnel_group_code: "人员组编码",
  open_id: "人事档案关联 Open ID",
  union_id: "人事档案关联 Union ID",
  open_id_app_id: "Open ID 所属机器人应用",
};

const FEISHU_APP_NAMES: Record<string, string> = {
  cli_aa7fc5a848791d0d: "小汇助手(新)（飞书通知绑定）",
  cli_aa7831f43a381cf5: "桓荣考勤机器人（仅通知）",
  cli_aa7107f0e5385d3f: "久昇考勤机器人（仅通知）",
  cli_aa7104336f381c0d: "旭聿考勤机器人（仅通知）",
  cli_aa710b1a97785c04: "久辉考勤机器人（仅通知）",
  cli_aa7107792ef89cf5: "森旭达考勤机器人（仅通知）",
};

function formatEmployeeDetailValue(
  key: string,
  value: string | number | boolean | null
): string {
  if (value === null || value === "") return "未设置";
  if (key === "gender") {
    const labels: Record<string, string> = {
      male: "男",
      female: "女",
      unknown: "未知",
    };
    return labels[String(value).toLowerCase()] || String(value);
  }
  if (typeof value === "boolean") return value ? "是" : "否";
  if (key === "status") {
    const labels: Record<string, string> = {
      ACTIVE: "在职",
      INACTIVE: "非在职",
      PARTIAL: "信息待完善",
    };
    return labels[String(value).toUpperCase()] || String(value);
  }
  if (key === "open_id_app_id") {
    const appName = FEISHU_APP_NAMES[String(value)];
    return appName ? `${appName} · ${value}` : String(value);
  }
  return String(value);
}

export default function SettingsPage() {
  const { me, securityNotices, refresh: refreshPortalContext } = usePortalAuth();
  const mustChangePassword = Boolean(me?.must_change_password);
  const weakPassword = securityNotices.some(
    (notice) => notice.code === "PASSWORD_TOO_SHORT"
  );
  const [loading, setLoading] = useState(true);

  // 个人资料
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [savingInfo, setSavingInfo] = useState(false);

  // 密码
  const [oldPwd, setOldPwd] = useState("");
  const [newPwd, setNewPwd] = useState("");
  const [newPwd2, setNewPwd2] = useState("");
  const [changingPwd, setChangingPwd] = useState(false);

  const [toast, setToast] = useState<{ t: string; m: string } | null>(null);
  const [pwdError, setPwdError] = useState<string | null>(null);
  const [infoError, setInfoError] = useState<string | null>(null);
  const [uploadingAvatar, setUploadingAvatar] = useState(false);
  const [feishu, setFeishu] = useState<FeishuBindingStatus | null>(null);
  const [bindingLoading, setBindingLoading] = useState(false);
  const [employeeBinding, setEmployeeBinding] =
    useState<EmployeeBindingStatus | null>(null);
  const [employeeDialog, setEmployeeDialog] = useState<"confirm" | "details" | null>(
    null
  );
  const [employeeActionLoading, setEmployeeActionLoading] = useState(false);
  const [employeeDetails, setEmployeeDetails] =
    useState<EmployeeInformationDetails | null>(null);
  const [employeeError, setEmployeeError] = useState<string | null>(null);
  const [realName, setRealName] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  const showToast = (t: string, m: string) => {
    setToast({ t, m });
    setTimeout(() => setToast(null), 2600);
  };

  useEffect(() => {
    if (!me) return;
    setDisplayName(me.display_name || "");
    setEmail(me.email || "");
    setLoading(false);
  }, [me]);

  const reloadFeishu = async () => {
    try {
      const status = await api.get<FeishuBindingStatus>("/api/feishu/binding/me");
      setFeishu(status);
    } catch {
      setFeishu(null);
    }
  };

  const reloadEmployeeBinding = async () => {
    try {
      const result = await api.get<EmployeeBindingStatus>(
        "/api/employee-binding/me"
      );
      setEmployeeBinding(result);
    } catch {
      setEmployeeBinding(null);
    }
  };

  useEffect(() => {
    void reloadFeishu();
    void reloadEmployeeBinding();
    const result = new URLSearchParams(window.location.search).get("feishu");
    if (result === "bound") showToast("success", "飞书账号已绑定");
    if (result === "conflict") {
      showToast("danger", "该飞书账号已绑定其他门户账号，请先解除原绑定");
    }
    if (result === "error") showToast("danger", "飞书绑定失败，请稍后重试");
    if (result) {
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, []);

  useEffect(() => {
    if (!employeeDialog) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !employeeActionLoading) {
        setEmployeeDialog(null);
      }
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [employeeDialog, employeeActionLoading]);

  const bindFeishu = async () => {
    if (!feishu?.setup_ready) return;
    setBindingLoading(true);
    try {
      const result = await api.post<{ url: string }>(
        "/api/feishu/binding/me/oauth-url"
      );
      window.location.href = result.url;
    } catch (error) {
      showToast("danger", error instanceof HttpError ? error.message : "无法发起飞书绑定");
      setBindingLoading(false);
    }
  };

  const unbindFeishu = async () => {
    setBindingLoading(true);
    try {
      await api.delete("/api/feishu/binding/me");
      await reloadFeishu();
      showToast("success", "飞书绑定已解除");
    } catch (error) {
      showToast("danger", error instanceof HttpError ? error.message : "解除绑定失败");
    } finally {
      setBindingLoading(false);
    }
  };

  const openEmployeeConfirm = () => {
    setRealName("");
    setEmployeeError(null);
    setEmployeeDialog("confirm");
  };

  const confirmEmployeeInformation = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = realName.trim();
    if (!name) {
      setEmployeeError("请输入真实姓名");
      return;
    }
    setEmployeeActionLoading(true);
    setEmployeeError(null);
    try {
      await api.post("/api/employee-binding/me/confirm", { real_name: name });
      await reloadEmployeeBinding();
      setEmployeeDialog(null);
      showToast("success", "员工档案资料已确认并绑定");
    } catch (error) {
      setEmployeeError(
        error instanceof HttpError ? error.message : "员工档案资料确认失败"
      );
    } finally {
      setEmployeeActionLoading(false);
    }
  };

  const openEmployeeDetails = async () => {
    setEmployeeDialog("details");
    setEmployeeDetails(null);
    setEmployeeError(null);
    setEmployeeActionLoading(true);
    try {
      const result = await api.get<EmployeeInformationDetails>(
        "/api/employee-binding/me/details"
      );
      setEmployeeDetails(result);
    } catch (error) {
      setEmployeeError(
        error instanceof HttpError ? error.message : "员工详情加载失败"
      );
    } finally {
      setEmployeeActionLoading(false);
    }
  };

  const refreshEmployeeInformation = async () => {
    setEmployeeActionLoading(true);
    setEmployeeError(null);
    try {
      await api.post("/api/employee-binding/me/refresh");
      await reloadEmployeeBinding();
      showToast("success", "员工档案资料已刷新");
    } catch (error) {
      showToast(
        "danger",
        error instanceof HttpError ? error.message : "员工档案资料刷新失败"
      );
    } finally {
      setEmployeeActionLoading(false);
    }
  };

  const unbindEmployeeInformation = async () => {
    if (
      !window.confirm(
        "解除后，当前员工档案资料将从门户移除。再次确认时需要重新验证姓名，是否继续？"
      )
    ) {
      return;
    }
    setEmployeeActionLoading(true);
    setEmployeeError(null);
    try {
      await api.delete("/api/employee-binding/me");
      await reloadEmployeeBinding();
      showToast("success", "员工档案资料已解绑");
    } catch (error) {
      showToast(
        "danger",
        error instanceof HttpError ? error.message : "员工档案资料解绑失败"
      );
    } finally {
      setEmployeeActionLoading(false);
    }
  };

  const saveInfo = async () => {
    if (!me) return;
    setSavingInfo(true);
    setInfoError(null);
    try {
      await api.patch("/api/v1/iam/auth/me", {
        display_name: displayName || null,
        email: email || null,
      });
      showToast("success", "个人信息已更新");
      await refreshPortalContext();
    } catch (e) {
      const msg = e instanceof HttpError ? e.message : "更新失败";
      setInfoError(
        msg
      );
    } finally {
      setSavingInfo(false);
    }
  };

  const changePwd = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwdError(null);
    if (!oldPwd || !newPwd) { setPwdError("请填写原密码与新密码"); return; }
    const passwordError = validatePassword(newPwd);
    if (passwordError) { setPwdError(`新密码需为 ${PASSWORD_RULE}`); return; }
    if (newPwd !== newPwd2) { setPwdError("两次输入的新密码不一致"); return; }
    if (newPwd === oldPwd) { setPwdError("新密码不能与原密码相同"); return; }
    setChangingPwd(true);
    try {
      await api.post("/api/auth/change-password", {
        old_password: oldPwd,
        new_password: newPwd,
      });
      removeToken();
      window.location.replace("/login?reason=password_changed");
    } catch (e) {
      setPwdError(e instanceof HttpError ? e.message : "修改失败");
    } finally {
      setChangingPwd(false);
    }
  };

  const handleAvatarUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setUploadingAvatar(true);
    try {
      const prepared =
        file.size > IMAGE_UPLOAD_LIMIT_BYTES
          ? await prepareImageForUpload(file)
          : null;
      const formData = new FormData();
      formData.append("file", prepared?.file || file);
      await api.upload<{ avatar_url: string }>("/api/auth/avatar", formData);
      showToast(
        "success",
        prepared?.compressed
          ? "图片超过 2MB，已经自动压缩上传"
          : "头像已更新"
      );
      await refreshPortalContext();
    } catch (err) {
      showToast("danger", err instanceof HttpError ? err.message : "上传失败");
    } finally {
      setUploadingAvatar(false);
    }
  };

  if (loading && !me) {
    return (
      <div className="panel hud p-10 text-center animate-fade-in"
           style={{color:"var(--text-muted)"}}>
        <Loader2 className="w-5 h-5 inline-block mr-2 align-[-2px] animate-spin" />
        正在加载…
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="page-title">个人设置</h1>
        <div className="page-subtitle">
          查看账户信息、修改登录密码。
        </div>
      </div>

      {/* 基础信息卡片 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="panel hud p-6">
          <div className="flex items-center gap-4 mb-5">
            <div
              className="relative shrink-0 group cursor-pointer"
              onClick={() => fileInputRef.current?.click()}
            >
              {me?.avatar_url ? (
                <img
                  src={me.avatar_url}
                  alt="头像"
                  className="block w-16 h-16 shrink-0 rounded-2xl object-cover"
                  style={{ boxShadow: "0 8px 24px -8px var(--glow-color)" }}
                />
              ) : (
                <div className="w-16 h-16 shrink-0 rounded-2xl flex items-center justify-center text-2xl font-bold"
                     style={{background:"var(--accent-gradient)", color:"#fff",
                             boxShadow:"0 8px 24px -8px var(--glow-color)"}}>
                  {((me?.display_name || me?.username || "?").slice(0,1)).toUpperCase()}
                </div>
              )}
              <div className="absolute inset-0 rounded-2xl bg-black/40 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity">
                {uploadingAvatar ? (
                  <Loader2 className="w-5 h-5 animate-spin text-white" />
                ) : (
                  <Camera className="w-5 h-5 text-white" />
                )}
              </div>
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/png,image/jpeg,image/gif,image/webp"
              className="hidden"
              onChange={handleAvatarUpload}
            />
            <div className="min-w-0 flex-1">
              <div className="truncate text-lg font-semibold">{me?.display_name || me?.username}</div>
              <div className="truncate text-xs mt-0.5" style={{color:"var(--text-muted)"}}>
                @{me?.username}
              </div>
              <div className="mt-2 min-w-0 flex flex-wrap gap-1.5">
                {(me?.roles || []).map((r) => (
                  <span
                    key={r}
                    title={r}
                    className={`badge max-w-full min-w-0 ${r==="admin" ? "danger" : "primary"}`}
                  >
                    <ShieldCheck className="w-3 h-3 shrink-0" />
                    <span className="truncate">{r}</span>
                  </span>
                ))}
              </div>
            </div>
          </div>
          <ul className="text-sm space-y-2 pt-4" style={{borderTop:"1px dashed var(--border-color)"}}>
            <li className="flex items-center gap-2">
              <UserIcon className="w-4 h-4" style={{color:"var(--text-muted)"}} />
              <span style={{color:"var(--text-muted)"}}>用户名：</span>
              <b>{me?.username}</b>
            </li>
            <li className="flex items-center gap-2">
              <AtSign className="w-4 h-4" style={{color:"var(--text-muted)"}} />
              <span style={{color:"var(--text-muted)"}}>邮箱：</span>
              <b>{me?.email || <span style={{color:"var(--text-muted)", fontWeight:400}}>未设置</span>}</b>
            </li>
            <li className="flex items-center gap-2">
              <UserCog className="w-4 h-4" style={{color:"var(--text-muted)"}} />
              <span style={{color:"var(--text-muted)"}}>显示名：</span>
              <b>{me?.display_name || <span style={{color:"var(--text-muted)", fontWeight:400}}>未设置</span>}</b>
            </li>
          </ul>
        </div>

        {/* 编辑资料 */}
        <div className="panel hud p-6 lg:col-span-2">
          <h2 className="text-base font-semibold mb-4 flex items-center gap-2">
            <UserCog className="w-4 h-4" style={{color:"var(--accent-primary)"}} />
            个人信息
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="label">显示名</label>
              <input className="input" value={displayName}
                     onChange={(e) => setDisplayName(e.target.value)}
                     placeholder="如：张三" />
            </div>
            <div>
              <label className="label">邮箱</label>
              <input type="email" className="input" value={email}
                     onChange={(e) => setEmail(e.target.value)}
                     placeholder="you@company.com" />
            </div>
          </div>
          {infoError && (
            <div className="mt-4 text-sm px-3 py-2 rounded-lg"
                 style={{
                   background:"color-mix(in srgb, var(--accent-warn) 14%, transparent)",
                   color:"var(--accent-warn)",
                   border:"1px solid color-mix(in srgb, var(--accent-warn) 35%, transparent)",
                 }}>
              {infoError}
            </div>
          )}
          <div className="mt-5 flex justify-end">
            <button type="button" className="btn-primary" onClick={saveInfo} disabled={savingInfo}>
              {savingInfo ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
              {savingInfo ? "保存中…" : "保存信息"}
            </button>
          </div>
        </div>
      </div>

      {/* 员工档案资料 */}
      <div className="panel hud p-6">
        <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
          <div className="flex items-start gap-3">
            <div
              className="w-11 h-11 rounded-xl flex items-center justify-center shrink-0"
              style={{
                color: employeeBinding?.bound
                  ? "var(--accent-success)"
                  : "var(--accent-primary)",
                background: employeeBinding?.bound
                  ? "color-mix(in srgb, var(--accent-success) 12%, transparent)"
                  : "color-mix(in srgb, var(--accent-primary) 12%, transparent)",
              }}
            >
              <UserCheck className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-base font-semibold">员工档案资料</h2>
                <span
                  className={`badge ${
                    employeeBinding?.bound
                      ? "success"
                      : employeeBinding?.supported
                      ? "primary"
                      : "warn"
                  }`}
                >
                  {employeeBinding?.bound
                    ? "已确认"
                    : employeeBinding === null
                    ? "加载中"
                    : employeeBinding.supported
                    ? "待确认"
                    : "暂未接入"}
                </span>
              </div>
              <p
                className="text-sm mt-1"
                style={{ color: "var(--text-secondary)" }}
              >
                输入真实姓名并与当前公司的人事档案核对。此信息来自人事系统，可作为飞书通知绑定的备用投递通道。
              </p>
            </div>
          </div>

          {!employeeBinding?.bound && (
            <button
              type="button"
              className="btn-primary shrink-0"
              onClick={openEmployeeConfirm}
              disabled={
                !employeeBinding?.supported ||
                !employeeBinding?.configured ||
                employeeActionLoading
              }
              title={
                employeeBinding?.supported
                  ? employeeBinding?.configured
                    ? "输入真实姓名并核验员工档案资料"
                    : "人事系统尚未配置"
                  : "当前公司暂未接入人事系统"
              }
            >
              {employeeActionLoading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <UserCheck className="w-4 h-4" />
              )}
              信息确认
            </button>
          )}
        </div>

        {employeeBinding?.bound && employeeBinding.employee && (
          <>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-5 pt-4"
                 style={{ borderTop: "1px dashed var(--border-color)" }}>
              <div className="rounded-xl p-3" style={{ background: "var(--bg-surface-2)" }}>
                <div className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>
                  <UserIcon className="w-3.5 h-3.5 inline mr-1" />
                  姓名
                </div>
                <div className="text-sm font-semibold">
                  {employeeBinding.employee.real_name}
                </div>
              </div>
              <div className="rounded-xl p-3" style={{ background: "var(--bg-surface-2)" }}>
                <div className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>
                  <Building2 className="w-3.5 h-3.5 inline mr-1" />
                  部门
                </div>
                <div className="text-sm font-semibold">
                  {employeeBinding.employee.department_name || "未设置"}
                </div>
              </div>
              <div className="rounded-xl p-3" style={{ background: "var(--bg-surface-2)" }}>
                <div className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>
                  <Briefcase className="w-3.5 h-3.5 inline mr-1" />
                  岗位
                </div>
                <div className="text-sm font-semibold">
                  {employeeBinding.employee.job_title || "未设置"}
                </div>
              </div>
            </div>
            <div className="mt-4 flex flex-wrap justify-end gap-2">
              <button
                type="button"
                className="btn-ghost"
                onClick={() => void refreshEmployeeInformation()}
                disabled={employeeActionLoading}
              >
                {employeeActionLoading ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <RefreshCw className="w-4 h-4" />
                )}
                刷新信息
              </button>
              <button
                type="button"
                className="btn-ghost"
                onClick={() => void openEmployeeDetails()}
                disabled={employeeActionLoading}
              >
                <Eye className="w-4 h-4" />
                信息详情
              </button>
              <button
                type="button"
                className="btn-ghost"
                onClick={() => void unbindEmployeeInformation()}
                disabled={employeeActionLoading}
              >
                {employeeActionLoading ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <Unlink className="w-4 h-4" />
                )}
                信息解绑
              </button>
            </div>
          </>
        )}

        {employeeBinding && !employeeBinding.supported && (
          <div
            className="mt-4 px-3 py-2 rounded-lg text-xs"
            style={{
              color: "var(--text-muted)",
              background: "var(--bg-surface-2)",
              border: "1px solid var(--border-color)",
            }}
          >
            当前门户公司尚未配置对应的人事系统公司编码，暂不支持员工档案资料确认。
          </div>
        )}
      </div>

      {/* 飞书通知绑定 */}
      <div className="panel hud p-6">
        <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
          <div className="flex items-start gap-3">
            <div
              className="w-11 h-11 rounded-xl flex items-center justify-center shrink-0"
              style={{
                color: feishu?.bound ? "var(--accent-success)" : "var(--accent-primary)",
                background: feishu?.bound
                  ? "color-mix(in srgb, var(--accent-success) 12%, transparent)"
                  : "color-mix(in srgb, var(--accent-primary) 12%, transparent)",
              }}
            >
              <MessageCircle className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-base font-semibold">飞书通知绑定</h2>
                <span className={`badge ${feishu?.bound ? "success" : feishu?.setup_ready ? "primary" : "warn"}`}>
                  {feishu?.bound
                    ? "已绑定"
                    : feishu && !feishu.tenant_allowed
                    ? "专属机器人待接入"
                    : feishu?.setup_ready
                    ? "可绑定"
                    : "待启用"}
                </span>
              </div>
              <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
                公告与系统提醒优先使用此绑定；未绑定时自动回退到员工档案资料中的公司考勤机器人。
              </p>
              <div className="text-xs mt-2 space-y-1" style={{ color: "var(--text-muted)" }}>
                {feishu?.tenant_allowed ? (
                  <>
                    <div>
                      当前租户绑定应用：<b>{feishu.app_name}</b>
                      {feishu.app_id_masked ? `（${feishu.app_id_masked}）` : ""}
                    </div>
                    <div>“桓荣集团・枢纽”使用小汇助手（新）；其他五家公司使用各自独立通知机器人。</div>
                    <div>采用飞书网页应用 OAuth 2.0，仅保存 open_id / union_id，不保存用户 access token。</div>
                  </>
                ) : feishu ? (
                  <div>
                    当前公司应使用对应的独立通知机器人，不使用“小汇助手（新）”。该机器人的 OAuth 尚未开放。
                  </div>
                ) : (
                  <div>正在读取当前公司对应的飞书应用…</div>
                )}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {feishu?.bound ? (
              <>
                <div className="text-right mr-2">
                  <div className="text-sm font-medium">{feishu.feishu_name || "飞书用户"}</div>
                  <div className="text-[11px] font-mono" style={{ color: "var(--text-muted)" }}>
                    {feishu.open_id_masked}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => void unbindFeishu()}
                  disabled={bindingLoading}
                >
                  {bindingLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Unlink className="w-4 h-4" />}
                  解除绑定
                </button>
              </>
            ) : (
              <button
                type="button"
                className="btn-primary"
                onClick={() => void bindFeishu()}
                disabled={!feishu?.setup_ready || bindingLoading}
               title={
                 feishu?.tenant_allowed === false
                   ? "当前公司使用独立通知机器人，其 OAuth 尚未开放"
                   : feishu?.setup_ready
                   ? "前往飞书授权"
                   : "待飞书开放平台配置 OAuth 回调后开放"
               }
              >
                {bindingLoading ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : feishu?.setup_ready ? (
                  <ExternalLink className="w-4 h-4" />
                ) : (
                  <Link2 className="w-4 h-4" />
                )}
               {feishu?.tenant_allowed === false
                 ? "当前公司暂未开放"
                 : feishu?.setup_ready
                 ? "绑定飞书"
                 : "绑定飞书（待开放）"}
              </button>
            )}
          </div>
        </div>
        {feishu && !feishu.tenant_allowed && (
          <div
            className="mt-4 px-3 py-2 rounded-lg text-xs"
            style={{
              color: "var(--accent-warn)",
              background:
                "color-mix(in srgb, var(--accent-warn) 10%, transparent)",
              border:
                "1px solid color-mix(in srgb, var(--accent-warn) 30%, transparent)",
            }}
          >
            当前公司不能通过“小汇助手（新）”发起绑定；公告会回退使用员工档案资料确认时保存的公司考勤机器人。
          </div>
        )}
        {feishu?.tenant_allowed && !feishu.setup_ready && (
          <div
            className="mt-4 px-3 py-2 rounded-lg text-xs"
            style={{
              color: "var(--text-muted)",
              background: "var(--bg-surface-2)",
              border: "1px solid var(--border-color)",
            }}
          >
            需在飞书开放平台配置“小汇助手（新）”的网页应用重定向 URL、OAuth 能力和机器人发送权限。
          </div>
        )}
      </div>

      {/* 修改密码 */}
      <div className="panel hud p-6 settings-password-card">
        <div className="settings-password-head">
          <div>
            <span className="settings-password-kicker">PERSONAL SETTINGS / SECURITY</span>
            <h2>
              <KeyRound aria-hidden />
              修改登录密码
            </h2>
          </div>
          {mustChangePassword ? (
            <div
              className="settings-password-warning is-required"
              role="status"
              title="当前账号必须先修改初始密码"
            >
              <AlertTriangle aria-hidden />
              <span>
                <strong>需要修改初始密码</strong>
                <small>修改后才能访问其他关联系统</small>
              </span>
            </div>
          ) : weakPassword ? (
            <div
              className="settings-password-warning"
              role="status"
              title="当前密码不足 8 位"
            >
              <AlertTriangle aria-hidden />
              <span>
                <strong>密码安全提醒</strong>
                <small>当前密码不足 8 位</small>
              </span>
            </div>
          ) : (
            <span className="settings-security-badge">
              <ShieldCheck aria-hidden />
              ACCOUNT SECURITY
            </span>
          )}
        </div>
        <form onSubmit={changePwd} className="settings-password-form">
          <div className="settings-password-fields">
            <div>
              <label className="label" htmlFor="settings-old-password">原密码 *</label>
              <input
                id="settings-old-password"
                type="password"
                className="input"
                value={oldPwd}
                onChange={(e) => setOldPwd(e.target.value)}
                autoComplete="current-password"
              />
            </div>
            <div>
              <label className="label" htmlFor="settings-new-password">新密码 *</label>
              <input
                id="settings-new-password"
                type="password"
                className="input"
                value={newPwd}
                onChange={(e) => setNewPwd(e.target.value)}
                placeholder={`${PASSWORD_RULE}，请勿使用原密码`}
                autoComplete="new-password"
              />
            </div>
            <div>
              <label className="label" htmlFor="settings-confirm-password">确认新密码 *</label>
              <input
                id="settings-confirm-password"
                type="password"
                className="input"
                value={newPwd2}
                onChange={(e) => setNewPwd2(e.target.value)}
                autoComplete="new-password"
              />
            </div>
          </div>
          {pwdError && (
            <div className="settings-password-error">
              <ShieldCheck aria-hidden />
              <span>{pwdError}</span>
            </div>
          )}
          <div className="settings-password-actions">
            <p>修改成功后，当前账号的全部已登录设备将退出，需要重新登录。</p>
            <button type="submit" className="btn-primary" disabled={changingPwd}>
              {changingPwd ? <Loader2 className="w-4 h-4 animate-spin" /> : <KeyRound className="w-4 h-4" />}
              {changingPwd ? "提交中…" : "修改密码"}
            </button>
          </div>
        </form>
      </div>

      {employeeDialog && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center p-4"
          style={{ background: "rgba(0, 0, 0, 0.58)", backdropFilter: "blur(4px)" }}
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !employeeActionLoading) {
              setEmployeeDialog(null);
            }
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="employee-dialog-title"
            className="panel hud w-full max-w-xl overflow-hidden shadow-2xl"
            onMouseDown={(event) => event.stopPropagation()}
          >
            <div
              className="flex items-center justify-between px-5 py-4"
              style={{ borderBottom: "1px solid var(--border-color)" }}
            >
              <div>
                <div
                  className="text-[11px] tracking-[0.14em] mb-1"
                  style={{ color: "var(--accent-primary)" }}
                >
                  HR EMPLOYEE VERIFICATION
                </div>
                <h3 id="employee-dialog-title" className="text-base font-semibold">
                  {employeeDialog === "confirm" ? "确认员工档案资料" : "员工档案资料详情"}
                </h3>
              </div>
              <button
                type="button"
                className="btn-ghost !p-2"
                aria-label="关闭"
                disabled={employeeActionLoading}
                onClick={() => setEmployeeDialog(null)}
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {employeeDialog === "confirm" ? (
              <form onSubmit={confirmEmployeeInformation} className="p-5">
                <div
                  className="rounded-xl px-3 py-2 text-xs leading-5 mb-4"
                  style={{
                    background: "var(--bg-surface-2)",
                    color: "var(--text-secondary)",
                    border: "1px solid var(--border-color)",
                  }}
                >
                  请输入与人事档案一致的真实姓名。系统会在当前公司的人事系统中精确匹配；
                  同名员工不会自动选择。
                </div>
                <label className="label" htmlFor="employee-real-name">
                  真实姓名 *
                </label>
                <input
                  id="employee-real-name"
                  className="input"
                  value={realName}
                  onChange={(event) => setRealName(event.target.value)}
                  placeholder="请输入真实姓名"
                  autoFocus
                  maxLength={100}
                  autoComplete="name"
                />
                {employeeError && (
                  <div
                    className="mt-3 text-sm px-3 py-2 rounded-lg"
                    role="alert"
                    style={{
                      color: "var(--accent-danger)",
                      background:
                        "color-mix(in srgb, var(--accent-danger) 12%, transparent)",
                      border:
                        "1px solid color-mix(in srgb, var(--accent-danger) 35%, transparent)",
                    }}
                  >
                    {employeeError}
                  </div>
                )}
                <div className="mt-5 flex justify-end gap-2">
                  <button
                    type="button"
                    className="btn-ghost"
                    disabled={employeeActionLoading}
                    onClick={() => setEmployeeDialog(null)}
                  >
                    取消
                  </button>
                  <button
                    type="submit"
                    className="btn-primary"
                    disabled={employeeActionLoading || !realName.trim()}
                  >
                    {employeeActionLoading ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <UserCheck className="w-4 h-4" />
                    )}
                    {employeeActionLoading ? "核验中…" : "确认并绑定"}
                  </button>
                </div>
              </form>
            ) : (
              <div className="p-5 max-h-[70vh] overflow-y-auto">
                {employeeActionLoading && !employeeDetails ? (
                  <div
                    className="py-12 text-center text-sm"
                    style={{ color: "var(--text-muted)" }}
                  >
                    <Loader2 className="w-5 h-5 inline-block mr-2 animate-spin" />
                    正在加载员工详情…
                  </div>
                ) : employeeError ? (
                  <div
                    className="text-sm px-3 py-2 rounded-lg"
                    role="alert"
                    style={{
                      color: "var(--accent-danger)",
                      background:
                        "color-mix(in srgb, var(--accent-danger) 12%, transparent)",
                      border:
                        "1px solid color-mix(in srgb, var(--accent-danger) 35%, transparent)",
                    }}
                  >
                    {employeeError}
                  </div>
                ) : employeeDetails ? (
                  <>
                    <div
                      className="rounded-xl px-3 py-2 text-xs leading-5 mb-4"
                      style={{
                        color: "var(--text-secondary)",
                        background: "var(--bg-surface-2)",
                        border: "1px solid var(--border-color)",
                      }}
                    >
                      本面板来自人事档案。未完成“飞书通知绑定”时，公告会使用这里的 Open ID
                      和对应的公司考勤机器人发送飞书卡片。
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-5">
                      <div
                        className="rounded-xl p-3"
                        style={{ background: "var(--bg-surface-2)" }}
                      >
                        <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                          姓名
                        </div>
                        <div className="text-sm font-semibold mt-1">
                          {employeeDetails.employee.real_name}
                        </div>
                      </div>
                      <div
                        className="rounded-xl p-3"
                        style={{ background: "var(--bg-surface-2)" }}
                      >
                        <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                          部门
                        </div>
                        <div className="text-sm font-semibold mt-1">
                          {employeeDetails.employee.department_name || "未设置"}
                        </div>
                      </div>
                      <div
                        className="rounded-xl p-3"
                        style={{ background: "var(--bg-surface-2)" }}
                      >
                        <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                          岗位
                        </div>
                        <div className="text-sm font-semibold mt-1">
                          {employeeDetails.employee.job_title || "未设置"}
                        </div>
                      </div>
                    </div>
                    <div
                      className="rounded-xl overflow-hidden"
                      style={{ border: "1px solid var(--border-color)" }}
                    >
                      {Object.entries(employeeDetails.details)
                        .filter(([key, value]) =>
                          Boolean(EMPLOYEE_DETAIL_LABELS[key]) &&
                          value !== null &&
                          value !== ""
                        )
                        .map(([key, value], index) => (
                          <div
                            key={key}
                            className="grid grid-cols-[130px_1fr] gap-3 px-4 py-3 text-sm"
                            style={{
                              borderTop:
                                index === 0
                                  ? "none"
                                  : "1px solid var(--border-color)",
                            }}
                          >
                            <span style={{ color: "var(--text-muted)" }}>
                              {EMPLOYEE_DETAIL_LABELS[key]}
                            </span>
                            <span className="break-words">
                              {formatEmployeeDetailValue(key, value)}
                            </span>
                          </div>
                        ))}
                    </div>
                    <div className="mt-4 flex justify-end">
                      <button
                        type="button"
                        className="btn-primary"
                        onClick={() => setEmployeeDialog(null)}
                      >
                        关闭
                      </button>
                    </div>
                  </>
                ) : null}
              </div>
            )}
          </div>
        </div>
      )}

      {toast && (
        <div className="toast-wrap">
          <div className={`toast ${toast.t}`}>{toast.m}</div>
        </div>
      )}
    </div>
  );
}
