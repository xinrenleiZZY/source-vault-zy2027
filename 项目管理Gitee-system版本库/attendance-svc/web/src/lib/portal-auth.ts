import {
  createPublicKey,
  verify as verifySignature,
  type JsonWebKey,
} from "node:crypto";

export const PORTAL_COOKIE = "attendance_portal_token";
export const PORTAL_STATE_COOKIE = "attendance_sso_state";
export const PORTAL_CLOCK_TOLERANCE_SECONDS = 30;

export class PortalAuthError extends Error {
  constructor(
    message: string,
    public readonly status: 401 | 403 | 428 = 401,
  ) {
    super(message);
    this.name = "PortalAuthError";
  }
}

export function safeAttendancePath(raw: string | null) {
  const path = (raw || "/").trim();
  if (
    !path.startsWith("/") ||
    path.startsWith("//") ||
    path.includes("\\") ||
    /[\u0000-\u001f\u007f]/.test(path)
  ) {
    return "/";
  }
  return path;
}

export interface PortalUser {
  uid: string;
  tenantId: string;
  tenantCode: string;
  username: string;
  displayName: string;
  avatarUrl: string | null;
  roles: string[];
  permissions: string[];
  companyIds: string[];
  dataScope: {
    scopeType: string;
    hasScope: boolean;
    orgIds: number[];
    includeSelf: boolean;
  };
  portalToken?: string;
  tokenExpiresAt?: number;
  sessionId?: string;
  permissionVersion?: number;
  mustChangePassword?: boolean;
  devMode?: boolean;
}

const portalApiUrl = (
  process.env.PORTAL_API_URL || "http://192.168.40.194:6681"
).replace(/\/$/, "");
const portalIamUrl = (
  process.env.PORTAL_IAM_API_URL ||
  process.env.PORTAL_API_URL ||
  "http://192.168.40.194:6681"
).replace(/\/$/, "");
const portalJwksUrl = (
  process.env.PORTAL_JWKS_URL ||
  `${portalIamUrl}/api/v1/iam/.well-known/jwks.json`
).replace(/\/$/, "");
const portalIssuer = process.env.PORTAL_ISSUER || "portal";
const portalAudience = process.env.PORTAL_AUDIENCE || "portal";
const portalPublicBaseUrl = (
  process.env.PORTAL_PUBLIC_BASE_URL || "http://192.168.0.193:7800"
).replace(/\/$/, "");

function normalizePortalAvatarUrl(raw: unknown): string | null {
  if (typeof raw !== "string") return null;
  const value = raw.trim();
  if (!value) return null;
  try {
    const url = new URL(value, `${portalApiUrl}/`);
    if (url.protocol !== "http:" && url.protocol !== "https:") return null;
    return url.toString();
  } catch {
    return null;
  }
}

interface JsonWebKeySet {
  keys?: Array<JsonWebKey & { kid?: string }>;
}

export interface PortalClaims {
  iss: string;
  aud: string | string[];
  sub?: string;
  uid: string | number;
  tid: string | number;
  sid: string;
  pv: number;
  jti: string;
  exp: number;
  iat: number;
  roles?: string[];
  must_change_password?: boolean;
}

let jwksCache: {
  expiresAt: number;
  keys: Array<JsonWebKey & { kid?: string }>;
} | null = null;

function decodeJson<T>(segment: string): T {
  return JSON.parse(Buffer.from(segment, "base64url").toString("utf8")) as T;
}

async function loadJwks(force = false) {
  if (!force && jwksCache && jwksCache.expiresAt > Date.now()) {
    return jwksCache.keys;
  }
  const response = await fetch(portalJwksUrl, {
    cache: "no-store",
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) {
    throw new Error(`门户公钥服务不可用：HTTP ${response.status}`);
  }
  const payload = (await response.json()) as JsonWebKeySet;
  const keys = Array.isArray(payload.keys) ? payload.keys : [];
  if (!keys.length) throw new Error("门户公钥集为空");
  jwksCache = { keys, expiresAt: Date.now() + 5 * 60 * 1000 };
  return keys;
}

export async function verifyPortalToken(
  token: string,
  options: { allowExpired?: boolean } = {},
): Promise<PortalClaims> {
  const parts = token.split(".");
  if (parts.length !== 3) throw new Error("门户 JWT 格式无效");
  const header = decodeJson<{ alg?: string; kid?: string }>(parts[0]);
  if (header.alg !== "RS256") throw new Error("门户 JWT 必须使用 RS256");
  if (!header.kid) throw new Error("门户 JWT 缺少 kid");
  let key = (await loadJwks()).find((item) => item.kid === header.kid);
  if (!key) key = (await loadJwks(true)).find((item) => item.kid === header.kid);
  if (!key) throw new Error("门户 JWKS 中找不到签名公钥");
  const publicKey = createPublicKey({
    key: key as JsonWebKey,
    format: "jwk",
  });
  const valid = verifySignature(
    "RSA-SHA256",
    Buffer.from(`${parts[0]}.${parts[1]}`),
    publicKey,
    Buffer.from(parts[2], "base64url"),
  );
  if (!valid) throw new Error("门户 JWT 签名校验失败");

  const claims = decodeJson<PortalClaims>(parts[1]);
  const audiences = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
  const now = Math.floor(Date.now() / 1000);
  if (claims.iss !== portalIssuer) throw new PortalAuthError("门户 JWT 签发方不匹配");
  if (!audiences.includes(portalAudience)) {
    throw new PortalAuthError("门户 JWT 接收方不匹配");
  }
  const requiredClaims = ["exp", "iat", "iss", "aud", "sub", "uid", "tid", "sid", "pv", "jti"];
  const missing = requiredClaims.filter(
    (name) => (claims as unknown as Record<string, unknown>)[name] === undefined,
  );
  if (missing.length) {
    throw new PortalAuthError(`门户 JWT 缺少必需声明：${missing.join(", ")}`);
  }
  if (
    !options.allowExpired &&
    claims.exp <= now - PORTAL_CLOCK_TOLERANCE_SECONDS
  ) {
    throw new PortalAuthError("门户 JWT 已过期");
  }
  if (claims.iat > now + PORTAL_CLOCK_TOLERANCE_SECONDS) {
    throw new PortalAuthError("门户 JWT 签发时间异常");
  }
  if (!String(claims.sub || "").trim()) {
    throw new PortalAuthError("门户 JWT 缺少用户名");
  }
  if (!claims.uid || !claims.tid || !claims.sid || !claims.jti) {
    throw new PortalAuthError("门户 JWT 身份或会话信息不完整");
  }
  return claims;
}

async function portalJson(
  url: string,
  init: RequestInit = {},
): Promise<Record<string, unknown>> {
  const response = await fetch(url, {
    ...init,
    headers: {
      accept: "application/json",
      ...(init.headers || {}),
    },
    cache: "no-store",
    signal: init.signal || AbortSignal.timeout(10000),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(
      (payload as { detail?: string } | null)?.detail ||
        `门户请求失败：HTTP ${response.status}`,
    );
  }
  return (payload || {}) as Record<string, unknown>;
}

export function devUser(): PortalUser | null {
  if (process.env.NODE_ENV === "production") return null;

  const enabled = (
    process.env.ATTENDANCE_DEV_HEADERS_ENABLED || "false"
  ).toLowerCase();
  if (!["1", "true", "yes", "on"].includes(enabled)) return null;
  return {
    uid: process.env.ATTENDANCE_DEV_UID || "local-hr",
    tenantId: process.env.ATTENDANCE_DEV_TENANT_ID || "1",
    tenantCode: "local",
    username: "local-hr",
    displayName: process.env.ATTENDANCE_DEV_NAME || "本地人事",
    avatarUrl: null,
    roles: ["local-admin"],
    permissions: [process.env.ATTENDANCE_DEV_PERMISSIONS || "*"],
    companyIds: (
      process.env.ATTENDANCE_DEV_COMPANY_IDS || "C_HUANRONG"
    )
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean),
    dataScope: {
      scopeType: "tenant",
      hasScope: true,
      orgIds: [],
      includeSelf: false,
    },
    devMode: true,
  };
}

export async function exchangeCode(code: string): Promise<string> {
  const result = await portalJson(`${portalApiUrl}/api/auth/sso-exchange`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ code }),
  });
  const token = String(result.access_token || "");
  if (!token) throw new Error("门户未返回访问令牌");
  return token;
}

export async function loadPortalUser(
  token: string,
  verifiedClaims?: PortalClaims,
): Promise<PortalUser> {
  let activeToken = token;
  let claims: PortalClaims;
  if (verifiedClaims) {
    claims = verifiedClaims;
  } else {
    const resolved = await resolvePortalToken(token);
    activeToken = resolved.token;
    claims = resolved.claims;
  }
  const mustChangePassword = claims.must_change_password === true;
  if (mustChangePassword) {
    throw new PortalAuthError("必须先修改门户初始密码", 428);
  }
  const [me, permissionPayload, dataScopePayload] = await Promise.all([
    portalJson(`${portalApiUrl}/api/v1/iam/auth/me`, {
      headers: { authorization: `Bearer ${activeToken}` },
    }),
    portalJson(`${portalIamUrl}/api/v1/iam/auth/me/permissions`, {
      headers: { authorization: `Bearer ${activeToken}` },
    }),
    portalJson(
      `${portalIamUrl}/api/v1/iam/auth/me/data-scope?resource_code=${encodeURIComponent(
        "attendance:schedule",
      )}`,
      {
        headers: { authorization: `Bearer ${activeToken}` },
      },
    ),
  ]);
  const permissionItems = Array.isArray(permissionPayload.items)
    ? permissionPayload.items
    : [];
  const permissions = permissionItems.map(String);
  const uid = String(me.uid || "");
  const tenantId = String(me.tenant_id || claims.tid);
  if (!uid || uid !== String(claims.uid) || tenantId !== String(claims.tid)) {
    throw new Error("门户 JWT 与当前用户身份不一致");
  }
  const required = (
    process.env.ATTENDANCE_REQUIRED_PERMISSIONS ||
    "attendance:overview:read"
  )
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
  if (
    !permissions.includes("*") &&
    !required.every((permission) => permissions.includes(permission))
  ) {
    throw new PortalAuthError("当前账号没有人事考勤访问权限", 403);
  }
  const tenantCode = String(me.tenant_code || "");
  const companyIds = resolveCompanyIds(
    tenantId,
    tenantCode,
    permissions,
    dataScopePayload,
  );
  const user: PortalUser = {
    uid,
    tenantId,
    tenantCode,
    username: String(me.username || ""),
    displayName: String(me.display_name || me.username || ""),
    avatarUrl: normalizePortalAvatarUrl(me.avatar_url),
    roles: Array.isArray(me.roles)
      ? me.roles
          .map((role) =>
            typeof role === "string"
              ? role
              : String((role as { role_code?: string }).role_code || ""),
          )
          .filter(Boolean)
      : [],
    permissions,
    companyIds,
    dataScope: {
      scopeType: String(dataScopePayload.scope_type || "none"),
      hasScope: Boolean(dataScopePayload.has_scope),
      orgIds: Array.isArray(dataScopePayload.org_ids)
        ? dataScopePayload.org_ids.map(Number)
        : [],
      includeSelf: Boolean(dataScopePayload.include_self),
    },
    portalToken: activeToken,
    tokenExpiresAt: claims.exp,
    sessionId: claims.sid,
    permissionVersion: Number(claims.pv),
    mustChangePassword,
  };
  registerPortalSession(activeToken, claims);
  return user;
}

const renewalByToken = new Map<string, Promise<string>>();

export async function renewPortalToken(token: string): Promise<string> {
  const existing = renewalByToken.get(token);
  if (existing) return existing;
  const renewal = (async () => {
    const issued = await portalJson(`${portalApiUrl}/api/auth/sso-authorize`, {
      method: "POST",
      headers: {
        authorization: `Bearer ${token}`,
        "content-type": "application/json",
      },
      body: JSON.stringify({
        redirect: `${portalPublicBaseUrl}/api/auth/sso/callback`,
      }),
    });
    const code = String(issued.sso_code || "");
    if (!code) throw new PortalAuthError("门户未返回续期 SSO code");
    const renewed = await exchangeCode(code);
    await verifyPortalToken(renewed);
    return renewed;
  })();
  renewalByToken.set(token, renewal);
  try {
    return await renewal;
  } finally {
    renewalByToken.delete(token);
  }
}

const SESSION_RENEW_BEFORE_MS = Math.max(
  60_000,
  Math.min(
    15 * 60_000,
    (Number(process.env.PORTAL_SESSION_RENEW_BEFORE_SECONDS) || 300) * 1000,
  ),
);
const BACKGROUND_TICK_MS = 10_000;

interface StoredPortalSession {
  token: string;
  claims: PortalClaims;
  renewAt: number;
  retryAt: number;
  failures: number;
}

interface PortalSessionRuntime {
  sessions: Map<string, StoredPortalSession>;
  timer: ReturnType<typeof setInterval> | null;
}

function portalSessionRuntime(): PortalSessionRuntime {
  const host = globalThis as typeof globalThis & {
    __attendancePortalSessionRuntime?: PortalSessionRuntime;
  };
  if (!host.__attendancePortalSessionRuntime) {
    host.__attendancePortalSessionRuntime = {
      sessions: new Map(),
      timer: null,
    };
  }
  return host.__attendancePortalSessionRuntime;
}

function renewAtFor(claims: PortalClaims) {
  return claims.exp * 1000 - SESSION_RENEW_BEFORE_MS;
}

async function refreshStoredPortalSession(
  runtime: PortalSessionRuntime,
  sessionId: string,
) {
  const current = runtime.sessions.get(sessionId);
  if (!current) return null;
  try {
    const renewedToken = await renewPortalToken(current.token);
    const renewedClaims = await verifyPortalToken(renewedToken);
    const replacement: StoredPortalSession = {
      token: renewedToken,
      claims: renewedClaims,
      renewAt: renewAtFor(renewedClaims),
      retryAt: 0,
      failures: 0,
    };
    if (renewedClaims.sid !== sessionId) {
      runtime.sessions.delete(sessionId);
    }
    runtime.sessions.set(renewedClaims.sid, replacement);
    return replacement;
  } catch {
    current.failures += 1;
    current.retryAt = Date.now() + 30_000;
    if (Date.now() > current.claims.exp * 1000 + 120_000) {
      runtime.sessions.delete(sessionId);
    }
    return null;
  }
}

async function renewDuePortalSessions(runtime: PortalSessionRuntime) {
  const now = Date.now();
  const due = [...runtime.sessions.entries()].filter(
    ([, session]) =>
      now >= session.renewAt &&
      now >= session.retryAt,
  );
  await Promise.all(due.map(([sessionId]) => refreshStoredPortalSession(runtime, sessionId)));
}

export function registerPortalSession(token: string, claims: PortalClaims) {
  const runtime = portalSessionRuntime();
  const existing = runtime.sessions.get(claims.sid);
  if (existing && existing.claims.exp > claims.exp) return;
  runtime.sessions.set(claims.sid, {
    token,
    claims,
    renewAt: renewAtFor(claims),
    retryAt: 0,
    failures: 0,
  });
  if (!runtime.timer) {
    runtime.timer = setInterval(() => {
      void renewDuePortalSessions(runtime);
    }, BACKGROUND_TICK_MS);
    runtime.timer.unref?.();
  }
}

export async function resolvePortalToken(token: string): Promise<{
  token: string;
  claims: PortalClaims;
}> {
  const runtime = portalSessionRuntime();
  let claims: PortalClaims;
  try {
    claims = await verifyPortalToken(token);
  } catch (error) {
    let expiredClaims: PortalClaims;
    try {
      expiredClaims = await verifyPortalToken(token, { allowExpired: true });
    } catch {
      throw error;
    }
    const stored = runtime.sessions.get(expiredClaims.sid);
    if (stored) {
      try {
        const storedClaims = await verifyPortalToken(stored.token);
        return { token: stored.token, claims: storedClaims };
      } catch {
        // 后台续期尚未成功或也已过期，回退到重新进入 SSO。
      }
    }
    throw error;
  }

  const stored = runtime.sessions.get(claims.sid);
  if (stored && stored.claims.exp > claims.exp) {
    try {
      const storedClaims = await verifyPortalToken(stored.token);
      registerPortalSession(stored.token, storedClaims);
      return { token: stored.token, claims: storedClaims };
    } catch {
      runtime.sessions.delete(claims.sid);
    }
  }

  registerPortalSession(token, claims);
  const registered = runtime.sessions.get(claims.sid);
  if (registered && Date.now() >= registered.renewAt) {
    void refreshStoredPortalSession(runtime, claims.sid);
  }
  return { token, claims };
}

export async function forgetPortalSession(token: string) {
  try {
    const claims = await verifyPortalToken(token, { allowExpired: true });
    portalSessionRuntime().sessions.delete(claims.sid);
  } catch {
    // 无法解码的会话不会进入后台续期集合。
  }
}

function resolveCompanyIds(
  tenantId: string,
  tenantCode: string,
  permissions: string[],
  dataScope: Record<string, unknown>,
) {
  if (permissions.includes("*")) return ["*"];
  const scopeType = String(dataScope.scope_type || "none");
  if (
    dataScope.has_scope !== true ||
    !["tenant", "all"].includes(scopeType)
  ) {
    return [];
  }
  let mapping: Record<string, string | string[]> = {};
  try {
    const parsed = JSON.parse(
      process.env.PORTAL_COMPANY_SCOPE_MAP || "{}",
    ) as Record<string, string | string[]>;
    mapping = parsed;
  } catch {
    throw new Error("PORTAL_COMPANY_SCOPE_MAP 不是合法 JSON");
  }
  const value =
    mapping[tenantId] ||
    mapping[tenantCode] ||
    mapping["*"] ||
    [];
  return (Array.isArray(value) ? value : [value])
    .map(String)
    .map((item) => item.trim())
    .filter(Boolean);
}

export function portalLoginUrl(callback: string, path: string, state: string) {
  const webUrl = (
    process.env.PORTAL_WEB_URL || "http://192.168.40.194:6690"
  ).replace(/\/$/, "");
  const redirect = `${callback}?path=${encodeURIComponent(
    path,
  )}&state=${encodeURIComponent(state)}`;
  return `${webUrl}/login?redirect=${encodeURIComponent(redirect)}`;
}
