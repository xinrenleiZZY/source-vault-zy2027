# 企业应用门户系统 实施计划

## Repository Research

**当前状态**：项目目录 `e:\2026ZZY\saas_jx_system` 下仅存在方案文档 `企业应用门户_项目方案.md`，无任何代码文件。需要从零搭建完整的三层架构系统。

**架构确认**（来自方案文档）：
- **portal-web**：Next.js 15 + React 19 + Tailwind CSS v4，前端门户（原端口 7600 → **新端口 6680**）
- **portal-api**：Python FastAPI + SQLAlchemy 异步 + PostgreSQL 驱动，后端 REST API（原端口 7601 → **新端口 6681**）
- **portal-db**：PostgreSQL 16 Alpine，持久化用户/角色/应用数据（原端口 7602 → **新端口 6682**）
- **认证**：JWT（python-jose + bcrypt），无状态令牌
- **部署**：Docker Compose 三服务编排
- **跳转策略**：点击应用卡片 → `window.open(url, '_blank')` 新标签页跳转

**端口变更汇总**（统一调整至 6680-6690 范围）：

| 服务 | 原方案端口 | 新端口 | 映射 |
|------|-----------|--------|------|
| portal-web | 7600 | **6680** | 宿主机 6680 → 容器 3000 |
| portal-api | 7601 | **6681** | 宿主机 6681 → 容器 8000 |
| portal-db | 7602 | **6682** | 宿主机 6682 → 容器 5432 |

---

## Files and Modules

### 阶段一：后端 portal-api（FastAPI）

| 文件路径 | 变更类型 | 说明 |
|---------|---------|------|
| `portal-api/requirements.txt` | 新增 | Python 依赖：fastapi, uvicorn[standard], sqlalchemy[asyncio], asyncpg, python-jose[cryptography], passlib[bcrypt], python-multipart, pydantic-settings, psycopg2-binary |
| `portal-api/Dockerfile` | 新增 | Python 3.12-slim 基础镜像，安装依赖，uvicorn 启动 :8000 |
| `portal-api/main.py` | 新增 | FastAPI 应用入口：CORS 中间件、路由注册、启动事件（建表 + 初始化默认 admin/admin123 与默认角色） |
| `portal-api/app/__init__.py` | 新增 | 空文件 |
| `portal-api/app/database.py` | 新增 | SQLAlchemy 异步引擎、AsyncSessionLocal、Base  declarative_base、get_db 依赖 |
| `portal-api/app/models/__init__.py` | 新增 | 导出所有模型 |
| `portal-api/app/models/user.py` | 新增 | User 模型 + user_roles 多对多关联表 |
| `portal-api/app/models/role.py` | 新增 | Role 模型 + app_roles 多对多关联表 |
| `portal-api/app/models/app.py` | 新增 | App 模型 |
| `portal-api/app/schemas/__init__.py` | 新增 | 导出所有 schema |
| `portal-api/app/schemas/user.py` | 新增 | UserCreate / UserUpdate / UserResponse / UserWithRoles / LoginRequest |
| `portal-api/app/schemas/role.py` | 新增 | RoleCreate / RoleUpdate / RoleResponse |
| `portal-api/app/schemas/app.py` | 新增 | AppCreate / AppUpdate / AppResponse / AppRolesUpdate / LoginResponse Token schema |
| `portal-api/app/routers/__init__.py` | 新增 | 空文件 |
| `portal-api/app/routers/auth.py` | 新增 | POST /api/auth/login（bcrypt 校验 + JWT 签发）、GET /api/auth/me（JWT 依赖返回当前用户+角色）、GET /api/health |
| `portal-api/app/routers/users.py` | 新增 | GET/POST/PUT/DELETE /api/users + PUT /api/users/{id}/roles，全部需要 admin 角色依赖 |
| `portal-api/app/routers/roles.py` | 新增 | GET/POST/PUT/DELETE /api/roles，DELETE 拦截 is_system=True，admin 依赖 |
| `portal-api/app/routers/apps.py` | 新增 | GET /api/apps（当前用户可访问，登录即可）、GET /api/apps/all + POST/PUT/DELETE /api/apps/{id} + PUT /api/apps/{id}/roles（admin） |

### 阶段二：前端 portal-web（Next.js 15）

| 文件路径 | 变更类型 | 说明 |
|---------|---------|------|
| `portal-web/package.json` | 新增 | Next 15, React 19, react-dom, typescript, tailwindcss @tailwindcss/postcss, lucide-react, @types/node, @types/react, @types/react-dom, postcss |
| `portal-web/tsconfig.json` | 新增 | Next.js TypeScript 配置，strict: true，paths @/* → src/* |
| `portal-web/next.config.ts` | 新增 | output: 'standalone'，images.remotePatterns，NEXT_PUBLIC_API_BASE_URL 指向 http://{HOST}:6681 |
| `portal-web/postcss.config.js` | 新增 | 加载 @tailwindcss/postcss 插件 |
| `portal-web/tailwind.config.ts` | 新增 | darkMode: 'class'，content: [src/**/*.{ts,tsx}]，主题扩展（CSS 变量对接） |
| `portal-web/Dockerfile` | 新增 | 多阶段构建：install → build（传递 NEXT_PUBLIC_API_HOST/PORT 构建参数）→ runner，暴露 3000 |
| `portal-web/src/middleware.ts` | 新增 | 匹配 /((?!login|_next|public).*)，读 cookie 中 jwt_token，过期或无效重定向 /login；admin 路由（/users,/roles,/apps）校验角色 |
| `portal-web/src/lib/types.ts` | 新增 | User, Role, App, LoginRequest, LoginResponse, ApiError 等接口类型 |
| `portal-web/src/lib/auth.ts` | 新增 | setToken/getToken/removeToken（cookie 操作）、parseJwt（解析 payload 得 roles/username/exp）、isTokenExpired、requireAdmin |
| `portal-web/src/lib/api.ts` | 新增 | fetch 封装：baseUrl 读 NEXT_PUBLIC_API_BASE_URL，Authorization Bearer 注入，统一 401 清除 token 跳 /login，超时处理 |
| `portal-web/src/app/globals.css` | 新增 | @import "tailwindcss"；:root / .dark CSS 变量（科技风：蓝紫渐变、HUD 边框、发光效果）；@theme 自定义 token；全局 reset、滚动条美化 |
| `portal-web/src/app/layout.tsx` | 新增 | RootLayout：html lang zh-CN，body 挂载 ThemeToggle 逻辑，子路由为侧边栏+主内容双栏布局（login 路由除外：独立全屏布局） |
| `portal-web/src/app/page.tsx` | 新增 | Server Component redirect('/dashboard') |
| `portal-web/src/app/login/page.tsx` | 新增 | Client Component：居中玻璃拟态卡片，用户名/密码表单，onSubmit 调 login API，成功存 token + 跳 /dashboard，失败 toast |
| `portal-web/src/app/dashboard/page.tsx` | 新增 | 欢迎标题 + 统计条（应用数、启用数） + AppCard 网格（map 当前用户 apps） |
| `portal-web/src/app/apps/page.tsx` | 新增 | 管理员：应用表格 + 新增/编辑 Modal（名称/URL/图标/分类/open_mode/sort/enabled/角色多选） + 删除确认 + 保存调用 /api/apps/* |
| `portal-web/src/app/users/page.tsx` | 新增 | 管理员：用户表格 + 新增（username/password/display_name/email） + 编辑 + 角色分配 Dialog + 启用切换 + 删除 |
| `portal-web/src/app/roles/page.tsx` | 新增 | 管理员：角色表格 + 新增/编辑（name/description） + 删除（系统角色禁删 + 标识） |
| `portal-web/src/app/settings/page.tsx` | 新增 | 当前用户信息展示 + 修改密码（原密码/新密码/确认） + 修改显示名 |
| `portal-web/src/components/NavSidebar.tsx` | 新增 | 固定侧边栏：Logo/版本、仪表盘链接、分隔线、外部应用列表（带 ↗ 外链图标，点击 window.open）、管理员菜单（users/roles/apps）、分隔线、设置 + 登出按钮；active 高亮；dark 适配 |
| `portal-web/src/components/AuthGuard.tsx` | 新增 | Client Component 守卫：无 token 渲染 null + useEffect 重定向，children 包裹用 |
| `portal-web/src/components/ThemeToggle.tsx` | 新增 | 太阳/月亮按钮，切换 html.dark class，localStorage 记主题偏好，SSR 默认 light |
| `portal-web/src/components/AppCard.tsx` | 新增 | 卡片：emoji 图标大圆、名称加粗、描述小号文字、悬停发光+上移动画、点击 window.open(app.url,'_blank','noopener,noreferrer') |

### 阶段三：部署配置

| 文件路径 | 变更类型 | 说明 |
|---------|---------|------|
| `docker-compose.yml` | 新增 | 三服务 portal-db / portal-api / portal-web，端口 6682/6681/6680，健康检查，卷 portal_pgdata，depends_on condition service_healthy，build args NEXT_PUBLIC_API_PORT=6681 |
| `.env.example` | 新增 | PORTAL_HOST、PORTAL_WEB_PORT=6680、PORTAL_API_PORT=6681、PORTAL_DB_PORT=6682、DB_PASSWORD、JWT_SECRET、JWT_EXPIRE_MINUTES、ADMIN_DEFAULT_PASSWORD |

---

## Implementation Steps（依赖顺序）

### Step 1：项目骨架创建
- 创建目录结构：`portal-api/` 下 `app/{models,schemas,routers}`；`portal-web/` 下 `src/{app,components,lib}`，`.trae/documents/` 已就绪

### Step 2：后端数据库层
- 编写 `requirements.txt`
- 编写 `app/database.py`（异步 SQLAlchemy + asyncpg）
- 编写 3 个模型：`models/user.py`（User + user_roles 关联表）、`models/role.py`（Role + app_roles 关联表）、`models/app.py`（App）
- 编写 `models/__init__.py` 统一导出

### Step 3：后端 Pydantic Schemas
- 编写 `schemas/user.py`、`schemas/role.py`、`schemas/app.py`（含 Token 响应）
- 编写 `schemas/__init__.py` 统一导出

### Step 4：后端路由层（先写公共依赖再写路由）
- 编写 `routers/auth.py`：实现 JWT create_access_token、get_current_user 依赖、login/me/health 3 个端点
- 编写 `routers/users.py`：用户 CRUD + 角色分配 + require_admin 依赖
- 编写 `routers/routers.py`→ 文件名 `roles.py`：角色 CRUD，DELETE 检查 is_system
- 编写 `routers/apps.py`：公开 apps 列表（按当前用户角色过滤 JOIN）+ admin 全量 CRUD + 角色设置

### Step 5：后端入口 main.py
- 创建 FastAPI app，配置 CORS origins=[*] 方便开发
- include_router 全部 4 个路由，prefix=/api
- lifespan startup 事件：async create_all + 检查默认 admin 不存在则创建（bcrypt hash 密码）+ 检查默认 admin/viewer 角色不存在则创建
- 健康检查端点 GET /api/health 可被 docker 调用

### Step 6：后端 Docker 化
- 编写 `portal-api/Dockerfile`（多阶段或单阶段，pip install requirements，EXPOSE 8000，CMD uvicorn main:app --host 0.0.0.0 --port 8000）

### Step 7：前端配置文件
- 编写 `package.json`（Next 15、scripts dev/start/build、dependencies 全列齐）
- 编写 `tsconfig.json`、`next.config.ts`（standalone + NEXT_PUBLIC_API_BASE_URL 环境变量读取）
- 编写 `postcss.config.js` + `tailwind.config.ts`（darkMode: 'class'，content 覆盖 src，theme.extend 读 CSS var）
- 编写 `portal-web/Dockerfile`（node 20-alpine，多阶段：deps → builder → runner，NEXT_PUBLIC 构建参数）

### Step 8：前端基础库
- `src/lib/types.ts`：TypeScript 接口
- `src/lib/auth.ts`：token 存 cookie（HttpOnly 不可行时用普通 cookie 或 localStorage + middleware 可读）、解析、过期判断、admin 判定
- `src/lib/api.ts`：fetch 封装，JWT 注入，401 统一清理并跳转，超时

### Step 9：前端 Next.js Middleware
- `src/middleware.ts`：读取 cookies.jwt_token，解析 JWT payload 校验 exp，无效 → 307 /login；访问 /users|/roles|/apps 需 payload.roles includes 'admin' 否则 /dashboard

### Step 10：前端全局样式与根布局
- `src/app/globals.css`：Tailwind + 科技风 CSS 变量（亮/暗两套）+ HUD 边框样式 + 按钮发光
- `src/app/layout.tsx`：根布局，路由判断是否为 /login（渲染独立布局）否则渲染侧边栏 + 主内容 + ThemeToggle + AuthGuard

### Step 11：前端页面组件
1. `src/app/page.tsx`：redirect('/dashboard')
2. `src/app/login/page.tsx`：登录页（表单 + 科技风背景）
3. `src/components/ThemeToggle.tsx`：主题切换
4. `src/components/AuthGuard.tsx`：守卫
5. `src/components/NavSidebar.tsx`：侧边栏（核心）
6. `src/components/AppCard.tsx`：应用卡片
7. `src/app/dashboard/page.tsx`：仪表盘
8. `src/app/apps/page.tsx`：应用管理（admin）
9. `src/app/users/page.tsx`：用户管理（admin）
10. `src/app/roles/page.tsx`：角色管理（admin）
11. `src/app/settings/page.tsx`：个人设置

### Step 12：部署配置
- `docker-compose.yml`：新端口 6680/6681/6682，service healthcheck depends_on，build args NEXT_PUBLIC_API_PORT=${PORTAL_API_PORT:-6681}
- `.env.example`：端口统一 6680/6681/6682，其它默认值

---

## Dependencies and Considerations

- **Next.js 15 + React 19 组合**：Next.js 15 需 React 19，package.json 使用 `next: "^15.0.0"` + `react: "^19.0.0"`，注意 peer deps
- **Tailwind CSS v4**：使用 `@tailwindcss/postcss` 而不是 tailwindcss/postcss，`globals.css` 用 `@import "tailwindcss";` + 可选 `@theme {}` 块；darkMode 仍在 tailwind.config.ts 中指定为 'class'
- **JWT 在 middleware 可读**：Next.js middleware 运行在 Edge Runtime，可读 cookies。方案选用普通 cookie `jwt_token`（非 HttpOnly 但 Path=/，SameSite=Lax）使 middleware 能读到并做路由守卫。若后续升级安全等级，可让后端登录端点同时 Set-Cookie HttpOnly。
- **后端 FastAPI 异步**：全部用 async/await（async def endpoints，AsyncSession，async with engine.begin() create_all）
- **bcrypt 在 Docker 中可用**：passlib[bcrypt] 需编译，Dockerfile 装 `build-base` 等编译依赖或使用 bcrypt==4.x wheels
- **端口 6680-6682**：所有配置文件、env、compose 全部使用新端口，不在任何文件中保留 7600-7602
- **create_all vs Alembic**：项目方案未指定数据库迁移工具，首期使用 Base.metadata.create_all 在 startup 建表，简单够用；如后续需要迁移再引入 Alembic

---

## Validation

1. **后端启动验证**：单独运行 `cd portal-api && pip install -r requirements.txt && python -c "from app.database import *"` 无 ImportError；启动后 `GET http://localhost:8000/api/health` 返回 200
2. **后端登录验证**：启动后 POST /api/auth/login `{username:"admin",password:"admin123"}` 返回 access_token；用 token 调 GET /api/auth/me 返回 id/username/roles
3. **后端 CRUD 验证**：admin token 调 GET/POST/PUT/DELETE /api/users、/api/roles、/api/apps/all，返回 2xx 或合法 4xx
4. **前端构建验证**：`cd portal-web && npm install && npx tsc --noEmit` 无类型错误；`npm run build` 完成无错误
5. **前端启动验证**：`npm run dev` → 浏览器打开 http://localhost:3000 → 自动跳 /login → 登录 admin/admin123 → 跳 /dashboard 且侧边栏渲染 → 点击 用户管理 进入 /users 不被重定向（因为是 admin）
6. **Docker Compose 验证**：`docker compose config` 语法通过，ports 显示 6680/6681/6682；`docker compose up -d --build` 三容器均 healthy
7. **集成验证**：浏览器 http://宿主机IP:6680 → 登录成功 → 在应用管理新增一个应用（URL 任意如 https://example.com），勾选 viewer 角色 → 仪表盘看到卡片 → 点击在新标签页打开

---

## Risks

- **风险 1：Next.js 15 与 React 19 公测兼容性坑**（版本 API 变动）→ 应对：使用明确的稳定版本号（若 latest 有问题则锁为 next@15.0.0 具体 patch）；build 失败立即切换到已知稳定的 `next@15.0.3` + `react@19.0.0-rc-*` 最终版
- **风险 2：Tailwind CSS v4 配置方式差异**（相比 v3 有 breaking）→ 应对：遵循官方 v4 迁移指南，只用 `@tailwindcss/postcss` + CSS 内 `@import "tailwindcss";`，不用 v3 的旧 directives；若有问题回退到 v3
- **风险 3：异步 SQLAlchemy + asyncpg 首次连接慢/连接串错误** → 应对：compose 中确保 api depends_on db service_healthy；main.py lifespan 中做 `async with engine.connect()` 测试连接成功再 create_all
- **风险 4：JWT 解析 Edge Runtime 兼容**（Next.js middleware 跑 Edge，不能用全部 crypto 库）→ 应对：在 middleware 内用 atob + JSON.parse 手工解析 JWT payload（不做签名验证，仅读 exp/roles）；签名验证统一由后端 /api/auth/me 完成
- **风险 5：端口 6680-6682 被占用** → 应对：.env 支持 PORTAL_WEB_PORT 等覆盖，用户可自行修改
