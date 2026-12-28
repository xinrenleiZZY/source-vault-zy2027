import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

function apiUrl() {
  return (
    process.env.ATTENDANCE_API_URL || "http://attendance-api:8000"
  ).replace(/\/$/, "");
}

function unavailable() {
  return NextResponse.json(
    { detail: "接口契约暂时不可用，请稍后重试。" },
    {
      status: 503,
      headers: { "Cache-Control": "no-store" },
    },
  );
}

export async function GET() {
  let upstream: Response;
  try {
    upstream = await fetch(`${apiUrl()}/openapi.json`, {
      headers: { accept: "application/json" },
      cache: "no-store",
    });
  } catch {
    return unavailable();
  }

  if (!upstream.ok) return unavailable();

  const body = await upstream.text();
  try {
    JSON.parse(body);
  } catch {
    return unavailable();
  }

  return new NextResponse(body, {
    status: 200,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
