# 平台 V1-A 上线记录（2026-11-21）

## 范围

本次执行 53 号方案中的 V1-A 稳定底座：

- IAM/角色收尾。
- 真实 readiness。
- Redis SSO code。
- 全局只读权限。
- 新 edge。
- 外部 PostgreSQL 自动逻辑备份。
- 滚动更新 API/Web。

本记录不代表 V1-B/C 的组织、文件、审批服务已经完成。

## 已部署

| 组件 | 状态 | 说明 |
|---|---|---|
| `portal-v1-edge` | healthy | 供宿主 Nginx 从 `127.0.0.1:18080` 访问 |
| Windows 宿主 Nginx | running | 接收 80、6680、6690 并保留真实客户端 IP |
| `portal-api` | healthy | 新镜像，`/healthz` 检查 DB/Redis/JWKS |
| `portal-web` | healthy | 新角色编码页面 |
| `portal-redis` | healthy | 登录限流与 SSO code |
| `portal-v1-backup` | healthy | 每日 PostgreSQL 全量备份 |
| `xiaohui-bot` | running | 保持原服务 |
| `portal-v1-minio` | 未启动 | Docker 镜像源不可用 |

## 数据库

- 正式库：`192.168.40.140:5432/portal`
- PostgreSQL：16.16
- Alembic：`0007 (head)`
- 新增权限：
  - `portal:app:read:all`
  - `portal:vm:read:all`
- 新增角色模板：`executive` / 高管
- 未自动分配任何用户

## 切流

- 宿主 Nginx 作为外层入口，容器 edge 作为内部路由。
- 入口链路：浏览器 → 宿主 Nginx → `127.0.0.1:18080` edge → API/Web。
- 宿主 Nginx 写入真实 `X-Forwarded-For`，edge realip 后透传。
- 443 暂未启用，缺少可信证书。
- 6681 仍保留为 API 直连兼容入口。
- 已执行一次旧 Nginx 回载和 edge 再接入演练。

脚本：

```text
deploy/v1/cutover-edge.ps1
deploy/v1/rollback-edge.ps1
```

## 验证结果

- `/api/health`：200，DB/Redis/JWKS 全部 ok。
- 80/6680/6690 登录页：200。
- JWKS：200，两个 kid。
- 登录：200。
- refresh：200。
- SSO code 首次交换：200。
- SSO code 重放：401。
- 普通用户原始可见范围：2 应用 / 1 VM。
- 增加 read:all 后：25 应用 / 21 VM。
- 角色编码创建/删除探针：201/200。
- 头像静态文件经 edge：200。
- 真实 IP 探针写入 `192.168.40.194`，不再写入“旧入口”。

## 备份

- 目录：`backups/v1`
- 最新备份：`portal_20261123_020251.dump`
- SHA256：`EF987E58221732AB7B890EC0DBE8EA156B13E246A59E7AD76532B0373D881AF5`
- 归档完整性：37 个 TABLE DATA 条目。

本机 PostgreSQL 镜像是 16.15，正式库是 16.16。16.15 的 `pg_restore`
无法解析 16.16 备份中的 `pg_attver` 属性；正式恢复必须使用 16.16 客户端。
这属于工具版本限制，不是备份损坏。

## 待完成

- 修复 Docker registry mirror 后启动 MinIO。
- 配置 MinIO bucket、生命周期、对象路由。
- V1-B：最小组织、file-svc、头像迁移。
- V1-C：flow-svc、8 个审批模板、6100/7609 联调。
- TLS/DNS/443。
- 40.140 的 pgBackRest/WAL/PITR。
