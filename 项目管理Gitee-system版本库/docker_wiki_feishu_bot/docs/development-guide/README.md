# JXSpace 开发指南

本目录是 JXSpace 当前代码的统一开发入口，面向 Web、API、业务插件和部署维护开发。

## 阅读顺序

1. [系统架构](01-architecture.md)：进程、插件内核、数据和应用边界。
2. [插件开发](02-plugin-development.md)：Manifest、API、页面目录和操作归属。
3. [发布与回滚](03-release-and-rollback.md)：不可变版本、健康检查、蓝绿切换和退役。
4. [环境配置](04-environment.md)：`.env`、Token、数据库兼容名和 Compose。
5. [质量检查](05-quality-checks.md)：Ruff、单元测试、TypeScript 和生产构建。

## 目录约定

```text
jxspace-api/                    统一 API、BFF、插件目录与发布状态机
jxspace-web/                    Next.js 门户、SSO 会话和应用导航
jxspace-framework/              桌面任务框架和运行数据
services/<id>-service/          独立插件源码
services/plugin-agent/          唯一持有 Docker Socket 的部署节点
docs/                           架构、迁移和开发规范
scripts/                        数据库迁移、巡检和运维脚本
```

## 核心原则

- 业务功能通过插件贡献 API、页面、目录、任务和事件能力。
- 应用·插件统一对已登录门户用户开放，不要求为每个插件新增 IAM 权限点。
- 新插件不修改平台核心路由、导航或静态权限文件。
- 服务型插件和任务型插件均以不可变 Docker 版本独立发布。
- 发布必须经过候选容器健康检查，失败保留旧活动版本。
- 回滚移动活动指针，不重建或覆盖旧发布物。
- 系统从已验签的门户登录会话自动记录创建人、更新人、发布人、回滚人和停用人。
- 插件不能持有 Docker Socket、主系统数据库连接或独立登录体系。
- 现有 `hzx_*` PostgreSQL 物理库名是数据兼容标识，不是品牌残留，不能无迁移改名。

## 最短验证流程

```powershell
python -m pip install -r .\requirements-dev.txt
python -m ruff check .

Push-Location .\jxspace-api
python -m unittest discover -s tests -v
Pop-Location

Push-Location .\jxspace-web
npm install
npm run build
Pop-Location

docker compose config --quiet
docker compose build jxspace-api jxspace-web plugin-agent
```
