import type { NextConfig } from "next";

// 容器内代理地址必须由构建环境显式注入，不能读取本地 .env.local；
// 否则会把容器内的 127.0.0.1:9101 固化进 routes-manifest，导致所有 /api 请求 500。
const apiBaseUrl = process.env.API_BASE_URL || "http://127.0.0.1:9101";
if (process.env.NODE_ENV === "production" && apiBaseUrl.includes("127.0.0.1:9101")) {
  throw new Error(
    "生产构建禁止使用 http://127.0.0.1:9101 作为 API_BASE_URL；容器内必须使用 http://api:8001",
  );
}

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [
      {
        source: "/health",
        destination: `${apiBaseUrl}/health`,
      },
      {
        source: "/openapi.json",
        destination: `${apiBaseUrl}/openapi.json`,
      },
      {
        source: "/api/:path*",
        destination: `${apiBaseUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
