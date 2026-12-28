"use client";

import {
  BookOpen,
  Check,
  ChevronDown,
  ChevronRight,
  Clipboard,
  Code2,
  Database,
  ExternalLink,
  FileJson,
  KeyRound,
  Layers3,
  Loader2,
  LockKeyhole,
  Menu,
  Moon,
  Search,
  Server,
  ShieldCheck,
  Sun,
  Terminal,
  X,
  type LucideIcon,
} from "lucide-react";
import {
  useDeferredValue,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useBrand } from "@/components/BrandProvider";

type JsonRecord = Record<string, any>;
type DocsCategory =
  | "quickstart"
  | "guide"
  | "reference"
  | "models"
  | "errors"
  | "updates";

interface OpenApiDocument {
  info: { title: string; version: string; description?: string };
  paths: Record<string, Record<string, JsonRecord>>;
  components?: {
    schemas?: Record<string, JsonRecord>;
    parameters?: Record<string, JsonRecord>;
  };
  security?: JsonRecord[];
}

interface TocItem {
  id: string;
  title: string;
  level?: 2 | 3;
}

interface DocPage {
  id: string;
  title: string;
  group: string;
  category: DocsCategory;
  description: string;
  toc: TocItem[];
  searchText: string;
}

interface ApiOperation {
  id: string;
  domId: string;
  method: string;
  path: string;
  title: string;
  summary?: string;
  description?: string;
  operationId?: string;
  groupKey: string;
  groupLabel: string;
  secured: boolean;
  parameters: JsonRecord[];
  requestBody?: JsonRecord;
  responses: Record<string, JsonRecord>;
}

interface ApiGroup {
  key: string;
  label: string;
  description: string;
  operations: ApiOperation[];
}

interface SearchEntry {
  pageId: string;
  anchor?: string;
  title: string;
  group: string;
  text: string;
  kind: "page" | "endpoint";
}

const METHODS = ["get", "post", "put", "patch", "delete", "options", "head"];
const METHOD_CN: Record<string, string> = {
  GET: "查询", POST: "提交", PUT: "更新", PATCH: "修改",
  DELETE: "删除", OPTIONS: "选项", HEAD: "概要",
};
const RESOURCE_CN: Record<string, string> = {
  auth: "认证", login: "登录", logout: "登出", refresh: "刷新令牌",
  users: "用户", user: "用户", roles: "角色", permissions: "权限",
  apps: "应用", app: "应用", vms: "虚拟机", vm: "虚拟机",
  notifications: "通知", favorites: "收藏", analytics: "统计", search: "搜索",
  tenants: "租户", tenant: "租户", orgs: "组织", members: "成员",
  membership: "成员关系", resources: "资源", inherits: "继承关系",
  data: "数据", audit: "审计", logs: "日志", sessions: "会话",
  scope: "数据范围", scopes: "数据范围", object: "对象", grants: "授权",
  requests: "申请", request: "申请", decision: "审批", import: "权限导入",
  me: "当前账号", health: "健康检查", heartbeat: "会话心跳", send: "发送",
  sent: "发送记录", options: "选项", capabilities: "能力清单",
  stream: "流式响应", agent: "智能体", knowledge: "知识检索",
  feishu: "飞书", sources: "数据源", credentials: "凭据", binding: "绑定",
  skills: "技能", runs: "运行记录", history: "历史", departments: "部门",
  dashboard: "概览", connect: "连接", disconnect: "断开", remind: "提醒",
  rdp: "RDP 连接", visitors: "访客", presence: "在线状态", deliver: "投递",
  upsert: "写入或更新", acknowledge: "确认", drafts: "草稿箱",
  draft: "草稿", archive: "归档", card: "卡片", sync: "同步",
};

const CATEGORIES: Array<{ key: DocsCategory; label: string; icon: LucideIcon }> = [
  { key: "quickstart", label: "快速开始", icon: BookOpen },
  { key: "guide", label: "API 指南", icon: ShieldCheck },
  { key: "reference", label: "API 文档", icon: Code2 },
  { key: "models", label: "数据模型", icon: Database },
  { key: "errors", label: "错误码", icon: Terminal },
  { key: "updates", label: "更新日志", icon: Layers3 },
];

const GROUP_DEFS: Array<{
  key: string;
  label: string;
  prefixes: string[];
  description: string;
}> = [
  { key: "system", label: "系统状态", prefixes: ["/api/health"], description: "服务存活、依赖就绪与基础探针接口。" },
  { key: "iam-auth", label: "IAM 认证与会话", prefixes: ["/api/v1/iam/auth"], description: "RS256 登录、刷新、会话注销、租户切换、权限与数据范围快照。" },
  { key: "iam-users", label: "IAM 用户", prefixes: ["/api/v1/iam/users"], description: "用户目录、账号状态、成员关系、组织归属、角色与数据范围维护。" },
  { key: "iam-roles", label: "IAM 角色与权限", prefixes: ["/api/v1/iam/roles"], description: "角色模板、继承关系、权限绑定、有效权限和角色级数据范围。" },
  { key: "iam-tenants", label: "IAM 租户", prefixes: ["/api/v1/iam/tenants"], description: "租户生命周期、成员列表、邀请成员和租户用户选项。" },
  { key: "iam-orgs", label: "IAM 组织", prefixes: ["/api/v1/iam/orgs"], description: "组织树、部门维护、用户组织归属和部门级数据范围基础数据。" },
  { key: "iam-object-grants", label: "对象与数据授权", prefixes: ["/api/v1/iam/object-grants"], description: "第三方业务对象的 allow / deny 授权及授权撤销。" },
  { key: "iam-account-upgrade", label: "访客认证升级", prefixes: ["/api/v1/iam/account-upgrade"], description: "访客申请转为正式账号、审批选项、申请进度与审批决定。" },
  { key: "approval-center", label: "审批中心", prefixes: ["/api/v1/approval-center"], description: "统一待办、组织加入、租户加入和流程任务审批。" },
  { key: "iam-permissions", label: "权限目录与导入", prefixes: ["/api/v1/iam/permissions", "/api/v1/iam/permission-import-exemptions"], description: "权限清单、第三方权限导入、审批任务和免导入例外。" },
  { key: "iam-notifications", label: "租户公告", prefixes: ["/api/v1/iam/notifications"], description: "公告发送、草稿箱、归档、IAM 用户 UID、user_names 与人事 employee_name 解析落库，以及通知绑定优先、员工考勤机器人回退的飞书卡片投递。" },
  { key: "iam-internal", label: "IAM 内部服务", prefixes: ["/api/v1/iam/internal"], description: "仅供受信服务间调用：服务用户读取和统一授权判断。" },
  { key: "iam-general", label: "IAM 安全与审计", prefixes: ["/api/v1/iam"], description: "JWKS、集团资料和安全审计日志等 IAM 平台级接口。" },
  { key: "legacy-auth", label: "兼容认证接口", prefixes: ["/api/auth"], description: "门户页面和存量外部应用使用的登录、注册、找回密码及 SSO 接口。" },
  { key: "legacy-users", label: "兼容用户管理", prefixes: ["/api/users"], description: "兼容旧版门户页面的用户管理接口，新接入优先使用 IAM 用户接口。" },
  { key: "legacy-roles", label: "兼容角色管理", prefixes: ["/api/roles"], description: "兼容旧版角色字典的查询、创建、修改和删除接口。" },
  { key: "apps", label: "门户应用", prefixes: ["/api/apps"], description: "应用注册、启停、打开方式、角色可见范围和门户应用目录。" },
  { key: "vms", label: "虚拟机", prefixes: ["/api/vms"], description: "虚拟机目录、角色可见范围、在线会话、RDP 票据和连接提醒。" },
  { key: "search", label: "智能搜索", prefixes: ["/api/search"], description: "聚合检索、DeepSeek 单次问答、NDJSON 流式响应与 Tool Calling 智能体。" },
  { key: "skill-center", label: "技能中心", prefixes: ["/api/v2/skill-center"], description: "技能运行看板、部门范围、运行记录和历史数据。" },
  { key: "notifications", label: "账号通知", prefixes: ["/api/notifications"], description: "当前账号站内通知、未读状态、确认操作，以及通过飞书交互卡片投递。" },
  { key: "favorites", label: "收藏", prefixes: ["/api/favorites"], description: "应用、虚拟机等门户资源的个人收藏与取消收藏。" },
  { key: "analytics", label: "统计与访客审计", prefixes: ["/api/analytics"], description: "仪表盘指标、应用访问、在线状态和访客行为审计。" },
  { key: "feishu", label: "飞书集成", prefixes: ["/api/feishu"], description: "当前用户飞书身份绑定、解绑、OAuth 发起和回调。" },
  { key: "knowledge", label: "知识检索", prefixes: ["/api/knowledge"], description: "飞书知识源健康检查、凭据、来源目录和知识问答。" },
  { key: "other", label: "其他接口", prefixes: [], description: "未被以上业务域归类的兼容接口或新增接口。" },
];

const STATIC_PAGES: DocPage[] = [
  {
    id: "section-00-01", title: "门户 API", group: "文档首页",
    category: "quickstart", description: "统一身份、租户、RBAC、数据权限、门户资源、智能搜索与技能中心的开发者参考。",
    toc: [
      { id: "docs-overview", title: "文档概览", level: 2 },
      { id: "docs-start", title: "从哪里开始", level: 2 },
      { id: "docs-resource", title: "机器可读资源", level: 2 },
    ],
    searchText: "API 文档 首页 概览 OpenAPI Swagger ReDoc 企业门户 IAM",
  },
  {
    id: "section-01-01", title: "1.1 服务入口与首次调用", group: "快速开始",
    category: "quickstart", description: "确认同源入口、直连 API 和文档地址，完成第一次健康检查与认证请求。",
    toc: [
      { id: "quick-services", title: "服务入口", level: 2 },
      { id: "quick-flow", title: "调用流程", level: 2 },
      { id: "quick-first-call", title: "第一次调用", level: 2 },
    ],
    searchText: "首次调用 服务入口 地址 health 同源 API Swagger ReDoc 环境",
  },
  {
    id: "section-01-02", title: "1.2 获取访问令牌", group: "快速开始",
    category: "quickstart", description: "通过门户登录取得 RS256 access token，并理解 refresh 与门户会话 Cookie 的职责。",
    toc: [
      { id: "quick-login", title: "登录并获取令牌", level: 2 },
      { id: "quick-auth", title: "携带令牌", level: 2 },
      { id: "quick-refresh", title: "刷新与注销", level: 2 },
    ],
    searchText: "登录 获取访问令牌 access token refresh Bearer Cookie JWT 鉴权 会话",
  },
  {
    id: "section-01-03", title: "1.3 第一个业务请求", group: "快速开始",
    category: "quickstart", description: "读取当前用户、租户和权限，再访问门户应用与智能搜索接口。",
    toc: [
      { id: "quick-me", title: "读取当前用户", level: 2 },
      { id: "quick-apps", title: "读取应用目录", level: 2 },
      { id: "quick-search", title: "调用智能搜索", level: 2 },
    ],
    searchText: "第一个业务请求 me apps search 当前用户 应用目录 智能搜索",
  },
  {
    id: "section-01-04", title: "1.4 调试、示例与接入资源", group: "快速开始",
    category: "quickstart", description: "使用 Swagger、ReDoc、OpenAPI JSON 和 cURL 完成联调、校验与客户端生成。",
    toc: [
      { id: "quick-debug", title: "在线调试", level: 2 },
      { id: "quick-openapi", title: "OpenAPI 契约", level: 2 },
      { id: "quick-mistakes", title: "接入常见误区", level: 2 },
    ],
    searchText: "调试 示例 接入 资源 Swagger ReDoc OpenAPI cURL 客户端 生成",
  },
  {
    id: "section-02-01", title: "2.1 系统架构与请求路径", group: "API 指南",
    category: "guide", description: "浏览器、外部系统、门户反向代理与 FastAPI 之间的请求路径。",
    toc: [
      { id: "guide-architecture", title: "请求链路", level: 2 },
      { id: "guide-routing", title: "路径约定", level: 2 },
      { id: "guide-cors", title: "同源与 CORS", level: 2 },
    ],
    searchText: "系统架构 请求路径 路由 同源 CORS 代理 Nginx FastAPI",
  },
  {
    id: "section-02-02", title: "2.2 认证、令牌与会话", group: "API 指南",
    category: "guide", description: "门户登录、RS256 签名、JWKS、数据库会话、refresh 轮换和注销规则。",
    toc: [
      { id: "guide-token", title: "令牌模型", level: 2 },
      { id: "guide-session", title: "会话校验", level: 2 },
      { id: "guide-sso", title: "外部应用 SSO", level: 2 },
    ],
    searchText: "认证 令牌 会话 RS256 JWKS refresh logout SSO access token",
  },
  {
    id: "section-02-03", title: "2.3 租户上下文与切换", group: "API 指南",
    category: "guide", description: "JWT 中的 tid、服务端 active_tenant_id 和数据隔离必须始终一致。",
    toc: [
      { id: "guide-tenant", title: "租户边界", level: 2 },
      { id: "guide-switch", title: "切换流程", level: 2 },
      { id: "guide-membership", title: "成员关系", level: 2 },
    ],
    searchText: "租户 上下文 切换 tid active_tenant_id 数据隔离 成员",
  },
  {
    id: "section-02-04", title: "2.4 权限、角色与数据范围", group: "API 指南",
    category: "guide", description: "理解功能权限、角色继承、deny 优先和第三方对象授权的协作方式。",
    toc: [
      { id: "guide-permission", title: "授权模型", level: 2 },
      { id: "guide-data-scope", title: "数据范围", level: 2 },
      { id: "guide-object", title: "第三方对象权限", level: 2 },
    ],
    searchText: "权限 角色 数据范围 allow deny 对象授权 第三方 资源授权 RBAC",
  },
  {
    id: "section-02-05", title: "2.5 流式响应、分页与审计", group: "API 指南",
    category: "guide", description: "处理智能搜索 NDJSON、列表分页、写操作审计和幂等性建议。",
    toc: [
      { id: "guide-stream", title: "NDJSON 流式响应", level: 2 },
      { id: "guide-pagination", title: "分页与筛选", level: 2 },
      { id: "guide-audit", title: "审计与重试", level: 2 },
    ],
    searchText: "流式 NDJSON 分页 筛选 limit offset 审计 重试 幂等 request id",
  },
  {
    id: "section-02-06", title: "2.6 安全边界与接入建议", group: "API 指南",
    category: "guide", description: "生产接入必须遵循的 HTTPS、密钥、最小权限、敏感数据与多实例约束。",
    toc: [
      { id: "guide-security", title: "生产安全基线", level: 2 },
      { id: "guide-integration", title: "第三方接入建议", level: 2 },
      { id: "guide-limits", title: "已知边界", level: 2 },
    ],
    searchText: "安全 接入 HTTPS 密钥 最小权限 敏感数据 多实例 SSO 边界",
  },
];

function groupFor(path: string) {
  return GROUP_DEFS.find((group) =>
    group.prefixes.some((prefix) => path.startsWith(prefix))
  ) || GROUP_DEFS[GROUP_DEFS.length - 1];
}

function resourceName(path: string) {
  const parts = path
    .replace(/^\/api\/v2\/skill-center\//, "")
    .replace(/^\/api\/v1\/iam\//, "")
    .replace(/^\/api\//, "")
    .split("/")
    .filter((part) => part && !part.startsWith("{") && part !== "v1" && part !== "v2");
  for (let index = parts.length - 1; index >= 0; index -= 1) {
    if (RESOURCE_CN[parts[index]]) return RESOURCE_CN[parts[index]];
  }
  return parts.at(-1) || "接口";
}

function operationTitle(method: string, path: string, summary?: string) {
  if (summary && /[\u3400-\u9fff]/.test(summary)) return summary;
  return `${METHOD_CN[method] || method}${resourceName(path)}`;
}

function slug(value: string) {
  return value
    .toLowerCase()
    .replace(/[{}]/g, "")
    .replace(/[^a-z0-9\u3400-\u9fff]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

function typeLabel(schema: unknown): string {
  if (!schema || typeof schema !== "object") return "—";
  const value = schema as JsonRecord;
  if (value.$ref) return String(value.$ref).split("/").at(-1) || "object";
  if (value.type === "array") return `${typeLabel(value.items)}[]`;
  if (value.oneOf) return "oneOf";
  if (value.anyOf) return "anyOf";
  if (value.allOf) return "allOf";
  return value.type || "object";
}

function resolveSchema(schema: unknown, doc: OpenApiDocument | null, depth = 0): JsonRecord {
  if (!schema || typeof schema !== "object") return {};
  const value = schema as JsonRecord;
  if (value.$ref && doc && depth < 4) {
    const name = String(value.$ref).split("/").at(-1) || "";
    return resolveSchema(doc.components?.schemas?.[name], doc, depth + 1);
  }
  if (Array.isArray(value.allOf) && depth < 4) {
    return value.allOf.reduce(
      (merged: JsonRecord, part: JsonRecord) => ({
        ...merged,
        ...resolveSchema(part, doc, depth + 1),
        properties: {
          ...(merged.properties || {}),
          ...(resolveSchema(part, doc, depth + 1).properties || {}),
        },
      }),
      { ...value }
    );
  }
  return value;
}

function schemaProperties(schema: unknown, doc: OpenApiDocument | null) {
  const resolved = resolveSchema(schema, doc);
  return Object.entries((resolved.properties || {}) as Record<string, JsonRecord>);
}

function schemaName(schema: unknown): string | null {
  if (!schema || typeof schema !== "object") return null;
  const value = schema as JsonRecord;
  return value.$ref ? String(value.$ref).split("/").at(-1) || null : null;
}

function requestSchema(requestBody?: JsonRecord) {
  if (!requestBody) return null;
  const content = requestBody.content as Record<string, JsonRecord> | undefined;
  return content?.["application/json"]?.schema ||
    content?.["multipart/form-data"]?.schema || null;
}

function responseSchema(response?: JsonRecord) {
  if (!response) return null;
  const content = response.content as Record<string, JsonRecord> | undefined;
  return content?.["application/json"]?.schema ||
    Object.values(content || {})[0]?.schema || null;
}

function sampleFromSchema(schema: unknown, doc: OpenApiDocument | null, depth = 0): unknown {
  if (!schema || typeof schema !== "object" || depth > 4) return null;
  const value = resolveSchema(schema, doc, depth);
  if (value.example !== undefined) return value.example;
  if (value.default !== undefined) return value.default;
  if (Array.isArray(value.enum) && value.enum.length) return value.enum[0];
  if (value.type === "array") return [sampleFromSchema(value.items, doc, depth + 1)];
  if (value.type === "object" || value.properties) {
    const output: JsonRecord = {};
    const required = new Set<string>(value.required || []);
    for (const [key, child] of Object.entries((value.properties || {}) as Record<string, JsonRecord>)) {
      if (required.has(key) || depth === 0) output[key] = sampleFromSchema(child, doc, depth + 1);
    }
    return output;
  }
  if (value.type === "integer" || value.type === "number") return 0;
  if (value.type === "boolean") return false;
  if (value.format === "date-time") return "2026-12-09T10:00:00Z";
  return `<${value.type || "value"}>`;
}

function operationCurl(operation: ApiOperation, origin: string, doc: OpenApiDocument | null) {
  const path = operation.path.replace(/\{([^}]+)\}/g, "<$1>");
  const query = operation.parameters.filter((parameter) => parameter.in === "query");
  const queryString = query.length
    ? `?${query.map((parameter) => `${parameter.name}=<${typeLabel(parameter.schema)}>`).join("&")}`
    : "";
  const schema = requestSchema(operation.requestBody);
  const body = schema
    ? JSON.stringify(sampleFromSchema(schema, doc), null, 2).replace(/'/g, "'\\''")
    : "";
  return [
    `curl -X ${operation.method} '${origin}${path}${queryString}'`,
    "  -H 'Accept: application/json'",
    operation.secured ? "  -H 'Authorization: Bearer <ACCESS_TOKEN>'" : "",
    schema ? "  -H 'Content-Type: application/json'" : "",
    schema ? `  -d '${body}'` : "",
  ].filter(Boolean).join(" \\\n");
}

function schemaFamily(name: string) {
  if (
    /^(Login|Register|SSO|SwitchTenant|SelectTenant|Forgot|Profile)/i.test(name) ||
    /LoginRequest|ChangePasswordRequest|SSO/.test(name)
  ) return { key: "auth", label: "认证与租户模型" };
  if (/^(User|Role|Tenant|Org|Permission|Object)/.test(name)) {
    return { key: "iam", label: "IAM 与权限模型" };
  }
  if (/^(App|VM)/.test(name)) return { key: "resources", label: "门户资源模型" };
  if (/^(AccountUpgrade|FlowTask|OrgJoin|TenantJoin|Announcement)/.test(name)) {
    return { key: "approval", label: "审批与公告模型" };
  }
  if (/^(Notification|Presence|Skill|Knowledge|LLM)/.test(name)) {
    return { key: "service", label: "通知、搜索与技能模型" };
  }
  return { key: "common", label: "通用与校验模型" };
}

function schemaDisplayName(name: string) {
  return name
    .replace(/^app__iam__schemas__/, "")
    .replace(/^app__schemas__/, "")
    .replace(/^Body_/, "")
    .replace(/_/g, " ");
}

function pageIdFromHash() {
  const raw = decodeURIComponent(window.location.hash.replace(/^#/, ""));
  return raw.split("::")[0];
}

export default function ApiDocsPage() {
  const brand = useBrand();
  const [doc, setDoc] = useState<OpenApiDocument | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeId, setActiveId] = useState("section-00-01");
  const [pendingAnchor, setPendingAnchor] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query.trim().toLowerCase());
  const [searchOpen, setSearchOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [expandedOps, setExpandedOps] = useState<Set<string>>(new Set());
  const [copied, setCopied] = useState<string | null>(null);
  const [origin, setOrigin] = useState("");
  const [dark, setDark] = useState(false);
  const [announcementOpen, setAnnouncementOpen] = useState(true);
  const searchInputRef = useRef<HTMLInputElement>(null);

  const loadDocument = () => {
    setLoading(true);
    setError(null);
    fetch("/api/openapi.json", { cache: "no-store", credentials: "include" })
      .then((response) => {
        if (!response.ok) throw new Error(`OpenAPI 读取失败（HTTP ${response.status}）`);
        return response.json() as Promise<OpenApiDocument>;
      })
      .then((value) => {
        setDoc(value);
        setLoading(false);
      })
      .catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "OpenAPI 读取失败");
        setLoading(false);
      });
  };

  useEffect(() => {
    setOrigin(window.location.origin);
    setDark(document.documentElement.classList.contains("dark"));
    const saved = pageIdFromHash();
    if (saved) setActiveId(saved);
    loadDocument();
  }, []);

  useEffect(() => {
    const applyHash = () => {
      const raw = decodeURIComponent(window.location.hash.replace(/^#/, ""));
      const [pageId, anchor] = raw.split("::");
      if (pageId) setActiveId(pageId);
      if (anchor) setPendingAnchor(anchor);
    };
    window.addEventListener("hashchange", applyHash);
    window.addEventListener("popstate", applyHash);
    return () => {
      window.removeEventListener("hashchange", applyHash);
      window.removeEventListener("popstate", applyHash);
    };
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen(true);
        window.setTimeout(() => searchInputRef.current?.focus(), 20);
      }
      if (event.key === "Escape") setSearchOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const operations = useMemo(() => {
    if (!doc) return [];
    const rows: ApiOperation[] = [];
    for (const [path, pathItem] of Object.entries(doc.paths || {})) {
      for (const [rawMethod, rawOperation] of Object.entries(pathItem || {})) {
        if (!METHODS.includes(rawMethod)) continue;
        const operation = (rawOperation || {}) as JsonRecord;
        const method = rawMethod.toUpperCase();
        const group = groupFor(path);
        rows.push({
          id: `${method}-${path}`,
          domId: `endpoint-${slug(group.key)}-${slug(`${method}-${path}`)}`,
          method, path,
          title: operationTitle(method, path, operation.summary),
          summary: operation.summary,
          description: operation.description,
          operationId: operation.operationId,
          groupKey: group.key,
          groupLabel: group.label,
          secured: Array.isArray(operation.security)
            ? operation.security.length > 0
            : Array.isArray(doc.security) && doc.security.length > 0,
          parameters: [
            ...((pathItem.parameters as JsonRecord[] | undefined) || []),
            ...((operation.parameters as JsonRecord[] | undefined) || []),
          ],
          requestBody: operation.requestBody as JsonRecord | undefined,
          responses: (operation.responses as Record<string, JsonRecord>) || {},
        });
      }
    }
    return rows.sort((left, right) => {
      const groupCompare = GROUP_DEFS.findIndex((group) => group.key === left.groupKey) -
        GROUP_DEFS.findIndex((group) => group.key === right.groupKey);
      return groupCompare ||
        left.path.localeCompare(right.path) ||
        left.method.localeCompare(right.method);
    });
  }, [doc]);

  const groups = useMemo<ApiGroup[]>(
    () => GROUP_DEFS
      .map((definition) => ({
        key: definition.key,
        label: definition.label,
        description: definition.description,
        operations: operations.filter((operation) => operation.groupKey === definition.key),
      }))
      .filter((group) => group.operations.length > 0),
    [operations]
  );

  const referencePages = useMemo<DocPage[]>(
    () => groups.map((group, index) => ({
      id: `section-03-${String(index + 1).padStart(2, "0")}`,
      title: group.label,
      group: group.label,
      category: "reference",
      description: group.description,
      toc: [
        { id: `${group.key}-summary`, title: "分组概览", level: 2 },
        ...group.operations.map((operation) => ({
          id: operation.domId,
          title: `${operation.method} ${operation.path}`,
          level: 3 as const,
        })),
      ],
      searchText: [
        group.label,
        group.description,
        ...group.operations.flatMap((operation) => [
          operation.title, operation.method, operation.path, operation.operationId || "",
        ]),
      ].join(" "),
    })),
    [groups]
  );

  const modelSchemas = useMemo(
    () => Object.entries(doc?.components?.schemas || {})
      .sort(([left], [right]) => left.localeCompare(right))
      .map(([name, schema], index) => ({
        name,
        schema,
        family: schemaFamily(name),
        id: `section-04-${String(index + 1).padStart(3, "0")}`,
      })),
    [doc]
  );

  const modelPages = useMemo<DocPage[]>(
    () => modelSchemas.map(({ name, schema, family, id }) => ({
      id,
      title: schemaDisplayName(name),
      group: family.label,
      category: "models",
      description: `OpenAPI schema ${name}${schema.description ? ` · ${schema.description}` : ""}`,
      toc: [
        { id: `${id}-fields`, title: "字段定义", level: 2 },
        { id: `${id}-raw`, title: "原始 Schema", level: 2 },
      ],
      searchText: `${name} ${family.label} ${schema.description || ""} ${
        schemaProperties(schema, doc).map(([property]) => property).join(" ")
      }`,
    })),
    [doc, modelSchemas]
  );

  const staticPages: DocPage[] = [
    ...STATIC_PAGES.map((page) =>
      page.id === "section-00-01"
        ? { ...page, title: brand.portal.apiTitle }
        : page
    ),
    {
      id: "section-05-01", title: "HTTP 状态码与业务错误", group: "错误码",
      category: "errors", description: "根据状态码、detail 字段和 request id 定位业务、权限和上游错误。",
      toc: [
        { id: "errors-http", title: "状态码速查", level: 2 },
        { id: "errors-envelope", title: "错误响应结构", level: 2 },
        { id: "errors-auth", title: "认证与权限排查", level: 2 },
      ],
      searchText: "错误码 HTTP 400 401 403 404 409 422 423 428 500 detail request id",
    },
    {
      id: "section-05-02", title: "运行环境与上游故障排查", group: "错误码",
      category: "errors", description: "处理反向代理、数据库、Redis、DeepSeek、飞书和知识源连接问题。",
      toc: [
        { id: "errors-runtime", title: "运行环境", level: 2 },
        { id: "errors-upstream", title: "外部依赖", level: 2 },
        { id: "errors-checklist", title: "故障排查清单", level: 2 },
      ],
      searchText: "运行环境 上游 故障 排查 Nginx 数据库 Redis DeepSeek 飞书 知识源 timeout",
    },
    {
      id: "section-06-01", title: "API 文档更新记录", group: "更新日志",
      category: "updates", description: "记录文档结构、接口覆盖范围与接入约定的变化。",
      toc: [
        { id: "updates-latest", title: "2026-12-09 · 文档重构", level: 2 },
        { id: "updates-20261125", title: "2026-11-25 · 实时 OpenAPI", level: 2 },
        { id: "updates-maintenance", title: "维护约定", level: 2 },
      ],
      searchText: "更新日志 文档重构 独立页面 搜索 数据模型 2026-12-09",
    },
  ];

  const pages = useMemo(
    () => [...staticPages, ...referencePages, ...modelPages],
    [modelPages, referencePages, staticPages]
  );
  const pageMap = useMemo(
    () => Object.fromEntries(pages.map((page) => [page.id, page])),
    [pages]
  );
  const activePage = pageMap[activeId] || pages[0];
  const activeCategory = activePage?.category || "quickstart";

  useEffect(() => {
    if (!pages.length || pageMap[activeId]) return;
    // Dynamic API/model pages only exist after OpenAPI has loaded. Keep a
    // valid deep-link hash until that request completes instead of falling
    // back to the first page and losing the requested section.
    if (!doc) return;
    const saved = pageIdFromHash();
    if (saved && pageMap[saved]) {
      setActiveId(saved);
      return;
    }
    setActiveId(pages[0].id);
  }, [activeId, doc, pageMap, pages]);

  useEffect(() => {
    if (!pendingAnchor) return;
    const timer = window.setTimeout(() => {
      document.getElementById(pendingAnchor)?.scrollIntoView({
        behavior: "smooth", block: "start",
      });
      setPendingAnchor(null);
    }, 120);
    return () => window.clearTimeout(timer);
  }, [activeId, pendingAnchor]);

  const searchEntries = useMemo<SearchEntry[]>(() => {
    const entries: SearchEntry[] = pages.map((page) => ({
      pageId: page.id, title: page.title, group: page.group,
      text: page.searchText, kind: "page",
    }));
    const pageByGroup = Object.fromEntries(referencePages.map((page) => [page.title, page.id]));
    for (const operation of operations) {
      entries.push({
        pageId: pageByGroup[operation.groupLabel] || referencePages[0]?.id || "section-00-01",
        anchor: operation.domId,
        title: `${operation.method} ${operation.path}`,
        group: operation.groupLabel,
        text: [operation.title, operation.summary, operation.description, operation.operationId]
          .filter(Boolean).join(" "),
        kind: "endpoint",
      });
    }
    return entries;
  }, [operations, pages, referencePages]);

  const searchResults = useMemo(() => {
    if (!deferredQuery) {
      return searchEntries
        .filter((entry) => entry.kind === "page" &&
          ["section-00-01", "section-01-02", "section-02-04"].includes(entry.pageId))
        .slice(0, 12);
    }
    return searchEntries
      .map((entry) => {
        const title = entry.title.toLowerCase();
        const group = entry.group.toLowerCase();
        const text = entry.text.toLowerCase();
        const score = title.includes(deferredQuery) ? 120 :
          group.includes(deferredQuery) ? 70 :
            text.includes(deferredQuery) ? 30 : 0;
        return { entry, score };
      })
      .filter((result) => result.score > 0)
      .sort((left, right) =>
        right.score - left.score || left.entry.title.localeCompare(right.entry.title))
      .slice(0, 36)
      .map((result) => result.entry);
  }, [deferredQuery, searchEntries]);

  const copy = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(id);
      window.setTimeout(() => setCopied(null), 1300);
    } catch {
      setCopied(null);
    }
  };

  const openPage = (id: string, anchor = "", replace = false) => {
    if (!pageMap[id] && pages.length) id = pages[0].id;
    setActiveId(id);
    setMenuOpen(false);
    setSearchOpen(false);
    setPendingAnchor(anchor || null);
    const hash = `#${id}${anchor ? `::${anchor}` : ""}`;
    if (replace) window.history.replaceState(null, "", hash);
    else window.history.pushState(null, "", hash);
    if (!anchor) window.setTimeout(() => window.scrollTo({ top: 0, behavior: "smooth" }), 0);
  };

  const openSearch = () => {
    setSearchOpen(true);
    window.setTimeout(() => {
      searchInputRef.current?.focus();
      searchInputRef.current?.select();
    }, 20);
  };

  const toggleTheme = () => {
    const next = !document.documentElement.classList.contains("dark");
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem("portal-theme", next ? "dark" : "light");
    setDark(next);
  };

  const toggleOperation = (id: string) => {
    setExpandedOps((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const categoryPages = pages.filter((page) => page.category === activeCategory);
  const serviceOrigin = origin || "http://<门户地址>";
  const apiBase = `${serviceOrigin}/api`;

  return (
    <div className="portal-api-docs">
      <style jsx global>{`
        .portal-api-docs{--docs-blue:var(--accent-primary);--docs-blue-strong:color-mix(in srgb,var(--accent-primary) 76%,#1242a6);--docs-blue-soft:color-mix(in srgb,var(--accent-primary) 10%,var(--bg-surface));--docs-line:var(--border-color);--docs-muted:var(--text-muted);--docs-surface:var(--bg-surface);--docs-soft:color-mix(in srgb,var(--bg-surface-2) 78%,var(--bg-page));--docs-code:color-mix(in srgb,var(--bg-surface-2) 88%,#eef2f7);margin:-24px;min-height:calc(100vh - 72px);background:var(--bg-page);color:var(--text-primary);font-size:14px;line-height:1.7}
        @media(min-width:1024px){.portal-api-docs{margin:-32px}}
        .docs-announcement{min-height:38px;padding:0 46px;display:flex;align-items:center;justify-content:center;gap:8px;position:relative;color:#fff;background:linear-gradient(90deg,#2563eb,#4f7df3 58%,#7c62e8);font-size:13px;text-align:center}
        .docs-announcement button{border:0;background:transparent;color:#fff;text-decoration:underline;text-underline-offset:3px;font-weight:650}
        .docs-announcement-close{position:absolute;right:15px;top:7px;width:24px;height:24px;padding:0;display:grid;place-items:center;color:#fff;text-decoration:none!important;opacity:.85}
        .docs-navbar{height:60px;position:sticky;top:72px;z-index:90;display:flex;align-items:center;gap:22px;padding:0 26px;border-bottom:1px solid var(--docs-line);background:color-mix(in srgb,var(--docs-surface) 94%,transparent);backdrop-filter:blur(14px)}
        .docs-menu-button{display:none;width:36px;height:36px;padding:0;place-items:center;border:0;border-radius:8px;background:transparent;color:var(--text-primary)}
        .docs-brand{min-width:0;display:flex;align-items:center;gap:10px;color:var(--text-primary);white-space:nowrap}
        .docs-brand-mark{width:31px;height:31px;display:grid;place-items:center;flex:0 0 31px;border-radius:9px;background:linear-gradient(135deg,#1d4ed8,#7c62e8);color:#fff;box-shadow:0 5px 15px -7px rgba(37,99,235,.8);font-size:10px;font-weight:800;letter-spacing:.04em}
        .docs-brand-copy{min-width:0;display:flex;flex-direction:column;line-height:1.25}
        .docs-brand-copy strong{overflow:hidden;font-size:14px;text-overflow:ellipsis}
        .docs-brand-copy small{color:var(--docs-muted);font-size:9px;letter-spacing:.13em}
        .docs-search-trigger{width:min(330px,31vw);height:40px;padding:0 10px 0 13px;display:flex;align-items:center;gap:9px;border:1px solid var(--docs-line);border-radius:8px;background:var(--docs-soft);color:var(--docs-muted);text-align:left}
        .docs-search-trigger span{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .docs-kbd{padding:1px 7px;border:1px solid var(--docs-line);border-bottom-width:2px;border-radius:5px;background:var(--docs-surface);color:var(--docs-muted);font:10px/1.5 ui-monospace,Consolas,monospace}
        .docs-nav-actions{min-width:0;margin-left:auto;display:flex;align-items:center;gap:16px;color:var(--text-secondary);font-size:12px}
        .docs-nav-actions a,.docs-nav-button{min-height:34px;display:inline-flex;align-items:center;gap:5px;border:0;border-radius:6px;background:transparent;color:var(--text-secondary);white-space:nowrap}
        .docs-nav-actions a:hover,.docs-nav-button:hover{color:var(--docs-blue)}
        .docs-icon-button{width:36px;height:36px;padding:0;display:grid;place-items:center;border:0;border-radius:999px;background:transparent;color:var(--text-secondary)}
        .docs-icon-button:hover{background:var(--docs-soft);color:var(--docs-blue)}
        .docs-category-nav{height:44px;position:sticky;top:132px;z-index:80;overflow-x:auto;border-bottom:1px solid var(--docs-line);background:var(--docs-surface)}
        .docs-category-inner{max-width:1536px;height:100%;margin:auto;padding:0 26px;display:flex;align-items:stretch;gap:30px}
        .docs-category-tab{padding:0 3px;display:inline-flex;align-items:center;gap:6px;flex:0 0 auto;border:0;border-bottom:3px solid transparent;background:transparent;color:var(--text-secondary);font-size:13px;font-weight:650;white-space:nowrap}
        .docs-category-tab svg{width:15px;height:15px}
        .docs-category-tab.active{border-bottom-color:var(--docs-blue);color:var(--docs-blue-strong)}
        .docs-category-count{padding:0 6px;border-radius:999px;background:var(--docs-soft);color:var(--docs-muted);font-size:9px;line-height:18px}
        .docs-layout{max-width:1536px;margin:0 auto;padding:0 26px;display:grid;grid-template-columns:244px minmax(0,800px) 206px;gap:42px;align-items:start}
        .docs-sidebar{height:calc(100vh - 177px);position:sticky;top:177px;overflow-y:auto;padding:18px 12px 60px 0;scrollbar-width:thin}
        .docs-side-group{margin:16px 9px 6px;color:var(--text-primary);font-size:12px;font-weight:750;letter-spacing:.01em}
        .docs-side-link{width:100%;padding:7px 10px;display:block;border:0;border-radius:6px;background:transparent;color:var(--text-secondary);font-size:12px;line-height:1.45;text-align:left}
        .docs-side-link:hover{background:var(--docs-soft);color:var(--text-primary)}
        .docs-side-link.active{background:var(--docs-blue-soft);color:var(--docs-blue-strong);font-weight:700}
        .docs-side-meta{margin:5px 9px 14px;padding-top:12px;border-top:1px solid var(--docs-line);color:var(--docs-muted);font:9px/1.7 ui-monospace,Consolas,monospace}
        .docs-main{min-width:0;padding:29px 0 90px}
        .docs-page-kicker{margin-bottom:7px;color:var(--docs-blue);font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase}
        .docs-page-title{margin:0;color:var(--text-primary);font-size:clamp(27px,2.5vw,38px);font-weight:760;line-height:1.28;letter-spacing:-.025em}
        .docs-page-description{margin:10px 0 0;color:var(--text-secondary);font-size:14px}
        .docs-article{margin-top:24px}
        .docs-article h2{margin:36px 0 13px;scroll-margin-top:190px;font-size:21px;line-height:1.4}
        .docs-article h3{margin:28px 0 11px;scroll-margin-top:190px;font-size:17px;line-height:1.4}
        .docs-article p{margin:11px 0;color:var(--text-secondary)}
        .docs-article ul,.docs-article ol{margin:10px 0;padding-left:23px;color:var(--text-secondary)}
        .docs-article li{margin:5px 0}
        .docs-article code{padding:.13em .36em;border-radius:4px;background:var(--docs-code);color:var(--text-primary);font:.9em/1.55 ui-monospace,SFMono-Regular,Consolas,monospace;word-break:break-word}
        .docs-article a{color:var(--docs-blue-strong)}
        .docs-lead-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:18px 0}
        .docs-feature-card{min-width:0;padding:15px;border:1px solid var(--docs-line);border-radius:10px;background:linear-gradient(150deg,var(--docs-surface),var(--docs-soft))}
        .docs-feature-card>svg{width:18px;height:18px;color:var(--docs-blue)}
        .docs-feature-card h3{margin:9px 0 4px;font-size:14px}
        .docs-feature-card p{margin:0;color:var(--docs-muted);font-size:12px}
        .docs-stats{margin:16px 0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:9px}
        .docs-stat{min-width:0;padding:13px 14px;border:1px solid var(--docs-line);border-radius:9px;background:var(--docs-surface)}
        .docs-stat strong{display:block;color:var(--text-primary);font-size:22px;line-height:1.25}
        .docs-stat span{color:var(--docs-muted);font-size:9px;letter-spacing:.11em;text-transform:uppercase}
        .docs-callout{margin:15px 0;padding:11px 14px;display:flex;align-items:flex-start;gap:9px;border:1px solid color-mix(in srgb,var(--docs-blue) 24%,var(--docs-line));border-radius:8px;background:var(--docs-blue-soft);color:var(--text-secondary);font-size:12px}
        .docs-callout svg{width:16px;height:16px;margin-top:1px;flex:0 0 16px;color:var(--docs-blue)}
        .docs-table-wrap{margin:14px 0 20px;overflow-x:auto;border:1px solid var(--docs-line);border-radius:8px}
        .docs-table{width:100%;border-collapse:collapse;font-size:12px}
        .docs-table th,.docs-table td{padding:9px 11px;border-bottom:1px solid var(--docs-line);text-align:left;vertical-align:top}
        .docs-table tr:last-child td{border-bottom:0}
        .docs-table th{background:var(--docs-soft);color:var(--text-secondary);font-weight:700}
        .docs-table td{color:var(--text-secondary)}
        .docs-code{position:relative;margin:12px 0 18px;overflow:hidden;border:1px solid var(--docs-line);border-radius:8px;background:var(--docs-code)}
        .docs-code pre{margin:0;padding:15px 50px 15px 15px;overflow:auto;color:var(--text-primary);font:12px/1.65 ui-monospace,SFMono-Regular,Consolas,monospace;tab-size:2}
        .docs-copy{position:absolute;top:7px;right:7px;width:31px;height:29px;padding:0;display:grid;place-items:center;border:1px solid var(--docs-line);border-radius:5px;background:var(--docs-surface);color:var(--docs-muted)}
        .docs-copy:hover{color:var(--docs-blue)}
        .docs-copy svg{width:14px;height:14px}
        .docs-inline-actions{display:flex;flex-wrap:wrap;gap:8px;margin:15px 0}
        .docs-inline-link{padding:8px 11px;display:inline-flex;align-items:center;gap:6px;border:1px solid var(--docs-line);border-radius:7px;background:var(--docs-surface);color:var(--text-secondary);font-size:12px;font-weight:650}
        .docs-inline-link:hover{border-color:var(--docs-blue);color:var(--docs-blue)}
        .docs-inline-link svg{width:13px;height:13px}
        .docs-steps{margin:16px 0;display:grid;gap:10px}
        .docs-step{display:grid;grid-template-columns:28px minmax(0,1fr);gap:10px;align-items:start}
        .docs-step>span{width:25px;height:25px;display:grid;place-items:center;border:1px solid color-mix(in srgb,var(--docs-blue) 32%,var(--docs-line));border-radius:7px;background:var(--docs-blue-soft);color:var(--docs-blue);font:10px/1 ui-monospace,Consolas,monospace}
        .docs-step strong{display:block;color:var(--text-primary);font-size:13px}
        .docs-step p{margin:1px 0 0;font-size:12px}
        .docs-group-summary{padding:13px 15px;display:flex;align-items:center;justify-content:space-between;gap:16px;border:1px solid var(--docs-line);border-radius:9px;background:var(--docs-soft)}
        .docs-group-summary strong{font-size:14px}
        .docs-group-summary p{margin:2px 0 0;font-size:11px}
        .docs-op-list{margin-top:12px;display:grid;gap:8px}
        .docs-operation{scroll-margin-top:190px;overflow:hidden;border:1px solid var(--docs-line);border-radius:8px;background:var(--docs-surface)}
        .docs-operation-row{width:100%;min-height:45px;padding:8px 11px;display:grid;grid-template-columns:57px minmax(190px,1fr) minmax(100px,.45fr) 18px;align-items:center;gap:10px;border:0;background:transparent;color:var(--text-primary);text-align:left}
        .docs-operation-row:hover{background:var(--docs-soft)}
        .docs-operation-row>svg{width:15px;height:15px;color:var(--docs-muted)}
        .docs-method{padding:3px 5px;border-radius:4px;text-align:center;font:800 9px/1.5 ui-monospace,Consolas,monospace;letter-spacing:.02em}
        .docs-method.get{color:#047857;background:#d1fae5}.docs-method.post{color:#1d4ed8;background:#dbeafe}.docs-method.put{color:#a16207;background:#fef3c7}.docs-method.patch{color:#7c3aed;background:#ede9fe}.docs-method.delete{color:#b91c1c;background:#fee2e2}
        html.dark .docs-method.get{color:#6ee7b7;background:rgba(6,78,59,.75)}html.dark .docs-method.post{color:#93c5fd;background:rgba(30,64,175,.55)}html.dark .docs-method.put{color:#fde68a;background:rgba(113,63,18,.6)}html.dark .docs-method.patch{color:#c4b5fd;background:rgba(76,29,149,.6)}html.dark .docs-method.delete{color:#fca5a5;background:rgba(127,29,29,.6)}
        .docs-op-path{min-width:0;overflow:hidden;color:var(--text-secondary);font:10.5px/1.5 ui-monospace,Consolas,monospace;text-overflow:ellipsis;white-space:nowrap}
        .docs-op-title{min-width:0;overflow:hidden;color:var(--docs-muted);font-size:11px;text-overflow:ellipsis;white-space:nowrap}
        .docs-op-detail{padding:13px;border-top:1px solid var(--docs-line)}
        .docs-chips{margin-bottom:10px;display:flex;flex-wrap:wrap;gap:5px}
        .docs-chip{padding:2px 7px;display:inline-flex;align-items:center;gap:4px;border:1px solid var(--docs-line);border-radius:5px;background:var(--docs-soft);color:var(--docs-muted);font:9px/1.7 ui-monospace,Consolas,monospace}
        .docs-chip.safe{color:var(--accent-success)}.docs-chip.locked{color:var(--docs-blue)}
        .docs-detail-label{margin:13px 0 6px;color:var(--text-primary);font-size:11px;font-weight:700}
        .docs-op-description{margin:0 0 10px;color:var(--text-secondary);font-size:12px}
        .docs-schema-card{overflow:hidden;border:1px solid var(--docs-line);border-radius:9px;background:var(--docs-surface)}
        .docs-schema-meta{padding:12px 14px;display:flex;flex-wrap:wrap;align-items:center;gap:7px;border-bottom:1px solid var(--docs-line);background:var(--docs-soft)}
        .docs-schema-meta code{font-size:12px}.docs-schema-body{padding:1px 14px 14px}
        .docs-model-link{padding:0;border:0;background:transparent;color:var(--docs-blue-strong);font:inherit;text-decoration:underline;text-underline-offset:2px}
        .docs-toc{max-height:calc(100vh - 188px);position:sticky;top:188px;overflow-y:auto;padding:22px 0 40px;font-size:11px}
        .docs-toc-title{margin:0 0 8px;color:var(--docs-muted);font-weight:700}
        .docs-toc a{padding:4px 0 4px 12px;display:block;overflow:hidden;border-left:1px solid var(--docs-line);color:var(--docs-muted);line-height:1.45;text-overflow:ellipsis;white-space:nowrap}
        .docs-toc a[data-level="3"]{padding-left:22px;font-family:ui-monospace,Consolas,monospace;font-size:9.5px}
        .docs-toc a:hover,.docs-toc a.active{border-left-color:var(--docs-blue);color:var(--docs-blue-strong)}
        .docs-error,.docs-loading{margin-top:18px;padding:28px;border:1px solid var(--docs-line);border-radius:9px;background:var(--docs-surface);color:var(--text-secondary);text-align:center}
        .docs-error{border-color:color-mix(in srgb,var(--accent-danger) 30%,var(--docs-line));color:var(--accent-danger)}
        .docs-error button{margin-top:10px;padding:6px 10px;border:1px solid currentColor;border-radius:6px;background:transparent;color:inherit}
        .docs-search-modal{position:fixed;inset:0;z-index:200;padding-top:8vh;background:rgba(9,16,38,.48);backdrop-filter:blur(3px)}
        .docs-search-panel{width:min(740px,calc(100vw - 28px));max-height:78vh;margin:auto;overflow:hidden;border:1px solid var(--docs-line);border-radius:12px;background:var(--docs-surface);box-shadow:0 25px 70px -28px rgba(15,23,42,.75)}
        .docs-search-input-row{padding:13px 15px;display:flex;align-items:center;gap:9px;border-bottom:1px solid var(--docs-line);color:var(--docs-muted)}
        .docs-search-input-row>svg{width:18px;height:18px;flex:0 0 18px}
        .docs-search-input-row input{min-width:0;flex:1;border:0;outline:0;background:transparent;color:var(--text-primary);font-size:16px}
        .docs-search-results{max-height:calc(78vh - 64px);padding:7px;overflow-y:auto}
        .docs-search-result{width:100%;padding:9px 11px;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 12px;border:0;border-radius:7px;background:transparent;color:var(--text-primary);text-align:left}
        .docs-search-result:hover,.docs-search-result:focus{outline:0;background:var(--docs-blue-soft)}
        .docs-search-result strong{overflow:hidden;font-size:12px;text-overflow:ellipsis;white-space:nowrap}
        .docs-search-result span{color:var(--docs-muted);font-size:9px;white-space:nowrap}
        .docs-search-result small{grid-column:1/-1;overflow:hidden;color:var(--docs-muted);font-size:10px;text-overflow:ellipsis;white-space:nowrap}
        .docs-empty{padding:28px;color:var(--docs-muted);text-align:center}
        .docs-update{padding:14px 0;display:grid;grid-template-columns:92px minmax(0,1fr);gap:14px;border-bottom:1px solid var(--docs-line)}
        .docs-update:last-child{border-bottom:0}.docs-update strong{font-size:13px}.docs-update p{margin:3px 0 0;font-size:12px}
        @media(max-width:1360px){.docs-layout{grid-template-columns:224px minmax(0,1fr);gap:30px}.docs-toc{display:none}}
        @media(max-width:1040px){.docs-nav-actions>a{display:none}.docs-search-trigger{width:min(300px,38vw)}}
        @media(max-width:940px){.docs-navbar{padding:0 16px;gap:12px}.docs-menu-button{display:grid}.docs-brand-copy small{display:none}.docs-nav-actions>a,.docs-nav-actions>.docs-nav-button,.docs-nav-actions>span{display:none}.docs-category-inner{padding:0 16px;gap:20px}.docs-layout{display:block;padding:0 20px}.docs-sidebar{width:292px;height:auto;max-height:calc(100vh - 142px);position:fixed;z-index:130;top:132px;left:0;display:none;padding:14px 12px 30px;border-right:1px solid var(--docs-line);background:var(--docs-surface);box-shadow:20px 0 50px -36px rgba(15,23,42,.75)}.docs-sidebar.open{display:block}.docs-main{padding-top:24px}}
        @media(max-width:720px){.portal-api-docs{margin:-18px}.docs-announcement{padding:5px 38px 5px 12px;font-size:11px}.docs-announcement-close{top:2px}.docs-navbar{height:56px;padding:0 12px;gap:8px}.docs-brand-copy strong{font-size:12px}.docs-brand-mark{width:28px;height:28px;flex-basis:28px}.docs-search-trigger{width:38px;padding:0;justify-content:center}.docs-search-trigger span,.docs-search-trigger .docs-kbd{display:none}.docs-nav-actions{gap:4px}.docs-category-inner{padding:0 12px;gap:16px}.docs-category-tab{font-size:12px}.docs-category-tab svg{display:none}.docs-layout{padding:0 15px}.docs-main{padding-bottom:64px}.docs-page-title{font-size:25px}.docs-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.docs-lead-grid{grid-template-columns:1fr}.docs-operation-row{grid-template-columns:53px minmax(0,1fr) 18px;gap:8px}.docs-op-title{display:none}.docs-group-summary{align-items:flex-start;flex-direction:column;gap:6px}.docs-update{grid-template-columns:1fr;gap:6px}}
      `}</style>

      {announcementOpen ? (
        <div className="docs-announcement">
          <span>
            API 文档已升级：实时收录 {operations.length} 个操作、{modelSchemas.length} 个数据模型，
            并支持 {pages.length} 个独立章节深链。
          </span>
          <button type="button" onClick={() => openPage("section-06-01")}>查看更新日志</button>
          <button type="button" className="docs-announcement-close" aria-label="关闭公告"
            onClick={() => setAnnouncementOpen(false)}><X size={15} /></button>
        </div>
      ) : null}

      <header className="docs-navbar">
        <button type="button" className="docs-menu-button" aria-label="打开文档目录"
          onClick={() => setMenuOpen((value) => !value)}><Menu size={18} /></button>
        <button type="button" className="docs-brand"
          style={{ border: 0, background: "transparent", padding: 0, textAlign: "left" }}
          onClick={() => openPage("section-00-01")}>
          <span className="docs-brand-mark">{brand.group.abbreviation}</span>
          <span className="docs-brand-copy">
            <strong>{brand.portal.apiDocTitle}</strong><small>DEVELOPER REFERENCE</small>
          </span>
        </button>
        <button type="button" className="docs-search-trigger" onClick={openSearch}>
          <Search size={17} /><span>搜索接口、参数或章节</span><kbd className="docs-kbd">Ctrl K</kbd>
        </button>
        <nav className="docs-nav-actions" aria-label="文档资源">
          <a href="/api/docs" target="_blank" rel="noreferrer">Swagger <ExternalLink size={12} /></a>
          <a href="/api/redoc" target="_blank" rel="noreferrer">ReDoc <ExternalLink size={12} /></a>
          <a href="/api/openapi.json" target="_blank" rel="noreferrer">OpenAPI <FileJson size={13} /></a>
          <button type="button" className="docs-icon-button" onClick={toggleTheme}
            aria-label={dark ? "切换到亮色主题" : "切换到暗色主题"}>
            {dark ? <Sun size={17} /> : <Moon size={17} />}
          </button>
        </nav>
      </header>

      <nav className="docs-category-nav" aria-label="文档分类">
        <div className="docs-category-inner">
          {CATEGORIES.map((category) => {
            const Icon = category.icon;
            const count = pages.filter((page) => page.category === category.key).length;
            return (
              <button key={category.key} type="button"
                className={`docs-category-tab ${activeCategory === category.key ? "active" : ""}`}
                onClick={() => {
                  const target = pages.find((page) => page.category === category.key);
                  if (target) openPage(target.id);
                }}>
                <Icon />{category.label}<span className="docs-category-count">{count}</span>
              </button>
            );
          })}
        </div>
      </nav>

      <div className="docs-layout">
        <aside className={`docs-sidebar ${menuOpen ? "open" : ""}`} aria-label="章节目录">
          {categoryPages.map((page, index) => {
            const previous = categoryPages[index - 1];
            const groupCount = categoryPages.filter((item) => item.group === page.group).length;
            return (
              <div key={page.id}>
                {page.group !== previous?.group &&
                (groupCount > 1 || page.title !== page.group) ? (
                  <div className="docs-side-group">{page.group}</div>
                ) : null}
                <button type="button"
                  className={`docs-side-link ${page.id === activePage?.id ? "active" : ""}`}
                  onClick={() => openPage(page.id)}>{page.title}</button>
              </div>
            );
          })}
          <div className="docs-side-meta">
            {doc?.info.version ? `API ${doc.info.version}` : "LIVE OPENAPI"}<br />
            {operations.length} OPERATIONS · {modelSchemas.length} SCHEMAS · {pages.length} PAGES
          </div>
        </aside>

        <main className="docs-main">
          {activePage ? (
            <>
              <div className="docs-page-kicker">{activePage.group}</div>
              <h1 className="docs-page-title">{activePage.title}</h1>
              <p className="docs-page-description">{activePage.description}</p>
              {error ? (
                <div className="docs-error">
                  {error}<br />
                  <button type="button" onClick={loadDocument}>重新读取 OpenAPI</button>
                </div>
              ) : null}
              {loading && !doc ? (
                <div className="docs-loading">
                  <Loader2 className="inline animate-spin" size={17} /> 正在读取运行中的 OpenAPI…
                </div>
              ) : null}
              <article className="docs-article">
                <DocsPageContent
                  page={activePage} doc={doc} operations={operations} groups={groups}
                  referencePages={referencePages} modelSchemas={modelSchemas}
                  apiBase={apiBase} serviceOrigin={serviceOrigin}
                  expandedOps={expandedOps} copied={copied}
                  onToggleOperation={toggleOperation} onCopy={copy} onOpenPage={openPage}
                />
              </article>
            </>
          ) : null}
        </main>

        <aside className="docs-toc" aria-label="本页目录">
          <div className="docs-toc-title">本页目录</div>
          <a href={`#${activePage?.id || "section-00-01"}`} className="active" data-level="2"
            onClick={(event) => {
              event.preventDefault();
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}>{activePage?.title || "文档首页"}</a>
          {activePage?.toc.map((item) => (
            <a key={item.id} href={`#${activePage.id}::${item.id}`} data-level={item.level || 2}
              onClick={(event) => {
                event.preventDefault();
                document.getElementById(item.id)?.scrollIntoView({
                  behavior: "smooth", block: "start",
                });
                window.history.replaceState(null, "", `#${activePage.id}::${item.id}`);
              }}>{item.title}</a>
          ))}
        </aside>
      </div>

      {searchOpen ? (
        <div className="docs-search-modal" role="dialog" aria-modal="true"
          aria-label="搜索 API 文档"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setSearchOpen(false);
          }}>
          <div className="docs-search-panel">
            <div className="docs-search-input-row">
              <Search />
              <input ref={searchInputRef} value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="搜索接口、路径、权限或数据模型…" autoComplete="off" />
              <span className="docs-kbd">Esc</span>
            </div>
            <div className="docs-search-results">
              {searchResults.length ? searchResults.map((entry, index) => (
                <button key={`${entry.kind}-${entry.pageId}-${entry.title}-${index}`}
                  type="button" className="docs-search-result"
                  onClick={() => {
                    openPage(entry.pageId, entry.anchor);
                    setQuery("");
                  }}>
                  <strong>{entry.title}</strong>
                  <span>{entry.kind === "endpoint" ? "接口" : "章节"}</span>
                  <small>{entry.group}{entry.text ? ` · ${entry.text.slice(0, 120)}` : ""}</small>
                </button>
              )) : <div className="docs-empty">没有找到相关内容</div>}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function DocsPageContent({
  page, doc, operations, groups, referencePages, modelSchemas, apiBase,
  serviceOrigin, expandedOps, copied, onToggleOperation, onCopy, onOpenPage,
}: {
  page: DocPage;
  doc: OpenApiDocument | null;
  operations: ApiOperation[];
  groups: ApiGroup[];
  referencePages: DocPage[];
  modelSchemas: Array<{
    name: string;
    schema: JsonRecord;
    family: { key: string; label: string };
    id: string;
  }>;
  apiBase: string;
  serviceOrigin: string;
  expandedOps: Set<string>;
  copied: string | null;
  onToggleOperation: (id: string) => void;
  onCopy: (id: string, text: string) => Promise<void>;
  onOpenPage: (id: string, anchor?: string) => void;
}) {
  if (page.id === "section-00-01") {
    return <HomePage doc={doc} operations={operations}
      modelCount={modelSchemas.length} onOpenPage={onOpenPage} />;
  }
  if (page.id.startsWith("section-01-")) {
    return <QuickStartPage page={page} apiBase={apiBase} serviceOrigin={serviceOrigin}
      copied={copied} onCopy={onCopy} onOpenPage={onOpenPage} />;
  }
  if (page.id.startsWith("section-02-")) {
    return <GuidePage page={page} apiBase={apiBase} copied={copied} onCopy={onCopy} />;
  }
  if (page.id.startsWith("section-03-")) {
    const index = referencePages.findIndex((item) => item.id === page.id);
    const group = groups[index];
    return group ? <ReferencePage group={group} doc={doc} apiBase={apiBase}
      expandedOps={expandedOps} copied={copied} onToggleOperation={onToggleOperation}
      onCopy={onCopy} onOpenPage={onOpenPage} /> : null;
  }
  if (page.id.startsWith("section-04-")) {
    const model = modelSchemas.find((item) => item.id === page.id);
    return model ? <ModelPage model={model} doc={doc} copied={copied}
      onCopy={onCopy} onOpenPage={onOpenPage} /> : null;
  }
  if (page.id === "section-05-01") {
    return <HttpErrorsPage copied={copied} onCopy={onCopy} />;
  }
  if (page.id === "section-05-02") return <RuntimeErrorsPage />;
  if (page.id === "section-06-01") {
    return <UpdatesPage operations={operations.length} modelCount={modelSchemas.length} />;
  }
  return null;
}

function HomePage({
  doc, operations, modelCount, onOpenPage,
}: {
  doc: OpenApiDocument | null;
  operations: ApiOperation[];
  modelCount: number;
  onOpenPage: (id: string, anchor?: string) => void;
}) {
  return (
    <>
      <section id="docs-overview">
        <div className="docs-callout">
          <ShieldCheck />
          <span>本页从运行中的 <code>/api/openapi.json</code> 实时读取契约。接口、参数、请求体和响应模型随部署更新。</span>
        </div>
        <div className="docs-stats">
          <Stat value={Object.keys(doc?.paths || {}).length} label="Paths" />
          <Stat value={operations.length} label="Operations" />
          <Stat value={modelCount} label="Schemas" />
          <Stat value={doc?.info.version || "—"} label="API Version" />
        </div>
        <div className="docs-lead-grid">
          <FeatureCard icon={KeyRound} title="统一身份与租户" page="section-02-02"
            text="RS256/JWKS、数据库会话、refresh 轮换、租户上下文与 SSO。" onOpenPage={onOpenPage} />
          <FeatureCard icon={ShieldCheck} title="细粒度授权" page="section-02-04"
            text="角色继承、功能权限、数据范围和第三方对象 allow / deny。" onOpenPage={onOpenPage} />
          <FeatureCard icon={Server} title="门户资源" page="section-03-17"
            text="应用注册、角色可见范围、虚拟机会话、RDP 连接与审计。" onOpenPage={onOpenPage} />
          <FeatureCard icon={Search} title="智能检索" page="section-02-05"
            text="聚合搜索、DeepSeek 问答、NDJSON 流式和 Tool Calling。" onOpenPage={onOpenPage} />
        </div>
      </section>
      <section id="docs-start">
        <h2>从哪里开始</h2>
        <div className="docs-steps">
          <Step number="01" title="确认入口与健康状态" text="浏览器使用门户同源 /api；外部系统可直连 portal-api。先调用 /api/health。" />
          <Step number="02" title="登录并取得 access token" text="调用登录接口，保存 access token，并允许浏览器携带 HttpOnly refresh Cookie。" />
          <Step number="03" title="读取租户、权限与数据范围" text="先读取 /api/v1/iam/auth/me，可避免盲目调用被权限拒绝的接口。" />
          <Step number="04" title="按业务域调用接口" text="从左侧 API 文档选择分组；每个接口都提供参数、模型、响应和 cURL 示例。" />
        </div>
        <div className="docs-inline-actions">
          <button type="button" className="docs-inline-link"
            onClick={() => onOpenPage("section-01-01")}>开始接入 <ChevronRight /></button>
          <button type="button" className="docs-inline-link"
            onClick={() => onOpenPage("section-03-01")}>浏览全部接口 <Code2 /></button>
        </div>
      </section>
      <section id="docs-resource">
        <h2>机器可读资源</h2>
        <p>页面适合阅读和搜索，OpenAPI JSON 适合生成客户端、做契约测试和接入网关。Swagger UI 适合在线调试，ReDoc 适合按分类快速浏览。</p>
        <div className="docs-inline-actions">
          <a className="docs-inline-link" href="/api/openapi.json" target="_blank" rel="noreferrer">OpenAPI JSON <FileJson /></a>
          <a className="docs-inline-link" href="/api/docs" target="_blank" rel="noreferrer">Swagger UI <ExternalLink /></a>
          <a className="docs-inline-link" href="/api/redoc" target="_blank" rel="noreferrer">ReDoc <ExternalLink /></a>
        </div>
      </section>
    </>
  );
}

function QuickStartPage({
  page, apiBase, serviceOrigin, copied, onCopy, onOpenPage,
}: {
  page: DocPage;
  apiBase: string;
  serviceOrigin: string;
  copied: string | null;
  onCopy: (id: string, text: string) => Promise<void>;
  onOpenPage: (id: string, anchor?: string) => void;
}) {
  if (page.id === "section-01-01") {
    const snippet = `curl '${serviceOrigin}/api/health'\n\ncurl -X POST '${apiBase}/auth/login' \\\n  -H 'Content-Type: application/json' \\\n  -d '{"username":"<USERNAME>","password":"<PASSWORD>"}'`;
    return (
      <>
        <section id="quick-services">
          <h2>服务入口</h2>
          <p>门户前端与 API 默认同源部署，浏览器不需要处理跨域；外部系统也可以按需直接调用 portal-api。</p>
          <div className="docs-table-wrap"><table className="docs-table">
            <thead><tr><th>服务</th><th>地址</th><th>用途</th></tr></thead>
            <tbody>
              <tr><td>门户统一入口</td><td><code>{serviceOrigin}</code></td><td>页面、同源 `/api` 和静态资源</td></tr>
              <tr><td>当前 API 基址</td><td><code>{apiBase}</code></td><td>浏览器内文档生成 cURL 和示例</td></tr>
              <tr><td>API 文档</td><td><code>{serviceOrigin}/system/api-docs</code></td><td>分类导航、搜索、独立章节和模型浏览</td></tr>
              <tr><td>Swagger UI</td><td><code>{serviceOrigin}/api/docs</code></td><td>在线调试和授权</td></tr>
              <tr><td>ReDoc</td><td><code>{serviceOrigin}/api/redoc</code></td><td>按接口分类阅读</td></tr>
              <tr><td>OpenAPI JSON</td><td><code>{serviceOrigin}/api/openapi.json</code></td><td>客户端生成和契约校验</td></tr>
            </tbody>
          </table></div>
        </section>
        <section id="quick-flow">
          <h2>调用流程</h2>
          <div className="docs-steps">
            <Step number="01" title="健康检查" text="确认 API 可达，并检查数据库和依赖状态。" />
            <Step number="02" title="登录" text="取得短期 access token，同时保留 HttpOnly refresh Cookie。" />
            <Step number="03" title="读取上下文" text="确认当前用户、当前租户、成员类型和权限版本。" />
            <Step number="04" title="调用业务接口" text="使用 Bearer token，并根据权限码处理 403 和 422。" />
          </div>
        </section>
        <section id="quick-first-call">
          <h2>第一次调用</h2>
          <CodeBlock id="first-call" text={snippet} copied={copied === "first-call"} onCopy={onCopy} />
          <div className="docs-callout"><LockKeyhole /><span>生产环境必须使用 HTTPS。不要把 refresh Cookie、access token 或管理员密码写入前端日志。</span></div>
          <button type="button" className="docs-inline-link"
            onClick={() => onOpenPage("section-01-02")}>下一步：获取访问令牌 <ChevronRight /></button>
        </section>
      </>
    );
  }

  if (page.id === "section-01-02") {
    const loginSnippet = `curl -X POST '${apiBase}/v1/iam/auth/login' \\\n  -H 'Content-Type: application/json' \\\n  -d '{"username":"<USERNAME>","password":"<PASSWORD>"}'`;
    const authSnippet = `GET ${apiBase}/v1/iam/auth/me\nAuthorization: Bearer <ACCESS_TOKEN>\nCookie: portal_refresh=<HTTP_ONLY_REFRESH_COOKIE>`;
    const refreshSnippet = `curl -X POST '${apiBase}/v1/iam/auth/refresh' \\\n  --cookie 'portal_refresh=<HTTP_ONLY_REFRESH_COOKIE>' \\\n  --cookie-jar cookies.txt`;
    return (
      <>
        <section id="quick-login">
          <h2>登录并获取令牌</h2>
          <p>优先使用 <code>POST /api/v1/iam/auth/login</code>。登录成功后 API 返回 RS256 access token，并通过 HttpOnly Cookie 写入门户会话和 refresh token。</p>
          <CodeBlock id="login" text={loginSnippet} copied={copied === "login"} onCopy={onCopy} />
          <div className="docs-table-wrap"><table className="docs-table">
            <thead><tr><th>字段</th><th>使用方式</th></tr></thead>
            <tbody>
              <tr><td><code>access_token</code></td><td>仅保存在浏览器内存，通过 <code>Authorization: Bearer</code> 发送</td></tr>
              <tr><td><code>expires_in</code></td><td>access token 有效期，默认 30 分钟</td></tr>
              <tr><td><code>portal_refresh</code></td><td>HttpOnly refresh Cookie，默认 7 天并轮换</td></tr>
              <tr><td><code>portal_session</code></td><td>数据库会话标识；注销后服务端立即失效</td></tr>
            </tbody>
          </table></div>
        </section>
        <section id="quick-auth">
          <h2>携带令牌</h2>
          <p>后端同时支持 Bearer access token 和门户会话 Cookie。外部系统推荐明确使用 Bearer。</p>
          <CodeBlock id="auth" text={authSnippet} copied={copied === "auth"} onCopy={onCopy} />
        </section>
        <section id="quick-refresh">
          <h2>刷新与注销</h2>
          <p>刷新接口会轮换 refresh token。每次请求都应从响应或 Cookie Jar 读取新值。</p>
          <CodeBlock id="refresh" text={refreshSnippet} copied={copied === "refresh"} onCopy={onCopy} />
          <p>退出当前会话调用 <code>POST /api/v1/iam/auth/logout</code>；注销全部设备调用 <code>POST /api/v1/iam/auth/logout-all</code>。</p>
        </section>
      </>
    );
  }

  if (page.id === "section-01-03") {
    const meSnippet = `curl '${apiBase}/v1/iam/auth/me' \\\n  -H 'Authorization: Bearer <ACCESS_TOKEN>'`;
    const appsSnippet = `curl '${apiBase}/apps' \\\n  -H 'Authorization: Bearer <ACCESS_TOKEN>'`;
    const searchSnippet = `curl -X POST '${apiBase}/search/agent' \\\n  -H 'Authorization: Bearer <ACCESS_TOKEN>' \\\n  -H 'Content-Type: application/json' \\\n  -d '{"q":"当前有哪些门户应用","history":[]}'`;
    return (
      <>
        <section id="quick-me"><h2>读取当前用户</h2>
          <p>用 <code>/api/v1/iam/auth/me</code> 获取当前用户、租户、成员类型、角色和权限版本。</p>
          <CodeBlock id="me" text={meSnippet} copied={copied === "me"} onCopy={onCopy} />
        </section>
        <section id="quick-apps"><h2>读取应用目录</h2>
          <p>门户应用接口会自动按当前租户、角色可见范围和启停状态过滤结果。</p>
          <CodeBlock id="apps" text={appsSnippet} copied={copied === "apps"} onCopy={onCopy} />
        </section>
        <section id="quick-search"><h2>调用智能搜索</h2>
          <p>智能体会组合门户目录、业务数据源和已配置工具；对耗时调用应设置合理超时。</p>
          <CodeBlock id="search" text={searchSnippet} copied={copied === "search"} onCopy={onCopy} />
        </section>
      </>
    );
  }

  return (
    <>
      <section id="quick-debug"><h2>在线调试</h2>
        <p>Swagger UI 可直接填写 Bearer token 并发起请求；调试写接口时应使用测试租户和测试账号。</p>
        <div className="docs-inline-actions">
          <a className="docs-inline-link" href="/api/docs" target="_blank" rel="noreferrer">打开 Swagger <ExternalLink /></a>
          <a className="docs-inline-link" href="/api/redoc" target="_blank" rel="noreferrer">打开 ReDoc <ExternalLink /></a>
        </div>
      </section>
      <section id="quick-openapi"><h2>OpenAPI 契约</h2>
        <p>以下命令可用于检查契约能否生成并统计操作数量：</p>
        <CodeBlock id="openapi-check"
          text={`curl '${serviceOrigin}/api/openapi.json' -o openapi.json\n\npython -c "import json; d=json.load(open('openapi.json')); print(len(d['paths']))"`}
          copied={copied === "openapi-check"} onCopy={onCopy} />
      </section>
      <section id="quick-mistakes"><h2>接入常见误区</h2>
        <ul>
          <li>不要在浏览器持久化 access token；页面刷新通过 refresh Cookie 恢复。</li>
          <li>不要把“能看到菜单”等同于“能调用接口”，后端仍会校验权限码和租户。</li>
          <li>不要在外部系统直接复用门户 Cookie；外部应用应走 SSO code 换取 JWT。</li>
          <li>不要用通配 CORS 搭配 credentials，生产使用明确来源白名单。</li>
          <li>不要把 <code>request id</code> 省略在故障报告中，它是服务端日志关联的重要线索。</li>
        </ul>
      </section>
    </>
  );
}

function GuidePage({
  page, apiBase, copied, onCopy,
}: {
  page: DocPage;
  apiBase: string;
  copied: string | null;
  onCopy: (id: string, text: string) => Promise<void>;
}) {
  if (page.id === "section-02-01") {
    return (
      <>
        <section id="guide-architecture"><h2>请求链路</h2>
          <CodeBlock id="architecture"
            text={`局域网浏览器\n  → Windows Nginx / 门户入口\n  → portal-web\n  → /api 反向代理\n  → portal-api / FastAPI\n  → PostgreSQL / Redis / DeepSeek / 飞书 / 业务数据源`}
            copied={copied === "architecture"} onCopy={onCopy} />
          <p>门户页面统一使用同源 <code>/api</code>。外部应用可直连 API，按实际 Nginx 和防火墙配置选择入口。</p>
        </section>
        <section id="guide-routing"><h2>路径约定</h2>
          <div className="docs-table-wrap"><table className="docs-table">
            <thead><tr><th>前缀</th><th>含义</th><th>建议</th></tr></thead>
            <tbody>
              <tr><td><code>/api/v1/iam</code></td><td>新 IAM 主接口</td><td>新系统优先接入</td></tr>
              <tr><td><code>/api/auth</code></td><td>门户兼容认证</td><td>仅门户页面和存量应用</td></tr>
              <tr><td><code>/api/v2/skill-center</code></td><td>技能中心</td><td>按当前用户和数据范围访问</td></tr>
              <tr><td><code>/api/health</code></td><td>健康探针</td><td>负载均衡和监控调用</td></tr>
            </tbody>
          </table></div>
        </section>
        <section id="guide-cors"><h2>同源与 CORS</h2>
          <p>浏览器走门户同源代理时无需额外 CORS。外部网页直连 API 时，须把准确 origin 加入 <code>CORS_ALLOW_ORIGINS</code>，不能使用 credentials + 通配来源。</p>
        </section>
      </>
    );
  }
  if (page.id === "section-02-02") {
    return (
      <>
        <section id="guide-token"><h2>令牌模型</h2>
          <div className="docs-lead-grid">
            <FeatureCardStatic icon={KeyRound} title="Access token" text="RS256、默认 30 分钟；通过 Authorization: Bearer 发送。" />
            <FeatureCardStatic icon={ShieldCheck} title="Refresh token" text="默认 7 天、每次刷新轮换；存入 HttpOnly Cookie。" />
            <FeatureCardStatic icon={Database} title="服务端会话" text="JWT 中的 sid 对应数据库会话；注销后立即失效。" />
            <FeatureCardStatic icon={FileJson} title="JWKS" text="使用 kid 匹配公钥，支持密钥轮换。" />
          </div>
        </section>
        <section id="guide-session"><h2>会话校验</h2>
          <p>每次受保护请求会校验签名、kid、会话状态、当前租户、权限版本和账号状态。修改角色或重置密码后应预期旧会话失效。</p>
        </section>
        <section id="guide-sso"><h2>外部应用 SSO</h2>
          <ol>
            <li>外部应用打开门户登录页，并携带允许的回调地址。</li>
            <li>门户登录成功后签发一次性 sso_code，有效期 60 秒。</li>
            <li>外部应用后端调用 <code>POST /api/auth/sso-exchange</code> 换取 JWT。</li>
            <li>JWT 写入外部应用自己的安全 Cookie 或服务端会话。</li>
          </ol>
          <div className="docs-callout"><LockKeyhole /><span>SSO code 只能使用一次，当前适合单 API 实例；多实例部署须迁移到 Redis 或数据库。</span></div>
        </section>
      </>
    );
  }
  if (page.id === "section-02-03") {
    return (
      <>
        <section id="guide-tenant"><h2>租户边界</h2>
          <p>所有租户资源都应使用“当前用户 + JWT tid + 服务端 active_tenant_id + 成员关系”联合判断。</p>
          <CodeBlock id="tenant-check"
            text={`GET ${apiBase}/v1/iam/auth/me\nGET ${apiBase}/v1/iam/auth/me/tenants`}
            copied={copied === "tenant-check"} onCopy={onCopy} />
        </section>
        <section id="guide-switch"><h2>切换流程</h2>
          <ol>
            <li>确认目标租户出现在 <code>/me/tenants</code>。</li>
            <li>调用 <code>POST /api/v1/iam/auth/switch-tenant</code>。</li>
            <li>使用返回的新 access token 替换内存中的旧 token。</li>
            <li>重新读取用户、权限和应用目录。</li>
          </ol>
        </section>
        <section id="guide-membership"><h2>成员关系</h2>
          <p>访客、员工、供应商和系统账号具有不同成员类型。移除成员关系会使该租户下的会话和资源访问失效。</p>
        </section>
      </>
    );
  }
  if (page.id === "section-02-04") {
    return (
      <>
        <section id="guide-permission"><h2>授权模型</h2>
          <p>当前授权由身份与租户、功能权限、数据权限三层组成。多角色权限取并集；用户 deny 收窄，deny 优先。</p>
          <div className="docs-table-wrap"><table className="docs-table">
            <thead><tr><th>层级</th><th>控制对象</th><th>示例</th></tr></thead>
            <tbody>
              <tr><td>租户</td><td>资源和成员关系</td><td>应用、用户、通知只出现在当前租户</td></tr>
              <tr><td>功能权限</td><td>接口和操作</td><td><code>iam.user.read</code>、<code>portal.app.manage</code></td></tr>
              <tr><td>数据权限</td><td>行范围和业务对象</td><td>self、department、tenant、custom、all</td></tr>
            </tbody>
          </table></div>
        </section>
        <section id="guide-data-scope"><h2>数据范围</h2>
          <CodeBlock id="scope"
            text={`GET ${apiBase}/v1/iam/auth/me/data-scope\nGET ${apiBase}/v1/iam/roles/{role_id}/data-scopes\nGET ${apiBase}/v1/iam/users/{user_id}/data-scopes`}
            copied={copied === "scope"} onCopy={onCopy} />
          <p>门户负责计算并返回数据范围，不代替第三方查询业务库。第三方列表、详情、统计和导出必须自行执行过滤。</p>
        </section>
        <section id="guide-object"><h2>第三方对象权限</h2>
          <p>批量判断权限使用 <code>POST /api/v1/iam/auth/me/object-permissions:batch</code>；显式授权通过对象授权接口维护。</p>
          <div className="docs-callout"><ShieldCheck /><span>精确 resource_code 规则优先于 * 默认规则；未配置的第三方对象默认仅本人可见。</span></div>
        </section>
      </>
    );
  }
  if (page.id === "section-02-05") {
    return (
      <>
        <section id="guide-stream"><h2>NDJSON 流式响应</h2>
          <p><code>POST /api/search/llm/stream</code> 每行返回一个 JSON 事件，应按行解析，不要等待完整响应。</p>
          <CodeBlock id="stream"
            text={`{"type":"intent"}\n{"type":"results"}\n{"type":"delta","text":"..."}\n{"type":"done","answer":"..."}\n{"type":"error","message":"..."}`}
            copied={copied === "stream"} onCopy={onCopy} />
        </section>
        <section id="guide-pagination"><h2>分页与筛选</h2>
          <p>列表接口通常支持 page、page_size、limit 或 q。以每个接口展开后的参数表为准，不要复用其他资源的分页参数。</p>
        </section>
        <section id="guide-audit"><h2>审计与重试</h2>
          <ul>
            <li>写操作会记录操作人、租户、资源和结果，客户端不要重复提交未确认的写请求。</li>
            <li>网络超时后先查询资源状态，再决定是否重试。</li>
            <li>记录响应头和错误体中的 request id，便于关联 portal-api 日志。</li>
          </ul>
        </section>
      </>
    );
  }
  return (
    <>
      <section id="guide-security"><h2>生产安全基线</h2>
        <ul>
          <li>全链路 HTTPS，门户只暴露在内网或 VPN。</li>
          <li>RS256 私钥、JWT_SECRET、数据库密码和第三方密钥不得进入代码库或前端。</li>
          <li>使用最小权限账号和明确 CORS / SSO 来源白名单。</li>
          <li>管理员、成员删除、重置密码和对象授权变更应进入审计。</li>
          <li>生产关闭不必要的调试接口和本地开发登录。</li>
        </ul>
      </section>
      <section id="guide-integration"><h2>第三方接入建议</h2>
        <div className="docs-steps">
          <Step number="01" title="申请权限码" text="按页面、接口和动作拆分权限点，避免只申请一个管理员通配权限。" />
          <Step number="02" title="接入 SSO" text="使用一次性 code 换取 JWT，不共享门户 Cookie。" />
          <Step number="03" title="执行服务端鉴权" text="每次请求校验 JWT，并按 resource_code 判断对象权限。" />
          <Step number="04" title="实现数据过滤" text="列表、详情、统计和导出统一应用数据范围。" />
        </div>
      </section>
      <section id="guide-limits"><h2>已知边界</h2>
        <ul>
          <li>OpenAPI 描述接口结构，不等于当前数据或权限状态。</li>
          <li>外部应用只验 JWT 时会使用令牌内快照，角色变更可能滞后至 token 过期。</li>
          <li>飞书机器人当前使用共享服务账号，公共群不应查询敏感数据。</li>
          <li>上游模型能力、价格和限速以实际供应商为准。</li>
        </ul>
      </section>
    </>
  );
}

function ReferencePage({
  group, doc, apiBase, expandedOps, copied, onToggleOperation, onCopy, onOpenPage,
}: {
  group: ApiGroup;
  doc: OpenApiDocument | null;
  apiBase: string;
  expandedOps: Set<string>;
  copied: string | null;
  onToggleOperation: (id: string) => void;
  onCopy: (id: string, text: string) => Promise<void>;
  onOpenPage: (id: string, anchor?: string) => void;
}) {
  return (
    <>
      <section id={`${group.key}-summary`}>
        <div className="docs-group-summary">
          <div><strong>{group.label}</strong><p>{group.description}</p></div>
          <span className="docs-chip">{group.operations.length} operations</span>
        </div>
        <div className="docs-callout">
          <Code2 /><span>展开接口可查看鉴权要求、参数、请求体字段、响应状态和可直接复制的 cURL 示例。</span>
        </div>
      </section>
      <div className="docs-op-list">
        {group.operations.map((operation) => (
          <OperationCard key={operation.id} operation={operation} doc={doc} apiBase={apiBase}
            open={expandedOps.has(operation.id)} copied={copied === operation.id}
            onToggle={() => onToggleOperation(operation.id)} onCopy={onCopy} onOpenPage={onOpenPage} />
        ))}
      </div>
    </>
  );
}

function OperationCard({
  operation, doc, apiBase, open, copied, onToggle, onCopy, onOpenPage,
}: {
  operation: ApiOperation;
  doc: OpenApiDocument | null;
  apiBase: string;
  open: boolean;
  copied: boolean;
  onToggle: () => void;
  onCopy: (id: string, text: string) => Promise<void>;
  onOpenPage: (id: string, anchor?: string) => void;
}) {
  const bodySchema = requestSchema(operation.requestBody);
  const parameterRows = operation.parameters.map((rawParameter) => {
    const parameter = rawParameter.$ref && doc?.components?.parameters
      ? doc.components.parameters[String(rawParameter.$ref).split("/").at(-1) || ""] || rawParameter
      : rawParameter;
    return parameter;
  });
  const curl = operationCurl(operation, apiBase.replace(/\/api$/, ""), doc);
  return (
    <article id={operation.domId} className="docs-operation">
      <button type="button" className="docs-operation-row" onClick={onToggle} aria-expanded={open}>
        <span className={`docs-method ${operation.method.toLowerCase()}`}>{operation.method}</span>
        <span className="docs-op-path" title={operation.path}>{operation.path}</span>
        <span className="docs-op-title">{operation.title}</span>
        {open ? <ChevronDown /> : <ChevronRight />}
      </button>
      {open ? (
        <div className="docs-op-detail">
          <div className="docs-chips">
            <span className={`docs-chip ${operation.secured ? "locked" : "safe"}`}>
              {operation.secured ? <LockKeyhole size={10} /> : <ShieldCheck size={10} />}
              {operation.secured ? "需要认证" : "公开接口"}
            </span>
            <span className="docs-chip">{operation.groupLabel}</span>
            {operation.operationId ? <span className="docs-chip">{operation.operationId}</span> : null}
          </div>
          {operation.description ? <p className="docs-op-description">{operation.description}</p> : null}
          {parameterRows.length ? (
            <>
              <div className="docs-detail-label">请求参数</div>
              <div className="docs-table-wrap"><table className="docs-table">
                <thead><tr><th>名称</th><th>位置</th><th>类型</th><th>必填</th><th>说明</th></tr></thead>
                <tbody>{parameterRows.map((parameter, index) => (
                  <tr key={`${parameter.name}-${parameter.in}-${index}`}>
                    <td><code>{parameter.name || "—"}</code></td>
                    <td>{parameter.in || "—"}</td><td>{typeLabel(parameter.schema)}</td>
                    <td>{parameter.required ? "是" : "否"}</td>
                    <td>{parameter.description || "—"}</td>
                  </tr>
                ))}</tbody>
              </table></div>
            </>
          ) : null}
          {bodySchema ? (
            <>
              <div className="docs-detail-label">请求体</div>
              <SchemaTable schema={bodySchema} doc={doc} onOpenPage={onOpenPage} />
            </>
          ) : null}
          <div className="docs-detail-label">响应状态</div>
          <div className="docs-table-wrap"><table className="docs-table">
            <thead><tr><th>状态</th><th>说明</th><th>响应模型</th></tr></thead>
            <tbody>{Object.entries(operation.responses).map(([status, response]) => (
              <tr key={status}><td><code>{status}</code></td>
                <td>{response.description || "Response"}</td>
                <td>{schemaName(responseSchema(response)) || typeLabel(responseSchema(response))}</td>
              </tr>
            ))}</tbody>
          </table></div>
          <div className="docs-detail-label">cURL 示例</div>
          <CodeBlock id={operation.id} text={curl} copied={copied}
            onCopy={() => onCopy(operation.id, curl)} />
        </div>
      ) : null}
    </article>
  );
}

function SchemaTable({
  schema, doc, onOpenPage,
}: {
  schema: unknown;
  doc: OpenApiDocument | null;
  onOpenPage?: (id: string, anchor?: string) => void;
}) {
  const resolved = resolveSchema(schema, doc);
  const properties = schemaProperties(schema, doc);
  const required = new Set<string>(resolved.required || []);
  const reference = schemaName(schema);
  if (Array.isArray(resolved.enum)) {
    return <div className="docs-chips">{resolved.enum.map((value: unknown) => (
      <span className="docs-chip" key={String(value)}>{String(value)}</span>
    ))}</div>;
  }
  if (!properties.length) {
    return <p><code>{typeLabel(schema)}</code> 暂无对象字段，可由请求示例或响应直接确定结构。</p>;
  }
  return (
    <>
      {reference ? <p>模型：<code>{reference}</code></p> : null}
      <div className="docs-table-wrap"><table className="docs-table">
        <thead><tr><th>字段</th><th>类型</th><th>必填</th><th>说明</th></tr></thead>
        <tbody>{properties.map(([name, property]) => (
          <tr key={name}>
            <td><code>{name}</code></td><td>{typeLabel(property)}</td>
            <td>{required.has(name) ? "是" : "否"}</td>
            <td>{property.description || "—"}{Array.isArray(property.enum)
              ? ` · 可选值：${property.enum.join(" / ")}` : ""}</td>
          </tr>
        ))}</tbody>
      </table></div>
    </>
  );
}

function ModelPage({
  model, doc, copied, onCopy, onOpenPage,
}: {
  model: {
    name: string;
    schema: JsonRecord;
    family: { key: string; label: string };
    id: string;
  };
  doc: OpenApiDocument | null;
  copied: string | null;
  onCopy: (id: string, text: string) => Promise<void>;
  onOpenPage: (id: string, anchor?: string) => void;
}) {
  const raw = JSON.stringify(model.schema, null, 2);
  return (
    <>
      <section id={`${model.id}-fields`}>
        <div className="docs-schema-card">
          <div className="docs-schema-meta">
            <code>{model.name}</code><span className="docs-chip">{typeLabel(model.schema)}</span>
            <span className="docs-chip">{model.family.label}</span>
          </div>
          <div className="docs-schema-body">
            {model.schema.description ? <p>{model.schema.description}</p> : null}
            <SchemaTable schema={model.schema} doc={doc} />
          </div>
        </div>
      </section>
      <section id={`${model.id}-raw`}>
        <h2>原始 Schema</h2>
        <CodeBlock id={`${model.id}-raw-code`} text={raw}
          copied={copied === `${model.id}-raw-code`} onCopy={onCopy} />
      </section>
      <div className="docs-callout"><Database /><span>模型字段来自 OpenAPI components.schemas。若需查看引用此模型的接口，请使用 <strong>Ctrl K</strong> 搜索模型名或字段名。</span></div>
      <button type="button" className="docs-inline-link"
        onClick={() => onOpenPage("section-03-01")}>浏览接口分组 <ChevronRight /></button>
    </>
  );
}

function HttpErrorsPage({
  copied,
  onCopy,
}: {
  copied: string | null;
  onCopy: (id: string, text: string) => Promise<void>;
}) {
  const errors = [
    ["400", "请求无效", "检查必填字段、字段类型、日期格式和幂等参数"],
    ["401", "未认证或凭据失效", "重新登录；refresh 失败时清理本地 token"],
    ["403", "无权限或租户不匹配", "检查权限码、角色继承、数据范围与当前租户"],
    ["404", "资源不存在", "确认 ID 正确且资源属于当前租户"],
    ["409", "状态冲突", "处理重复数据、并发修改或状态机不允许的操作"],
    ["422", "模型校验失败", "按响应 loc / msg 定位具体字段"],
    ["423", "账号或 IP 临时锁定", "等待登录限流窗口结束，不要高频重试"],
    ["428", "必须先修改初始密码", "完成修改密码后重新登录"],
    ["429", "请求过于频繁", "遵守 Retry-After 并退避重试"],
    ["500", "服务内部错误", "携带 request id 检查 portal-api 日志"],
    ["502 / 503 / 504", "网关或上游不可用", "检查 Nginx、portal-api、数据库和外部依赖健康状态"],
  ];
  return (
    <>
      <section id="errors-http"><h2>状态码速查</h2>
        <div className="docs-table-wrap"><table className="docs-table">
          <thead><tr><th>状态</th><th>含义</th><th>排查方向</th></tr></thead>
          <tbody>{errors.map(([code, title, note]) => (
            <tr key={code}><td><span className="docs-chip">{code}</span></td><td>{title}</td><td>{note}</td></tr>
          ))}</tbody>
        </table></div>
      </section>
      <section id="errors-envelope"><h2>错误响应结构</h2>
        <CodeBlock id="error-envelope"
          text={`{\n  "detail": "权限不足",\n  "code": "PERMISSION_DENIED",\n  "request_id": "<REQUEST_ID>"\n}`}
          copied={copied === "error-envelope"} onCopy={onCopy} />
        <p>FastAPI 参数校验错误通常返回 detail 数组；IAM 和业务错误可能返回字符串 detail，同时提供稳定错误码。</p>
      </section>
      <section id="errors-auth"><h2>认证与权限排查</h2>
        <ol>
          <li>确认 Authorization 头前缀是 <code>Bearer </code>，且 token 未过期。</li>
          <li>确认 JWT kid 与服务端 JWKS 匹配。</li>
          <li>确认服务端会话未注销，账号未被禁用或锁定。</li>
          <li>确认 JWT tid 与服务端 active_tenant_id 一致。</li>
          <li>确认权限码、角色继承、数据范围和对象级 deny 规则。</li>
        </ol>
      </section>
    </>
  );
}

function RuntimeErrorsPage() {
  return (
    <>
      <section id="errors-runtime"><h2>运行环境</h2>
        <div className="docs-table-wrap"><table className="docs-table">
          <thead><tr><th>现象</th><th>可能原因</th><th>检查项</th></tr></thead>
          <tbody>
            <tr><td>页面可开但 API 502</td><td>Nginx 代理或 API 容器异常</td><td>容器状态、Nginx upstream、API 端口</td></tr>
            <tr><td>服务启动失败</td><td>数据库迁移未执行</td><td>Alembic head、iam_user 是否存在</td></tr>
            <tr><td>登录被锁定</td><td>Redis 限流或账号失败次数</td><td>Redis 可用性、锁定 TTL、账号状态</td></tr>
            <tr><td>刷新后掉登录</td><td>Cookie 域、SameSite、HTTPS 或 refresh 轮换</td><td>Set-Cookie、浏览器存储、反向代理头</td></tr>
          </tbody>
        </table></div>
      </section>
      <section id="errors-upstream"><h2>外部依赖</h2>
        <ul>
          <li>DeepSeek：检查 API 地址、Key、模型名、超时和上游 429。</li>
          <li>飞书：检查 App ID / Secret、长连接、消息权限和群 ID 白名单。</li>
          <li>知识源：检查健康接口、凭据有效期和数据源网络连通性。</li>
          <li>业务数据：不可用数据源通常会被跳过，应查看 trace 和部分结果标记。</li>
        </ul>
      </section>
      <section id="errors-checklist"><h2>故障排查清单</h2>
        <div className="docs-steps">
          <Step number="01" title="记录 request id" text="保存时间、用户、租户、方法、路径、状态码和响应体。" />
          <Step number="02" title="复现最小请求" text="先用 health、me 和只读接口判断是全局故障还是单个权限问题。" />
          <Step number="03" title="检查服务端日志" text="按 request id 关联 portal-api 日志；不要打印完整 token 和密码。" />
          <Step number="04" title="检查外部依赖" text="确认数据库、Redis、DeepSeek、飞书和业务数据源状态。" />
        </div>
      </section>
    </>
  );
}

function UpdatesPage({ operations, modelCount }: { operations: number; modelCount: number }) {
  return (
    <>
      <section id="updates-latest"><h2>2026-12-09 · 文档重构</h2>
        <div className="docs-update"><span className="docs-chip">2026-12-09</span>
          <div><strong>按参考文档重构为独立章节页</strong>
            <p>新增顶部分类导航、左侧章节目录、右侧页内目录、全局搜索、代码复制、明暗主题和移动端抽屉。接口分组与数据模型都使用可直接访问的 hash 深链。</p>
          </div>
        </div>
        <div className="docs-update"><span className="docs-chip">覆盖</span>
          <div><strong>{operations} 个实时操作 · {modelCount} 个数据模型</strong>
            <p>接口详情包含认证要求、参数、请求体字段、响应状态、模型引用和自动生成 cURL。</p>
          </div>
        </div>
      </section>
      <section id="updates-20261125"><h2>2026-11-25 · 实时 OpenAPI</h2>
        <div className="docs-update"><span className="docs-chip">2026-11-25</span>
          <div><strong>Portal API 浏览文档上线</strong>
            <p>新增实时 OpenAPI 读取、分类导航、接口展开、Swagger / ReDoc 入口和错误码速查。</p>
          </div>
        </div>
      </section>
      <section id="updates-maintenance"><h2>维护约定</h2>
        <ul>
          <li>后端新增或修改路由后，应确认 <code>/api/openapi.json</code> 可以生成。</li>
          <li>接口标题、描述、请求模型和响应模型应尽量在 FastAPI 路由中维护，浏览器文档不重复硬编码契约。</li>
          <li>新增业务域时，在页面分组配置中补充中文名称与说明；未分组接口会自动进入“其他接口”。</li>
          <li>文档验证至少包括：登录、当前用户、一个列表接口、一个写接口和错误码响应。</li>
        </ul>
      </section>
    </>
  );
}

function CodeBlock({
  id, text, copied, onCopy,
}: {
  id: string;
  text: string;
  copied: boolean;
  onCopy: (id: string, text: string) => Promise<void>;
}) {
  return (
    <div className="docs-code">
      <button type="button" className="docs-copy" aria-label="复制代码"
        onClick={() => void onCopy(id, text)}>
        {copied ? <Check /> : <Clipboard />}
      </button>
      <pre><code>{text}</code></pre>
    </div>
  );
}

function Stat({ value, label }: { value: number | string; label: string }) {
  return <div className="docs-stat"><strong>{value || "—"}</strong><span>{label}</span></div>;
}

function FeatureCard({
  icon: Icon, title, text, page, onOpenPage,
}: {
  icon: LucideIcon;
  title: string;
  text: string;
  page: string;
  onOpenPage: (id: string, anchor?: string) => void;
}) {
  return (
    <button type="button" className="docs-feature-card"
      style={{ textAlign: "left", color: "inherit" }} onClick={() => onOpenPage(page)}>
      <Icon /><h3>{title}</h3><p>{text}</p>
    </button>
  );
}

function FeatureCardStatic({
  icon: Icon, title, text,
}: {
  icon: LucideIcon;
  title: string;
  text: string;
}) {
  return <div className="docs-feature-card"><Icon /><h3>{title}</h3><p>{text}</p></div>;
}

function Step({
  number, title, text,
}: {
  number: string;
  title: string;
  text: ReactNode;
}) {
  return (
    <div className="docs-step">
      <span>{number}</span><div><strong>{title}</strong><p>{text}</p></div>
    </div>
  );
}
