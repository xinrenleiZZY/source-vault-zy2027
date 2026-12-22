/**
 * Fetch client with in-memory access tokens, HttpOnly refresh cookies and
 * single-flight refresh/retry.
 */
import {
  ensureAccessToken,
  getToken,
  refreshAccessToken,
  removeToken,
} from "./auth";
import type { ApiError } from "./types";

const _rawBase = process.env.NEXT_PUBLIC_API_BASE_URL;
export const API_BASE_URL: string =
  typeof _rawBase === "string" && _rawBase.trim() !== "" ? _rawBase : "";

export const DEFAULT_TIMEOUT_MS = 15_000;

export class HttpError extends Error {
  status: number;
  body: ApiError | null;
  constructor(status: number, message: string, body: ApiError | null = null) {
    super(message);
    this.name = "HttpError";
    this.status = status;
    this.body = body;
  }
}

async function fetchWithTimeout(
  input: RequestInfo | URL,
  init: RequestInit & { timeout?: number } = {}
): Promise<Response> {
  const { timeout = DEFAULT_TIMEOUT_MS, ...rest } = init;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);
  try {
    return await fetch(input, { ...rest, signal: ctrl.signal });
  } finally {
    clearTimeout(timer);
  }
}

export interface FetchOptions extends RequestInit {
  timeout?: number;
  skipAuth?: boolean;
  skipRedirect?: boolean;
}

async function parseBody(resp: Response): Promise<unknown> {
  const text = await resp.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return { detail: text };
  }
}

export async function apiFetch<T = unknown>(
  path: string,
  options: FetchOptions = {}
): Promise<T> {
  const { timeout, skipAuth, skipRedirect, headers, body, method, ...rest } = options;
  const url = path.startsWith("http") ? path : `${API_BASE_URL}${path}`;

  async function requestWithToken(token: string | null): Promise<Response> {
    const reqHeaders: Record<string, string> = {
      Accept: "application/json",
      ...(body && !(body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {}),
      ...(headers as Record<string, string> | undefined),
    };
    if (token) reqHeaders.Authorization = `Bearer ${token}`;
    return fetchWithTimeout(url, {
      method: method || (body ? "POST" : "GET"),
      headers: reqHeaders,
      body:
        body instanceof FormData || typeof body === "string"
          ? body
          : body
          ? JSON.stringify(body)
          : undefined,
      credentials: "include",
      timeout,
      ...rest,
    });
  }

  let resp: Response;
  try {
    let token: string | null = null;
    if (!skipAuth) {
      token = await ensureAccessToken();
      if (!token) {
        if (!skipRedirect && typeof window !== "undefined") {
          const back = `${window.location.pathname}${window.location.search}`;
          window.location.href = `/login?redirect=${encodeURIComponent(back)}`;
        }
        throw new HttpError(401, "登录已过期，请重新登录");
      }
    }
    resp = await requestWithToken(token);
    if (resp.status === 401 && !skipAuth) {
      const refreshed = await refreshAccessToken(true);
      if (refreshed) resp = await requestWithToken(refreshed);
    }
  } catch (e: unknown) {
    if (e instanceof HttpError) throw e;
    const msg = e instanceof Error ? e.message : String(e);
    if (msg.toLowerCase().includes("abort")) {
      throw new HttpError(0, "请求超时，请检查网络或稍后重试");
    }
    throw new HttpError(0, `网络错误：${msg}`);
  }

  if (resp.status === 401 && !skipRedirect && typeof window !== "undefined") {
    removeToken();
    if (!window.location.pathname.startsWith("/login")) {
      const back = `${window.location.pathname}${window.location.search}`;
      window.location.href = back.startsWith("/")
        ? `/login?redirect=${encodeURIComponent(back)}`
        : "/login";
    }
    throw new HttpError(401, "登录已过期，请重新登录");
  }

  const data = await parseBody(resp);
  if (!resp.ok) {
    const detail =
      (data && typeof data === "object" && "detail" in data
        ? String((data as ApiError).detail)
        : undefined) || `请求失败（HTTP ${resp.status}）`;
    throw new HttpError(resp.status, detail, data as ApiError | null);
  }
  return data as T;
}

export const api = {
  get: <T>(p: string, o?: FetchOptions) => apiFetch<T>(p, { ...o, method: "GET" }),
  post: <T>(p: string, body?: unknown, o?: FetchOptions) =>
    apiFetch<T>(p, { ...o, method: "POST", body: body as BodyInit | undefined | null }),
  put: <T>(p: string, body?: unknown, o?: FetchOptions) =>
    apiFetch<T>(p, { ...o, method: "PUT", body: body as BodyInit | undefined | null }),
  patch: <T>(p: string, body?: unknown, o?: FetchOptions) =>
    apiFetch<T>(p, { ...o, method: "PATCH", body: body as BodyInit | undefined | null }),
  delete: <T>(p: string, o?: FetchOptions) => apiFetch<T>(p, { ...o, method: "DELETE" }),
  upload: <T>(p: string, body: FormData, o?: FetchOptions) =>
    apiFetch<T>(p, { ...o, method: "POST", body }),
};
