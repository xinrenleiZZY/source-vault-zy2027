# 技术栈映射：Next.js + TypeScript

> 派生文件。约束来自 `.ai/AI-CODING-RULES.md`，本文件只做手段替换。
> 适用：Next.js 15 + React 19 + TypeScript + TailwindCSS。

---

## 1. 工具映射

| 母版要求 | 母版举例 | 本栈等价物 | 必须满足的不变量 |
| --- | --- | --- | --- |
| 可安装包 / 版本 | `pyproject.toml` | `package.json`（`name` / `version` / `engines.node`） | 版本单一来源；构建产物可追溯 |
| Lint | ruff | ESLint（`next/core-web-vitals`）+ prettier | 进 CI，失败阻断 |
| 严格类型 | `mypy --strict` | `tsconfig`：`strict: true` + `noUncheckedIndexedAccess` | `tsc --noEmit` 退出码 0 |
| 数据校验 | Pydantic | zod | 表单输入与 API 响应都校验 |
| 配置 | pydantic-settings + SecretStr | 用 zod 在**启动时**校验环境变量，缺失即失败 | 敏感值只走服务端 |
| 测试 | pytest | vitest（单元）+ Playwright（E2E） | 不连生产接口；用 MSW 或录制回放 |
| 依赖锁定 | uv.lock | `package-lock.json` / `pnpm-lock.yaml` + **`npm ci`** | 只用 `npm ci`，不用 `npm install` |
| 契约 / 集成 | 契约测试 | 由 OpenAPI **生成** TS 类型（如 openapi-typescript） | **禁止手写 API 类型定义** |
| CI | lint → 类型 → 测试 → 构建 | `npm ci && tsc --noEmit && eslint . && vitest run && next build` | 失败阻断 + 分支保护 |

---

## 2. 本栈特有风险

1. **`NEXT_PUBLIC_*` 会被编译进浏览器 JavaScript，等于公开**
   任何密钥、token、内网地址 **MUST NOT** 加此前缀。客户端的可见性由前缀决定，不由你的意图决定。
2. **构建期注入不等于运行期私密**
   `NEXT_PUBLIC_*` 在 `next build` 时被内联进产物。用 Docker build arg 注入敏感值，等于把密钥烤进镜像，`docker history` 和产物里都能挖出来。
3. **Server Component 与 Client Component 能读到的 env 不是一回事**
   服务端能读全部，客户端只拿到 `NEXT_PUBLIC_*`。混用会导致"本地能跑、线上拿不到"，或反过来把密钥送上浏览器。
4. **内网服务名不能给浏览器用**
   形如 `API_BASE_URL=http://hzx2-api:8000` 的 compose 内网名，浏览器**解析不了**。前端必须走服务端代理（Route Handler / rewrites）或对外域名。这个坑在本地联调时通常不暴露，一上生产才炸。
5. **`dangerouslySetInnerHTML` 默认禁用**（除非经过 sanitize）；外部数据一律走 React 默认转义。
6. **Docker 构建**：多阶段（deps → builder → runner）、启用 `output: "standalone"`、非 root 运行、**MUST NOT** COPY `.env`；`.next/` 与 `node_modules/` 进 `.gitignore`，同时进 `.dockerignore`。
7. **前后端版本对齐**：前端构建产物与后端 API 版本必须可对应（要么发布具备原子性，要么后端保证跨版本兼容），否则出现"前端发了、后端没发"的字段错位。

---

## 3. 落地片段

环境变量启动期校验（对应母版 CR-6）：

```ts
import { z } from "zod";

const serverEnvSchema = z.object({
  API_BASE_URL: z.string().url(),          // 服务端用，绝不加 NEXT_PUBLIC_
  JWT_SECRET: z.string().min(32),
  DATABASE_URL: z.string().url(),
});

// 模块加载即校验；缺失或格式错误直接启动失败——不允许"静默用默认值"
export const serverEnv = serverEnvSchema.parse(process.env);
```

---

## 4. 需要调整的母版条款

| 母版条款 | 本栈如何满足 |
| --- | --- |
| 「handlers 对外响应必须是结构化数据」 | 前端对应的是：API Route Handler **MUST** 返回稳定的 JSON 结构与错误码，**MUST NOT** 返回纯文本提示 |
| 「依赖漏洞扫描」 | `npm audit --production`（或 osv-scanner）进 CI；Dependabot / Renovate 定期升级 |
| 「产出可追溯」 | 构建产物标注 `version` + commit，便于回答"线上这个包是哪次构建" |
