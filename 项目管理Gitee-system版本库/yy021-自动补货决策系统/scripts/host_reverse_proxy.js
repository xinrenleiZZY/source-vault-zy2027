"use strict";

/**
 * Windows 宿主机反向代理：9100 -> 127.0.0.1:9102 (Docker web)
 *
 * Docker Desktop 的发布端口会在进入容器前把来源改写成 Docker 网关
 * （常见为 172.22.0.1），导致容器内无法取得真实客户端 IP。
 * 该代理直接监听宿主机 9100，在转发前使用 TCP 对端地址覆盖
 * X-Forwarded-For / X-Real-IP，且不信任客户端自带的转发头。
 */

const fs = require("fs");
const http = require("http");
const net = require("net");
const path = require("path");

const LISTEN_HOST = process.env.YY021_PROXY_LISTEN_HOST || "0.0.0.0";
const LISTEN_PORT = Number(process.env.YY021_PROXY_LISTEN_PORT || 9100);
const TARGET_HOST = process.env.YY021_PROXY_TARGET_HOST || "127.0.0.1";
const TARGET_PORT = Number(process.env.YY021_PROXY_TARGET_PORT || 9102);
const PARENT_DIR = path.join(__dirname, "..");
// 仓库运行：<project>/logs；安装后运行：<ProgramData>/YY021/HostReverseProxy/logs。
const LOG_DIR = fs.existsSync(path.join(PARENT_DIR, "docker-compose.yml"))
  ? path.join(PARENT_DIR, "logs")
  : path.join(__dirname, "logs");
const LOG_FILE = path.join(LOG_DIR, "host-reverse-proxy.log");
const MAX_LOG_BYTES = 5 * 1024 * 1024;

function rotateLogIfNeeded() {
  try {
    if (fs.existsSync(LOG_FILE) && fs.statSync(LOG_FILE).size >= MAX_LOG_BYTES) {
      const backup = `${LOG_FILE}.1`;
      if (fs.existsSync(backup)) fs.rmSync(backup, { force: true });
      fs.renameSync(LOG_FILE, backup);
    }
  } catch {
    // 日志轮转失败不影响代理运行。
  }
}

function log(message) {
  const line = `${new Date().toISOString()} [host-proxy] ${message}\n`;
  try {
    fs.mkdirSync(LOG_DIR, { recursive: true });
    rotateLogIfNeeded();
    fs.appendFileSync(LOG_FILE, line, "utf8");
  } catch {
    // 忽略日志写失败，代理继续工作。
  }
}

function normalizeIp(address) {
  if (!address) return "";
  let value = String(address).trim();
  if (value.startsWith("::ffff:")) value = value.slice(7);
  if (value === "::1") return "127.0.0.1";
  return value;
}

function hostPort(hostHeader) {
  if (!hostHeader) return String(LISTEN_PORT);
  const raw = String(hostHeader).trim();
  const ipv6 = raw.match(/^\[[^\]]+\]:(\d+)$/);
  if (ipv6) return ipv6[1];
  const ipv4 = raw.match(/:(\d+)$/);
  return ipv4 ? ipv4[1] : "80";
}

function forwardedHeaderValue(ip) {
  if (!ip) return "unknown";
  return ip.includes(":") ? `"[${ip}]"` : ip;
}

function buildHeaders(req) {
  const headers = { ...req.headers };
  const ip = normalizeIp(req.socket.remoteAddress);
  const host = String(req.headers.host || `127.0.0.1:${LISTEN_PORT}`);
  const proto = "http";

  // 这是最外层代理：覆盖而不是追加，避免客户端伪造 X-Forwarded-For。
  delete headers["forwarded"];
  delete headers["x-forwarded-for"];
  delete headers["x-real-ip"];
  delete headers["x-forwarded-proto"];
  delete headers["x-forwarded-host"];
  delete headers["x-forwarded-port"];
  delete headers["proxy-connection"];

  headers["x-forwarded-for"] = ip || "unknown";
  headers["x-real-ip"] = ip || "unknown";
  headers["x-forwarded-proto"] = proto;
  headers["x-forwarded-host"] = host;
  headers["x-forwarded-port"] = hostPort(host);
  const formattedHost = !host.startsWith("[") && host.split(":").length > 2 ? `[${host}]` : host;
  headers["forwarded"] = `for=${forwardedHeaderValue(ip)};proto=${proto};host="${formattedHost}"`;
  return headers;
}

function proxyHttp(req, res) {
  const headers = buildHeaders(req);
  const upstream = http.request({
    host: TARGET_HOST,
    port: TARGET_PORT,
    method: req.method,
    path: req.url,
    headers,
    timeout: 0,
  });

  upstream.on("response", (upstreamResponse) => {
    if (!res.headersSent) {
      res.writeHead(upstreamResponse.statusCode || 502, upstreamResponse.headers);
    }
    upstreamResponse.pipe(res);
  });

  upstream.on("error", (error) => {
    if (error && error.code !== "ECONNRESET") {
      log(`upstream error ${req.method} ${req.url?.split("?")[0] || ""}: ${error.code || error.message}`);
    }
    if (!res.headersSent) {
      res.writeHead(502, {
        "content-type": "application/json; charset=utf-8",
        "cache-control": "no-store",
      });
      res.end(JSON.stringify({ detail: "Web 服务暂不可用" }));
    } else if (!res.writableEnded) {
      res.end();
    }
  });

  req.on("aborted", () => upstream.destroy());
  res.on("close", () => {
    if (!res.writableEnded) upstream.destroy();
  });
  req.pipe(upstream);
}

function proxyUpgrade(req, clientSocket, head) {
  const headers = buildHeaders(req);
  const socket = net.connect(TARGET_PORT, TARGET_HOST, () => {
    const lines = [`${req.method} ${req.url} HTTP/${req.httpVersion}`];
    for (const [name, value] of Object.entries(headers)) {
      if (value === undefined) continue;
      if (Array.isArray(value)) {
        for (const item of value) lines.push(`${name}: ${item}`);
      } else {
        lines.push(`${name}: ${value}`);
      }
    }
    socket.write(`${lines.join("\r\n")}\r\n\r\n`);
    if (head && head.length) socket.write(head);
    socket.pipe(clientSocket);
    clientSocket.pipe(socket);
  });

  socket.on("error", (error) => {
    log(`upgrade error: ${error.code || error.message}`);
    if (clientSocket.writable) {
      clientSocket.end("HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\n\r\n");
    }
  });
  clientSocket.on("error", () => socket.destroy());
}

const server = http.createServer(proxyHttp);
server.requestTimeout = 0;
server.headersTimeout = 60_000;
server.keepAliveTimeout = 65_000;
server.on("upgrade", proxyUpgrade);
server.on("clientError", (_error, socket) => {
  if (socket.writable) socket.end("HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n");
});

server.on("error", (error) => {
  log(`server error ${error.code || error.message}`);
  process.exit(1);
});

server.listen(LISTEN_PORT, LISTEN_HOST, () => {
  log(`listening ${LISTEN_HOST}:${LISTEN_PORT} -> ${TARGET_HOST}:${TARGET_PORT} pid=${process.pid}`);
});

function shutdown(signal) {
  log(`received ${signal}, shutting down`);
  server.close(() => process.exit(0));
  setTimeout(() => process.exit(0), 5_000).unref();
}

process.on("SIGTERM", () => shutdown("SIGTERM"));
process.on("SIGINT", () => shutdown("SIGINT"));
