# 发布与回滚

## 状态机

```text
building → verifying → active
                    ↘ failed
active → superseded → retired
active → disabled
```

每个 release 记录不可变镜像摘要、容器实例、Manifest、创建/发布时间、状态和操作
归属。活动版本由注册表中的活动指针决定。

## 发布流程

1. 旧活动容器继续运行。
2. 构建唯一版本标签的镜像。
3. 启动唯一主机名的候选容器。
4. 从平台 Docker 网络执行 `/health`。
5. 健康通过后，一次性切换目录条目和活动指针。
6. 旧版本进入 `superseded`，默认排空 300 秒。
7. 延迟清理或 API 启动补偿清理停止旧容器，但保留镜像和发布记录。

健康检查失败会删除候选容器并记录错误，旧版本不受影响。

## 回滚

回滚只把活动指针移回已有 release：

- 旧实例仍运行且健康时直接路径切回；
- 旧实例已停止时，用记录的镜像摘要启动新实例；
- 回滚失败时，当前活动版本保持不变。
- `platform` 插件会同时恢复对应版本的页面快照；仍需重建 `jxspace-web` 才会
  把回滚后的页面编译进主站。

## API 与页面

```text
GET    /api/plugin-releases/{plugin_id}
POST   /api/plugin-releases/{plugin_id}/rollback
POST   /api/plugin-releases/{plugin_id}/{release_id}/retire
POST   /api/plugin-releases/{plugin_id}/cleanup
```

管理写接口需要 `X-JXSpace-Admin-Token` 请求头和已配置的
`JXSPACE_MODULE_ADMIN_TOKEN`。管理 Token 用于限制发布能力；具体操作人来自
`jxspace-web` 验证登录会话后传递的门户账号，不能由浏览器直接伪造。
页面入口是“系统管理 → 应用·插件”。

版本记录字段：

- `created_by`：应用创建人；后续版本继续保留原创建人；
- `published_by` / `published_at`：该版本的发布人和发布时间；
- `rollback_by`：最近一次回滚操作人；
- `disabled_by`：停用操作人；
- `last_action`：最近一次发布、回滚、停用或停止旧实例的操作人、动作和时间。

在“应用·插件”中点击已发布应用右侧的“···”可进入插件详情页，维护：

- 应用名称、介绍、图标、分类、标签、作者和主页；
- 下一版本号；
- 当前活动版本、页面源码映射和运行状态；
- 创建人、最近更新人；
- 版本历史、发布人、回滚人、停用人、回滚、停止旧实例和停用应用。

新应用不需要注册门户权限点。所有已登录用户进入 JXSpace 后都可以使用全部应用。
