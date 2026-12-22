import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  serverExternalPackages: ["nodemailer"],
  async rewrites() {
    // 客户端请求走同源 /api/*，由 Next.js 转发到后端，避免依赖固定 IP/端口
    const backend = process.env.API_BASE_URL || "http://jxspace-api:8000";
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};

export default nextConfig;
