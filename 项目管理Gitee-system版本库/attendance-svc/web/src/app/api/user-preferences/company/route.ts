import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { NextRequest, NextResponse } from "next/server";
import {
  PORTAL_COOKIE,
  devUser,
  loadPortalUser,
} from "@/lib/portal-auth";

interface PreferenceEntry {
  company_id: string;
  updated_at: string;
}

type PreferenceStore = Record<string, PreferenceEntry>;

function preferenceFile() {
  const configured = process.env.ATTENDANCE_COMPANY_PREFERENCE_FILE?.trim();
  if (configured) return configured;
  const bootFile = process.env.ATTENDANCE_BOOT_CONFIG_FILE?.trim();
  if (bootFile) {
    return path.join(path.dirname(bootFile), "company-preferences.json");
  }
  return path.join(process.cwd(), "data", "company-preferences.json");
}

async function readStore(): Promise<PreferenceStore> {
  try {
    const payload = JSON.parse(await readFile(preferenceFile(), "utf8"));
    return payload && typeof payload === "object" ? payload : {};
  } catch {
    return {};
  }
}

async function writeStore(store: PreferenceStore) {
  const target = preferenceFile();
  await mkdir(path.dirname(target), { recursive: true });
  const temporary = `${target}.${crypto.randomUUID()}.tmp`;
  await writeFile(temporary, JSON.stringify(store, null, 2), "utf8");
  await rename(temporary, target);
}

async function currentUser(request: NextRequest) {
  const token = request.cookies.get(PORTAL_COOKIE)?.value;
  if (!token) return devUser();
  try {
    return await loadPortalUser(token);
  } catch {
    return null;
  }
}

function unauthorized() {
  return NextResponse.json(
    { detail: "未登录或登录已过期" },
    { status: 401 },
  );
}

export async function GET(request: NextRequest) {
  const user = await currentUser(request);
  if (!user) return unauthorized();
  const store = await readStore();
  return NextResponse.json({
    company_id: store[user.uid]?.company_id || null,
  });
}

export async function POST(request: NextRequest) {
  const user = await currentUser(request);
  if (!user) return unauthorized();
  const payload = await request.json().catch(() => null);
  const companyId =
    typeof payload?.company_id === "string" ? payload.company_id.trim() : "";
  if (!companyId) {
    return NextResponse.json({ detail: "请选择要绑定的公司" }, { status: 400 });
  }
  if (
    !user.companyIds.includes("*") &&
    !user.companyIds.includes(companyId)
  ) {
    return NextResponse.json(
      { detail: "当前账号无权绑定该公司" },
      { status: 403 },
    );
  }
  const store = await readStore();
  store[user.uid] = {
    company_id: companyId,
    updated_at: new Date().toISOString(),
  };
  await writeStore(store);
  return NextResponse.json({ company_id: companyId });
}

export async function DELETE(request: NextRequest) {
  const user = await currentUser(request);
  if (!user) return unauthorized();
  const store = await readStore();
  delete store[user.uid];
  await writeStore(store);
  return NextResponse.json({ company_id: null });
}
