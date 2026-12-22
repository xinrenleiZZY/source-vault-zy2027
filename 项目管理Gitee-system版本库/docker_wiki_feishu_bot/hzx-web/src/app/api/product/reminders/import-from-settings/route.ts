import { NextResponse } from "next/server";

const API_BASE = process.env.API_BASE_URL || "http://localhost:7501";

export async function POST() {
  try {
    const res = await fetch(`${API_BASE}/api/product/reminders/import-from-settings`, { method: "POST" });
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json({ error: "导入失败" }, { status: 500 });
  }
}
