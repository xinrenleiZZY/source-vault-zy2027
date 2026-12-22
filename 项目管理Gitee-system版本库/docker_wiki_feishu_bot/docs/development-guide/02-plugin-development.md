# 插件开发

## 创建插件

复制已可运行的模板：

```powershell
Copy-Item -Recurse .\services\_module-template `
  .\services\warehouse-alert-service
```

目录名去掉 `-service` 必须与 `module.json.id` 一致。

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
  "permission": "jxspace:plugin:warehouse-alert",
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

## 页面和权限

门户根据注册表生成权限映射，不要求修改 `permissions.ts`。管理员仍需在 IAM 中为角色
授予 Manifest 声明的权限。页面路径和 `/api/<plugin-id>/*` 会同时检查该权限。

## 页面放置约定

`platform` 插件不要求开发者手工修改主站导航、目录或权限文件，只需在插件源码中维护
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
2. ZIP：上传包含 `module.json` 的压缩包；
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
“+”执行构建、健康检查和安装。勾选覆盖后可更新已存在的同名源码目录。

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
