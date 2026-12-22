import { NextResponse } from "next/server";

const API_BASE = process.env.API_BASE_URL || "http://localhost:7501";

export async function PUT(request: Request, { params }: { params: Promise<{ chatId: string }> }) {
  const { chatId } = await params;
  try {
    const body = await request.json();
    const res = await fetch(`${API_BASE}/api/product/group-chats/${chatId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json({ error: "Failed" }, { status: 500 });
  }
}

export async function DELETE(_request: Request, { params }: { params: Promise<{ chatId: string }> }) {
  const { chatId } = await params;
  try {
    const res = await fetch(`${API_BASE}/api/product/group-chats/${chatId}`, { method: "DELETE" });
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json({ error: "Failed" }, { status: 500 });
  }
}
