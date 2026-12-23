# 系统架构

## 运行面

```text
浏览器
  → jxspace-web / Next.js
      SSO 会话、页面、动态导航、可信用户上下文
  → jxspace-api / FastAPI
      操作审计上下文、代理、插件目录、发布控制
  ├─ 服务型插件容器
  ├─ 任务型插件容器
  └─ plugin-agent（唯一 Docker 管理节点）
```

## 平台内核职责

- 统一门户身份校验、API 请求防护和可信用户上下文传递。
- 插件注册、活动版本、历史版本和目录索引。
- 页面、菜单、搜索、iframe 入口和 API 代理。
- 健康检查、错误转换，以及创建、更新、发布、回滚和停用审计。
- 配置、密钥引用、对象存储和任务基础设施。

## 插件职责

- 提供自身 API 和业务规则。
- 声明页面、任务、元数据和应用类型。
- 使用平台注入的环境变量与 Token。
- 提供真实 `/health` 和 `/meta`。
- 自行管理数据库迁移和幂等业务写入。

应用不需要自行声明或维护插件权限点。门户 SSO 应用授权只决定用户能否进入
JXSpace；进入后所有已登录用户都能看到和使用全部应用·插件。

## 插件发布边界

- `plugin-agent` 挂载只读插件源码根目录和 Docker Socket。
- `jxspace-api` 不挂载 Docker Socket，通过内部 Token 调用 agent。
- 默认网络为 Compose 网络，插件不暴露宿主机端口。
- 浏览器统一访问 `/api/<plugin-id>/*`，由平台代理。

## 数据边界

新插件数据库使用 `jxspace_*`。已经部署的 `hzx_manage`、`hzx_purchase`、
`hzx_product` 和 `hzx_newbie_track` 保留物理名称，待单独执行备份、停机窗口和数
据迁移后才能改名。
