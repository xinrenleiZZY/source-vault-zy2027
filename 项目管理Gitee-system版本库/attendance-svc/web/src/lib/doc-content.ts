export type ApiMethod = "GET" | "POST" | "PATCH" | "PUT" | "DELETE";

export interface ApiEndpoint {
  id: string;
  method: ApiMethod;
  path: string;
  summary: string;
  permission: string;
  note?: string;
}

export interface ApiGroup {
  id: string;
  title: string;
  kicker: string;
  description: string;
  endpoints: ApiEndpoint[];
}

export interface DocHeading {
  id: string;
  label: string;
}

export interface DocSidebarGroup {
  title: string;
  items: DocHeading[];
}

export const DOC_HEADINGS: DocHeading[] = [
  { id: "overview", label: "文档概览" },
  { id: "quickstart", label: "快速开始" },
  { id: "authentication", label: "认证与权限" },
  { id: "conventions", label: "通用约定" },
  { id: "api-reference", label: "API 参考" },
  { id: "errors", label: "错误码" },
  { id: "versions", label: "版本记录" },
];

export const HELP_HEADINGS: DocHeading[] = [
  { id: "overview", label: "系统概览" },
  { id: "first-login", label: "首次进入" },
  { id: "navigation", label: "导航与页面" },
  { id: "schedule-workflow", label: "排班流程" },
  { id: "rules", label: "规则与绑定" },
  { id: "adjustments", label: "人工调整" },
  { id: "connectors", label: "飞书同步" },
  { id: "settings", label: "系统设置" },
  { id: "faq", label: "常见问题" },
];

export const API_GROUPS: ApiGroup[] = [
  {
    id: "organization",
    title: "公司与组织 API",
    kicker: "ORGANIZATION",
    description: "查询授权公司、人员、考勤组和班次快照。",
    endpoints: [
      {
        id: "companies-list",
        method: "GET",
        path: "/api/hr-attendance/companies",
        summary: "返回当前账号授权范围内的公司租户。",
        permission: "attendance:company:read",
      },
      {
        id: "companies-create",
        method: "POST",
        path: "/api/hr-attendance/companies",
        summary: "新增本系统公司租户。",
        permission: "attendance:company:manage",
      },
      {
        id: "groups-list",
        method: "GET",
        path: "/api/hr-attendance/companies/{company_id}/attendance-groups",
        summary: "查询公司考勤组快照。",
        permission: "attendance:group:read",
      },
      {
        id: "groups-upsert",
        method: "POST",
        path: "/api/hr-attendance/companies/{company_id}/attendance-groups",
        summary: "按飞书同步结果批量写入考勤组快照。",
        permission: "attendance:connector:sync",
      },
      {
        id: "shifts-list",
        method: "GET",
        path: "/api/hr-attendance/companies/{company_id}/shifts",
        summary: "查询班次及工作时间规则。",
        permission: "attendance:shift:read",
      },
      {
        id: "shifts-upsert",
        method: "POST",
        path: "/api/hr-attendance/companies/{company_id}/shifts",
        summary: "批量写入飞书班次快照。",
        permission: "attendance:connector:sync",
      },
      {
        id: "employees-list",
        method: "GET",
        path: "/api/hr-attendance/companies/{company_id}/employees",
        summary: "查询授权范围内人员、资料、飞书 open_id/user_id 和当前考勤配置，支持姓名/工号/部门搜索及部门、状态筛选。",
        permission: "attendance:employee:read",
      },
      {
        id: "employees-detail",
        method: "GET",
        path: "/api/hr-attendance/companies/{company_id}/employees/{employee_id}",
        summary: "查看员工基础资料、当前考勤归属和日度考勤结果。",
        permission: "attendance:employee:read",
      },
      {
        id: "employees-upsert",
        method: "POST",
        path: "/api/hr-attendance/companies/{company_id}/employees",
        summary: "批量写入人员和组别快照。",
        permission: "attendance:connector:sync",
      },
      {
        id: "employees-assignment",
        method: "PATCH",
        path: "/api/hr-attendance/companies/{company_id}/employees/{employee_id}",
        summary: "更新人员考勤组、班次或规则分组。",
        permission: "attendance:personnel-group:manage",
      },
      {
        id: "employees-profile",
        method: "PATCH",
        path: "/api/hr-attendance/companies/{company_id}/employees/{employee_id}/profile",
        summary: "更新员工本地资料中的职务、性别、部门名称或工号，并写入审计日志。",
        permission: "attendance:personnel-group:manage",
      },
    ],
  },
  {
    id: "connectors",
    title: "飞书连接 API",
    kicker: "FEISHU CONNECTORS",
    description: "维护连接器配置，并受控触发只读同步。",
    endpoints: [
      {
        id: "connectors-list",
        method: "GET",
        path: "/api/hr-attendance/companies/{company_id}/connectors",
        summary: "返回连接器状态，不返回 Secret 值。",
        permission: "attendance:connector:read",
      },
      {
        id: "connectors-create",
        method: "POST",
        path: "/api/hr-attendance/companies/{company_id}/connectors",
        summary: "登记机器人 App ID 和 Secret 环境变量名。",
        permission: "attendance:connector:manage",
      },
      {
        id: "connectors-sync",
        method: "POST",
        path: "/api/hr-attendance/companies/{company_id}/connectors/{connector_id}/sync",
        summary: "触发一次受控的飞书只读同步。",
        permission: "attendance:connector:sync",
        note: "当前系统保持飞书写入关闭；同步只拉取组织、班次、考勤组和人员快照。",
      },
    ],
  },
  {
    id: "rules",
    title: "规则与日历 API",
    kicker: "RULES & CALENDAR",
    description: "管理本地排班规则、规则绑定和节假日。",
    endpoints: [
      {
        id: "rules-list",
        method: "GET",
        path: "/api/hr-attendance/companies/{company_id}/rules",
        summary: "查询公司排班规则及版本。",
        permission: "attendance:rule:read",
      },
      {
        id: "rules-create",
        method: "POST",
        path: "/api/hr-attendance/companies/{company_id}/rules",
        summary: "新增周模式、周期模式、显式日期或默认工作日规则。",
        permission: "attendance:rule:create",
      },
      {
        id: "bindings-list",
        method: "GET",
        path: "/api/hr-attendance/companies/{company_id}/rule-bindings",
        summary: "查询考勤组、班次、规则分组和规则之间的绑定。",
        permission: "attendance:binding:read",
      },
      {
        id: "bindings-create",
        method: "POST",
        path: "/api/hr-attendance/companies/{company_id}/rule-bindings",
        summary: "新增具有优先级和有效期的规则绑定。",
        permission: "attendance:binding:manage",
      },
      {
        id: "calendar-list",
        method: "GET",
        path: "/api/hr-attendance/companies/{company_id}/calendar",
        summary: "查询法定节假日、公司假日和补班日。",
        permission: "attendance:calendar:read",
      },
      {
        id: "calendar-upsert",
        method: "POST",
        path: "/api/hr-attendance/companies/{company_id}/calendar",
        summary: "批量新增或覆盖公司特殊日期。",
        permission: "attendance:calendar:manage",
      },
    ],
  },
  {
    id: "adjustments",
    title: "人工调整 API",
    kicker: "MANUAL OVERRIDES",
    description: "在规则结果之外处理指定人员、日期和目标班次。",
    endpoints: [
      {
        id: "adjustments-list",
        method: "GET",
        path: "/api/hr-attendance/companies/{company_id}/adjustments",
        summary: "查询公司人工调整记录。",
        permission: "attendance:adjustment:read",
      },
      {
        id: "adjustments-create",
        method: "POST",
        path: "/api/hr-attendance/companies/{company_id}/adjustments",
        summary: "创建指定人员日期范围的人工调整。",
        permission: "attendance:adjustment:create",
      },
      {
        id: "adjustments-approve",
        method: "POST",
        path: "/api/hr-attendance/companies/{company_id}/adjustments/{override_id}/approve",
        summary: "审批人工调整，使其参与后续排班生成。",
        permission: "attendance:adjustment:approve",
      },
    ],
  },
  {
    id: "schedules",
    title: "排班 API",
    kicker: "SCHEDULING",
    description: "生成、查询、诊断和导出月度排班。",
    endpoints: [
      {
        id: "overview",
        method: "GET",
        path: "/api/hr-attendance/overview",
        summary: "返回指定公司的排班覆盖和运行概览。",
        permission: "attendance:overview:read",
      },
      {
        id: "schedules-generate",
        method: "POST",
        path: "/api/hr-attendance/schedules/generate",
        summary: "按规则、节假日和人工调整生成月度排班。",
        permission: "attendance:schedule:generate",
      },
      {
        id: "schedules-list",
        method: "GET",
        path: "/api/hr-attendance/schedules",
        summary: "查询指定公司、月份的每日排班。",
        permission: "attendance:schedule:read",
        note: "必需查询参数：company_id、month（YYYY-MM）。",
      },
      {
        id: "runs-list",
        method: "GET",
        path: "/api/hr-attendance/schedules/runs",
        summary: "查询排班生成任务和异常摘要。",
        permission: "attendance:schedule-anomaly:read",
      },
      {
        id: "runs-detail",
        method: "GET",
        path: "/api/hr-attendance/schedules/runs/{run_id}",
        summary: "查询单次排班生成任务、计数和异常。",
        permission: "attendance:schedule:read",
      },
      {
        id: "schedules-export",
        method: "POST",
        path: "/api/hr-attendance/schedules/export",
        summary:
          "导出系统内部 XLSX/CSV，或按飞书模板导出 XLSX 通用排班表。",
        permission: "attendance:schedule:export",
      },
    ],
  },
  {
    id: "portal",
    title: "门户与系统 API",
    kicker: "PORTAL & SYSTEM",
    description: "门户会话、当前用户、Web 健康检查和启动动画配置。",
    endpoints: [
      {
        id: "auth-me",
        method: "GET",
        path: "/api/auth/me",
        summary: "返回当前门户身份、权限、数据范围、JWT 到期时间和会话标识。",
        permission: "门户会话",
        note: "未登录返回 401；前端不应在本地存储门户 JWT。",
      },
      {
        id: "auth-renew",
        method: "POST",
        path: "/api/auth/renew",
        summary: "使用仍有效的 JWT 通过 sso-authorize 静默轮换外部应用会话。",
        permission: "门户会话",
        note: "只轮换考勤自己的 HttpOnly Cookie，不读取或复制门户 refresh token。",
      },
      {
        id: "auth-redirect",
        method: "GET",
        path: "/api/auth/sso-redirect",
        summary: "生成一次性 state 并跳转企业门户登录。",
        permission: "无",
        note: "仅供浏览器登录流程使用，不是数据接口。",
      },
      {
        id: "auth-callback",
        method: "GET",
        path: "/api/auth/sso/callback",
        summary: "校验 state、交换门户 code 并建立 HttpOnly 会话。",
        permission: "门户一次性 code",
        note: "SSO 内部回调，不允许第三方直接构造调用。",
      },
      {
        id: "auth-logout",
        method: "POST",
        path: "/api/auth/logout",
        summary: "清除人事考勤会话，并返回门户退出地址。",
        permission: "门户会话",
      },
      {
        id: "auth-logout-portal",
        method: "GET",
        path: "/api/auth/logout/portal",
        summary: "清除本系统 Cookie 后，以浏览器顶层跳转退出门户。",
        permission: "门户会话",
      },
      {
        id: "boot-config-read",
        method: "GET",
        path: "/api/boot-config",
        summary: "读取启动动画配置和管理权限标识。",
        permission: "门户会话",
      },
      {
        id: "boot-config-write",
        method: "POST",
        path: "/api/boot-config",
        summary: "保存启用状态、显示模式、动画样式和跳过设置。",
        permission: "ADMIN 或 *",
      },
      {
        id: "web-health",
        method: "GET",
        path: "/api/health",
        summary: "返回人事考勤 Web 服务状态和版本。",
        permission: "无需门户会话",
      },
    ],
  },
  {
    id: "operations",
    title: "运维与元信息 API",
    kicker: "OPERATIONS",
    description: "用于健康检查、版本核对和前端能力读取。",
    endpoints: [
      {
        id: "health",
        method: "GET",
        path: "/api/hr-attendance/health",
        summary: "检查服务和数据库状态。",
        permission: "无需门户会话",
        note: "该端点通过 Web 同源代理访问，不返回数据库路径或连接串。",
      },
      {
        id: "meta",
        method: "GET",
        path: "/api/hr-attendance/meta",
        summary: "返回服务版本、API 版本和业务时区。",
        permission: "门户会话",
      },
    ],
  },
];

export const ALL_ENDPOINTS = API_GROUPS.flatMap((group) => group.endpoints);

export const DOC_SIDEBAR: DocSidebarGroup[] = [
  {
    title: "开始使用",
    items: DOC_HEADINGS.slice(0, 3),
  },
  {
    title: "接口约定",
    items: DOC_HEADINGS.slice(3, 5),
  },
  {
    title: "业务域 API",
    items: API_GROUPS.map((group) => ({
      id: group.id,
      label: group.title,
    })),
  },
  {
    title: "其他参考",
    items: DOC_HEADINGS.slice(5),
  },
];

export const HELP_SIDEBAR: DocSidebarGroup[] = [
  {
    title: "开始使用",
    items: HELP_HEADINGS.slice(0, 3),
  },
  {
    title: "核心业务",
    items: HELP_HEADINGS.slice(3, 7),
  },
  {
    title: "系统与支持",
    items: HELP_HEADINGS.slice(7),
  },
];
