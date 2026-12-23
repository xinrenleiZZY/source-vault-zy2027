import { promises as fs } from "node:fs";
import path from "node:path";
import { NextRequest, NextResponse } from "next/server";
import {
  PORTAL_COOKIE,
  devUser,
  loadPortalUser,
  type PortalUser,
} from "@/lib/portal-auth";
import {
  DEFAULT_BOOT_CONFIG,
  normalizeBootConfig,
  type BootConfig,
} from "@/lib/boot-config";
import { isCrossSiteRequest } from "@/lib/request-security";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const configPath =
  process.env.ATTENDANCE_BOOT_CONFIG_FILE ||
  path.join(process.cwd(), "data", "boot.json");

let writeQueue: Promise<void> = Promise.resolve();

async function currentUser(request: NextRequest): Promise<PortalUser | null> {
  const token = request.cookies.get(PORTAL_COOKIE)?.value;
  if (!token) return devUser();
  try {
    return await loadPortalUser(token);
  } catch {
    return null;
  }
}

function canManage(user: PortalUser) {
  return (
    user.permissions.includes("*") ||
    user.permissions.includes("attendance:settings:manage") ||
    user.roles.some((role) => role.toLowerCase().includes("admin"))
  );
}

async function readConfig(): Promise<BootConfig> {
  try {
    const content = await fs.readFile(configPath, "utf8");
    return normalizeBootConfig(JSON.parse(content));
  } catch {
    return { ...DEFAULT_BOOT_CONFIG };
  }
}

async function writeConfig(next: BootConfig) {
  const run = writeQueue.then(async () => {
    await fs.mkdir(path.dirname(configPath), { recursive: true });
    const temporary = `${configPath}.${process.pid}.tmp`;
    await fs.writeFile(temporary, `${JSON.stringify(next, null, 2)}\n`, "utf8");
    await fs.rename(temporary, configPath);
  });
  writeQueue = run.catch(() => undefined);
  await run;
}

export async function GET(request: NextRequest) {
  const user = await currentUser(request);
  if (!user) {
    return NextResponse.json(
      { detail: "未登录或登录已过期" },
      { status: 401 },
    );
  }
  return NextResponse.json(
    {
      ok: true,
      config: await readConfig(),
      defaults: DEFAULT_BOOT_CONFIG,
      canManage: canManage(user),
    },
    { headers: { "cache-control": "no-store" } },
  );
}

export async function POST(request: NextRequest) {
  if (isCrossSiteRequest(request)) {
    return NextResponse.json(
      { detail: "拒绝跨站写请求" },
      { status: 403 },
    );
  }
  const user = await currentUser(request);
  if (!user) {
    return NextResponse.json(
      { detail: "未登录或登录已过期" },
      { status: 401 },
    );
  }
  if (!canManage(user)) {
    return NextResponse.json(
      { detail: "当前账号没有启动动画配置权限" },
      { status: 403 },
    );
  }
  const payload = await request.json().catch(() => null);
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    return NextResponse.json(
      { detail: "请求体必须是 JSON 对象" },
      { status: 400 },
    );
  }
  const current = await readConfig();
  const config = normalizeBootConfig({ ...current, ...payload });
  await writeConfig(config);
  return NextResponse.json(
    {
      ok: true,
      config,
      defaults: DEFAULT_BOOT_CONFIG,
      canManage: true,
    },
    { headers: { "cache-control": "no-store" } },
  );
}
