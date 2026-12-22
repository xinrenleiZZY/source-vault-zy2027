# 品牌配置

品牌显示文案统一由本目录配置，修改后无需修改前后端源码。

## 读取优先级

1. OSS `/f/resources/portal/config/brand-oss.json`
2. 容器挂载的 `/app/config/brand-oss.json`
3. `/app/config/brand.json`
4. 代码内置默认品牌

OSS 优先通过 HTTP 读取，默认地址：

```text
http://192.168.0.193:9600/f/resources/portal/config/brand-oss.json
```

在 OSS 管理界面中对应：

```text
bucket: resources
key:    portal/config/brand-oss.json
```

OSS 文件不存在、网络不可达或 JSON 无效时，系统自动回退到本地挂载文件与仓库
`brand.json`，不需要手工把同一文件复制到服务器目录。

OSS 配置会按字段覆盖仓库配置，因此可以只填写需要变更的字段。

OSS 配置默认缓存 30 秒，可通过 `PORTAL_BRAND_CACHE_SECONDS` 调整。
`GET /api/branding/profile` 的 `meta.source` 会显示实际来源：
`oss-remote`、`oss`、`repo` 或 `default`。

## 部署挂载

Compose 已将本目录只读挂载到：

```text
portal-web:/app/config
portal-api:/app/config
```

上传 OSS 配置后，等待缓存到期并刷新浏览器即可。若同时修改了 FastAPI 启动标题，
可以重启后端使 OpenAPI 标题立即同步：

```powershell
docker compose up -d --force-recreate portal-api
```

前端品牌文案通过 `/api/branding/profile` 获取，通常无需重启前端。Logo 对象优先由 `assets.logoObject` 控制；
仅当该字段留空时才回退到环境变量 `ZOSS_BRANDING_OBJECT`。

## 注意事项

- 只修改显示文案，不修改 `tenantCode`、`hzxrdp`、任务头、权限编码等技术标识；
- `group.legalName` 用于合同、版权和正式邮件；
- `group.shortName` 用于界面简称；
- `portal.displayName` 是登录页和主要标题；
- `portal.productName` 用于顶部栏和通用产品名称；
- `assets.logoFallback` 必须是 `portal/apps/web/public` 中存在的文件。
