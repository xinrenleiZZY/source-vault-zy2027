# JXSpace Plugin Agent

插件部署节点是生产环境中唯一挂载 Docker Socket 的服务。`jxspace-api` 通过内部
HTTP 接口请求它构建镜像、启动候选容器、检查状态、停止旧实例和白名单重启。

## 必填配置

```env
JXSPACE_PLUGIN_AGENT_TOKEN=<随机长字符串>
JXSPACE_MODULE_SOURCE_ROOT=/app/project/services
JXSPACE_DOCKER_NETWORK=docker_wiki_feishu_bot_default
JXSPACE_AGENT_RESTART_ALLOWLIST=jxspace-api,jxspace-web,purchase-service,monitor-service,product-service,kfw-service,feishu-listener
```

Token 未配置时 agent 保持运行但拒绝所有部署操作。源码目录以只读方式挂载；只有
受控 agent 持有 `/var/run/docker.sock`，业务 API 容器不再直接拥有宿主机 Docker
权限。
