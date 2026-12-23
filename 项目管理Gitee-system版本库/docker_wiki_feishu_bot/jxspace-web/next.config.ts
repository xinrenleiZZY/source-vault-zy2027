import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  serverExternalPackages: ["nodemailer"],
  experimental: {
    // 插件压缩包后端上限为 1GB；为 multipart 边界、文件路径和文件夹上传预留余量。
    middlewareClientMaxBodySize: "1050mb",
    // 插件镜像构建与健康检查可能持续数分钟，避免代理 30 秒先断开造成假 500。
    proxyTimeout: 15 * 60 * 1000,
  },
  async rewrites() {
    // 客户端请求走同源 /api/*，由 Next.js 转发到后端，避免依赖固定 IP/端口
    const backend = process.env.API_BASE_URL || "http://jxspace-api:8000";
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};

export default nextConfig;
