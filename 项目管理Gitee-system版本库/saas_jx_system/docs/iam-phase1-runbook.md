# IAM 一期运行手册

## 已落地能力

- Alembic `0001` 旧库基线、`0002` IAM DDL、`0003` VM 密文字段、`0004` 权限种子、`0005` 存量迁移。
- RS256 access token、双 `kid`、JWKS、HttpOnly refresh cookie、MySQL-free 会话落库。
- 用户名密码登录、1/N 租户选择、切换租户、登出、修改密码、强制改密。
- IAM 用户/角色/权限/审计管理 API。
- 旧 `/api/auth/*` 和 `/api/users|roles|apps|vms` 兼容层。
- 旧账号 `legacy_user_id`、旧角色 `legacy_role_id` 与旧门户表影子同步。
- Fernet 历史 VM 密码读取兼容，新写入 AES-256-GCM；21 个存量密文已迁移。

## 部署顺序

```text
确认正式库 192.168.40.140:5432/portal 可连接 → pg_dump
→ alembic stamp 0001（仅存量库）→ alembic upgrade head
→ python -m app.iam.vm_migrate
→ 有明确初始管理员凭据时：BOOTSTRAP_ADMIN_PASSWORD=... python -m app.iam.bootstrap
→ docker compose up -d --build
```

空库直接从 `alembic upgrade head` 开始，不能把存量库的 `stamp` 用在空库上。

2026-11-19 已完成从 `192.168.40.194:6682` 到
`192.168.40.140:5432` 的全量数据切换。目标库通过逐表行数与内容哈希校验，
Alembic 为 `0006 (head)`。旧本地 `portal-db` 和 `portal_pgdata` 保留作为回滚资产，
正常 `docker compose up` 不再启动旧数据库。

## 必填配置

- `JWT_SECRET`：仅用于过渡期 HS256 验签与飞书 OAuth state，不能使用模板值。
- `JWT_PRIVATE_KEY_PATH`、`JWT_PUBLIC_KEY_PATH`、下一把密钥路径：不能提交 Git。
- `DB_HOST`、`DB_PORT`、`DB_NAME`、`DB_USER`、`DB_PASSWORD`：正式 PostgreSQL 连接配置。
- `SSO_ALLOW_REGISTERED_APPS=true`：自动信任应用注册表中已有的内网 origin。同一
  `scheme + host + port` 下的所有应用只算一个 origin，不需要逐个应用添加。
- `SSO_ALLOWED_ORIGINS`：仅填应用注册表之外的例外 origin，逗号分隔。
- `IAM_INTERNAL_TOKEN`：服务间鉴权，不能为空。
- `VM_PASSWORD_ENCRYPTION_KEY`：旧 Fernet 兼容密钥。
- `VM_AES_GCM_KEY`：可选；不设置时从 Fernet key 派生 32-byte AES key。

## 验收命令

```text
GET  /api/health
GET  /api/v1/iam/.well-known/jwks.json
POST /api/v1/iam/auth/login
POST /api/v1/iam/auth/refresh
GET  /api/v1/iam/auth/me
GET  /api/apps
GET  /api/vms
GET  /api/roles
GET  /api/users?page=1&page_size=5
```

至少验证：

1. 单租户登录直接拿到 access，refresh cookie 存在。
2. 5 个标签页同时过期只有一个 refresh 成功，其余重试或广播新 access。
3. `portal_session=1` 只让页面进入刷新流程，不能携带角色授权。
4. 普通用户只看到旧 `user` 角色授权的应用/VM，不能看到旧 `gm` 的 20 个应用和 21 台 VM。
5. 角色权限修改后旧 access 在下一次请求返回 401，并重新登录。
6. `sso-authorize` 对白名单外 redirect 返回 400。
7. `sys_audit_log_pdefault` 行数为 0。

## 回滚

- 应用先回滚前端和 API 镜像，保留 IAM 新增表。
- 旧 `users/roles/user_roles` 在观察期内不删除，旧业务表仍可回读。
- 切库故障从 `backups/portal_target_pre_overwrite_20261119.dump` 恢复目标库旧副本，
  或将 Compose 的 `DATABASE_URL` 临时切回旧本地 `portal-db:5432`。
- 切换后若新库已产生写入，回退旧库会丢失这些新数据；必须先冻结写入并完成导出。
- 常规数据库故障从正式库定时备份或 PITR 恢复，不再依赖本地容器备份。
- VM 密钥迁移后回滚必须从密文迁移前备份恢复，不能把明文写回。

