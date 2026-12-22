# IAM 安全加固与数据范围实施说明

> 更新日期：2026-11-24  
> 数据库版本：Alembic `0024`

## 1. flow-svc 服务令牌

flow-svc 除 `/healthz` 外的全部接口均要求：

```http
X-Internal-Token: <IAM_INTERNAL_TOKEN>
```

portal-api 调用 flow-svc 时自动携带该令牌。未携带或令牌错误返回 `401`。

运维要求：

- `IAM_INTERNAL_TOKEN` 必须是高熵随机值；
- 只在 portal-api 和 flow-svc 容器环境中配置；
- 不把令牌下发到浏览器、第三方前端或普通业务应用；
- 轮换令牌后同时重启 portal-api 和 flow-svc。

## 2. JWT、Cookie 与 HTTPS

当前旧 HS256 已关闭：

```text
AUTH_LEGACY_HS256_ENABLED=false
```

当前内网 HTTP 部署仍使用：

```text
IAM_COOKIE_SECURE=false
PORTAL_REQUIRE_HTTPS=false
```

正式启用 HTTPS 时：

1. 使用 `deploy/nginx/portal-https.conf.example` 配置证书和 HSTS；
2. 设置 `PORTAL_REQUIRE_HTTPS=true`；
3. 设置 `IAM_COOKIE_SECURE=true`；
4. 确认 Nginx 转发 `X-Forwarded-Proto: https`；
5. 重启 portal-api 和 portal-web；
6. 验证 HTTP 登录返回“必须通过 HTTPS 访问认证接口”。

不要在没有 HTTPS 的情况下设置 `IAM_COOKIE_SECURE=true`，否则浏览器不会回传 Refresh Cookie。

## 3. PostgreSQL RLS

以下表启用了 `ENABLE + FORCE ROW LEVEL SECURITY`：

```text
apps
vms
favorites
user_presence
visitor_events
vm_connection_sessions
notifications
portal_announcement
portal_announcement_recipient
iam_resource_grant
iam_account_upgrade_request
iam_permission_import_exemption
```

统一策略：

```sql
tenant_id = current_setting('app.tenant_id')::bigint
```

portal-api 在认证成功后设置：

```sql
SELECT set_config('app.tenant_id', '<tenant_id>', false);
```

请求结束前会重置该会话变量。

默认拒绝：

```text
未设置 app.tenant_id → 受 RLS 保护的表返回 0 行
```

直接运行数据库脚本或管理工具时，必须先设置当前租户：

```sql
SELECT set_config('app.tenant_id', '1', false);
```

## 4. Principal 权限缓存

缓存键：

```text
iam:principal:v1:<tenant_id>:<user_id>:<perm_version>
```

缓存内容仅包括：

- 租户编码；
- 角色编码；
- 有效权限点；
- deny 权限点。

以下内容仍每次查数据库：

- 登录会话是否有效；
- 用户是否停用；
- 租户成员关系是否存在；
- Token 与当前租户是否一致。

权限变更会递增 `perm_version`，从而自动切换到新缓存键。

```text
IAM_PRINCIPAL_CACHE_TTL_SECONDS=300
```

## 5. 组织与数据范围

新增表：

```text
iam_org
iam_user_org
iam_role_data_scope
iam_user_data_scope
iam_object_grant
```

新增权限：

```text
iam:org:read
iam:org:manage
iam:data-scope:read
iam:data-scope:assign
```

### 组织 API

```text
GET    /api/v1/iam/orgs
POST   /api/v1/iam/orgs
PATCH  /api/v1/iam/orgs/{org_id}
DELETE /api/v1/iam/orgs/{org_id}
GET    /api/v1/iam/users/{user_id}/orgs
PUT    /api/v1/iam/users/{user_id}/orgs
```

### 角色数据范围 API

```text
GET /api/v1/iam/roles/{role_id}/data-scopes
PUT /api/v1/iam/roles/{role_id}/data-scopes
GET /api/v1/iam/users/{user_id}/data-scopes
PUT /api/v1/iam/users/{user_id}/data-scopes
GET /api/v1/iam/auth/me/data-scope?resource_code=<resource>
POST /api/v1/iam/auth/me/object-permissions:batch
```

支持的数据范围：

```text
self
department
department_tree
tenant
all
```

支持字段掩码，例如：

```json
{
  "email": true
}
```

当前用户列表接口已应用组织数据范围，并支持邮箱脱敏。第三方业务系统可以调用
`/api/v1/iam/auth/me/data-scope` 获取当前用户的数据范围上下文，再在自身查询中执行过滤。
用户级 allow/deny、有效期和对象授权接入见
[DS 数据权限与对象授权接入指南](59-DS数据权限与对象授权接入指南.md)。

## 6. 敏感权限防提权

只有平台管理员可以分配以下敏感权限：

```text
*
iam:permission:assign
iam:tenant:manage
iam:data-scope:assign
iam:role:assign
```

非平台管理员不能修改自己所属角色的权限，也不能给自己授予限时免审权。

## 7. 旧接口权限统一

用户角色分配已从错误的 `iam:user:update` 迁移为：

```text
iam:role:assign
```

用户资料修改、停用和密码重置分别按以下权限检查：

```text
iam:user:update
iam:user:disable
iam:user:reset-password
iam:user:delete
iam:user:purge
```

用户修改、租户解绑和账号级永久删除已拆分：

- `iam:user:update`：修改用户资料；
- `iam:user:delete`：只解绑当前租户，账号及其他租户保留；
- `iam:user:purge`：账号级永久删除，关闭全部租户成员关系和会话。

仅拥有 `iam:user:update` 不能解绑或删除用户。

租户删除使用 `iam:tenant:delete`，并由后端额外校验 `admin` 角色。任何
其他角色即使获得该权限码也不能删除租户。当前正在使用的租户和仍有下级
租户的租户不能删除。删除采用逻辑关闭，保留审计和引用完整性。

