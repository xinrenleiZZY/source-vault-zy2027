# Portal V1 部署说明

## 当前入口

- Windows 宿主 Nginx：接收 80、6680、6690，保留局域网真实客户端 IP。
- `portal-v1-edge`：仅供宿主 Nginx 从 `127.0.0.1:18080` 访问，并透传真实 IP。
- `portal-v1-backup`：每天从 40.140 生成 PostgreSQL 全量逻辑备份。
- `portal-api`、`portal-web`、`portal-redis`、`xiaohui-bot`：沿用现有 Compose。
- `portal-v1-local-db`、`portal-v1-flow`、`portal-v1-file`：V1-B 本地开发环境。
- MinIO 配置已保留在 `object-storage` profile；镜像源修复后启动。
- 443/TLS 尚未启用，等待可信证书和内网 DNS。

## 启动

```powershell
Set-Location E:\2026ZZY\应用门户系统\saas_jx_system
docker compose -f deploy\v1\portal-infra\compose.yml up -d
docker compose -f deploy\v1\portal-app\compose.yml up -d
```

## 健康检查

```powershell
Invoke-WebRequest http://192.168.40.194/api/health
Invoke-WebRequest http://192.168.40.194:6680/login
Invoke-WebRequest http://192.168.40.194:6690/login
docker inspect portal-v1-edge portal-v1-backup portal-v1-local-db portal-v1-flow portal-v1-file
```

## 备份

- 目录：`backups/v1`
- 文件：`portal_YYYYMMDD_HHMMSS.dump`
- 摘要：同名 `.sha256`
- 成功标记：`last_success`
- 保留：30 天

```powershell
docker restart portal-v1-backup
```

## Edge 切换

```powershell
.\deploy\v1\cutover-edge.ps1
```

## Edge 完整回滚

```powershell
.\deploy\v1\rollback-edge.ps1
```

完整回滚会停止 `portal-v1-edge`，恢复
`C:\nginx-1.31.3\conf\portal.conf.before-v1-edge-20261122`，再回载宿主 Nginx。

## MinIO 启用前置

当前机器 Docker registry mirror `hub-mirror.c.163.com` DNS 失效，导致
`minio/minio` 无法拉取。修复镜像源后执行：

```powershell
docker compose -f deploy\v1\portal-infra\compose.yml --profile object-storage up -d minio
```

MinIO 凭据保存在被 Git 忽略的 `deploy/v1/portal-infra/.env`。
