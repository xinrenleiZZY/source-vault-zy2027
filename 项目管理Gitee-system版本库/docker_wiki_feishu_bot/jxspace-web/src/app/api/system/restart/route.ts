import { NextResponse } from "next/server";

const API_BASE = process.env.API_BASE_URL || "http://localhost:7501";

export async function POST() {
  try {
    const res = await fetch(`${API_BASE}/api/system/restart`, { method: "POST" });
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json(
      { status: "error", message: "重启指令已发送，服务正在重启，请稍候刷新页面" },
      { status: 200 }
    );
  }
}
