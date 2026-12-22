import { NextResponse } from "next/server";

const API_BASE = process.env.API_BASE_URL || "http://localhost:7501";

export async function GET(
  _request: Request,
  { params }: { params: Promise<{ filename: string }> }
) {
  const { filename } = await params;
  try {
    const res = await fetch(`${API_BASE}/api/monitor/log-files/${filename}`);
    if (!res.ok) {
      const text = await res.text();
      return NextResponse.json({ error: text }, { status: res.status });
    }
    const data = await res.json();
    return NextResponse.json(data);
  } catch {
    return NextResponse.json({ content: "获取日志失败\n" });
  }
}
