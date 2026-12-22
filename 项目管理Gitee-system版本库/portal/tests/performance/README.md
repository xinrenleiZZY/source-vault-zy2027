# 门户性能测试

## 浏览器测试

需要本机临时安装 Playwright 和 Lighthouse，以及 Chrome：

```powershell
.\tests\performance\setup-tools.ps1
node .\tests\performance\dashboard-waterfall.mjs
node .\tests\performance\user-page-probe.mjs
node .\tests\performance\settings-probe.mjs
node .\tests\performance\spa-probe.mjs
```

脚本默认访问 `http://127.0.0.1:6690`，账号从 `saas_jx_system/.env` 的 `BOT_PORTAL_*` 读取。

## API 与并发测试

脚本在 API 容器内运行，避免客户端网络干扰：

```powershell
Get-Content .\tests\performance\api-benchmark.py -Raw |
  docker exec -i portal-api python -

Get-Content .\tests\performance\vm-maintenance-smoke.py -Raw |
  docker exec -i portal-api python -
```

## 2026-12-11 优化后基线

- 仪表盘首屏 API：16 → 7；
- `/api/auth/me` 重复：4 → 0；
- 用户列表：约 1.5–1.8 s → 约 0.24–0.37 s；
- 用户列表 SQL：197 → 10；
- 10 路并行刷新：全部成功；
- 2 worker 下并发 20：
  - `/api/apps` P95 约 239 ms；
  - `/api/users` P95 约 361 ms；
  - `/api/analytics/dashboard` P95 约 246 ms。

## 通过标准

- 12 个核心页面无脚本错误；
- 仪表盘 API 数不超过 8；
- 用户页不重复请求 `/api/auth/me`；
- GET 用户列表没有 INSERT/UPDATE/DELETE；
- GET 虚拟机列表没有 INSERT/UPDATE/DELETE；
- 并发 20 无 5xx；
- 10 路并行 refresh 全部返回可用 Access Token。
- 设置页不请求 `/api/auth/me`；
- 本地 flow/file 数据库备份可恢复。
