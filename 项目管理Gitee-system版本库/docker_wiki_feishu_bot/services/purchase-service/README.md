# 采购进度独立服务

把原来的 `产品采购进度提醒项目/cgjd_main.py` 包装成独立 FastAPI 服务。主系统通过 `jxspace-api` 适配层访问，不直接依赖模块源码目录。

## 端点

```text
GET  /health
GET  /meta
GET  /openapi.json

GET  /api/purchase/scheduler/status
POST /api/purchase/scheduler/start
POST /api/purchase/scheduler/stop
POST /api/purchase/scheduler/tasks/{slot}/start
POST /api/purchase/scheduler/tasks/{slot}/stop

POST /api/purchase/trigger?slot=morning&dry_run=false
GET  /api/purchase/logs?limit=20
GET  /api/purchase/logs/{log_id}

GET    /api/purchase/persons
POST   /api/purchase/persons
PUT    /api/purchase/persons/{person_id}
DELETE /api/purchase/persons/{person_id}
```

固定任务 `slot`：

| slot | 时间 | 说明 |
|---|---|---|
| `morning` | 周一、三、五 09:00 | 填表检查 |
| `due` | 每天 09:30 | 寄样和下单到期合并提醒 |
| `evening` | 周一、三、五 17:00 | 收尾检查 |
| `nightly` | 每天 23:00 | 源表增量同步到汇总表；每月第一个周一同时清理已下单历史 |

`scheduler/tasks/{slot}/start|stop` 的启停状态写入 `purchase_settings`，立即生效。
总开关停止后，启动总开关会恢复各任务上次的选择。

## 环境变量

| 变量 | 说明 |
|---|---|
| `DATABASE_URL` | PostgreSQL 地址；当前生产使用 `hzx_purchase`；为空时使用本地 SQLite |
| `PURCHASE_PROJECT_DIR` | `cgjd_main.py` 所在目录 |
| `PURCHASE_CONFIG_PATH` | `config.json` 路径 |
| `PURCHASE_SERVICE_TOKEN` | 模块服务 Token；为空时不校验 |
| `PURCHASE_RUN_TIMEOUT` | 单次提醒执行超时，默认 300 秒 |
| `PURCHASE_BACKEND` | `service` 时默认恢复本服务定时任务 |
| `PURCHASE_SERVICE_SCHEDULER_ENABLED` | 可选覆盖；留空时按 `PURCHASE_BACKEND` 自动决定 |

灰度期间主系统可能仍是 `PURCHASE_BACKEND=legacy`，此时服务默认不恢复定时任务，
由旧实现负责；切换主系统到 `PURCHASE_BACKEND=service` 后，服务会自动恢复定时任务。
需要强制关闭时，设置 `PURCHASE_SERVICE_SCHEDULER_ENABLED=0`。

## 本地运行

```bash
cd services/purchase-service
python -m pip install -r requirements.txt
PURCHASE_PROJECT_DIR="../../产品采购进度提醒项目" \
  uvicorn app.main:app --reload --port 8000
```

## Docker

从仓库根目录构建：

```bash
docker build -f services/purchase-service/Dockerfile -t jxspace-purchase-service .
```

生产环境把 `config.json` 挂载到 `/app/legacy/config.json`，不要把配置和凭据打进镜像。脚本可能会写回负责人映射缓存，因此该文件需要可写。
