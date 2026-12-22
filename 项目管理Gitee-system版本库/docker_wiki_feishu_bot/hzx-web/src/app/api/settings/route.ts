import { NextResponse } from "next/server";

const API_BASE = process.env.API_BASE_URL || "http://localhost:7501";

export async function GET() {
  try {
    const res = await fetch(`${API_BASE}/api/settings`);
    const data = await res.json();
    return NextResponse.json(data);
  } catch {
    return NextResponse.json({ theme: "light", err_report: false, err_email: "" });
  }
}

export async function PUT(request: Request) {
  try {
    const body = await request.json();
    const res = await fetch(`${API_BASE}/api/settings`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json(
      { status: "error", message: "保存失败" },
      { status: 502 }
    );
  }
}
