# ==============================================================
# portal-web Dockerfile
# 多阶段构建：deps -> builder -> runner
# 构建参数：
#   NEXT_PUBLIC_API_HOST  —— 后端 API 所在宿主机 IP（客户端浏览器访问用）
#   NEXT_PUBLIC_API_PORT  —— 后端 API 宿主机端口（默认 6681）
# ==============================================================

# -------- 1. 安装依赖 --------
FROM node:20-alpine AS deps
WORKDIR /app
RUN apk add --no-cache libc6-compat
COPY package.json package-lock.json ./
# 使用锁文件保证可复现构建；React 19 过渡期兼容 peer deps 警告
RUN npm ci --no-audit --no-fund --legacy-peer-deps

# -------- 2. 构建 Next.js standalone --------
FROM node:20-alpine AS builder
WORKDIR /app
# 构建参数（客户端代码中 NEXT_PUBLIC_* 会被内联）
ARG NEXT_PUBLIC_API_HOST=localhost
ARG NEXT_PUBLIC_API_PORT=6681
ARG NEXT_PUBLIC_API_BASE_URL=""
ENV NEXT_PUBLIC_API_HOST=${NEXT_PUBLIC_API_HOST} \
    NEXT_PUBLIC_API_PORT=${NEXT_PUBLIC_API_PORT} \
    NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL} \
    NEXT_TELEMETRY_DISABLED=1

COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

# -------- 3. 运行镜像（仅保留 standalone + public + .next/static）--------
FROM node:20-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    TZ=Asia/Shanghai \
    PORT=3000 \
    HOSTNAME=0.0.0.0

RUN apk add --no-cache curl tzdata \
 && addgroup --system --gid 1001 nodejs \
 && adduser  --system --uid 1001 nextjs

# standalone 输出（Next.js output:'standalone'）
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
# public 与 .next/static 需要额外复制（standalone 不含）
COPY --from=builder --chown=nextjs:nodejs /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs
EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD curl -f http://localhost:3000/login || exit 1

CMD ["node", "server.js"]
