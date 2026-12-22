# 2026-12-11 性能与目录治理实施摘要

## 1. 完成范围

本次按五步执行：

1. 完成 P0/P1 性能修复；
2. 同步门户 Nginx 配置基线；
3. 补充版本、架构、ADR 和性能测试；
4. 将 Web/API/Bot 移入 `portal/apps/*`；
5. 迁移独立产品并归档旧源码、旧设计和无用备份。

## 2. 性能改造

### 身份与用户

- `get_current_user()` 复用 `get_principal()`，每请求只解析一次 Principal；
- 旧用户加载改为只读，不再在 GET 中同步旧表和 commit；
- 用户列表改为分页、成员、角色批量查询；
- 用户页初始加载入口合并为一个；
- 用户页从 PortalAuthProvider 读取权限，不再请求 `/api/auth/me`。

结果：

| 指标 | 改造前 | 改造后 |
| --- | ---: | ---: |
| `/api/users` SQL | 197 | 10 |
| `/api/users` 单请求 | 约 1.5–1.8 s | 约 0.21–0.37 s |
| 用户页切换脚本结果 | 约 2.18 s | 约 0.93 s（脚本含 500 ms 稳定等待） |
| GET 用户列表写 SQL | 有旧表同步 | 0 |

### 首屏

- 新增 `/api/portal/bootstrap`；
- 新增 `/api/portal/dashboard`；
- 新增 PortalAuthProvider；
- 移除 AuthGuard 的 420 ms + 780 ms 强制等待；
- 仪表盘、侧边栏、顶部栏共享用户和应用数据。

结果：

| 指标 | 改造前 | 改造后 |
| --- | ---: | ---: |
| 仪表盘 API 数 | 16 | 7 |
| `/api/auth/me` 重复 | 4 | 0 |
| 登录到仪表盘可见 | 约 3.95 s | 约 2.99 s |
| 登录页下载 | 约 788 KiB | 约 214 KiB |

### 缓存、轮询和并发

- 仪表盘统计改为数据库聚合；
- 仪表盘读模型增加 15 秒 Redis 缓存；
- 通知改为完整列表 + 60 秒轻量未读计数；
- VM 轮询调整为 60 秒，页签不可见时暂停；
- VM 过期/失联会话改由每分钟 Redis 单实例后台任务清理；
- Skill 仪表盘轮询调整为 30 秒，页签不可见时暂停；
- API 调整为 2 个 Uvicorn worker；
- Skill 提醒轮询增加 Redis leader 锁；
- 搜索、经营分析、YY021、飞书知识库、飞书 token、领星目录和利润结果统一迁移 Redis；
- 个人设置直接使用 Provider `refresh()`，不再请求 `/api/auth/me`；
- refresh 并发返回幂等结果；宽限期内重复请求直接返回同会话 Access Token。

### 2 worker 并发结果

| 接口 | 并发 20 RPS | P95 |
| --- | ---: | ---: |
| `/api/auth/me` | 52.7 | 560 ms |
| `/api/apps` | 73.0 | 239 ms |
| `/api/users` | 56.2 | 361 ms |
| `/api/analytics/dashboard` | 88.9 | 246 ms |

20 路并行 refresh 全部返回可用 Access Token。

## 3. Nginx

- 仓库 `portal.conf` 与线上 SHA256 一致；
- 不将共享 `nginx.conf`、Nginx 二进制、证书和其他系统配置纳入门户仓库；
- 新增门户 Nginx 测试、安装、回滚脚本；
- `nginx -t` 通过；
- portal edge 使用 Docker DNS 动态解析 API 容器，API 重建后不再需要手工重启 edge；
- portal edge 同样动态解析 Web 容器。

## 4. 目录

当前应用：

```text
saas_jx_system/portal/apps/
├── api/
├── web/
└── bot/
```

独立产品：

```text
E:\2026ZZY\HZX-采购数据管家
E:\2026ZZY\update-server
```

归档：

```text
E:\2026ZZY\应用门户系统\归档\20261211
```

## 5. 验证

- Python compileall 通过；
- TypeScript type-check 通过；
- Next.js production build 通过；
- `docker compose config` 通过；
- 门户 API health 通过；
- 12 个 SPA 核心路由回归 0 错误；
- 飞书机器人重新登录并建立 WebSocket；
- feishu-identity-api 正常启动；
- 6670 服务新路径重建并 HTTP 200；
- 10/20 路刷新并发全部成功；
- 设置页网络记录中 `/api/auth/me` 为 0；
- Redis 搜索缓存和领星目录缓存已实际生成；
- 本地 flow/file 备份已生成、健康检查通过，并完成临时库恢复验证。

## 6. 保留问题

- 用户列表已降至 10 条 SQL；
- 虚拟机列表 GET 已移除过期连接清理，当前 GET 写 SQL 为 0；
- 主要外部读缓存已迁移 Redis；密码重置/SSO/登录限流仍保留 Redis 故障时的进程内安全回退；
- PostgreSQL `pg_stat_statements` 尚未启用；
- 本轮改动已提交并打标签 `release-20261211-portal-performance-r2`；远端尚未推送；
- 本地 flow/file 备份已启用；40.140 正式库因权限未授权暂不备份；
- NAS/异地第二备份落点尚未配置。
