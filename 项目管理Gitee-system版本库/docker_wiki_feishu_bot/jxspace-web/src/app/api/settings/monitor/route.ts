import { NextResponse } from "next/server";

const API_BASE = process.env.API_BASE_URL || "http://localhost:7501";

export async function GET() {
  try {
    const res = await fetch(`${API_BASE}/api/settings/monitor`);
    const data = await res.json();
    return NextResponse.json(data);
  } catch {
    return NextResponse.json({
      bot_app_id: "cli_aa63224f03381d0f",
      bot_user_id: "ou_2b85c964e6689224c2c4973d758a8ab7",
      clpm_user_id: "",
      bot_options: [],
    });
  }
}

export async function PUT(request: Request) {
  try {
    const body = await request.json();
    const res = await fetch(`${API_BASE}/api/settings/monitor`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json({ status: "error", message: "保存失败" }, { status: 502 });
  }
}
