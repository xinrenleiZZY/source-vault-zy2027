import { safeInternalPath } from "@/lib/paths";

export const SESSION_COOKIE = "jxspace_session";
export const IDENTITY_COOKIE = "jxspace_identity";
export const STATE_COOKIE = "jxspace_sso_state";
export const SUPPRESSED_COOKIE = "jxspace_sso_suppressed";

export interface PortalClaims {
  iss: string;
  aud: string | string[];
  sub?: string;
  uid?: number | string;
  user_id?: number;
  tid?: number | string;
  display_name?: string;
  avatar_url?: string | null;
  roles?: string[];
  sid?: string;
  pv?: number;
  jti?: string;
  must_change_password?: boolean;
  exp: number;
  iat?: number;
  nbf?: number;
}

export interface SessionUser {
  portalUid: number | string | null;
  username: string;
  displayName: string;
  avatarUrl: string | null;
  roles: string[];
  tenantId: number | string | null;
  tenantCode: string | null;
  exp: number;
}

interface PortalMeResponse {
  id?: number;
  uid?: number | string;
  username?: string;
  display_name?: string | null;
  avatar_url?: string | null;
  roles?: Array<string | { role_code?: string; name?: string }>;
  tenant_id?: number | string | null;
  tenant_code?: string | null;
}

interface SessionEnvelope {
  v: 2;
  user: SessionUser;
}

interface JwkSet {
  keys: Array<JsonWebKey & { kid?: string; alg?: string; use?: string }>;
}

const encoder = new TextEncoder();
const decoder = new TextDecoder();

let jwksCache: { keys: JwkSet["keys"]; expiresAt: number } | null = null;
const portalUserCache = new Map<
  string,
  { user: SessionUser; expiresAt: number }
>();
const PORTAL_USER_CACHE_MS = 30_000;

export function portalConfig() {
  const publicBaseUrl = (
    process.env.PORTAL_PUBLIC_BASE_URL || "http://192.168.40.194:6690"
  ).replace(/\/+$/, "");
  const apiBaseUrl = (
    process.env.PORTAL_API_BASE_URL || "http://192.168.40.194:6681"
  ).replace(/\/+$/, "");

  return {
    publicBaseUrl,
    apiBaseUrl,
    loginUrl: (
      process.env.PORTAL_LOGIN_URL || `${publicBaseUrl}/login`
    ).replace(/\/+$/, ""),
    logoutUrl: (
      process.env.PORTAL_LOGOUT_URL || `${publicBaseUrl}/logout`
    ).replace(/\/+$/, ""),
    jwksUrl:
      process.env.PORTAL_JWKS_URL ||
      `${apiBaseUrl}/api/v1/iam/.well-known/jwks.json`,
    issuer: process.env.PORTAL_ISSUER || "portal",
    audience: process.env.PORTAL_AUDIENCE || "portal",
  };
}

export function publicOrigin(request: Request): string {
  const explicit = (
    process.env.JXSPACE_PUBLIC_BASE_URL ||
    process.env.APP_PUBLIC_BASE_URL ||
    ""
  ).trim().replace(/\/+$/, "");
  if (explicit) return explicit;

  const url = new URL(request.url);
  const host =
    request.headers.get("x-forwarded-host") ||
    request.headers.get("host") ||
    url.host;
  const protocol =
    request.headers.get("x-forwarded-proto")?.split(",")[0]?.trim() ||
    url.protocol.replace(/:$/, "");
  return `${protocol}://${host}`;
}

export function requestUsesHttps(request: Request): boolean {
  return (
    request.headers.get("x-forwarded-proto")?.split(",")[0]?.trim() === "https" ||
    new URL(request.url).protocol === "https:"
  );
}

export function cookieSecure(request: Request): boolean {
  if (process.env.APP_COOKIE_SECURE === "true") return true;
  if (process.env.APP_COOKIE_SECURE === "false") return false;
  return requestUsesHttps(request);
}

export function callbackUrl(request: Request): string {
  return (
    process.env.JXSPACE_SSO_CALLBACK_URL?.trim() ||
    process.env.SSO_CALLBACK_URL?.trim() ||
    `${publicOrigin(request)}/api/auth/sso/callback`
  );
}

export function redirectPathFromRequest(request: Request): string {
  const url = new URL(request.url);
  return safeInternalPath(
    url.searchParams.get("path") || url.searchParams.get("next"),
  );
}

export function buildPortalLoginUrl(callback: URL): string {
  const portalLogin = new URL(portalConfig().loginUrl);
  portalLogin.searchParams.set("redirect", callback.toString());
  return portalLogin.toString();
}

export async function fetchPortalMe(token: string): Promise<SessionUser & {
  portalUid: number | string | null;
}> {
  const response = await fetch(`${portalConfig().apiBaseUrl}/api/v1/iam/auth/me`, {
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    signal: AbortSignal.timeout(8000),
  });
  if (!response.ok) {
    throw new Error(`门户用户信息校验失败: ${response.status}`);
  }
  const me = (await response.json()) as PortalMeResponse;
  const roles = (me.roles || []).map((role) =>
    typeof role === "string" ? role : role.role_code || role.name || "",
  ).filter(Boolean);

  return {
    portalUid: me.uid ?? me.id ?? null,
    username: me.username || "",
    displayName: me.display_name || me.username || "门户用户",
    avatarUrl: me.avatar_url || null,
    roles,
    tenantId: me.tenant_id ?? null,
    tenantCode: me.tenant_code ?? null,
    exp: 0,
  };
}

export function randomUrlSafe(bytes = 32): string {
  const data = new Uint8Array(bytes);
  crypto.getRandomValues(data);
  return base64UrlEncode(data);
}

export function constantTimeEqual(left: string, right: string): boolean {
  if (!left || !right || left.length !== right.length) return false;
  let result = 0;
  for (let index = 0; index < left.length; index += 1) {
    result |= left.charCodeAt(index) ^ right.charCodeAt(index);
  }
  return result === 0;
}

export async function verifyPortalJwt(token: string): Promise<PortalClaims> {
  const parts = token.split(".");
  if (parts.length !== 3) throw new Error("JWT 格式无效");

  let header: { alg?: string; kid?: string; typ?: string };
  let claims: PortalClaims;
  try {
    header = JSON.parse(decoder.decode(base64UrlDecode(parts[0])));
    claims = JSON.parse(decoder.decode(base64UrlDecode(parts[1])));
  } catch {
    throw new Error("JWT 内容无法解析");
  }

  if (header.alg !== "RS256" || !header.kid) {
    throw new Error("JWT 算法或 kid 无效");
  }

  const config = portalConfig();
  const now = Math.floor(Date.now() / 1000);
  const audience = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
  const requiredClaims: Array<[string, unknown]> = [
    ["sub", claims.sub],
    ["uid", claims.uid],
    ["tid", claims.tid],
    ["sid", claims.sid],
    ["pv", claims.pv],
    ["jti", claims.jti],
    ["iat", claims.iat],
    ["exp", claims.exp],
  ];
  const missing = requiredClaims
    .filter(([, value]) => value === undefined || value === null || value === "")
    .map(([name]) => name);
  if (missing.length) {
    throw new Error(`JWT 缺少必要声明: ${missing.join(", ")}`);
  }
  if (
    claims.iss !== config.issuer ||
    !audience.includes(config.audience) ||
    !Number.isFinite(claims.exp) ||
    claims.exp <= now - 30 ||
    !Number.isFinite(claims.iat) ||
    (claims.iat || 0) > now + 30 ||
    (claims.nbf !== undefined && claims.nbf > now + 30)
  ) {
    throw new Error("JWT 声明无效或已过期");
  }

  let key = await findJwk(header.kid, false);
  if (!key) key = await findJwk(header.kid, true);
  if (!key) throw new Error("JWKS 中找不到匹配公钥");

  const cryptoKey = await crypto.subtle.importKey(
    "jwk",
    key,
    { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" },
    false,
    ["verify"],
  );
  const verified = await crypto.subtle.verify(
    "RSASSA-PKCS1-v1_5",
    cryptoKey,
    base64UrlDecode(parts[2]),
    encoder.encode(`${parts[0]}.${parts[1]}`),
  );
  if (!verified) throw new Error("JWT 签名校验失败");
  return claims;
}

export async function createSessionCookieValue(
  token: string,
  user: SessionUser,
): Promise<string> {
  // 应用·插件统一对已登录用户开放，不再把页级权限列表写入浏览器 Cookie。
  const compactUser: SessionUser = {
    ...user,
  };
  const payload = base64UrlEncode(
    encoder.encode(
      JSON.stringify({ v: 2, user: compactUser } satisfies SessionEnvelope),
    ),
  );
  const signature = await signSessionPayload(payload, token);
  return `${payload}.${signature}`;
}

export async function readSessionCookieValue(
  value: string | undefined,
  options: {
    identityToken?: string;
    verifyIdentityToken?: boolean;
    refreshPortalUser?: boolean;
  } = {},
): Promise<{ token: string; user: SessionUser } | null> {
  if (!value) return null;
  const separator = value.lastIndexOf(".");
  if (separator <= 0) return null;
  const payload = value.slice(0, separator);
  const signature = value.slice(separator + 1);

  let envelope: SessionEnvelope;
  try {
    envelope = JSON.parse(
      decoder.decode(base64UrlDecode(payload)),
    ) as SessionEnvelope;
  } catch {
    return null;
  }
  if (envelope?.v !== 2 || !envelope.user) {
    return null;
  }

  const token = String(options.identityToken || "");
  if (typeof token !== "string" || !token) return null;

  const expected = await signSessionPayload(payload, token);
  if (!constantTimeEqual(signature, expected)) return null;

  const now = Math.floor(Date.now() / 1000);
  if (
    !Number.isFinite(envelope.user.exp) ||
    envelope.user.exp <= now
  ) {
    return null;
  }

  // 登录回调已经完成过完整的门户/JWKS 验签。后续页面导航使用本地签名
  // 会话和过期时间，避免门户短暂不可用导致每次点击链接都被误判为未登录。
  if (options.verifyIdentityToken) {
    try {
      const claims = await verifyPortalJwt(token);
      if (!claims.exp || claims.exp !== envelope.user.exp) return null;
      if (options.refreshPortalUser) {
        const effectiveUser = await effectivePortalUser(
          token,
          envelope.user,
        );
        if (!effectiveUser) return null;
        return { token, user: effectiveUser };
      }
    } catch {
      return null;
    }
  }

  return { token, user: envelope.user };
}

async function effectivePortalUser(
  token: string,
  identity: SessionUser,
): Promise<SessionUser | null> {
  const now = Date.now();
  const cached = portalUserCache.get(token);
  if (cached && cached.expiresAt > now) return cached.user;

  try {
    const profile = await fetchPortalMe(token);
    const user: SessionUser = {
      ...profile,
      exp: identity.exp,
    };
    if (portalUserCache.size >= 200) {
      const oldest = portalUserCache.keys().next().value;
      if (oldest) portalUserCache.delete(oldest);
    }
    portalUserCache.set(token, {
      user,
      expiresAt: now + PORTAL_USER_CACHE_MS,
    });
    return user;
  } catch (error) {
    const message = error instanceof Error ? error.message : "";
    if (message.includes(": 401") || message.includes(": 403")) {
      portalUserCache.delete(token);
      return null;
    }
    // 门户短暂不可用时允许继续使用最近一次有效权限，缓存过期后也必须重新验证。
    return cached?.user || null;
  }
}

function appCookieHeader(
  name: string,
  value: string,
  maxAge: number,
  secure: boolean,
): string {
  const base = `${name}=${value}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${maxAge}`;
  return secure ? `${base}; Secure` : base;
}

export function buildSessionCookie(
  value: string,
  maxAge: number,
  secure: boolean,
): string {
  return appCookieHeader(SESSION_COOKIE, value, maxAge, secure);
}

export function buildIdentityCookie(
  token: string,
  maxAge: number,
  secure: boolean,
): string {
  return appCookieHeader(IDENTITY_COOKIE, token, maxAge, secure);
}

export function buildStateCookie(
  value: string,
  secure: boolean,
  maxAge = 300,
): string {
  const base = `${STATE_COOKIE}=${value}; Path=/api/auth; HttpOnly; SameSite=Lax; Max-Age=${maxAge}`;
  return secure ? `${base}; Secure` : base;
}

export function clearSessionCookie(secure: boolean): string {
  return appCookieHeader(SESSION_COOKIE, "", 0, secure);
}

export function clearIdentityCookie(secure: boolean): string {
  return appCookieHeader(IDENTITY_COOKIE, "", 0, secure);
}

export function clearStateCookie(secure: boolean): string {
  return buildStateCookie("", secure, 0);
}

export function clearSuppressedCookie(secure: boolean): string {
  const base = `${SUPPRESSED_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0`;
  return secure ? `${base}; Secure` : base;
}

async function findJwk(kid: string, forceRefresh: boolean): Promise<JsonWebKey | null> {
  const now = Date.now();
  const cachedKey =
    jwksCache?.keys.find((item) => item.kid === kid) || null;
  if (!forceRefresh && jwksCache && jwksCache.expiresAt > now) {
    return cachedKey;
  }

  try {
    const response = await fetch(portalConfig().jwksUrl, {
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    if (!response.ok) throw new Error(`JWKS 请求失败: ${response.status}`);
    const data = (await response.json()) as JwkSet;
    if (!Array.isArray(data.keys)) throw new Error("JWKS 格式无效");
    jwksCache = {
      keys: data.keys.filter(
        (item) =>
          item.kty === "RSA" &&
          (!item.alg || item.alg === "RS256") &&
          (!item.use || item.use === "sig"),
      ),
      expiresAt: now + 5 * 60 * 1000,
    };
    return jwksCache.keys.find((item) => item.kid === kid) || null;
  } catch (error) {
    // 门户短暂不可用时继续使用已缓存的同 kid 公钥，避免正常导航掉登录。
    if (cachedKey) return cachedKey;
    throw error;
  }
}

async function signSessionPayload(payload: string, token: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", encoder.encode(token));
  const key = await crypto.subtle.importKey(
    "raw",
    digest,
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const signature = await crypto.subtle.sign(
    "HMAC",
    key,
    encoder.encode(payload),
  );
  return base64UrlEncode(new Uint8Array(signature));
}

function base64UrlEncode(bytes: Uint8Array): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function base64UrlDecode(value: string): Uint8Array<ArrayBuffer> {
  const normalized = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, "=");
  const binary = atob(padded);
  const bytes = new Uint8Array(new ArrayBuffer(binary.length));
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  return bytes;
}
