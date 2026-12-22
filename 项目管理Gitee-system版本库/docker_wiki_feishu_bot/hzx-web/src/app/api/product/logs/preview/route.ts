import { NextResponse } from "next/server";

const API_BASE = process.env.API_BASE_URL || "http://localhost:7501";

export async function GET() {
  try {
    const res = await fetch(`${API_BASE}/api/product/logs/preview`);
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json({ total: 0, progress_count: {}, records: [] });
  }
}
