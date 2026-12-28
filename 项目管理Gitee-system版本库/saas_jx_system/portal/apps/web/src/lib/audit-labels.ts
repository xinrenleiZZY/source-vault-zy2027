const MODULE_LABELS: Record<string, string> = {
  iam: "身份与权限",
  approval: "审批中心",
  portal: "门户管理",
};

const ACTION_DESCRIPTIONS: Record<string, string> = {
  "approval.approval_reminder_send": "发送审批提醒",
  "iam.account_upgrade_decision": "审批访客账号升级",
  "iam.account_upgrade_request": "提交访客账号升级申请",
  "iam.audit_log_read": "查看审计日志",
  "iam.account_baseline_role_repair": "修复账户基础角色",
  "iam.create_account_upgrade_request": "提交账户认证申请",
  "iam.object_grant_create": "新增对象数据授权",
  "iam.object_grant_revoke": "撤销对象数据授权",
  "iam.org_create": "新增组织",
  "iam.org_delete": "删除组织",
  "iam.org_join_decision": "审批加入组织申请",
  "iam.org_join_request": "提交加入组织申请",
  "iam.org_update": "修改组织信息",
  "iam.password_change": "修改登录密码",
  "iam.password_reset": "重置登录密码",
  "iam.permission_import": "导入权限点",
  "iam.permission_import_decision": "审批权限导入",
  "iam.permission_import_exemption_grant": "授予权限导入免审权",
  "iam.permission_import_exemption_revoke": "撤销权限导入免审权",
  "iam.permission_import_request": "提交权限导入申请",
  "iam.role_create": "新增角色",
  "iam.role_data_scopes_update": "修改角色数据范围",
  "iam.role_delete": "删除角色",
  "iam.role_inherits_update": "修改角色继承关系",
  "iam.role_permissions_update": "修改角色权限",
  "iam.role_update": "修改角色信息",
  "iam.sso_app_access_denied": "SSO 应用访问授权被拒绝",
  "iam.tenant_create": "新增租户",
  "iam.tenant_delete": "删除租户",
  "iam.tenant_join_decision": "审批加入租户申请",
  "iam.tenant_join_request": "提交加入租户申请",
  "iam.tenant_members_update": "修改租户成员",
  "iam.tenant_update": "修改租户信息",
  "iam.user_create": "新增用户",
  "iam.user_data_scopes_update": "修改用户数据范围",
  "iam.user_org_update": "修改用户所属组织",
  "iam.user_purge": "彻底删除用户",
  "iam.user_roles_update": "修改用户角色",
  "iam.user_tenant_unbind": "移除用户租户关系",
  "iam.user_update": "修改用户信息",
  "portal.announcement_send": "发布门户公告",
  "portal.app_create": "新增应用",
  "portal.app_delete": "删除应用",
  "portal.app_roles_update": "修改应用本租户角色授权",
  "portal.app_share_accept": "接受应用资源共享",
  "portal.app_share_reject": "拒绝应用资源共享",
  "portal.app_share_request": "发起应用资源共享",
  "portal.app_share_revoke": "撤销应用资源共享",
  "portal.app_update": "修改应用",
  "portal.binding_status": "查询飞书账号绑定状态",
  "portal.connect_vm": "尝试连接虚拟机",
  "portal.disconnect_vm": "结束虚拟机会话",
  "portal.employee_profile_confirm": "确认员工档案资料",
  "portal.employee_profile_refresh": "刷新员工档案资料",
  "portal.employee_profile_unbind": "解绑员工档案资料",
  "portal.portal_dashboard": "加载门户仪表盘",
  "portal.presence": "用户在线状态心跳",
  "portal.vm_create": "新增虚拟机",
  "portal.vm_delete": "删除虚拟机",
  "portal.vm_roles_update": "修改虚拟机本租户角色授权",
  "portal.vm_share_accept": "接受虚拟机资源共享",
  "portal.vm_share_reject": "拒绝虚拟机资源共享",
  "portal.vm_share_request": "发起虚拟机资源共享",
  "portal.vm_share_revoke": "撤销虚拟机资源共享",
  "portal.vm_update": "修改虚拟机",
};

const ACTION_VERBS: Record<string, string> = {
  approve: "审批",
  change: "修改",
  create: "新增",
  decide: "审批",
  delete: "删除",
  get: "查看",
  grant: "授予",
  list: "查看",
  purge: "彻底删除",
  read: "查看",
  remove: "移除",
  reset: "重置",
  revoke: "撤销",
  send: "发送",
  set: "修改",
  switch: "切换",
  unbind: "解除绑定",
  update: "修改",
};

const ACTION_TOKENS: Record<string, string> = {
  announcement: "公告",
  attempt: "申请",
  audit: "审计",
  data: "数据",
  decision: "审批",
  exemption: "免审权",
  exemptions: "免审权",
  grant: "授权",
  identity: "身份",
  import: "导入",
  join: "加入",
  log: "日志",
  logs: "日志",
  member: "成员",
  members: "成员",
  org: "组织",
  organization: "组织",
  password: "密码",
  permission: "权限",
  permissions: "权限",
  request: "申请",
  role: "角色",
  roles: "角色",
  scope: "范围",
  scopes: "范围",
  tenant: "租户",
  tenantt: "租户",
  user: "用户",
  users: "用户",
};

export function auditModuleLabel(module: string): string {
  return MODULE_LABELS[module] || module;
}

export function auditActionDescription(module: string, action: string): string {
  const exact =
    ACTION_DESCRIPTIONS[`${module}.${action}`] || ACTION_DESCRIPTIONS[action];
  if (exact) return exact;

  const parts = action.toLowerCase().split("_").filter(Boolean);
  const verb = ACTION_VERBS[parts[0]];
  if (verb && parts.length > 1) {
    const subject = parts
      .slice(1)
      .map((part) => ACTION_TOKENS[part] || part)
      .join("");
    return `${verb}${subject}`;
  }
  return `执行「${auditModuleLabel(module)}」操作`;
}

const RESOURCE_LABELS: Record<string, string> = {
  app: "应用",
  api_request: "API 请求",
  employee_profile_binding: "员工档案资料",
  iam_user: "用户",
  iam_role: "角色",
  iam_org: "组织",
  iam_org_join_request: "加入组织申请",
  iam_tenant: "租户",
  iam_tenant_join_request: "加入租户申请",
  iam_account_upgrade_request: "账户认证申请",
  permission: "权限点",
  vm: "虚拟机",
};

export function auditResourceLabel(resource: string | null | undefined): string {
  if (!resource) return "—";
  return RESOURCE_LABELS[resource] || resource;
}

export function auditResultLabel(result: string): string {
  const value = result.trim().toLowerCase();
  if (value === "success" || value === "succeeded" || value === "ok") return "成功";
  if (value === "failure" || value === "failed" || value === "fail" || value === "error") {
    return "失败";
  }
  if (value === "denied" || value === "forbidden") return "已拒绝";
  return result || "—";
}
