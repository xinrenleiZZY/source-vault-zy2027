# 当前门户实际架构

更新时间：2026-12-11

## 1. 请求链路

```text
局域网浏览器
  → Windows 共享 Nginx :6690
  → portal-v1-edge :18080
  → portal-web :3000 / portal-api :8000

portal-api
  → PostgreSQL 192.168.40.140:5432/portal
  → portal-redis
  → Skill 管理中心 192.168.40.34:3002
  → 其他业务数据源和外部 API
```

Windows Nginx 是多系统共享实例。门户只拥有：

- `deploy/nginx/portal.conf`
- 门户自己的安装、校验和回滚脚本

共享的 `C:\nginx-1.31.3\conf\nginx.conf`、Nginx 程序、日志、证书和其他 server 不进入门户仓库。

## 2. 应用组件

| 组件 | 职责 |
| --- | --- |
| `portal-web` | Next.js 页面、客户端路由、AuthProvider、应用/VM/搜索/管理页面 |
| `portal-api` | FastAPI、IAM、门户资源、统计、通知、搜索和 Skill 网关 |
| `portal-v1-edge` | 容器内 Nginx，按 `/api`、`/static`、`/docs` 分流 |
| `portal-redis` | 会话限流、Principal 缓存、刷新幂等结果、统计缓存 |
| `xiaohui-bot` | 飞书 WebSocket 机器人和门户 API 客户端 |
| `portal-v1-flow` | 审批流程服务 |
| `portal-v1-file` | 文件服务 |

## 3. 身份与权限

```text
refresh cookie
  → /api/v1/iam/auth/refresh
  → Access Token
  → get_principal()
  → resolve_principal_from_access()
  → Principal + Redis 权限快照
  → get_current_user()
  → 旧 users 表只读兼容对象
```

约束：

- 每个业务请求只解析一次 Principal；
- JWT 不直接信任角色判断，数据库会话和 `perm_version` 为权威；
- `get_current_user()` 不再同步旧用户表，不再在 GET 中提交写事务；
- 旧 `users/roles/user_roles/app_roles/vm_roles` 暂时保留，只读兼容。

## 4. 首屏数据

```text
portal-web
  → GET /api/portal/bootstrap
      用户、租户、应用目录、未读数
  → GET /api/portal/dashboard
      收藏、虚拟机、统计
  → GET /api/notifications
  → POST /api/analytics/presence
```

侧边栏、顶部栏和仪表盘共享 Provider 数据，不再分别请求 `/api/auth/me`。

## 5. 资源权限

- 应用与虚拟机可见性由 `IAMResourceGrant` 决定；
- 用户当前角色 ID 由 Principal 桥接上下文提供；
- 资源列表查询显式禁用旧 ORM 的应用/虚拟机关系加载；
- 收藏列表按类型批量计算可见 ID，不逐收藏逐资源鉴权。

## 6. 数据库

| 项目 | 当前值 |
| --- | --- |
| PostgreSQL | 16.16 |
| Alembic | 0037 |
| 正式数据库 | `192.168.40.140:5432/portal` |
| 备份 | 本地 flow/file 数据库每日备份；40.140 暂因全库导出权限未授权而停用 |

- 本地备份恢复验证：flow/file 各 5 张表；
- 备份健康检查已恢复 healthy；

## 7. 性能基线

2026-12-11 优化后：

- 仪表盘首屏 API：16 → 7；
- 首个 `/api/auth/me` 重复：4 → 0（Provider 使用 bootstrap）；
- 用户列表：约 1.5–1.8 s → 约 0.24–0.37 s；
- `/api/portal/dashboard` P50 约 130 ms，缓存命中时更低；
- 2 个 API worker；
- 登录页资源约 788 KiB → 约 214 KiB。

完整复测见 `tests/performance/README.md`。
