# 插件开发

## 创建插件

### 从下载包创建

在“应用·插件 → Add → 下载模板与开发指南”下载工具包并解压。在本机上把
`template/` 复制一份作为插件工作目录，按本文修改 `module.json`、接口和页面。
这一步不需要把模板复制到主系统或服务器目录。

完成本地测试后，在“应用·插件 → Add”选择：

- “上传插件文件夹”：选择修改后的整个插件目录；
- “上传插件压缩包（推荐 ZIP）”：上传包含插件目录的 ZIP、RAR、7Z、TAR 或
  TAR.GZ 压缩包。

单个压缩包和整个文件夹的上传大小上限为 1GB；出于压缩炸弹防护，解压后的总大小
也限制为 1GB。

平台会递归查找 `module.json`，校验 `id` 和名称，然后自动复制到
`services/<plugin-id>-service/`。上传只完成源码导入，随后还需在应用列表中点击
“+”执行构建、健康检查和安装。

插件源码中的 `.whl` 文件会在导入时自动兼容：如果 Windows 打包工具写入了反斜杠
路径，平台会将其规范化为 Linux 与 pip 可识别的正斜杠路径；符合规范的 wheel
保持原样。

### 在主仓库中直接开发

只有直接修改 JXSpace 主仓库时，才需要在仓库内复制模板：

```powershell
Copy-Item -Recurse .\services\_module-template `
  .\services\warehouse-alert-service
```

复制后修改源码，再通过“应用·插件 → Add → 重新扫描本地文件夹”识别。目录名去掉
`-service` 必须与 `module.json.id` 一致。

## Manifest

```json
{
  "id": "warehouse-alert",
  "name": "仓库预警",
  "department": "仓储部",
  "description": "监控库存阈值并生成预警。",
  "icon": "🚨",
  "category": "仓储自动化",
  "tags": ["库存", "预警"],
  "author": "仓储开发组",
  "homepage": "https://example.com/warehouse-alert",
  "version": "1.0.0",
  "plugin_type": "service",
  "container_port": 8000,
  "pages": [
    {
      "id": "overview",
      "label": "仓库预警",
      "path": "/warehouse-alert"
    }
  ],
  "ui": {
    "mode": "iframe",
    "entry": "/ui/"
  }
}
```

- `plugin_type=service`：常驻 API、调度器或事件监听。
- `plugin_type=task`：提供任务 API；当前以独立常驻容器发布，可按任务扩展 Worker。
- `icon` 支持 Emoji、站内路径或 `http(s)` 图标地址。
- `description/category/tags/author/homepage` 会显示在“应用·插件”和详情页。
- 不需要填写 `permission`，系统也不会生成 `jxspace:plugin:<id>` 权限点。
- `ui.mode=iframe`：页面和静态资源随插件版本独立发布。
- `ui.mode=platform`：页面源码放在插件的 `web/<route>/page.tsx`，安装时平台自动
  同步到 `jxspace-web/src/app/<route>/page.tsx`；仍需重建前端镜像。

## 接口契约

每个插件至少提供：

- `GET /health`：真实检查数据库和关键依赖，正常返回 `status=ok`。
- `GET /meta`：返回 ID、名称、部门、版本和 API 版本。
- `/api/<plugin-id>/*`：业务接口。

可选的 `MODULE_SERVICE_TOKEN` 校验必须只比较服务端注入的 Token，禁止信任浏览器
身份。

## 访问策略与操作归属

- 门户 SSO 只检查用户是否能进入 JXSpace，这是外层应用门槛。
- JXSpace 内部不再按应用·插件分化权限。所有通过门户登录的用户都能看到页面、
  容器页面和 `/api/<plugin-id>/*` 代理接口。
- 安装新插件时不需要在 IAM、导航或 `jxspace-web` 中新增权限点或权限映射。
- 用户首次导入或安装应用时，系统从已验签登录会话自动把当前账号写入
  `created_by` 和 `owner`，无需手写进 `module.json`。
- 后续更新应用信息会保留原创建人并记录 `updated_by`；每次发布版本会记录
  `published_by`，回滚和停用也会记录对应操作人、动作与时间。
- Manifest 中的 `author` 只表示业务作者或团队，不等同于门户创建人。

## 页面放置约定

`platform` 插件不要求开发者手工修改主站导航、目录或访问配置，只需在插件源码中维护
独立页面目录：

```text
services/warehouse-alert-service/
├─ module.json
├─ app/main.py
└─ web/warehouse-alert/
   ├─ page.tsx
   └─ components/
```

点击“应用·插件 → +”构建安装时，平台会识别 `web/warehouse-alert/` 并同步到：

```text
jxspace-web/src/app/warehouse-alert/
```

同时为该版本保存页面快照，回滚时恢复对应快照。页面源码进入 Next.js 构建，因此安装
或更新后必须重建 `jxspace-web`，重建完成前页面可能短暂 404。

`iframe` 插件不使用该目录规则，应在容器中提供 `ui/` 并让 FastAPI 挂载到 `/ui/`。

## 插件自检

```powershell
Push-Location .\services\warehouse-alert-service
python -m unittest discover -s tests -v
docker build -t jxspace-plugin-warehouse-alert:dev .
Pop-Location
```

## 导入已有插件源码

“应用·插件”页面右上角 Add 支持四种来源：

1. Git 仓库或 Marketplace：填写 Source、Git ref、Sparse paths；
2. 压缩包：上传包含 `module.json` 的 ZIP、RAR、7Z、TAR 或 TAR.GZ；推荐使用 ZIP；
3. 文件夹：浏览器选择整个插件文件夹；
4. 本地扫描：从 `services/<id>-service/` 识别。

Git Marketplace 字段：

| 字段 | 示例 | 含义 |
|---|---|---|
| Source | `org/plugins` | 自动转换为 `https://github.com/org/plugins.git` |
| Git ref | `main` | 分支、Tag 或 Commit SHA |
| Sparse paths | `plugins/warehouse` | 每行一个子目录，避免拉取整仓 |
| Marketplace name | `内部插件市场` | 可选展示名称 |

拉取完成后平台递归寻找 `module.json`，把包含清单的目录复制到
`services/<id>-service/`。导入只完成源码识别，不会自动构建；随后在页面下方点击
“+”执行构建、健康检查和安装。导入人会成为插件创建人；勾选覆盖更新时保留原
创建人并记录新的更新人。

导入服务限制单次文件数、总大小和相对路径，拒绝 `..` 越界；服务端不回传 Git
原始 stderr，避免仓库 URL 中的凭据进入接口响应。

### Git 代理

在“应用·插件 → Add → Git 代理设置”中可配置：

- 代理主机或 IP；
- 端口；
- 可选用户名和密码；
- 启用/停用；
- 清除已保存密码。

代理会在下一次 Git clone/fetch 时立即生效，不需要重启服务。密码使用数据目录
`.secrets/git_proxy.key` 中的独立 Fernet 密钥加密，查询接口只返回
`password_configured`，不返回明文，也不会通过 `git` 命令行参数传递。

Git HTTP/HTTPS 代理环境变量等价于：

```text
HTTP_PROXY=http://<user>:<password>@<host>:<port>
HTTPS_PROXY=http://<user>:<password>@<host>:<port>
```
