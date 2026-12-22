import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const toolDir = path.join(process.env.TEMP || "", "portal-perf-tools");
const playwrightPath = path.join(toolDir, "node_modules", "playwright", "index.mjs");
const { chromium } = await import(pathToFileURL(playwrightPath).href);

const root = "E:\\2026ZZY\\应用门户系统\\saas_jx_system";
const env = Object.fromEntries(
  fs
    .readFileSync(path.join(root, ".env"), "utf8")
    .split(/\r?\n/)
    .map((line) => line.match(/^([A-Za-z_][A-Za-z0-9_]*)=(.*)$/))
    .filter(Boolean)
    .map((match) => [
      match[1],
      match[2].trim().replace(/^"(.*)"$/, "$1"),
    ])
);

const browser = await chromium.launch({
  executablePath: "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  headless: true,
  args: ["--disable-background-networking", "--no-first-run"],
});
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  locale: "zh-CN",
});
const page = await context.newPage();
const started = Date.now();
await page.goto("http://127.0.0.1:6690/login", { waitUntil: "load" });
await page.getByLabel("用户名").fill(env.BOT_PORTAL_USERNAME);
await page.getByLabel("密码").fill(env.BOT_PORTAL_PASSWORD);
await page.getByRole("button", { name: /登录门户/ }).click();
await page.waitForURL("**/dashboard", { timeout: 30_000 });
await page
  .locator("h1")
  .filter({ hasText: /好，/ })
  .first()
  .waitFor({ state: "visible" });
const loginToDashboardVisibleMs = Date.now() - started;
await page.waitForTimeout(2_000);

const entries = await page.evaluate(() =>
  performance
    .getEntriesByType("resource")
    .filter((entry) => entry.name.includes("/api/"))
    .map((entry) => ({
      path: new URL(entry.name).pathname,
      start: Math.round(entry.startTime * 10) / 10,
      duration: Math.round(entry.duration * 10) / 10,
      transferSize: entry.transferSize,
    }))
);
const counts = entries.reduce((acc, item) => {
  acc[item.path] = (acc[item.path] || 0) + 1;
  return acc;
}, {});

console.log(
  JSON.stringify(
    {
      loginToDashboardVisibleMs,
      apiRequestCount: entries.length,
      counts,
      entries,
    },
    null,
    2
  )
);
await browser.close();
