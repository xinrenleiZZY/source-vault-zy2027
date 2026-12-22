import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const toolDir = path.join(process.env.TEMP || "", "portal-perf-tools");
const playwrightPath = path.join(toolDir, "node_modules", "playwright", "index.mjs");
const { chromium } = await import(pathToFileURL(playwrightPath).href);

const projectRoot = "E:\\2026ZZY\\应用门户系统\\saas_jx_system";
const baseUrl = process.env.PORTAL_PERF_BASE_URL || "http://127.0.0.1:6690";

function readEnv(file) {
  const result = {};
  for (const line of fs.readFileSync(file, "utf8").split(/\r?\n/)) {
    const match = line.match(/^([A-Za-z_][A-Za-z0-9_]*)=(.*)$/);
    if (match) {
      result[match[1]] = match[2].trim().replace(/^"(.*)"$/, "$1");
    }
  }
  return result;
}

const env = readEnv(path.join(projectRoot, ".env"));
const browser = await chromium.launch({
  executablePath: "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  headless: true,
  args: ["--disable-background-networking", "--no-first-run"],
});
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  deviceScaleFactor: 1,
  locale: "zh-CN",
});
const page = await context.newPage();
page.setDefaultTimeout(20_000);

function round(value) {
  return value == null ? null : Math.round(value * 10) / 10;
}

async function waitForRenderedData() {
  await page.locator("h1").first().waitFor({ state: "visible" });
  await page
    .waitForFunction(
      () => {
        const text = document.body.innerText || "";
        const blocked = [
          "正在恢复安全会话",
          "正在核验身份",
          "正在读取权限权证",
          "读取完毕 · 核验通过",
          "正在加载收藏应用…",
          "正在加载收藏虚拟机…",
        ];
        return !blocked.some((item) => text.includes(item)) &&
          !text.includes("正在加载");
      },
      { timeout: 15_000 }
    )
    .catch(() => undefined);
  await page.waitForTimeout(250);
}

async function login() {
  await page.goto(`${baseUrl}/login`, { waitUntil: "load" });
  await page.getByLabel("用户名").fill(env.BOT_PORTAL_USERNAME);
  await page.getByLabel("密码").fill(env.BOT_PORTAL_PASSWORD);
  await page.getByRole("button", { name: /登录门户/ }).click();
  await page.waitForURL("**/dashboard", { timeout: 30_000 });
  await waitForRenderedData();
}

async function ensureGroup(name) {
  const current = page.getByRole("button", { name, exact: true }).first();
  if (await current.count()) {
    const expanded = await current.getAttribute("aria-expanded");
    if (expanded !== "true") await current.click();
  }
}

async function ensureLink(href, groups = []) {
  let link = page.locator(`a[href="${href}"]`).first();
  for (const group of groups) {
    if ((await link.count()) && (await link.isVisible())) return link;
    await ensureGroup(group);
    link = page.locator(`a[href="${href}"]`).first();
  }
  return link;
}

async function dashboard() {
  const link = await ensureLink("/dashboard");
  if ((await link.count()) && (await link.isVisible())) {
    await link.click();
    await page.waitForURL("**/dashboard");
    await waitForRenderedData();
  }
  await page.waitForTimeout(1_200);
}

async function measureLink(label, href, groups = [], expectedApi = []) {
  await dashboard();
  await page.evaluate(() => performance.clearResourceTimings());
  const started = Date.now();
  let error = null;
  try {
    const link = await ensureLink(href, groups);
    if (!(await link.count()) || !(await link.isVisible())) {
      throw new Error(`link not visible: ${href}`);
    }
    await link.click();
    await page.waitForURL((url) => url.pathname === href, { timeout: 20_000 });
    if (expectedApi.length) {
      await page.waitForFunction(
        (paths) =>
          paths.every((path) =>
            performance
              .getEntriesByType("resource")
              .some((entry) => {
                try {
                  return new URL(entry.name).pathname === path;
                } catch {
                  return false;
                }
              })
          ),
        expectedApi,
        { timeout: 20_000 }
      );
    }
    await waitForRenderedData();
  } catch (cause) {
    error = cause instanceof Error ? cause.message : String(cause);
  }
  const elapsed = Date.now() - started;
  const resources = await page.evaluate(() =>
    performance.getEntriesByType("resource").map((entry) => ({
      name: entry.name,
      duration: entry.duration,
      transferSize: entry.transferSize,
      initiatorType: entry.initiatorType,
    }))
  );
  const api = resources.filter((item) => item.name.includes("/api/"));
  const chunks = resources.filter((item) => item.name.includes("/_next/static/"));
  return {
    label,
    route: href,
    finalUrl: page.url(),
    elapsedToRenderedData: round(elapsed),
    title: await page.locator("h1").first().textContent().catch(() => null),
    apiRequests: api.length,
    apiDurationSum: round(api.reduce((sum, item) => sum + item.duration, 0)),
    apiBytes: api.reduce((sum, item) => sum + (item.transferSize || 0), 0),
    apiPaths: [...new Set(api.map((item) => new URL(item.name).pathname))],
    apiSamples: api.map((item) => ({
      path: new URL(item.name).pathname,
      duration: round(item.duration),
      bytes: item.transferSize || 0,
    })),
    chunks: chunks.length,
    chunkBytes: chunks.reduce((sum, item) => sum + (item.transferSize || 0), 0),
    error,
  };
}

await login();

const results = [];
results.push(await measureLink("仪表盘", "/dashboard"));
results.push(
  await measureLink("应用列表", "/app-center/apps", ["应用中心"], [
    "/api/favorites",
  ])
);
results.push(
  await measureLink("虚拟机列表", "/app-center/vms", ["应用中心"], ["/api/vms"])
);
results.push(await measureLink("小汇搜索", "/app-center/search", ["应用中心"]));
results.push(
  await measureLink(
    "租户管理",
    "/organization/tenants",
    ["组织管理"],
    ["/api/v1/iam/tenants"]
  )
);
results.push(
  await measureLink(
    "组织架构",
    "/organization/structure",
    ["组织管理"],
    ["/api/v1/iam/orgs"]
  )
);
results.push(
  await measureLink(
    "待我审批",
    "/approval/pending",
    ["审批中心"],
    ["/api/v1/iam/account-upgrade/options"]
  )
);
results.push(
  await measureLink(
    "审计日志",
    "/system/audit",
    ["系统管理"],
    ["/api/analytics/visitors"]
  )
);
results.push(
  await measureLink("用户管理", "/permissions/users", ["权限管理"], [
    "/api/users",
    "/api/v1/iam/roles",
  ])
);
results.push(
  await measureLink("角色管理", "/permissions/roles", ["权限管理"], [
    "/api/v1/iam/roles",
  ])
);
results.push(
  await measureLink("Skill 仪表盘", "/app-center/skill-center/dashboard", [
    "应用中心",
    "Skill 管理中心",
  ], ["/api/v2/skill-center/dashboard"])
);

await dashboard();
await page.evaluate(() => performance.clearResourceTimings());
const notificationsStarted = Date.now();
let notificationsError = null;
try {
  await page.getByRole("button", { name: /^通知/ }).click();
  await page.getByRole("button", { name: "查看全部" }).click();
  await page.waitForURL((url) => url.pathname === "/notifications");
  await page.waitForFunction(
    () =>
      performance
        .getEntriesByType("resource")
        .some((entry) => {
          try {
            return new URL(entry.name).pathname === "/api/notifications";
          } catch {
            return false;
          }
        }),
    { timeout: 20_000 }
  );
  await waitForRenderedData();
} catch (cause) {
  notificationsError = cause instanceof Error ? cause.message : String(cause);
}
const notificationResources = await page.evaluate(() =>
  performance.getEntriesByType("resource").map((entry) => ({
    name: entry.name,
    duration: entry.duration,
    transferSize: entry.transferSize,
  }))
);
const notificationApi = notificationResources.filter((item) =>
  item.name.includes("/api/")
);
results.push({
  label: "通知中心",
  route: "/notifications",
  finalUrl: page.url(),
  elapsedToRenderedData: round(Date.now() - notificationsStarted),
  title: await page.locator("h1").first().textContent().catch(() => null),
  apiRequests: notificationApi.length,
  apiDurationSum: round(
    notificationApi.reduce((sum, item) => sum + item.duration, 0)
  ),
  apiBytes: notificationApi.reduce(
    (sum, item) => sum + (item.transferSize || 0),
    0
  ),
  apiPaths: [
    ...new Set(notificationApi.map((item) => new URL(item.name).pathname)),
  ],
  apiSamples: notificationApi.map((item) => ({
    path: new URL(item.name).pathname,
    duration: round(item.duration),
    bytes: item.transferSize || 0,
  })),
  chunks: 0,
  chunkBytes: 0,
  error: notificationsError,
});

console.log(JSON.stringify({ environment: { baseUrl }, results }, null, 2));
await browser.close();
