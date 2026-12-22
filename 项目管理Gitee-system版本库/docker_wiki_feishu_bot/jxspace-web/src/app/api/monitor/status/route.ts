import { NextResponse } from "next/server";

const API_BASE = process.env.API_BASE_URL || "http://localhost:7501";

export async function GET() {
  try {
    const res = await fetch(`${API_BASE}/api/monitor/status`);
    const data = await res.json();
    return NextResponse.json(data);
  } catch {
    return NextResponse.json({ running: false, stopped: false, last_heartbeat: "" });
  }
}

export async function POST(request: Request) {
  try {
    const { action } = await request.json();
    const res = await fetch(`${API_BASE}/api/monitor/${action}`, { method: "POST" });
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json({ status: "error", message: "网络错误" }, { status: 502 });
  }
}
