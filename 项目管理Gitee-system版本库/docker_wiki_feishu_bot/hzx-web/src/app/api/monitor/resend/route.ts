import { NextResponse } from "next/server";

const API_BASE = process.env.API_BASE_URL || "http://localhost:7501";

export async function POST() {
  try {
    const res = await fetch(`${API_BASE}/api/monitor/resend`, {
      method: "POST",
      signal: AbortSignal.timeout(180000), // 3 minutes timeout
    });
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json({ status: "error", message: "重发请求失败，请检查网络连接" }, { status: 502 });
  }
}
