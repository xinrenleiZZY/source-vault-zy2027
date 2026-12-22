# 知识库：PostgreSQL 定义库与安全发布

## 1. 最终存储关系

| 数据 | 位置 | 作用 |
|---|---|---|
| 规则、红线、业务原则、解析说明、SOP | 宿主侧 PostgreSQL `ais_kb` | 唯一正式定义与草稿 |
| 发布版本、发布申请、修改审计 | PostgreSQL | 不可变版本、回滚和操作留痕 |
| `tools/qianniu/knowledge/1688-inquiry-kb.json` | Windows 宿主文件 | 由发布流程原子生成的运行时快照 |
| `tools/qianniu/sop-requirements.json` | Windows 宿主文件 | 由发布流程原子生成的 AI 解析快照 |
| 命中记录 | `im.db.auto_replies.detail` | 保存 `kb_rule_id`、动作、风险和 `kb_version` |

容器 API 不直接连接 PostgreSQL，也不直接修改只读挂载。写路径固定为：

```text
浏览器 → 容器 API → Windows 宿主代理 → 队列安全点 → PostgreSQL
                                               → 原子运行时 JSON
```

## 2. 启动与迁移

`.env` 默认配置：

```text
KB_DB_HOST=127.0.0.1
KB_DB_PORT=7403
KB_DB_NAME=ais_kb
KB_DB_USER=ais_kb
KB_DB_PASSWORD=ais_kb_local_2026
KB_PUBLISH_POLL_SEC=2
```

启动宿主代理时会自动执行：

```text
docker compose up -d kb-db
宿主代理初始化 PostgreSQL 表
空库首次导入现有 JSON
```

迁移是幂等的：只有 `kb_rule` 为空时才从 JSON 导入。正式定义进入 PostgreSQL 后，后续发布只会重写运行时 JSON。

首次迁移后的基线发布为 `YYYY.MM.DD-r1`。之后每次发布递增一个不可变 revision。

## 3. 实时 CRUD 与生效规则

- 新增、修改、归档和说明项编辑都立即写入 PostgreSQL 草稿，不影响正在运行的任务。
- 发布申请会冻结“点击发布时”的草稿，之后继续编辑不会混入本次发布。
- 队列每 2 秒检查待发布申请；也支持通过发布触发事件立即检查。
- 作业安全点：队列没有正在执行或等待执行的浏览器作业，当前作业结束即可发布。
- 流程安全点：除队列空闲外，还必须没有 `flow_runs.status='running'` 的全自动流程。
- 发布期间队列安全锁被持有，不会出现“检查空闲后，下一个作业与文件替换同时开始”的竞态。
- 发布完成后无需重启 Bridge、监听或 Docker；下一条消息自动读取新快照。

删除采用两级语义：

1. 页面“归档”：`archived=true`、`enabled=false`，历史记录保留，可恢复。
2. 管理员“彻底删除”：只允许删除已归档规则；已发布版本中的历史快照不受影响。

## 4. 单条消息固定版本

自动回复处理一条消息时只读取一次知识库快照和一份 SOP 快照。AI 报价解析、FAQ、红线、重复次数判断和发送前风险检查都使用这组固定版本。

命中记录会写入 `auto_replies.detail.kb_version` 和 `sop_version`。因此可以区分某次回复使用的知识库与 SOP 版本，不会出现同一条消息前半段用旧规则、后半段用新规则。

## 5. 接口

```text
GET    /api/knowledge
GET    /api/knowledge/health
POST   /api/knowledge/rules
PUT    /api/knowledge/rules/{id}
POST   /api/knowledge/rules/{id}/archive
POST   /api/knowledge/rules/{id}/restore
DELETE /api/knowledge/rules/{id}          # 仅允许已归档、管理员
PUT    /api/knowledge/sections/{section}/{item_key}
POST   /api/knowledge/preview             # 草稿试运行，不发送、不计数
POST   /api/knowledge/publish             # safe_scope=job|flow
GET    /api/knowledge/publish-requests
POST   /api/knowledge/publish-requests/{id}/cancel
GET    /api/knowledge/versions
POST   /api/knowledge/versions/{id}/rollback
```

## 6. 验证

```powershell
# 后端语法和回归
python -m compileall -q backend
python -m pytest -q

# Node 知识库与版本固定
node tools\qianniu\test-kb.mjs

# 前端
cd frontend
npm run build

# 在线接口
python backend\tests\smoke_api.py http://127.0.0.1:6900
```

PostgreSQL 独立集成测试需要单独测试库：

```powershell
$env:AIS_KB_TEST_DSN="host=127.0.0.1 port=7403 dbname=ais_kb_test user=ais_kb password=<password>"
python -m pytest backend\tests\test_knowledge_store.py -q
```

## 7. 运维注意

- PostgreSQL 数据在 Docker 命名卷 `automatic-inquiry_ais_kb_data`。
- `kb-db` 端口只绑定 `127.0.0.1:7403`，不直接暴露给局域网。
- 运行 `.\deploy\backup-knowledge.ps1` 会把 PostgreSQL 自定义格式备份和两份运行时快照
  一起写到 `data/backups/knowledge/<时间>/`。
- 发布失败会恢复旧运行时快照，发布申请标记为 `failed`，待发布不会继续阻塞后续请求。
- 如果宿主代理未运行，容器 API 的知识库读写会返回 503；商家自动回复仍使用最后一份运行时快照。
