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
    .map((match) => [match[1], match[2].trim().replace(/^"(.*)"$/, "$1")])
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
await page.waitForTimeout(800);
const group = page.getByRole("button", { name: "系统管理", exact: true });
if ((await group.getAttribute("aria-expanded")) !== "true") await group.click();
await page.evaluate(() => performance.clearResourceTimings());
await page.locator('a[href="/system/settings"]').click();
await page.waitForURL("**/system/settings");
await page.getByRole("heading", { name: "个人设置" }).waitFor().catch(() => undefined);
await page.waitForTimeout(500);
const paths = await page.evaluate(() =>
  performance.getEntriesByType("resource")
    .map((entry) => new URL(entry.name).pathname)
    .filter((value) => value.startsWith("/api/"))
);
console.log(JSON.stringify({ apiPaths: [...new Set(paths)], authMeCount: paths.filter((p) => p === "/api/auth/me").length }, null, 2));
await browser.close();
