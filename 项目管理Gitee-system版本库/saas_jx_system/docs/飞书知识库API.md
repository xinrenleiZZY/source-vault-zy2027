# 飞书知识库 API

## 已录入来源

来源凭证保存在宿主机 `secrets/feishu-knowledge-sources.json`，通过只读卷挂载到
`portal-api` 容器。API 不会返回 App Secret；OpenID 只返回脱敏值。

已录入：

- 虾掌柜(新)
- 二号虾掌柜(新)
- 三号虾掌柜(新)
- 四号虾掌柜(新)
- openclaw配置(新)

## 飞书后台权限

每个应用的机器人需要：

1. 开通知识库读取权限，任一即可：
   - `wiki:wiki`
   - `wiki:wiki:readonly`
   - `wiki:space:retrieve`
2. 被加入对应知识库空间，并授予阅读权限。
3. 文档正文检索使用 `docx:document:readonly` 或同级只读权限。

没有知识空间时，API 会返回“请把该飞书应用机器人加入知识库成员并授予阅读权限”。

## 鉴权范围

只有新增飞书机器人 App ID / OpenID 的凭证记录接口需要令牌：

```http
X-API-Token: <API_AUTH_TOKEN>
```

来源列表、健康检查和知识查询不要求该令牌，保持现有 API 的调用方式不变。

## 来源列表

```http
GET /api/knowledge/feishu/sources
```

不会返回 App Secret 和完整 OpenID。

## 受保护的凭证记录

```http
GET /api/knowledge/feishu/credentials
X-API-Token: <API_AUTH_TOKEN>
```

返回来源名称、App ID、OpenID 和“App Secret 已配置”状态。
默认不返回 App Secret。显式设置 `include_secret=true` 时才返回，
同时响应使用 `Cache-Control: no-store`。

按单个名称查询（GET）：

```http
GET /api/knowledge/feishu/credentials?name=虾掌柜(新)
X-API-Token: <API_AUTH_TOKEN>
```

读取 App Secret 必须显式请求：

```http
GET /api/knowledge/feishu/credentials?name=虾掌柜(新)&include_secret=true
X-API-Token: <API_AUTH_TOKEN>
```

按单个或多个名称查询（POST）：

```json
{
  "include_secret": true,
  "names": [
    "二号虾掌柜(新)",
    "四号虾掌柜(新)"
  ]
}
```

名称查询兼容中英文括号和空格差异，例如 `二号虾掌柜（新）` 可以匹配
`二号虾掌柜(新)`。

为兼容数据库字段，以下别名与原名等价：

- `feishu_bot_name` = `name`
- `feishu_bot_names` = `names`
- `feishu_app_id` = `app_id`
- `feishu_app_ids` = `app_ids`

返回记录同时包含 `feishu_bot_name` 和 `feishu_app_id` 字段别名。

GET 批量名称和 App ID：

```http
GET /api/knowledge/feishu/credentials?names=虾掌柜(新)&names=四号虾掌柜(新)&app_ids=cli_aa63244d48b8dd08
X-API-Token: <API_AUTH_TOKEN>
```

POST 批量名称和 App ID：

```json
{
  "names": [
    "二号虾掌柜(新)",
    "四号虾掌柜(新)"
  ],
  "app_ids": [
    "cli_aa63244d48b8dd08",
    "cli_aa6325962b78dcf5"
  ]
}
```

名称与 App ID 条件返回去重后的并集；App ID 优先精确匹配，同时兼容部分 App ID 查询。

知识库接口显式返回 UTF-8，并对中文使用 JSON Unicode 转义，避免
Windows PowerShell 5.1 出现乱码。

## 来源健康检查

```http
GET /api/knowledge/feishu/health
```

返回每个来源的知识空间数量、文档节点数量或飞书权限错误。

## 单个查询

```http
POST /api/knowledge/feishu/query
Content-Type: application/json
X-API-Token: <API_AUTH_TOKEN>

{
  "query": "采购规则",
  "sources": ["虾掌柜(新)"],
  "limit": 10,
  "include_content": true
}
```

也可以使用 GET：

```http
GET /api/knowledge/feishu/query?q=采购规则&sources=虾掌柜(新)
```

## 多个查询

```json
{
  "queries": [
    "虾掌柜采购规则",
    "二号虾掌柜物流流程"
  ],
  "sources": [
    "虾掌柜(新)",
    "二号虾掌柜(新)"
  ],
  "limit": 8,
  "include_content": true
}
```

## 多个来源

`sources` 不填时查询全部来源；填写多个名称时逐个查询并合并结果。
指定来源的写法：

```json
{
  "query": "广告规范",
  "sources": [
    "虾掌柜(新)",
    "四号虾掌柜(新)",
    "openclaw配置(新)"
  ]
}
```

## 返回结构

每条命中包含：

```json
{
  "source": "虾掌柜(新)",
  "space_name": "知识空间名称",
  "title": "文档标题",
  "path": "上级目录 / 文档标题",
  "node_token": "节点标识",
  "obj_token": "文档标识",
  "obj_type": "docx",
  "url": "飞书文档链接",
  "snippet": "命中摘要",
  "content": "可选，开启 include_content 后返回正文",
  "score": 820
}
```

查询失败会出现在该查询的 `errors` 数组中，不影响其他来源。
