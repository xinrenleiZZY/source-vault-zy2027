# 环境配置

## `.env` 与 `.env.example`

- `.env` 是当前机器或部署环境的真实配置，包含密钥和运行值，不能提交。
- `.env.example` 是完整可配置项模板，密钥留空，用于新环境和迁移核对。
- 两者键集合不同是正常现象：历史部署不一定配置所有可选能力，模板也会增加新平台
  变量。不要把真实 `.env` 直接覆盖成模板。

## 发布 Token

```env
JXSPACE_MODULE_ADMIN_TOKEN=
JXSPACE_PLUGIN_AGENT_TOKEN=
```

两者必须独立生成并保存在真实 `.env`：

- `JXSPACE_MODULE_ADMIN_TOKEN` 由管理员在发布页面输入；
- `JXSPACE_PLUGIN_AGENT_TOKEN` 只在 `jxspace-api` 和 `plugin-agent` 间使用。

未配置管理 Token 时发布 API 返回 `503`；未配置 agent Token 时 agent 拒绝构建和
容器操作。

## 兼容标识

- 现有物理库名保持 `hzx_*`，避免无迁移改坏数据。
- 新插件数据库必须使用 `jxspace_*`。
- 系统不再兼容旧 `hzx:*` 权限别名，也不会为新插件生成 `jxspace:plugin:*`
  权限点。门户应用授权只控制能否进入 JXSpace，应用·插件内部对所有登录用户开放。

## Compose

修改配置后可先检查：

```powershell
docker compose config --quiet
docker compose up -d --build --remove-orphans jxspace-api jxspace-web plugin-agent
```

`--remove-orphans` 只应在确认旧服务已由新服务替代后用于首次改名切换。
