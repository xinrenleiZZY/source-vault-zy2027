# 采购群监控独立服务

把原来由 `jxspace-api/main.py` 直接读取监控文件、直接控制 `.monitor_stop` 的接口，
收敛为独立 FastAPI 服务。主系统通过 `/api/monitor/*` 代理访问。

## 端点

```text
GET  /health
GET  /meta

GET  /api/monitor/logs
GET  /api/monitor/products
GET  /api/monitor/groups
GET  /api/monitor/status
POST /api/monitor/start
POST /api/monitor/stop

GET  /api/monitor/detail-log
GET  /api/monitor/log-files
GET  /api/monitor/log-files/{filename}
GET  /api/monitor/download
POST /api/monitor/resend
```

## 环境变量

| 变量 | 说明 |
|---|---|
| `JXSPACE_PROJECT_DIR` | 监控项目根目录，默认 `/app/project` |
| `JXSPACE_DATA_DIR` | `settings.json` 所在目录，默认 `/app/data` |
| `MONITOR_SERVICE_TOKEN` | 服务间 Token；为空时不校验 |
| `FEISHU_APP_ID` / `FEISHU_APP_SECRET` | 重发文件时使用 |

## 说明

当前服务同时运行 API 和工作进程：

- `monitor-service` 负责 API、状态、日志、产品、群聊和文件重发。
- 同一容器内的 worker 负责 WebSocket 监听和 `record_product.py`。
- 监控数据写入 `MONITOR_DATA_DIR`（默认 `/app/monitor-data`）。

