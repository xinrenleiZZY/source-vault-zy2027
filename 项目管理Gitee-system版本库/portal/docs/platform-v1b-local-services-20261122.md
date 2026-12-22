# 平台 V1-B 本地服务部署记录（2026-11-22）

## 组件

| 组件 | 状态 | 说明 |
|---|---|---|
| `portal-v1-local-db` | running/healthy | PostgreSQL 16.15 本地开发库 |
| `portal-v1-flow` | running/healthy | 最小审批服务 |
| `portal-v1-file` | running/healthy | 文件元数据 + 本地对象存储 |

## 本地数据库

宿主机：

```text
192.168.40.194:6683
```

Docker 内部：

```text
portal-v1-local-db:5432
```

| 数据库 | 用户 |
|---|---|
| `flow_db` | `flow_svc_rw` |
| `file_db` | `file_svc_rw` |
| `postgres` | `portal_v1_admin` |

密码保存在 Git 忽略的：

```text
deploy/v1/portal-app/.env
```

## flow-svc

- 8 个模板已初始化。
- 支持发起、待办、查看实例、同意、驳回、转办、超时扫描。
- 数据表：`flow_template`、`flow_instance`、`flow_task`、`flow_task_log`、`flow_attachment_ref`。
- 当前通过 Docker 内网 `http://portal-v1-flow:8000` 访问，尚未公开路由。

## file-svc

- 支持上传、列表、元数据、下载、删除和配额。
- 数据表：`file_folder`、`file_object`、`file_version`、`file_upload_session`、`file_quota`。
- 当前存储后端：本地卷 `portal_v1_file_data`。
- 当前通过 Docker 内网 `http://portal-v1-file:8000` 访问，尚未公开路由。

## PostgreSQL 迁移到 40.140

后续需要：

1. 在 40.140 创建 `flow_db`、`file_db`。
2. 创建 `flow_svc_rw`、`file_svc_rw` 和最小权限。
3. 在 `flow_db` 安装 `pgcrypto`、`pg_trgm`。
4. 在 `file_db` 安装 `pg_trgm`。
5. 迁移模式下停止本地 flow/file。
6. 使用 `pg_dump -Fc` 导出两个库。
7. 使用 PostgreSQL 16.16 的 `pg_restore` 恢复到 40.140。
8. 修改 Compose 的 `DATABASE_URL` 并重启两个服务。
9. 执行模板、流程、文件元数据和配额校验。

注意：本地 PostgreSQL 是 16.15，目标正式库是 16.16；正式恢复必须使用 16.16 客户端。

## 真实 IP

入口链路：

```text
局域网浏览器
→ Windows 宿主 Nginx :80/:6680/:6690
→ portal-v1-edge 127.0.0.1:18080
→ portal-api
```

宿主 Nginx 写入真实 `X-Forwarded-For`，容器 edge 使用 realip 模块透传。
已验证 `visitor_events.ip` 记录为局域网地址，而不是 Docker 网关。

## MinIO 当前阻塞

Docker daemon 配置了镜像代理：

```text
https://hub-mirror.c.163.com
```

该域名当前 DNS 无法解析，Docker 又不会自动回退到 Docker Hub，因此拉取失败。
另一个代理返回 repository denied/not found。

这不影响现有 edge、backup、flow 和 file 服务。MinIO 配置已保留为
`object-storage` profile，修复 Docker registry mirror 后可启动。
