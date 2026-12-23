import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import http from "node:http";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const encoder = new TextEncoder();

const keys = await crypto.webcrypto.subtle.generateKey(
  {
    name: "RSASSA-PKCS1-v1_5",
    modulusLength: 2048,
    publicExponent: new Uint8Array([1, 0, 1]),
    hash: "SHA-256",
  },
  true,
  ["sign", "verify"],
);
const publicJwk = await crypto.webcrypto.subtle.exportKey("jwk", keys.publicKey);
const now = Math.floor(Date.now() / 1000);
const token = await signJwt(
  {
    iss: "portal",
    aud: "portal",
    sub: "smoke-user",
    display_name: "联调用户",
    uid: 1001,
    tid: 1,
    roles: ["admin"],
    sid: "auth-smoke-session",
    pv: 1,
    jti: "auth-smoke-token",
    must_change_password: false,
    exp: now + 600,
    iat: now,
  },
  keys.privateKey,
);

const portal = http.createServer((request, response) => {
  response.setHeader("Content-Type", "application/json");
  if (request.url === "/api/auth/sso-exchange" && request.method === "POST") {
    response.end(
      JSON.stringify({
        access_token: token,
        token_type: "bearer",
        user_id: 1,
        username: "smoke-user",
        display_name: "联调用户",
        roles: ["admin"],
      }),
    );
    return;
  }
  if (request.url === "/api/v1/iam/auth/me") {
    assert.equal(request.headers.authorization, `Bearer ${token}`);
    response.end(
      JSON.stringify({
        uid: 1001,
        username: "smoke-user",
        display_name: "联调用户",
        roles: [{ role_code: "admin", name: "管理员" }],
        tenant_id: 1,
        tenant_code: "JXSpace",
      }),
    );
    return;
  }
  if (request.url === "/jwks") {
    response.end(
      JSON.stringify({
        keys: [{ ...publicJwk, kid: "auth-smoke", use: "sig", alg: "RS256" }],
      }),
    );
    return;
  }
  if (request.url === "/api/modules") {
    response.end(
      JSON.stringify({
        modules: [
          {
            id: "purchase-monitor",
            name: "采购群监控",
            department: "采购部",
            backend: "monitor-service",
            status: "ok",
            version: "1.0.0",
            api_version: "v1",
            external: false,
            ui: { mode: "platform" },
            menu: [
              { id: "monitor", label: "群监控面板", path: "/monitor" },
              {
                id: "products",
                label: "产品列表",
                path: "/procurement/products",
              },
              {
                id: "config",
                label: "采购部配置",
                path: "/procurement/config",
              },
            ],
            pages: [
              { id: "monitor", label: "群监控面板", path: "/monitor" },
              {
                id: "products",
                label: "产品列表",
                path: "/procurement/products",
              },
              {
                id: "config",
                label: "采购部配置",
                path: "/procurement/config",
              },
            ],
            health: {},
            error: null,
          },
          {
            id: "product-design-reminder",
            name: "产品部设计跟进提醒",
            department: "产品部",
            backend: "product-service",
            status: "ok",
            version: "1.0.0",
            api_version: "v1",
            external: false,
            ui: { mode: "platform" },
            menu: [{ id: "overview", label: "提醒概览", path: "/product" }],
            pages: [{ id: "overview", label: "提醒概览", path: "/product" }],
            health: {},
            error: null,
          },
        ],
        summary: { total: 2, ok: 2, degraded: 0, down: 0, legacy: 0 },
        checked_at: new Date().toISOString(),
      }),
    );
    return;
  }
  response.statusCode = 404;
  response.end(JSON.stringify({ detail: "not found" }));
});

await listen(portal, 0);
const portalAddress = portal.address();
assert.ok(portalAddress && typeof portalAddress === "object");
const portalBase = `http://127.0.0.1:${portalAddress.port}`;
const webPort = await availablePort();
const webBase = `http://127.0.0.1:${webPort}`;

const nextCli = path.join(root, "node_modules", "next", "dist", "bin", "next");
const web = spawn(process.execPath, [nextCli, "start", "-p", String(webPort)], {
  cwd: root,
  env: {
    ...process.env,
    PORTAL_PUBLIC_BASE_URL: portalBase,
    PORTAL_LOGIN_URL: `${portalBase}/login`,
    PORTAL_LOGOUT_URL: `${portalBase}/logout`,
    PORTAL_API_BASE_URL: portalBase,
    PORTAL_JWKS_URL: `${portalBase}/jwks`,
    JXSPACE_PUBLIC_BASE_URL: webBase,
    JXSPACE_SSO_CALLBACK_URL: `${webBase}/api/auth/sso/callback`,
    API_BASE_URL: portalBase,
    APP_COOKIE_SECURE: "false",
  },
  stdio: "ignore",
});

try {
  await waitForWeb(webBase);

  const anonymousApi = await request(`${webBase}/api/stats`);
  assert.equal(anonymousApi.status, 401);

  const login = await request(`${webBase}/login?next=%2Fdashboard`);
  assert.equal(login.status, 307);
  assert.match(login.headers.get("location") || "", /\/api\/auth\/sso-redirect/);

  const redirect = await request(
    `${webBase}/api/auth/sso-redirect?path=%2Fdashboard`,
  );
  assert.equal(redirect.status, 302);
  assert.match(redirect.headers.get("location") || "", /\/login\?redirect=/);
  const stateCookie = cookiePair(redirect, "jxspace_sso_state");
  assert.ok(stateCookie);
  const state = stateCookie.split("=")[1];

  const callback = await request(
    `${webBase}/api/auth/sso/callback?code=smoke-code&state=${encodeURIComponent(state)}&path=%2Fdashboard`,
    { headers: { Cookie: stateCookie } },
  );
  assert.equal(callback.status, 302);
  assert.equal(callback.headers.get("location"), `${webBase}/dashboard`);
  const sessionCookie = cookiePair(callback, "jxspace_session");
  const identityCookie = cookiePair(callback, "jxspace_identity");
  assert.ok(sessionCookie);
  assert.ok(identityCookie);
  assert.ok(sessionCookie.length < 4096, "session cookie must fit browser limit");
  assert.ok(identityCookie.length < 4096, "identity cookie must fit browser limit");
  const authCookies = `${sessionCookie}; ${identityCookie}`;

  const legacyCookie = legacySessionCookie(token);
  const legacySession = await request(`${webBase}/api/auth/me`, {
    headers: { Cookie: legacyCookie },
  });
  assert.equal(legacySession.status, 401);

  const dashboard = await request(`${webBase}/dashboard`, {
    headers: { Cookie: authCookies },
  });
  assert.equal(dashboard.status, 200);

  const unrestrictedPage = await request(`${webBase}/logs/files`, {
    headers: { Cookie: authCookies },
  });
  assert.equal(unrestrictedPage.status, 200);

  const me = await request(`${webBase}/api/auth/me`, {
    headers: { Cookie: authCookies },
  });
  assert.equal(me.status, 200);
  const meBody = await me.json();
  assert.equal(meBody.user.displayName, "联调用户");
  assert.equal("permissions" in meBody.user, false);

  const allowedApi = await request(`${webBase}/api/stats`, {
    headers: { Cookie: authCookies },
  });
  assert.notEqual(allowedApi.status, 401);

  if (process.argv.includes("--capture")) {
    await captureUi(webBase, authCookies);
  }

  const tampered = `${sessionCookie.slice(0, -1)}${sessionCookie.endsWith("A") ? "B" : "A"}`;
  const tamperedMe = await request(`${webBase}/api/auth/me`, {
    headers: { Cookie: `${tampered}; ${identityCookie}` },
  });
  assert.equal(tamperedMe.status, 401);

  const logout = await request(`${webBase}/api/auth/logout`, {
    method: "POST",
    headers: { Cookie: authCookies },
  });
  assert.equal(logout.status, 200);
  const suppressed = cookiePair(logout, "jxspace_sso_suppressed");
  assert.ok(suppressed);
  const loginAfterLogout = await request(
    `${webBase}/login?next=%2Fdashboard`,
    { headers: { Cookie: suppressed } },
  );
  assert.equal(loginAfterLogout.status, 307);
  assert.match(
    loginAfterLogout.headers.get("location") || "",
    /\/api\/auth\/sso-redirect\?path=%2Fdashboard/,
  );

  const invalidCallback = await request(
    `${webBase}/api/auth/sso/callback?code=bad&state=bad&path=%2Fdashboard`,
  );
  assert.equal(invalidCallback.status, 302);
  assert.match(
    invalidCallback.headers.get("location") || "",
    /\/api\/auth\/sso-redirect\?path=%2Fdashboard/,
  );

  console.log(
    "auth smoke passed: redirect, JWKS, callback, unrestricted apps, tamper, logout",
  );
} finally {
  web.kill();
  await new Promise((resolve) => portal.close(resolve));
}

async function signJwt(payload, privateKey) {
  const header = { alg: "RS256", kid: "auth-smoke", typ: "JWT" };
  const encodedHeader = base64Url(JSON.stringify(header));
  const encodedPayload = base64Url(JSON.stringify(payload));
  const signature = await crypto.webcrypto.subtle.sign(
    "RSASSA-PKCS1-v1_5",
    privateKey,
    encoder.encode(`${encodedHeader}.${encodedPayload}`),
  );
  return `${encodedHeader}.${encodedPayload}.${base64Url(signature)}`;
}

function base64Url(input) {
  const bytes =
    typeof input === "string" ? encoder.encode(input) : new Uint8Array(input);
  return Buffer.from(bytes).toString("base64url");
}

function cookiePair(response, name) {
  const values = response.headers.getSetCookie?.() || [];
  const match = values
    .map((item) => item.split(";", 1)[0])
    .find((item) => item.startsWith(`${name}=`));
  return match || null;
}

function legacySessionCookie(token) {
  const payload = base64Url(
    JSON.stringify({
      v: 1,
      token,
      user: {
        username: "smoke-user",
        displayName: "联调用户",
        avatarUrl: null,
        roles: ["admin"],
        permissions: ["jxspace:dashboard:view"],
        tenantId: 1,
        tenantCode: "JXSpace",
        exp: now + 600,
      },
    }),
  );
  const digest = crypto.createHash("sha256").update(token).digest();
  const signature = crypto
    .createHmac("sha256", digest)
    .update(payload)
    .digest("base64url");
  return `jxspace_session=${payload}.${signature}`;
}

function request(url, options = {}) {
  return fetch(url, { redirect: "manual", ...options });
}

function listen(server, port) {
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", resolve);
  });
}

function availablePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      server.close(() => {
        if (address && typeof address === "object") resolve(address.port);
        else reject(new Error("unable to allocate port"));
      });
    });
  });
}

async function waitForWeb(base) {
  let lastError;
  for (let attempt = 0; attempt < 50; attempt += 1) {
    try {
      const response = await request(`${base}/api/auth/me`);
      if (response.status === 401) return;
    } catch (error) {
      lastError = error;
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw lastError || new Error("JXSpace web did not start in time");
}

async function captureUi(webBase, authCookies) {
  const chromePath =
    process.env.CHROME_PATH ||
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
  const debugPort = await availablePort();
  const profileDir = fs.mkdtempSync(path.join(os.tmpdir(), "jxspace-ui-smoke-"));
  const chrome = spawn(
    chromePath,
    [
      "--headless=new",
      "--disable-gpu",
      "--hide-scrollbars",
      "--remote-allow-origins=*",
      `--remote-debugging-port=${debugPort}`,
      `--user-data-dir=${profileDir}`,
      "--window-size=1440,900",
      "about:blank",
    ],
    { stdio: "ignore" },
  );

  try {
    let page;
    for (let attempt = 0; attempt < 40; attempt += 1) {
      try {
        const pages = await (
          await fetch(`http://127.0.0.1:${debugPort}/json/list`)
        ).json();
        page = pages.find((item) => item.type === "page");
        if (page) break;
      } catch {
        // Chrome 调试端口尚未就绪。
      }
      await sleep(150);
    }
    assert.ok(page, "Chrome DevTools endpoint did not start");

    const socket = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => {
      socket.addEventListener("open", resolve, { once: true });
      socket.addEventListener("error", reject, { once: true });
    });
    let sequence = 0;
    const pending = new Map();
    socket.addEventListener("message", (event) => {
      const message = JSON.parse(String(event.data));
      if (!message.id || !pending.has(message.id)) return;
      const { resolve, reject } = pending.get(message.id);
      pending.delete(message.id);
      if (message.error) reject(new Error(message.error.message));
      else resolve(message.result);
    });
    const send = (method, params = {}) =>
      new Promise((resolve, reject) => {
        const id = ++sequence;
        pending.set(id, { resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
      });

    await send("Network.enable");
    await send("Page.enable");
    for (const cookie of authCookies.split("; ")) {
      const separator = cookie.indexOf("=");
      assert.ok(separator > 0, "invalid smoke cookie");
      await send("Network.setCookie", {
        name: cookie.slice(0, separator),
        value: cookie.slice(separator + 1),
        url: webBase,
        path: "/",
        httpOnly: true,
        sameSite: "Lax",
      });
    }

    await send("Page.navigate", { url: `${webBase}/dashboard?boot=1` });
    await sleep(1500);
    await writeScreenshot(send, path.join(os.tmpdir(), "jxspace-ui-boot.png"));
    await sleep(5200);
    await writeScreenshot(send, path.join(os.tmpdir(), "jxspace-ui-dashboard.png"));

    await send("Page.navigate", { url: `${webBase}/monitor` });
    await sleep(1800);
    const monitorState = await evaluate(
      send,
      `JSON.stringify({
        active: [...document.querySelectorAll(".portal-nav-item.is-active")]
          .map((node) => node.querySelector(":scope > span:last-child")?.textContent?.trim()),
        activeGroups: document.querySelectorAll(".portal-nav-group.is-active").length,
        title: document.querySelector(".portal-topbar-title > span")?.textContent?.trim()
      })`,
    );
    assert.deepEqual(JSON.parse(monitorState), {
      active: ["群监控面板"],
      activeGroups: 0,
      title: "采购群监控",
    });
    await writeScreenshot(send, path.join(os.tmpdir(), "jxspace-ui-monitor.png"));

    const navigationStructure = await evaluate(
      send,
      `JSON.stringify((() => {
        const overview = [...document.querySelectorAll(".portal-nav-item")]
          .find((node) =>
            node.querySelector(":scope > span:last-child")?.textContent?.trim() === "功能总览"
          );
        const groupButton = (label) =>
          [...document.querySelectorAll(".portal-nav-group")]
            .find((node) => node.querySelector(".portal-nav-label")?.textContent?.trim() === label);
        return {
          overviewIsTopLevel: Boolean(
            overview && !overview.closest(".portal-nav-children")
          ),
          functionExpanded: groupButton("功能中心")?.getAttribute("aria-expanded"),
          procurementExpanded: groupButton("采购部")?.getAttribute("aria-expanded"),
        };
      })())`,
    );
    assert.deepEqual(JSON.parse(navigationStructure), {
      overviewIsTopLevel: true,
      functionExpanded: "true",
      procurementExpanded: "true",
    });

    await evaluate(
      send,
      `[...document.querySelectorAll(".portal-nav-group")]
        .find((node) => node.querySelector(".portal-nav-label")?.textContent?.trim() === "产品部")
        ?.click()`,
    );
    await sleep(250);
    const expandedAfterSiblingClick = await evaluate(
      send,
      `JSON.stringify((() => {
        const groupButton = (label) =>
          [...document.querySelectorAll(".portal-nav-group")]
            .find((node) => node.querySelector(".portal-nav-label")?.textContent?.trim() === label);
        return {
          functionExpanded: groupButton("功能中心")?.getAttribute("aria-expanded"),
          procurementExpanded: groupButton("采购部")?.getAttribute("aria-expanded"),
          productExpanded: groupButton("产品部")?.getAttribute("aria-expanded"),
        };
      })())`,
    );
    assert.deepEqual(JSON.parse(expandedAfterSiblingClick), {
      functionExpanded: "true",
      procurementExpanded: "true",
      productExpanded: "true",
    });

    await evaluate(
      send,
      `[...document.querySelectorAll(".portal-nav-item")]
        .find((node) =>
          node.querySelector(":scope > span:last-child")?.textContent?.trim() === "采购部配置"
        )?.click()`,
    );
    await sleep(1200);
    const jumpedState = await evaluate(
      send,
      `JSON.stringify({
        path: location.pathname,
        active: [...document.querySelectorAll(".portal-nav-item.is-active")]
          .map((node) => node.querySelector(":scope > span:last-child")?.textContent?.trim()),
        activeGroups: document.querySelectorAll(".portal-nav-group.is-active").length,
        title: document.querySelector(".portal-topbar-title > span")?.textContent?.trim()
      })`,
    );
    assert.deepEqual(JSON.parse(jumpedState), {
      path: "/procurement/config",
      active: ["采购部配置"],
      activeGroups: 0,
      title: "采购管理",
    });

    await send("Emulation.setDeviceMetricsOverride", {
      width: 390,
      height: 844,
      deviceScaleFactor: 1,
      mobile: true,
    });
    await send("Page.navigate", { url: `${webBase}/dashboard` });
    await sleep(1000);
    await writeScreenshot(
      send,
      path.join(os.tmpdir(), "jxspace-ui-dashboard-mobile.png"),
    );
    socket.close();
    console.log(
      [
        path.join(os.tmpdir(), "jxspace-ui-boot.png"),
        path.join(os.tmpdir(), "jxspace-ui-dashboard.png"),
        path.join(os.tmpdir(), "jxspace-ui-monitor.png"),
        path.join(os.tmpdir(), "jxspace-ui-dashboard-mobile.png"),
      ].join("\n"),
    );
  } finally {
    chrome.kill();
  }
}

async function writeScreenshot(send, target) {
  const result = await send("Page.captureScreenshot", {
    format: "png",
    captureBeyondViewport: false,
  });
  fs.writeFileSync(target, Buffer.from(result.data, "base64"));
}

async function evaluate(send, expression) {
  const result = await send("Runtime.evaluate", {
    expression,
    returnByValue: true,
    awaitPromise: true,
  });
  if (result.exceptionDetails) {
    throw new Error(result.exceptionDetails.text || "browser evaluation failed");
  }
  return result.result.value;
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
