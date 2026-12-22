/**
 * Next.js 15 配置（TypeScript 原生格式）
 * - output: 'standalone' 用于 Docker 体积优化
 * - NEXT_PUBLIC_API_BASE_URL 由构建时环境变量决定（部署时指向 宿主机IP:6681）
 */
import type { NextConfig } from "next";

const apiHost = process.env.NEXT_PUBLIC_API_HOST || "localhost";
const apiPort = process.env.NEXT_PUBLIC_API_PORT || "6681";

// 注入默认值（如果未通过 .env 设置）
// 注意：用 ?? 而非 ||，这样 .env.local 里的空字符串 (") 不会被覆盖
// 空字符串表示走 Next.js rewrites 同源代理（/api/* → 后端）
process.env.NEXT_PUBLIC_API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  `http://${apiHost}:${apiPort}`;

const nextConfig: NextConfig = {
  output: "standalone",
  reactStrictMode: true,
  poweredByHeader: false,
  // 允许加载外部站点图片（若应用卡片将来使用 icon URL 资源）
  images: {
    remotePatterns: [
      { protocol: "http", hostname: "**" },
      { protocol: "https", hostname: "**" },
    ],
  },
  // 把 /api/* 代理到后端 API（Next.js 服务端转发，不受 Docker 端口映射限制）
  // 这样外部浏览器只需访问 6680，不需要直连 6681
  async redirects() {
    return [
      { source: "/search", destination: "/app-center/search" },
      { source: "/apps/list", destination: "/app-center/apps" },
      { source: "/skill-center", destination: "/app-center/skill-center" },
      {
        source: "/skill-center/:path*",
        destination: "/app-center/skill-center/:path*",
      },
      { source: "/vms/list", destination: "/app-center/vms" },
      { source: "/apps", destination: "/app-center/manage-apps" },
      { source: "/vms", destination: "/app-center/manage-vms" },
      { source: "/organizations", destination: "/organization/structure" },
      { source: "/tenants", destination: "/organization/tenants" },
      { source: "/users", destination: "/permissions/users" },
      { source: "/roles", destination: "/permissions/roles" },
      { source: "/account-upgrade", destination: "/system/account-auth" },
      { source: "/announcements", destination: "/system/announcements" },
      { source: "/visitors", destination: "/system/audit?tab=visitors" },
      { source: "/audit", destination: "/system/audit?tab=operations" },
      { source: "/api-docs", destination: "/system/api-docs" },
      { source: "/settings", destination: "/system/settings" },
    ].map((route) => ({ ...route, permanent: false }));
  },
  async rewrites() {
    // 容器内 127.0.0.1 指向容器自身，需用 host.docker.internal 访问宿主机上的 portal-api
    const backendUrl = `http://host.docker.internal:${apiPort}`;
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
      {
        source: "/static/:path*",
        destination: `${backendUrl}/static/:path*`,
      },
      {
        source: "/docs",
        destination: `${backendUrl}/docs`,
      },
      {
        source: "/openapi.json",
        destination: `${backendUrl}/openapi.json`,
      },
    ];
  },
  experimental: {
    // Next.js 15 typedEnv 等预留
  },
};

export default nextConfig;
