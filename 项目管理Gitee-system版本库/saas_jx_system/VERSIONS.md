# 生产版本清单

更新时间：2026-12-11（America/Santiago）

## 代码

| 项目 | 当前值 |
| --- | --- |
| 仓库 | `hzx-enterprise-portal-platform` |
| 当前提交 | `perf: complete cache backup and SQL tuning` |
| 发布标签 | `release-20261211-portal-performance-r2` |
| 分支 | `main` |
| 说明 | 性能优化、目录治理、Nginx 基线和测试已提交 |

## 数据库

| 项目 | 当前值 |
| --- | --- |
| PostgreSQL | 16.16 |
| 数据库 | `portal` |
| Alembic | `0037` |
| 地址 | `192.168.40.140:5432` |

## 容器镜像

| 服务 | 镜像 ID |
| --- | --- |
| `portal-api` | `sha256:5396f565c83234740b3d095dd550bd2190a68dc61e72a9b390a8b9db128fee7f` |
| `portal-web` | `sha256:bc278e344aeca57596215b6d0ffd355246eac31ec898de955f65c7bc9429b794` |
| `xiaohui-bot` | `sha256:da1499dfc5779878cdeae98f684e1280eec8d40633135b0a2275c8814a8c715f` |
| `feishu-identity-api` | `sha256:67649bc4e8649e7307eab6d74cb805ba3da320431833f2c68ecdf85b6970cd19` |

`portal-api` 运行 2 个 Uvicorn worker。以 `docker top portal-api` 和容器健康检查为准。

## 入口与端口

| 服务 | 当前入口 |
| --- | --- |
| 门户统一入口 | `http://192.168.40.194:6690` |
| Windows Nginx | `C:\nginx-1.31.3` |
| 容器 edge | `127.0.0.1:18080` |
| Next.js | `127.0.0.1:16680` |
| FastAPI 直连 | `http://192.168.40.194:6681` |

## Nginx 基线

| 项目 | 当前值 |
| --- | --- |
| 门户配置源 | `deploy/nginx/portal.conf` |
| 线上配置 | `C:\nginx-1.31.3\conf\portal.conf` |
| SHA256 | `1CB3991C024F456BA33C223E86555208420F7DA40F42AE00811C228DEDAA2A53` |
| 语法验证 | `nginx -t` 通过 |

## 静态资源

| 项目 | 当前值 |
| --- | --- |
| 品牌主对象 | `portal/branding/hzx-01-384.webp` |
| 384 WebP | 14,810 bytes |
| 256 WebP | 8,484 bytes |
| 本地回退 | `portal/apps/web/public/hzx-01-384.webp` |

## 更新规则

- 发布后更新本文件中的镜像、迁移和 Nginx 哈希；
- 数据库迁移版本以 `alembic_version` 为准；
- 入口配置以仓库文件加 `test-portal-nginx.ps1` 校验结果为准；
- 不在本文件中记录密码、密钥、Token 或证书正文。
