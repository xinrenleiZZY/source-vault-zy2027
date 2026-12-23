# JXSpace 模块模板

这是一个可以直接构建并启动的 FastAPI 模块模板，已包含：

- `GET /health`
- `GET /meta`
- `GET /openapi.json`（FastAPI 默认提供）
- 带可选服务令牌校验的 `/api/example-alert/hello`
- `module.json` 功能目录清单
- 主站原生页面示例 `web/example-alert/page.tsx`

`module.json` 是插件接入清单。`plugin_type` 支持 `service` 和 `task`；两种插件都
以不可变 Docker 镜像独立发布。安装后所有已登录用户都可以看到并使用该应用，
不需要在门户 IAM 中新增插件权限点。

## 开始开发

### 推荐：本地修改后通过页面上传

从“下载模板与开发指南”取得工具包后，在本机解压并把 `template/` 复制一份作为
插件工作目录。先不要复制到主系统或服务器目录。

在本地副本中完成以下修改：

1. `module.json` 的 `id` 改为新插件 ID，目录名也建议同步为 `<plugin-id>`。
2. `app/main.py` 中的模块常量改为新模块信息。
3. 业务路由改为 `/api/<plugin-id>/*`。
4. 把 `web/example-alert/` 改名为 `web/<route>/`。
5. 同步修改页面中的请求地址、中文名和 `module.json.pages[].path`。

完成本地测试后，进入“系统管理 → 应用·插件 → Add”，选择“上传插件文件夹”或
“上传插件压缩包（推荐 ZIP）”。压缩包支持 ZIP、RAR、7Z、TAR 和 TAR.GZ。
上传文件和压缩包解压后的总大小上限均为 1GB。
平台会自动查找 `module.json`，校验插件 ID，并复制到
`services/<plugin-id>-service/`，无需手动复制主系统目录。

上传只完成源码导入；导入成功后还要在应用列表中点击 `+` 执行构建、健康检查和
安装。如果希望页面随插件版本独立发布，应使用 `ui.mode = "iframe"`，由插件容器
提供页面；使用 `platform` 页面时，安装或更新后必须重建 `jxspace-web`。

### 备选：在主仓库中直接开发

如果当前已经在 JXSpace 主仓库中开发，可以在仓库内执行：

```powershell
Copy-Item -Recurse .\services\_module-template `
  .\services\warehouse-alert-service
```

然后在“应用·插件 → Add → 重新扫描本地文件夹”中识别。

使用 `platform` 页面时，发布会把页面源码同步到
`jxspace-web/src/app/<route>/page.tsx`，因此仍需重建 `jxspace-web`。

`platform` 页面安装或更新后必须执行：

```powershell
docker compose up -d --build jxspace-web
```

重建完成前，新页面可能短暂返回 404。

## 环境变量

```env
TZ=Asia/Shanghai
DATABASE_URL=
MODULE_SERVICE_TOKEN=
```

- 未设置 `DATABASE_URL` 时，`/health` 的 `database` 返回 `disabled`。
- 设置数据库后，健康检查会实际执行 `SELECT 1`。
- 源码安装时，`jxspace-api` 会根据 `module.json.token_env` 自动注入
  `MODULE_SERVICE_TOKEN`。

## 本地验证

```powershell
cd .\services\_module-template
python -m unittest discover -s tests -v
docker build -t jxspace-module-example-alert:test .
docker run --rm -p 18080:8000 jxspace-module-example-alert:test
```

容器启动后访问：

```text
http://127.0.0.1:18080/health
http://127.0.0.1:18080/meta
http://127.0.0.1:18080/api/example-alert/hello
```

`module.json.tasks` 只用于功能目录展示，不会自动创建调度器。正式模块必须在服务内或
外部调度系统中实现真实任务，并保证同一任务只有一个调度归属。
