import type { NextRequest } from "next/server";

export function isUnsafeMethod(method: string) {
  return !["GET", "HEAD", "OPTIONS"].includes(method.toUpperCase());
}

export function isCrossSiteRequest(request: NextRequest) {
  if (!isUnsafeMethod(request.method)) return false;
  if (request.headers.get("sec-fetch-site") === "cross-site") return true;
  const origin = request.headers.get("origin");
  if (!origin) return false;
  try {
    const originHost = new URL(origin).host;
    const trustedHosts = [
      request.nextUrl.host,
      request.headers.get("host"),
      request.headers.get("x-forwarded-host"),
    ].filter(Boolean);
    return !trustedHosts.includes(originHost);
  } catch {
    return true;
  }
}
