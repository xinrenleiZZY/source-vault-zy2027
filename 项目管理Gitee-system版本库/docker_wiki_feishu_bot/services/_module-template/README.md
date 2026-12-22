# JXSpace 模块模板

这是一个可以直接构建并启动的 FastAPI 模块模板，已包含：

- `GET /health`
- `GET /meta`
- `GET /openapi.json`（FastAPI 默认提供）
- 带可选服务令牌校验的 `/api/example-alert/hello`
- `module.json` 功能目录清单
- 主站原生页面示例 `web/example-alert/page.tsx`

`module.json` 是插件接入清单。`plugin_type` 支持 `service` 和 `task`；两种插件都
以不可变 Docker 镜像独立发布。`permission` 决定门户页面和代理 API 的访问权限，
默认值为 `jxspace:plugin:<id>`，需要由门户 IAM 授予对应用户。

## 复制并改名

```powershell
Copy-Item -Recurse .\services\_module-template `
  .\services\warehouse-alert-service
```

然后完成以下修改：

1. `module.json` 的 `id` 改为 `warehouse-alert`。
2. 同步修改 `permission`，例如 `jxspace:plugin:warehouse-alert`。
3. `app/main.py` 中的模块常量改为新模块信息。
4. 业务路由改为 `/api/warehouse-alert/*`。
5. 把 `web/example-alert/` 改名为 `web/warehouse-alert/`。发布时平台会智能识别该
   目录，并把 `page.tsx` 同步到 `jxspace-web/src/app/warehouse-alert/`。
6. 同步修改页面中的请求地址、中文名和 `module.json.pages[].path`。

如果希望页面随插件版本独立发布，应使用 `ui.mode = "iframe"`，由插件容器提供页面；
需要改主站原生 Next.js 页面的插件仍必须随 `jxspace-web` 一起构建。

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
