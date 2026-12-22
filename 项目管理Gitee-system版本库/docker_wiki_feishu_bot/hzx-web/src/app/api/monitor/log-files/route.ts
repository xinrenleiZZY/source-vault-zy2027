import { NextResponse } from "next/server";

const API_BASE = process.env.API_BASE_URL || "http://localhost:7501";

export async function GET() {
  try {
    const res = await fetch(`${API_BASE}/api/monitor/log-files`);
    const data = await res.json();
    return NextResponse.json(data);
  } catch {
    return NextResponse.json({ files: [], total: 0 });
  }
}
