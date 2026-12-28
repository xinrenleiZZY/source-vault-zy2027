# JWT 接入开发指南

> 文档版本：v3.1
> 最近更新：2026-11-26
> 代码基线：2026-11-26 当前工作区（IAM 多租户 P0–P5 已上线）
> 适用对象：需要接入汇挚鑫企业应用门户登录渠道的外部系统开发者
> 默认入口：`http://<门户IP>:6690`
> 门户 API：`http://<门户IP>:6681`
> PostgreSQL：`192.168.40.140:5432/portal`

本指南给出当前环境下**最快可落地**的外部系统接入路径。新系统只需要完成：

1. 跳转门户登录；
2. 接收一次性 SSO code；
3. 用 code 换取 JWT；
4. 通过门户 JWKS 验证 JWT；
5. 使用外部系统自己的 HttpOnly Cookie 建立会话。
6. 区分“外部系统本地退出”和“门户单点退出”，避免退出后立即被 SSO 自动登回。

> **新接入唯一推荐方式：RS256 + JWKS。**
> 外部系统不再共享门户 `JWT_SECRET`，不再使用 HS256 作为新接入方案。
> 旧 `JWT_SECRET` 仅保留给未迁移系统过渡验签，不代表新协议。

---

## 一、快速接入清单

### 1. 完成基础设施准备

- [ ] 从门户管理员获取浏览器可访问的门户地址，例如 `http://192.168.40.194:6690`。
- [ ] 确认外部系统后端可访问门户 API，例如 `http://192.168.40.194:6681`。
- [ ] 确认门户可访问外部应用的 SSO callback 地址。
- [ ] 在门户应用注册表中登记外部应用并启用，确保注册 URL 的 origin 与回调地址一致。
- [ ] 为目标角色配置该应用的资源授权，并确认账号具备 `portal:app:read`。

### 2. 外部系统实现最小路由

| 路由 | 方法 | 作用 |
| --- | --- | --- |
| `/api/auth/sso-redirect` | `GET` | 生成 state，302 到门户登录页 |
| `/api/auth/sso/callback` | `GET` | 校验 state，接收 code，服务端换取 JWT |
| `/api/auth/me` | `GET` | 返回当前用户信息 |
| `/api/auth/logout` | `POST` | 清除外部系统自己的会话 Cookie |
| 门户 `/logout` | `GET` | 推荐的单点退出入口：清除当前门户浏览器会话 |

建议外层统一使用一个中间件，读取应用自己的 HttpOnly Cookie，完成 JWT 验签后把用户信息放入请求上下文。

### 3. 只使用这两类门户接口

外部登录链路：

```text
GET  /login?redirect=<外部callback>
POST /api/auth/login?redirect=<外部callback>
POST /api/auth/sso-authorize
POST /api/auth/sso-exchange
GET  /api/v1/iam/.well-known/jwks.json
```

门户自身会话维护：

```text
POST /api/v1/iam/auth/refresh
POST /api/v1/iam/auth/logout
POST /api/v1/iam/auth/logout-all
GET  /api/v1/iam/auth/me
```

> 外部应用实现 SSO 登录时，当前仍应使用 `/api/auth/*` 兼容入口。
> `/api/v1/iam/auth/login` 是门户内部新版 IAM 登录接口，不提供外部 `redirect`
> 和 `sso_code` 回跳能力，不能直接替代 SSO 兼容入口。

### 4. 验证通过标准

- 未登录访问外部应用，能够进入门户登录页。
- 门户登录后，只回跳一次并携带一次性 code。
- 门户会在签发 code 前校验当前账号对目标注册应用的访问授权；无权时返回 `403`，不签发 code。
- 外部后端交换 code 成功，浏览器 URL 中不出现 JWT。
- JWT 使用 `kid` 对应的 RS256 公钥验签成功。
- JWT 的 `iss`、`aud`、`exp` 和必需 claims 校验通过。
- code 第二次使用返回 `401`。
- 外部应用写入了自己的 HttpOnly Cookie。
- 日志中没有完整 JWT、SSO code、密码或 refresh token。

---

## 二、当前认证模型

```text
┌──────────────────────┐
│ 浏览器               │
│ 门户 / 外部应用页面  │
└──────────┬───────────┘
           │
           ├──────────────────────────────┐
           ▼                              ▼
┌──────────────────────┐       ┌────────────────────────┐
│ portal-web :6680     │       │ 外部应用前端           │
│ Next.js 15           │       │ 使用外部应用自己的会话 │
└──────────┬───────────┘       └───────────┬────────────┘
           │                               │
           ▼                               ▼
┌──────────────────────┐       ┌────────────────────────┐
│ portal-api :6681     │◀──────│ 外部应用后端           │
│ FastAPI + IAM        │ code  │ 验签 / 写 HttpOnly     │
└──────┬────────┬──────┘       └────────────────────────┘
       │        │
       ▼        ▼
 PostgreSQL   Redis
 身份/权限     SSO code / 限流
```

### 2.1 门户浏览器会话

门户当前使用：

| 项目 | 当前实现 |
| --- | --- |
| Access Token | 仅保存在浏览器内存，默认 30 分钟 |
| Refresh Token | `portal_refresh` HttpOnly Cookie，默认 7 天轮换 |
| 页面会话标记 | `portal_session=1` HttpOnly Cookie |
| 权限判断 | 门户 API 查询数据库中的账号、租户、角色、权限点和权限版本 |

`portal_session` 只用于 Next.js middleware 做体验级页面判断，不携带角色，也不是授权依据。

### 2.2 外部应用会话

外部应用应当：

- 在服务端接收 JWT；
- 在服务端完成 JWKS 验签；
- 写入自己的 HttpOnly Cookie，例如 `app_session`；
- 不读取、不复制、不依赖门户的 `portal_refresh` 或 `portal_session`；
- 不把 JWT 放入 `localStorage`，也不放入 URL。

---

## 三、JWT 协议

### 3.1 Header

```json
{
  "alg": "RS256",
  "kid": "rsa-2026-11",
  "typ": "JWT"
}
```

验签必须：

- 只允许 `RS256`；
- 根据 header 中的 `kid` 从门户 JWKS 选择公钥；
- 遇到未知 `kid` 时刷新一次 JWKS；
- 不允许 `none`、HS256 或由 token 自报算法。

### 3.2 Payload

```json
{
  "iss": "portal",
  "aud": "portal",
  "sub": "admin",
  "display_name": "管理员",
  "uid": 1001,
  "user_id": 1,
  "legacy_uid": 1,
  "tid": 1,
  "org": null,
  "roles": ["admin"],
  "pv": 7,
  "must_change_password": false,
  "jti": "<token-id>",
  "sid": "<portal-session-id>",
  "iat": 1790000000,
  "exp": 1790001800,
  "avatar_url": "http://<门户IP>:6681/static/avatars/example.png"
}
```

### 3.3 Claims 说明

| 字段 | 必选 | 用途 |
| --- | --- | --- |
| `iss` | 是 | 签发方，默认 `portal` |
| `aud` | 是 | 接收方，默认 `portal` |
| `sub` | 是 | 用户名，仅用于显示或兼容 |
| `uid` | 是 | 新 IAM 用户 ID，推荐作为外部系统长期关联键 |
| `user_id` | 兼容 | 旧门户用户 ID |
| `legacy_uid` | 兼容 | 与 `user_id` 相同的旧 ID |
| `tid` | 是 | 当前租户 ID |
| `org` | 是 | 主组织 ID，可为 `null` |
| `roles` | 是 | 签发时的角色编码快照 |
| `pv` | 是 | 权限版本，用于判断权限是否已经变化 |
| `sid` | 是 | 门户会话 ID |
| `jti` | 是 | 单次 token ID |
| `iat` | 是 | 签发时间 |
| `exp` | 是 | 过期时间 |
| `display_name` | 否 | 显示名称 |
| `avatar_url` | 否 | 可公开访问的头像地址 |
| `must_change_password` | 是 | 是否必须先修改初始密码 |

### 3.4 身份关联规则

新系统应使用：

```text
主键 = uid + tid
```

不要使用用户名作为稳定主键。用户名可能修改，旧 `user_id` 也只用于兼容存量系统。

建议外部数据库至少保存：

| 字段 | 示例 | 说明 |
| --- | --- | --- |
| `portal_uid` | `1001` | 门户 IAM 用户 ID |
| `portal_user_id` | `1` | 旧门户用户 ID，兼容用 |
| `portal_tenant_id` | `1` | 门户租户 ID |
| `portal_username` | `admin` | 最近一次登录用户名 |
| `last_login_at` | 时间 | 最近一次成功 SSO |

唯一约束建议为：

```sql
UNIQUE (portal_tenant_id, portal_uid)
```

### 3.5 角色和权限的关系

JWT 中的 `roles` 是签发时快照，不是门户的实时权限清单。门户后端会重新查询数据库，
并检查：

- 账号状态；
- 会话状态；
- 当前租户成员关系；
- token `pv` 与数据库 `perm_version`；
- 角色、权限点和拒绝规则。

角色或授权变化后，门户会使旧 access token 在下一次 API 请求时失效。

应用访问授权由门户在签发 SSO code 前实时判断，**不写入 JWT claims**。JWT 继续只承担
身份与会话证明职责；外部应用不应根据 `roles` 自行推断是否已获得门户应用授权。

外部系统如果只做本地 JWT 验签，不会自动感知角色变化或会话撤销。需要实时权限时：

- 服务端携带用户 JWT 调用门户 `GET /api/v1/iam/auth/me`；或
- 可信内网服务调用门户内部鉴权接口 `POST /api/v1/iam/internal/authz/check`。

内部鉴权接口必须使用 `X-Internal-Token`，禁止暴露给浏览器。

---

## 四、SSO 登录流程

### 4.1 未登录用户

```text
1. 浏览器访问外部系统
2. 外部系统发现无会话
3. GET /api/auth/sso-redirect?path=/目标页
4. 外部系统生成 state，并写 HttpOnly state Cookie
5. 302 到门户：
   /login?redirect=<外部 callback?path=...&state=...>
6. 用户在门户完成登录
7. 门户返回 sso_code
8. 浏览器回到外部 callback：
   /api/auth/sso/callback?code=...&path=...&state=...
9. 外部后端校验 state
10. 外部后端调用 POST /api/auth/sso-exchange
11. 外部后端通过 JWKS 验签
12. 外部应用写自己的 HttpOnly Cookie
13. 302 到原本要访问的业务页
```

### 4.2 门户已经登录

```text
/login?redirect=<外部 callback>
  → 门户检查现有会话
  → POST /api/auth/sso-authorize
  → 返回新的 sso_code
  → 回到外部 callback
```

用户不会再次输入密码。

无论用户是刚完成密码登录，还是复用现有门户会话，门户都会在签发 code 前校验：

1. `redirect` 是否为当前租户已注册且启用的应用；
2. 当前账号是否具备 `portal:app:read`；
3. 当前角色是否拥有该应用的资源授权，且未被显式 deny。

任一校验不通过时返回 `403 当前账号无权访问目标应用`，不会调用 code 签发函数。

### 4.3 多租户账号

账号属于多个租户时，第一次登录响应为：

```json
{
  "access_token": "",
  "expires_in": 0,
  "requires_tenant_selection": true,
  "tenant_ticket": "<短期票据>",
  "tenants": [
    {
      "tenant_id": 1,
      "tenant_code": "HZX",
      "is_default": true
    }
  ],
  "user": {
    "id": 1,
    "username": "admin",
    "display_name": "管理员",
    "roles": []
  }
}
```

门户前端完成租户选择后才会获得 access token，并继续签发 SSO code。
外部应用无需直接处理 `tenant_ticket`，但需要兼容登录页短暂停留在租户选择状态。

### 4.4 为什么使用一次性 code

- JWT 不进入浏览器 URL、历史记录、Referer 或代理访问日志。
- code 有效期 60 秒。
- code 使用后立即删除。
- Redis 模式使用 `GETDEL` 原子消费，避免并发重放。
- Redis 不可用时存在单进程内存回退；生产环境应保证 Redis readiness 正常。

---

## 五、接口说明

### 5.1 健康检查

```http
GET /api/health
GET /healthz
```

全部依赖正常时返回 `200`：

```json
{
  "status": "ok",
  "service": "portal-api",
  "checks": {
    "database": { "status": "ok" },
    "redis": { "status": "ok" },
    "jwks": { "status": "ok", "keys": 2 }
  }
}
```

任一依赖异常时返回 `503`，`status` 为 `degraded`。

### 5.2 JWKS

```http
GET /api/v1/iam/.well-known/jwks.json
```

无需鉴权。响应示例：

```json
{
  "keys": [
    {
      "kty": "RSA",
      "use": "sig",
      "alg": "RS256",
      "kid": "rsa-2026-11",
      "n": "<base64url modulus>",
      "e": "AQAB"
    }
  ]
}
```

正常轮换窗口可能包含两把公钥。

### 5.3 门户登录并生成 SSO code

```http
POST /api/auth/login?redirect=<完整URL编码的外部回调地址>
Content-Type: application/json
```

```json
{
  "username": "admin",
  "password": "<密码>"
}
```

成功响应：

```json
{
  "access_token": "<portal-jwt>",
  "token_type": "bearer",
  "expires_in": 1800,
  "user": {
    "id": 1,
    "username": "admin",
    "display_name": "管理员",
    "avatar_url": "http://<门户IP>:6681/static/avatars/example.png",
    "roles": ["admin"]
  },
  "sso_code": "<一次性code>",
  "password_needs_update": false
}
```

注意：

- `access_token` 是门户自己的浏览器会话 token。
- 外部系统必须使用 `sso_code` 在服务端换取自己的 token。
- `password_needs_update` 由旧兼容接口返回；新版 IAM 中对应字段为
  `must_change_password`。

可能错误：

| 状态 | 含义 |
| --- | --- |
| `400` | `redirect` 不是完整地址，或 origin 未绑定当前租户的注册应用 |
| `401` | 用户名或密码错误 |
| `403` | 账号没有有效租户、目标应用已停用，或当前账号无权访问目标应用 |
| `423` | 账号或 IP 因连续失败被临时锁定 |

### 5.4 已登录签发新 code

```http
POST /api/auth/sso-authorize
Authorization: Bearer <门户JWT>
Content-Type: application/json
```

```json
{
  "redirect": "http://<外部应用IP>:<端口>/api/auth/sso/callback"
}
```

响应：

```json
{
  "sso_code": "<一次性code>"
}
```

`redirect` 必填，且必须是指向当前租户唯一启用注册应用的完整 `http(s)` 地址。
服务端会在签发前执行与登录接口相同的应用授权校验。

可能错误：

| 状态 | 含义 |
| --- | --- |
| `400` | 未提供完整回调地址、未匹配注册应用，或 origin 匹配到多个应用 |
| `403` | 目标应用已停用、未启用注册应用 SSO，或当前账号无权访问目标应用 |
| `428` | 账号必须先修改初始密码 |

### 5.5 code 换取 JWT

```http
POST /api/auth/sso-exchange
Content-Type: application/json
```

```json
{
  "code": "<一次性code>"
}
```

成功响应：

```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "user_id": 1,
  "username": "admin",
  "display_name": "管理员",
  "avatar_url": "http://<门户IP>:6681/static/avatars/example.png",
  "roles": ["admin"]
}
```

说明：

- 响应中不包含 `expires_in`；外部应用从 JWT 的 `exp` 判断有效期。
- 响应中的 `user_id` 是旧门户用户 ID；新系统应优先读取 JWT 的 `uid`。
- code 无效、过期、已使用或 Redis 状态丢失时返回 `401`：

```json
{
  "detail": "授权码无效或已过期"
}
```

### 5.6 当前门户用户与权限

```http
GET /api/v1/iam/auth/me
Authorization: Bearer <jwt>
```

主要响应字段：

```json
{
  "id": 1,
  "uid": 1001,
  "username": "admin",
  "display_name": "管理员",
  "email": null,
  "avatar_url": null,
  "status": "active",
  "roles": [
    {
      "id": 1,
      "role_code": "admin",
      "name": "系统管理员",
      "status": "enabled"
    }
  ],
  "permissions": [
    "portal:analytics:read",
    "portal:app:read"
  ],
  "tenant_id": 1,
  "tenant_code": "HZX",
  "must_change_password": false
}
```

该接口会查询数据库当前状态，因此适合高安全级别系统的第二层校验。

### 5.7 门户 refresh

```http
POST /api/v1/iam/auth/refresh
Cookie: portal_refresh=<HttpOnly refresh token>
```

该接口只供门户浏览器自身使用，外部应用不会从 SSO exchange 获得门户 refresh token。

特性：

- refresh token 默认 7 天；
- 每次刷新轮换；
- 同一 token 的并发刷新在短宽限期内可能返回 `409`，客户端应等待后重试；
- 重复使用已消费 token 会撤销 token family 和该用户全部会话，返回 `401`；
- 外部应用 access token 到期后，应重新进入 SSO，门户已登录时会自动签发新 code。

### 5.8 登出与单点退出（SLO）

#### 5.8.1 三个登出入口

| 接口 | 必需凭据 | 影响范围 | 推荐用途 |
|---|---|---|---|
| `POST /api/auth/logout` | `portal_refresh` Cookie | 当前门户会话 | 旧接口兼容 |
| `POST /api/v1/iam/auth/logout` | `portal_refresh` Cookie | 当前门户会话 | 正常单设备退出 |
| `POST /api/v1/iam/auth/logout-all` | Bearer access token | 该用户全部门户会话和 refresh token | 全设备强制下线 |
| `GET /logout`（门户页面） | 门户 Cookie | 当前浏览器门户会话 | 第三方浏览器顶层跳转 |

三个后端登出入口都会清除响应中的：

```text
portal_refresh
portal_session
```

#### 5.8.2 当前门户会话退出

```http
POST /api/v1/iam/auth/logout
Cookie: portal_refresh=<HttpOnly refresh token>
```

响应：

```json
{
  "ok": true
}
```

行为：

1. 按 `portal_refresh` 找到对应数据库会话；
2. 撤销该会话；
3. 撤销该会话下全部 active/used refresh token；
4. 清除 `portal_refresh` 和 `portal_session` Cookie；
5. 后续使用该门户会话的 API 请求立即失效。

特点：

- 不要求 Bearer access token；
- 没有 refresh Cookie 时仍会清 Cookie，可重复调用；
- 只退出当前浏览器会话，不影响该账号其他设备；
- 兼容旧入口 `POST /api/auth/logout`。

#### 5.8.3 注销该用户全部门户会话

```http
POST /api/v1/iam/auth/logout-all
Authorization: Bearer <ACCESS_TOKEN>
```

响应：

```json
{
  "ok": true
}
```

行为：

1. 根据 access token 识别 IAM 用户；
2. 撤销该用户所有未删除的 `iam_user_session`；
3. 撤销该用户所有未撤销的 refresh token；
4. 清除当前浏览器的门户 Cookie；
5. 该用户在电脑、手机、其他浏览器和所有租户中的门户会话全部失效。

该接口影响范围大，外部系统只有明确的“全设备退出”动作才能调用。

#### 5.8.4 本地退出不等于门户单点退出

门户和应用是两个不同来源，例如：

```text
门户：http://192.168.40.194:6690
应用：http://192.168.40.34:9100
```

应用自己的退出接口：

```http
POST http://192.168.40.34:9100/api/auth/logout
```

只能完成：

- 删除应用自己的 `app_session` Cookie；
- 删除应用自己的 state 或其他本地登录缓存；
- 将应用页面切换到未登录状态。

它不会自动：

- 删除门户域下的 `portal_refresh`；
- 删除门户域下的 `portal_session`；
- 撤销数据库中的门户会话；
- 让其他外部应用退出。

因此必须明确产品语义：

| 按钮语义 | 行为 |
|---|---|
| “退出本系统” | 只清本应用 Cookie |
| “退出企业门户” | 清本应用 Cookie，并跳转门户单点退出 |
| “退出全部设备” | 调用 `logout-all`，同时清本应用 Cookie |

#### 5.8.5 为什么应用退出后再次点击登录会直接进入

常见流程：

```text
用户退出 9100
→ 9100 本地 Cookie 已清除
→ 门户 portal_refresh / portal_session 仍然有效
→ 用户再次访问 9100
→ 9100 跳转门户登录
→ 门户发现已有有效会话
→ 门户签发新的 60 秒 SSO code
→ 9100 换取新的 JWT
→ 用户再次进入 9100
```

这不是 JWT 验签失败，也不是 OAuth/SSO state 错误，而是应用只实现了本地退出。

门户当前时间参数：

| 项目 | 默认时间 |
|---|---:|
| access token | 30 分钟 |
| refresh token / `portal_session` | 7 天 |
| 多租户选择 ticket | 5 分钟 |
| 一次性 SSO code | 60 秒 |

只要门户当前会话仍然有效，重新进入应用时就可能自动完成 SSO。

#### 5.8.6 推荐的单点退出流程

推荐使用浏览器顶层跳转，不要从第三方页面直接跨域 `fetch` 门户登出接口。

```text
1. 应用后端或前端清除 app_session
2. 浏览器顶层跳到门户 /logout
3. 门户调用 /api/v1/iam/auth/logout
4. 门户撤销当前 portal session 和 refresh token
5. 门户清除 portal_refresh / portal_session
6. 用户下次进入应用时必须重新完成门户认证
```

示例：

```javascript
async function logoutFromApplication() {
  await fetch("/api/auth/logout", {
    method: "POST",
    credentials: "same-origin",
  });

  window.location.replace("http://192.168.40.194:6690/logout");
}
```

使用顶层跳转的原因：

- `portal_refresh`、`portal_session` 是 HttpOnly Cookie；
- Cookie 只在门户域名下有效；
- 9100 的 JavaScript 不能读取或删除门户 Cookie；
- `SameSite=Lax` 下，跨站 `fetch` 不保证携带门户 Cookie；
- 顶层导航属于浏览器会话操作，门户可以正常接收并清除自己的 Cookie。

当前门户 `/logout` 完成后返回门户登录页。暂未实现标准的
`post_logout_redirect_uri` 自动返回第三方应用；如果需要退出后自动回到 9100，
应在门户增加受白名单约束的 `post_logout_redirect_uri` 参数和相应服务端校验。

#### 5.8.7 全设备退出流程

应用服务端可以使用当前 JWT 调用：

```http
POST /api/v1/iam/auth/logout-all
Authorization: Bearer <PORTAL_ACCESS_TOKEN>
```

适用场景：

- 用户发现账号泄露；
- 修改密码后的主动全设备退出；
- 管理员要求强制下线；
- 用户明确点击“退出全部设备”。

不适用于普通“退出当前应用”，否则会意外退出用户所有门户会话。

如果 JWT 已经超过 30 分钟，应用无法再调用 `logout-all`。此时仍可把浏览器
顶层跳转到门户 `/logout`，退出当前门户会话；已经出现在其他设备上的会话需要
用户重新登录后执行全设备退出，或由管理员撤销会话。

#### 5.8.8 外部应用 JWT 是否立即失效

门户撤销会话后：

- 门户 API 会立即拒绝该 `sid` 对应的会话；
- 应用如果只做本地 RS256 验签，仍可能在 JWT 自然到期前接受旧 token；
- 旧 JWT 最长还能被本地验签接受约 30 分钟，直到 `exp` 到期。

需要立即感知撤销的应用，应至少执行一种方式：

```text
外部应用请求时调用 GET /api/v1/iam/auth/me
```

或由可信服务调用：

```text
POST /api/v1/iam/internal/authz/check
```

对门户 API 的实时校验结果可以做短 TTL 缓存，但 TTL 不应覆盖完整 access token
有效期，否则“立即下线”会退化为最长 30 分钟后生效。

外部应用自己的 `app_session` 不会因为门户登出自动消失，必须同时删除。

#### 5.8.9 单点退出验收用例

| 用例 | 预期 |
|---|---|
| 只调用 9100 `/api/auth/logout` | 9100 本地会话清除，门户仍保持登录 |
| 本地退出后再次点击登录 | 门户会话有效时自动 SSO 进入 |
| 跳转门户 `/logout` | 当前门户会话和 Cookie 被清除 |
| 门户退出后重新进入 9100 | 要求重新输入门户账号密码 |
| 调用 `logout-all` | 该用户所有设备会话失效 |
| 门户会话撤销后访问门户 API | 使用旧 access token 也返回 `401` |
| 应用仅本地验签且不查门户 | 可能继续接受旧 JWT 至 `exp` |

### 5.9 可信内部鉴权

仅限可信内网服务：

```http
POST /api/v1/iam/internal/authz/check
X-Internal-Token: <IAM_INTERNAL_TOKEN>
Content-Type: application/json
```

```json
{
  "user_id": 1001,
  "tenant_id": 1,
  "permission": "portal:app:read"
}
```

响应：

```json
{
  "allowed": true,
  "permissions": ["portal:app:read"],
  "perm_version": 7
}
```

`user_id` 这里是 IAM 用户 ID，即 JWT 的 `uid`，不是旧 `user_id`。

该接口不允许从公网暴露，也不允许写入前端代码。

---

## 六、外部应用最低实现

### 6.1 推荐路由与职责

| 路由 | 方法 | 是否公开 | 说明 |
| --- | --- | --- | --- |
| `/api/auth/sso-redirect` | `GET` | 是 | 创建 state，跳转门户 |
| `/api/auth/sso/callback` | `GET` | 是 | 校验 state，交换和验证 JWT |
| `/api/auth/me` | `GET` | 否 | 返回外部应用当前用户 |
| `/api/auth/logout` | `POST` | 是 | 删除外部应用 Cookie |
| `/logout/portal` | `GET` | 是 | 清除本地 Cookie，并顶层跳转门户 `/logout` |

### 6.2 路径白名单

外部应用的 `path` 参数必须只允许本应用站内路径：

```python
def safe_internal_path(raw: str | None) -> str:
    value = (raw or "/").strip()
    if not value.startswith("/"):
        return "/"
    if value.startswith("//"):
        return "/"
    if "\\" in value:
        return "/"
    return value
```

不要接受：

```text
https://evil.example
//evil.example
/\evil.example
javascript:...
```

门户对注册应用 origin 的校验不替代外部应用的业务路径校验。

### 6.3 state 防护

当前门户 SSO 协议不会返回 OIDC `state`，因此外部应用应在发起登录时创建自己的 state：

1. 生成至少 32 字节随机 state；
2. 将 state 写入外部应用 HttpOnly、短时有效的 Cookie；
3. 将 state 放进门户 `redirect` 的 callback 查询参数；
4. callback 使用常量时间比较校验 state；
5. 无论成功或失败，立即删除 state Cookie。

### 6.4 Cookie 建议

```text
Name: app_session
HttpOnly: true
Secure: HTTPS 环境必须为 true
SameSite: Lax 或 Strict，按实际跳转场景选择
Path: /
Max-Age: 不超过 JWT exp 剩余时间
```

不要将 JWT 明文写入 `localStorage`、页面 URL、HTML 隐藏字段或可读 Cookie。

---

## 七、Python / FastAPI 参考实现

### 7.1 依赖

```bash
pip install "PyJWT[crypto]>=2.10,<3" "httpx>=0.27"
```

### 7.2 配置

```python
import os

PORTAL_PUBLIC_BASE_URL = os.getenv(
    "PORTAL_PUBLIC_BASE_URL", "http://192.168.40.194:6690"
).rstrip("/")
PORTAL_API_BASE_URL = os.getenv(
    "PORTAL_API_BASE_URL", "http://192.168.40.194:6681"
).rstrip("/")
PORTAL_LOGIN_URL = os.getenv(
    "PORTAL_LOGIN_URL", f"{PORTAL_PUBLIC_BASE_URL}/login"
).rstrip("/")
PORTAL_LOGOUT_URL = os.getenv(
    "PORTAL_LOGOUT_URL", f"{PORTAL_PUBLIC_BASE_URL}/logout"
).rstrip("/")
PORTAL_JWKS_URL = os.getenv(
    "PORTAL_JWKS_URL",
    f"{PORTAL_API_BASE_URL}/api/v1/iam/.well-known/jwks.json",
)
PORTAL_ISSUER = os.getenv("PORTAL_ISSUER", "portal")
PORTAL_AUDIENCE = os.getenv("PORTAL_AUDIENCE", "portal")

SSO_CALLBACK_URL = os.getenv(
    "SSO_CALLBACK_URL",
    "http://<外部应用IP>:<端口>/api/auth/sso/callback",
).rstrip("/")
APP_SESSION_COOKIE = os.getenv("APP_SESSION_COOKIE", "app_session")
APP_STATE_COOKIE = os.getenv("APP_STATE_COOKIE", "app_sso_state")
APP_COOKIE_SECURE = os.getenv("APP_COOKIE_SECURE", "false").lower() == "true"
```

### 7.3 JWT 验签

```python
import jwt
from jwt import PyJWKClient

from app.config import (
    PORTAL_AUDIENCE,
    PORTAL_ISSUER,
    PORTAL_JWKS_URL,
)

jwks_client = PyJWKClient(PORTAL_JWKS_URL)


def verify_portal_token(token: str) -> dict:
    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=PORTAL_AUDIENCE,
            issuer=PORTAL_ISSUER,
            options={
                "require": [
                    "exp",
                    "iat",
                    "iss",
                    "aud",
                    "sub",
                    "uid",
                    "tid",
                    "sid",
                    "pv",
                    "jti",
                ]
            },
            leeway=30,
        )
    except jwt.PyJWTError as exc:
        raise ValueError("门户令牌无效或已过期") from exc

    if not payload.get("uid") or not payload.get("tid"):
        raise ValueError("门户令牌缺少身份或租户信息")
    return payload
```

生产环境应：

- 启用 HTTPS 后使用 HTTPS JWKS 地址；
- 缓存 JWKS，不要每个请求都远程下载；
- 遇到未知 `kid` 时刷新一次 JWKS；
- 允许少量时钟偏差，例如 30 秒；
- 不在错误页输出完整 token。

### 7.4 SSO 路由

```python
import hmac
import secrets
from urllib.parse import quote

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.config import (
    APP_COOKIE_SECURE,
    APP_SESSION_COOKIE,
    APP_STATE_COOKIE,
    PORTAL_API_BASE_URL,
    PORTAL_LOGIN_URL,
    PORTAL_LOGOUT_URL,
    SSO_CALLBACK_URL,
)
from app.security import verify_portal_token

router = APIRouter(prefix="/api/auth", tags=["auth"])


def safe_internal_path(raw: str | None) -> str:
    value = (raw or "/").strip()
    if not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    return value


@router.get("/sso-redirect")
def sso_redirect(path: str = "/"):
    target = safe_internal_path(path)
    state = secrets.token_urlsafe(32)
    callback = (
        f"{SSO_CALLBACK_URL}"
        f"?path={quote(target, safe='')}"
        f"&state={quote(state, safe='')}"
    )
    login_url = f"{PORTAL_LOGIN_URL}?redirect={quote(callback, safe='')}"
    response = RedirectResponse(login_url, status_code=302)
    response.set_cookie(
        APP_STATE_COOKIE,
        state,
        max_age=300,
        httponly=True,
        secure=APP_COOKIE_SECURE,
        samesite="lax",
        path="/api/auth",
    )
    return response


@router.get("/sso/callback")
async def sso_callback(
    request: Request,
    code: str = "",
    path: str = "/",
    state: str = "",
):
    target = safe_internal_path(path)
    expected_state = request.cookies.get(APP_STATE_COOKIE, "")
    if not expected_state or not hmac.compare_digest(expected_state, state):
        return RedirectResponse(
            f"/api/auth/sso-redirect?path={quote(target, safe='')}",
            status_code=302,
        )
    if not code:
        return RedirectResponse(
            f"/api/auth/sso-redirect?path={quote(target, safe='')}",
            status_code=302,
        )

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            exchange = await client.post(
                f"{PORTAL_API_BASE_URL}/api/auth/sso-exchange",
                json={"code": code},
            )
        exchange.raise_for_status()
        token = exchange.json()["access_token"]
        payload = verify_portal_token(token)
    except (httpx.HTTPError, KeyError, ValueError):
        return RedirectResponse(
            f"/api/auth/sso-redirect?path={quote(target, safe='')}",
            status_code=302,
        )

    now = __import__("time").time()
    max_age = max(1, int(payload["exp"] - now))
    response = RedirectResponse(target, status_code=302)
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        APP_SESSION_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        secure=APP_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    response.delete_cookie(APP_STATE_COOKIE, path="/api/auth")
    return response
```

### 7.5 当前用户

```python
from fastapi import Depends, HTTPException, Request, status


def get_current_user(request: Request) -> dict:
    token = request.cookies.get(APP_SESSION_COOKIE, "")
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "未登录")
    try:
        return verify_portal_token(token)
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录已过期") from exc


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return {
        "uid": user["uid"],
        "tenant_id": user["tid"],
        "username": user["sub"],
        "display_name": user.get("display_name"),
        "roles": user.get("roles", []),
        "avatar_url": user.get("avatar_url"),
    }


@router.post("/logout")
def logout():
    from fastapi.responses import JSONResponse

    response = JSONResponse({"ok": True})
    response.delete_cookie(APP_SESSION_COOKIE, path="/")
    return response


@router.get("/logout/portal")
def logout_portal():
    """Clear the local application session, then leave the portal session."""
    from fastapi.responses import RedirectResponse

    response = RedirectResponse(PORTAL_LOGOUT_URL, status_code=302)
    response.delete_cookie(APP_SESSION_COOKIE, path="/")
    response.delete_cookie(APP_STATE_COOKIE, path="/api/auth")
    return response
```

前端按钮应根据产品语义选择：

```text
仅退出本系统   → POST /api/auth/logout
退出企业门户   → GET /logout/portal，浏览器顶层跳转
退出全部设备   → 服务端调用门户 /api/v1/iam/auth/logout-all，再清本地 Cookie
```

---

## 八、Node.js / Express 验签示例

依赖：

```bash
npm install express cookie-parser jsonwebtoken jwks-rsa axios
```

```javascript
const jwt = require("jsonwebtoken");
const jwksClient = require("jwks-rsa");

const PORTAL_JWKS_URL =
  process.env.PORTAL_JWKS_URL ||
  "http://192.168.40.194:6681/api/v1/iam/.well-known/jwks.json";
const PORTAL_ISSUER = process.env.PORTAL_ISSUER || "portal";
const PORTAL_AUDIENCE = process.env.PORTAL_AUDIENCE || "portal";

const client = jwksClient({
  jwksUri: PORTAL_JWKS_URL,
  cache: true,
  rateLimit: true,
});

function getSigningKey(header, callback) {
  if (!header.kid) {
    return callback(new Error("missing kid"));
  }
  client.getSigningKey(header.kid, (error, key) => {
    if (error) return callback(error);
    callback(null, key.getPublicKey());
  });
}

function verifyPortalToken(token) {
  return new Promise((resolve, reject) => {
    jwt.verify(
      token,
      getSigningKey,
      {
        algorithms: ["RS256"],
        issuer: PORTAL_ISSUER,
        audience: PORTAL_AUDIENCE,
        clockTolerance: 30,
      },
      (error, payload) => {
        if (error) return reject(error);
        if (!payload.uid || !payload.tid) {
          return reject(new Error("missing portal identity"));
        }
        resolve(payload);
      }
    );
  });
}
```

Node 方案中的 SSO redirect、callback 和 HttpOnly Cookie 流程与 Python 示例一致。

---

## 九、回调地址与注册应用校验

### 9.1 服务端校验规则

门户在生成 SSO code 前执行注册应用与资源授权校验：

1. SSO code 回调必须使用完整 `http(s)` URL，站内相对路径不签发 code；
2. 回调 URL 的 origin 必须在当前租户应用注册表中唯一匹配一个已启用应用；
3. `SSO_ALLOW_REGISTERED_APPS` 必须为 `true`；
4. 当前账号必须具备 `portal:app:read`；
5. 当前账号的角色必须拥有目标应用资源授权，显式 deny 优先；
6. 注册应用的“查看全部应用”权限必须显式拥有 `portal:app:read:all`；
   `portal:app:manage` 只管理应用注册信息，不代表有业务访问权。

origin 精确到：

```text
scheme://host[:port]
```

以下都是不同 origin：

```text
http://192.168.40.194:9091
https://192.168.40.194:9091
http://192.168.40.194:9092
```

### 9.2 接入配置要求

```env
SSO_ALLOW_REGISTERED_APPS=true
```

注意事项：

- 先通过门户应用管理注册目标系统并填写真实应用 URL；
- 同一租户不要让多个应用使用同一个 origin；
- 应用停用后，门户会拒绝新的 SSO code；
- 为目标角色配置该应用的资源授权；
- 仅配置 `SSO_ALLOWED_ORIGINS` 不能绕过注册应用和资源授权校验；
- 每个外部应用只使用稳定、专用的 callback 路径；
- 门户只校验 origin，callback 路径安全仍由外部应用负责。

---

## 十、会话、权限与撤销

### 10.1 门户内部

门户每次使用 access token 时会检查：

```text
JWT 签名和 exp
  → sid 对应会话是否 active
  → tid 是否与会话当前租户一致
  → uid 是否与会话用户一致
  → 用户和租户成员是否 active
  → pv 是否等于数据库 perm_version
```

角色和权限关系变化会通过数据库触发器递增 `perm_version`，使旧 token 返回 `401`。

### 10.2 外部应用

本地 JWKS 验签能判断：

- token 是否由门户签发；
- token 是否过期；
- 签发时用户、租户、角色和权限版本。

本地验签不能主动判断：

- 门户会话是否已被撤销；
- 用户是否刚被停用；
- 角色是否刚被修改；
- 权限版本是否已变化。

高安全级别外部应用应：

- 缩短自己的业务会话；
- 在敏感操作前调用门户 `GET /api/v1/iam/auth/me`；
- 或由可信内网服务使用内部鉴权接口；
- 对 `401` 立即清理外部会话并重新 SSO。
- 在“退出企业门户”动作中清除本地 Cookie 并顶层跳转门户 `/logout`；
- 不能把关闭第三方页面或清除第三方 Cookie 当作门户单点退出。

### 10.3 权限编码建议

门户权限点采用：

```text
module:resource:action
```

示例：

```text
portal:app:read
portal:app:manage
portal:vm:read
portal:vm:connect
iam:audit:read
```

角色可以用于外部应用的粗粒度展示，但最终业务权限应由外部应用自己的授权模型决定。
不要把门户 `roles` 直接等同于外部系统管理员权限。

---

## 十一、环境配置

### 11.1 门户环境变量

```env
PORTAL_HOST=192.168.40.194
PORTAL_API_PORT=6681
PORTAL_PUBLIC_BASE_URL=http://192.168.40.194:6690

JWT_PRIVATE_KEY_PATH=/run/secrets/jwt_private.pem
JWT_PUBLIC_KEY_PATH=/run/secrets/jwt_public.pem
JWT_NEXT_PRIVATE_KEY_PATH=/run/secrets/jwt_next_private.pem
JWT_NEXT_PUBLIC_KEY_PATH=/run/secrets/jwt_next_public.pem
JWT_KEY_ID=rsa-2026-11
JWT_NEXT_KEY_ID=rsa-2027-01
JWT_ISSUER=portal
JWT_AUDIENCE=portal

IAM_ACCESS_TTL_SECONDS=1800
IAM_REFRESH_TTL_SECONDS=604800
IAM_COOKIE_SECURE=false
IAM_COOKIE_DOMAIN=

SSO_ALLOW_REGISTERED_APPS=true
# 目标应用必须在门户应用管理中注册，并为角色配置应用资源授权

REDIS_URL=redis://redis:6379/0
IAM_INTERNAL_TOKEN=<足够长的随机值>
```

生产 HTTPS 环境：

```env
IAM_COOKIE_SECURE=true
```

### 11.2 外部应用环境变量

```env
PORTAL_PUBLIC_BASE_URL=http://192.168.40.194:6690
PORTAL_API_BASE_URL=http://192.168.40.194:6681
PORTAL_LOGIN_URL=http://192.168.40.194:6690/login
PORTAL_JWKS_URL=http://192.168.40.194:6681/api/v1/iam/.well-known/jwks.json
PORTAL_ISSUER=portal
PORTAL_AUDIENCE=portal

SSO_CALLBACK_URL=http://<外部应用IP>:<端口>/api/auth/sso/callback
APP_SESSION_COOKIE=app_session
APP_STATE_COOKIE=app_sso_state
APP_COOKIE_SECURE=false
```

外部应用**不需要**：

- `JWT_SECRET`；
- 门户私钥；
- 门户 refresh token；
- 门户数据库连接。

### 11.3 旧变量说明

| 变量 | 状态 |
| --- | --- |
| `JWT_SECRET` | 仅供旧 HS256 验签和极少数兼容逻辑，不应发给新接入方 |
| `JWT_EXPIRE_MINUTES` | 旧兼容模块变量；新 IAM token 使用 `IAM_ACCESS_TTL_SECONDS` |
| `AUTH_LEGACY_HS256_ENABLED` | 迁移开关，全部系统迁移完成后应设为 `false` |
| `JWT_ALGORITHM` | 旧兼容代码变量，不是新接入协议配置 |

---

## 十二、联调命令

### 12.1 健康检查

```bash
curl -fsS "http://<门户IP>:6681/api/health"
```

### 12.2 JWKS

```bash
curl -fsS \
  "http://<门户IP>:6681/api/v1/iam/.well-known/jwks.json"
```

### 12.3 登录并获得 SSO code

```bash
curl -sS -X POST \
  "http://<门户IP>:6681/api/auth/login?redirect=http%3A%2F%2F%3C外部应用IP%3E%3A%3C端口%3E%2Fapi%2Fauth%2Fsso%2Fcallback" \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"<密码>"}'
```

从响应中提取 `sso_code`。

### 12.4 用 code 换 JWT

```bash
curl -sS -X POST \
  "http://<门户IP>:6681/api/auth/sso-exchange" \
  -H "Content-Type: application/json" \
  -d '{"code":"<sso_code>"}'
```

### 12.5 验证 JWT

```bash
TOKEN="<access_token>"

curl -fsS \
  "http://<门户IP>:6681/api/v1/iam/auth/me" \
  -H "Authorization: Bearer ${TOKEN}"
```

### 12.6 必测负向场景

| 场景 | 预期 |
| --- | --- |
| 站内相对路径请求 SSO code | `400` |
| 未在应用注册表登记的目标 origin | `400 回调地址未绑定已注册应用` |
| 已停用的注册应用 | `403 目标应用已停用` |
| 访客访问未授权应用 | `403 当前账号无权访问目标应用`，且不产生 code |
| 同一 origin 对应多个注册应用 | `400` |
| 同一 code 第二次交换 | `401 授权码无效或已过期` |
| JWT 使用 HS256 | 验签失败 |
| JWT `kid` 不存在 | 验签失败或刷新 JWKS 后失败 |
| JWT `aud` 不匹配 | 验签失败 |
| JWT 过期 | `401` |
| 账号被停用后调用门户 API | `401` |
| 权限版本变化后旧 token | `401 权限已变更，请重新登录` |
| 强制改密账号调用普通业务 API | `428 必须先修改初始密码` |

---

## 十三、常见问题

### 13.1 登录后回跳 400

检查：

- callback URL 是否完整 URL 编码；
- 目标应用是否已在当前门户租户的“应用管理”中注册并启用；
- 同一租户是否存在多个应用使用相同 origin；
- `http` 与 `https` 是否混用；
- 端口是否一致；
- 是否错误地在 origin 末尾添加了 `/`。

### 13.1.1 登录后回跳 403

检查：

- 当前账号是否具备 `portal:app:read`；
- 当前角色的“应用可见范围/资源授权”是否包含目标应用；
- 是否存在针对目标应用的显式 deny；
- 目标应用是否已停用；
- 是否使用了错误的租户或账号。

`403` 属于预期的授权拒绝，不是 JWT 验签失败，也不应让外部应用反复回跳登录页。
门户会显示无权访问提示，不签发 SSO code。

### 13.2 code 换 token 返回 401

检查：

- code 是否超过 60 秒；
- code 是否已经被交换过；
- 门户 Redis 是否健康；
- 是否多实例部署但 Redis 不可用；
- 同一浏览器是否重复回放 callback。

### 13.3 JWT 验签失败

检查：

- 只使用 `RS256`；
- 通过 JWT header 的 `kid` 选择 JWKS 公钥；
- `issuer` 是否为 `portal`；
- `audience` 是否为 `portal`；
- 服务器时间是否正确；
- 是否误用了旧 `JWT_SECRET`；
- 是否把 JWKS 的 `n/e` 当成了 PEM。

### 13.4 登录响应要求选择租户

这是正常的多租户流程，不是登录失败。门户登录页会显示租户选择；
外部应用无需自行实现租户选择，只需要让登录流程停留在门户完成。

### 13.5 角色修改后外部系统仍有旧权限

外部系统如果只做本地 JWT 验签，旧 token 中的 `roles` 仍是签发时快照。
应缩短会话、调用门户 me 接口或在可信内网使用内部鉴权接口。

### 13.6 页面不断跳回登录

检查：

- 外部 callback 是否成功写入 Cookie；
- Cookie 的 Domain / Path / Secure / SameSite 是否适合当前地址；
- 外部 API 是否在收到 `401` 后清理 Cookie；
- 交换 code 和验签是否都成功；
- 代理是否缓存了 callback 响应。

callback 响应建议：

```http
Cache-Control: no-store
```

### 13.7 第三方退出后再次点击登录又自动进入

检查：

- 第三方退出是否只清除了自己的 `app_session`；
- 门户 `portal_refresh` / `portal_session` 是否仍然存在；
- 门户数据库中的 `iam_user_session` 是否仍然 active；
- 是否误以为第三方 `/api/auth/logout` 会清除门户 Cookie；
- 是否使用了跨域 `fetch`，导致门户 Cookie 没有参与登出。

如果门户页面地址是 `http://192.168.40.194:6690`，第三方应用地址是
`http://192.168.40.34:9100`，第三方 JavaScript 不能清除门户域下的 HttpOnly
Cookie。应使用浏览器顶层跳转：

```javascript
window.location.replace("http://192.168.40.194:6690/logout");
```

如果只调用第三方自身的 `/api/auth/logout`，门户会话仍有效，再次进入第三方时
会自动签发新的 SSO code，这是正常 SSO 行为，不是 JWT 验签失败。

---

## 十四、安全要求

### 14.1 必须执行

- 外部系统只使用 JWKS 公钥，不共享门户私钥或 `JWT_SECRET`。
- 固定允许算法为 `RS256`，禁止 token 自报算法。
- 校验 `iss`、`aud`、`exp`、`iat` 和必需 claims。
- 使用外部应用自己的 HttpOnly Cookie。
- HTML 应用使用 state 防登录 CSRF。
- code 只由后端交换，不写入页面正文。
- callback path 只允许外部应用站内路径。
- 日志脱敏 JWT、code、密码、refresh token 和完整 Authorization。
- 内部鉴权 token 不出内网。

### 14.2 密钥和证书

- 私钥只挂载到 `portal-api`。
- 私钥和旧 `JWT_SECRET` 不提交 Git。
- JWKS 公钥可以公开。
- 启用 HTTPS 后，所有生产 origin 应使用 `https`。
- 轮换时至少保留旧公钥到所有旧 access token 过期。

### 14.3 当前协议边界

- 当前 `aud` 统一为 `portal`，尚未按外部应用拆分成独立 audience。
- 当前没有通用的 token introspection/JWT 黑名单查询端点；会话撤销通过门户
  `/logout`、`/logout-all`、账号停用和管理员操作完成。
- 当前 `/logout` 完成后返回门户登录页，尚未支持 `post_logout_redirect_uri`
  自动返回第三方应用。
- 当前门户不签发 OIDC `state/nonce`，由外部应用自行补充 state。
- 当前 SSO callback 校验完整回调地址对应的已注册应用及账号应用授权，
  不校验具体 callback 路径；路径安全仍由外部应用负责。
- 外部应用仍应建立自己的 CSRF、CORS、CSP、审计和权限体系。

---

## 十五、从旧 HS256 迁移

旧接入系统升级步骤：

1. 增加 `PORTAL_JWKS_URL`。
2. 删除外部应用对门户 `JWT_SECRET` 的依赖。
3. 将 JWT 验签算法固定为 `RS256`。
4. 增加 `iss=portal`、`aud=portal` 校验。
5. 改用 JWT `uid + tid` 关联用户。
6. 将 Cookie 有效期限制在 access token 剩余有效期内。
7. 完成回跳、code 重放、过期、错误签名和权限变化测试。
8. 所有调用方迁移后，将门户 `AUTH_LEGACY_HS256_ENABLED=false`。
9. 确认无 HS256 请求后再删除旧共享密钥配置。

迁移期间可以临时继续接受旧 token，但不得为旧 token 延长过期时间。

---

## 十六、相关文档

- [IAM 一期运行手册](docs/iam-phase1-runbook.md)
- [IAM/RBAC 与资源授权模型](docs/iam-rbac-resource-authorization-migration.md)
- [平台 V1-A 上线记录](docs/platform-v1a-deployment-20261121.md)
- [平台 V1-B 本地服务记录](docs/platform-v1b-local-services-20261122.md)
- [外部接入任务清单](接入JWT方案任务列表_20260902_164904.md)

---

_v3.0 于 2026-11-24 按 `saas_jx_system` 当前认证实现重构。新接入优先使用
RS256 + JWKS、一次性 SSO code、`uid + tid` 身份关联和外部应用自己的 HttpOnly 会话。_
