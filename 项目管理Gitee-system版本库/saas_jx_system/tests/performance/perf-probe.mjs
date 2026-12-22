import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const toolDir = path.join(process.env.TEMP || "", "portal-perf-tools");
const playwrightPath = path.join(toolDir, "node_modules", "playwright", "index.mjs");
const { chromium } = await import(pathToFileURL(playwrightPath).href);

const projectRoot =
  "E:\\2026ZZY\\应用门户系统\\saas_jx_system";
const baseUrl = process.env.PORTAL_PERF_BASE_URL || "http://127.0.0.1:6690";

function readEnv(file) {
  const result = {};
  for (const line of fs.readFileSync(file, "utf8").split(/\r?\n/)) {
    const match = line.match(/^([A-Za-z_][A-Za-z0-9_]*)=(.*)$/);
    if (!match) continue;
    result[match[1]] = match[2].trim().replace(/^"(.*)"$/, "$1");
  }
  return result;
}

const env = readEnv(path.join(projectRoot, ".env"));
const username = env.BOT_PORTAL_USERNAME;
const password = env.BOT_PORTAL_PASSWORD;
if (!username || !password) {
  throw new Error("BOT_PORTAL_USERNAME/BOT_PORTAL_PASSWORD not found");
}

const chromePath =
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const browser = await chromium.launch({
  executablePath: chromePath,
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

function percentile(values, p) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.ceil((sorted.length - 1) * p)];
}

function round(value) {
  return value == null ? null : Math.round(value * 10) / 10;
}

async function readBrowserMetrics() {
  return page.evaluate(() => {
    const nav = performance.getEntriesByType("navigation")[0];
    const paints = Object.fromEntries(
      performance
        .getEntriesByType("paint")
        .map((entry) => [entry.name, entry.startTime])
    );
    const lcpEntries = performance.getEntriesByType("largest-contentful-paint");
    const resources = performance.getEntriesByType("resource").map((entry) => ({
      name: entry.name,
      initiatorType: entry.initiatorType,
      startTime: entry.startTime,
      duration: entry.duration,
      transferSize: entry.transferSize,
      encodedBodySize: entry.encodedBodySize,
      decodedBodySize: entry.decodedBodySize,
    }));
    return {
      navigation: nav
        ? {
            ttfb: nav.responseStart,
            domContentLoaded: nav.domContentLoadedEventEnd,
            load: nav.loadEventEnd,
            duration: nav.duration,
          }
        : null,
      paints,
      lcp: lcpEntries.length
        ? lcpEntries[lcpEntries.length - 1].startTime
        : null,
      resources,
    };
  });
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
        ];
        if (blocked.some((item) => text.includes(item))) return false;
        if (/正在加载(?:…|\.\.\.)?$/.test(text)) return false;
        return !text.includes("正在加载收藏应用…") &&
          !text.includes("正在加载收藏虚拟机…");
      },
      { timeout: 15_000 }
    )
    .catch(() => undefined);
  await page.waitForTimeout(250);
}

async function measureNavigation(route) {
  const started = Date.now();
  let response;
  let error = null;
  try {
    response = await page.goto(`${baseUrl}${route}`, {
      waitUntil: "domcontentloaded",
      timeout: 30_000,
    });
    await page.waitForLoadState("load", { timeout: 15_000 }).catch(() => undefined);
    await waitForRenderedData();
  } catch (cause) {
    error = cause instanceof Error ? cause.message : String(cause);
  }
  const elapsed = Date.now() - started;
  const metrics = await readBrowserMetrics();
  const apiEntries = metrics.resources.filter((item) =>
    item.name.includes("/api/")
  );
  const staticEntries = metrics.resources.filter(
    (item) =>
      item.name.includes("/_next/static/") || /\.(?:js|css)(?:\?|$)/.test(item.name)
  );
  return {
    route,
    status: response?.status() ?? null,
    finalUrl: page.url(),
    elapsedToRenderedData: round(elapsed),
    ttfb: round(metrics.navigation?.ttfb),
    fcp: round(metrics.paints["first-contentful-paint"]),
    lcp: round(metrics.lcp),
    domContentLoaded: round(metrics.navigation?.domContentLoaded),
    load: round(metrics.navigation?.load),
    apiRequests: apiEntries.length,
    apiBytes: apiEntries.reduce((sum, item) => sum + (item.transferSize || 0), 0),
    staticRequests: staticEntries.length,
    staticBytes: staticEntries.reduce(
      (sum, item) => sum + (item.transferSize || 0),
      0
    ),
    title: await page.locator("h1").first().textContent().catch(() => null),
    error,
  };
}

const initialLogin = {
  startedAt: new Date().toISOString(),
  browser: "Chrome headless / Playwright",
  viewport: "1440x900",
  baseUrl,
};

const loginPageStarted = Date.now();
await page.goto(`${baseUrl}/login`, {
  waitUntil: "load",
  timeout: 30_000,
});
const loginPageMetrics = await readBrowserMetrics();
initialLogin.loginPage = {
  elapsed: round(Date.now() - loginPageStarted),
  ttfb: round(loginPageMetrics.navigation?.ttfb),
  fcp: round(loginPageMetrics.paints["first-contentful-paint"]),
  lcp: round(loginPageMetrics.lcp),
  load: round(loginPageMetrics.navigation?.load),
};

const loginStarted = Date.now();
await page.getByLabel("用户名").fill(username);
await page.getByLabel("密码").fill(password);
await page.getByRole("button", { name: /登录门户/ }).click();
await page.waitForURL("**/dashboard", { timeout: 30_000 });
await waitForRenderedData();
initialLogin.loginToDashboard = round(Date.now() - loginStarted);
initialLogin.dashboardAfterLogin = await measureNavigation("/dashboard");

const routes = [
  "/dashboard",
  "/app-center/apps",
  "/app-center/vms",
  "/app-center/search",
  "/notifications",
  "/organization/tenants",
  "/organization/structure",
  "/approval-center",
  "/system/audit",
  "/permissions/users",
  "/permissions/roles",
  "/app-center/skill-center/dashboard",
];

const results = [];
for (const route of routes) {
  for (let run = 1; run <= 3; run += 1) {
    results.push({ run, ...(await measureNavigation(route)) });
  }
}

const summary = Object.fromEntries(
  routes.map((route) => {
    const rows = results.filter(
      (item) => item.route === route && !item.error && item.finalUrl.endsWith(route)
    );
    const values = (key) => rows.map((item) => item[key]).filter(Number.isFinite);
    const times = values("elapsedToRenderedData");
    return [
      route,
      {
        validRuns: rows.length,
        renderedP50: round(percentile(times, 0.5)),
        renderedP95: round(percentile(times, 0.95)),
        ttfbP50: round(percentile(values("ttfb"), 0.5)),
        fcpP50: round(percentile(values("fcp"), 0.5)),
        lcpP50: round(percentile(values("lcp"), 0.5)),
        apiRequestsP50: round(percentile(values("apiRequests"), 0.5)),
        apiBytesP50: round(percentile(values("apiBytes"), 0.5)),
        staticRequestsP50: round(percentile(values("staticRequests"), 0.5)),
        staticBytesP50: round(percentile(values("staticBytes"), 0.5)),
        errors: results
          .filter((item) => item.route === route && item.error)
          .map((item) => item.error),
      },
    ];
  })
);

console.log(JSON.stringify({ environment: initialLogin, summary, results }, null, 2));

await browser.close();
