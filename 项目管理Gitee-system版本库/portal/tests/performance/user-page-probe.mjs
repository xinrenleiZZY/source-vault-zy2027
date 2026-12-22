import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const toolDir = path.join(process.env.TEMP || "", "portal-perf-tools");
const playwrightPath = path.join(toolDir, "node_modules", "playwright", "index.mjs");
const { chromium } = await import(pathToFileURL(playwrightPath).href);
const root = "E:\\2026ZZY\\应用门户系统\\saas_jx_system";
const env = Object.fromEntries(
  fs.readFileSync(path.join(root, ".env"), "utf8")
    .split(/\r?\n/)
    .map((line) => line.match(/^([A-Za-z_][A-Za-z0-9_]*)=(.*)$/))
    .filter(Boolean)
    .map((m) => [m[1], m[2].trim().replace(/^"(.*)"$/, "$1")])
);
const browser = await chromium.launch({
  executablePath: "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  headless: true,
});
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const base = "http://127.0.0.1:6690";
await page.goto(`${base}/login`, { waitUntil: "load" });
await page.getByLabel("用户名").fill(env.BOT_PORTAL_USERNAME);
await page.getByLabel("密码").fill(env.BOT_PORTAL_PASSWORD);
await page.getByRole("button", { name: /登录门户/ }).click();
await page.waitForURL("**/dashboard");
await page.locator("h1").filter({ hasText: /好，/ }).waitFor();
await page.waitForTimeout(1000);

const group = page.getByRole("button", { name: "权限管理", exact: true });
if ((await group.getAttribute("aria-expanded")) !== "true") await group.click();
await page.evaluate(() => performance.clearResourceTimings());
const started = Date.now();
await page.locator('a[href="/permissions/users"]').click();
await page.waitForURL("**/permissions/users");
await page.waitForFunction(() =>
  performance.getEntriesByType("resource").some((entry) => {
    try { return new URL(entry.name).pathname === "/api/users"; }
    catch { return false; }
  })
);
await page.locator("h1").filter({ hasText: "用户管理" }).waitFor();
await page.waitForTimeout(500);
const resources = await page.evaluate(() =>
  performance.getEntriesByType("resource").map((entry) => ({
    path: new URL(entry.name).pathname,
    duration: Math.round(entry.duration * 10) / 10,
  }))
);
console.log(JSON.stringify({
  elapsedMs: Date.now() - started,
  api: resources.filter((item) => item.path.includes("/api/")),
}, null, 2));
await browser.close();
