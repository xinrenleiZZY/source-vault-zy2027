# 运行手册（Runbook）— 群消息推送服务

> 给谁看：值班的人、接手的人、事故当天被叫起来的人。
> 规则：每条都必须是**实际执行过**的；没验证过的步骤标 `未验证`。
> 最后更新：2026-10-14 ｜ 维护人（owner）：IT-钟（待确认）

---

## 1. 基本信息

| 项 | 内容 |
| --- | --- |
| 系统名 / 一句话定位 | 群消息推送服务：店铺绩效 + 亚马逊 Coupon 群消息 |
| 仓库地址 | 未纳入版本库（本地目录 `E:\ZY2026\店铺审查\群消息推送服务`） |
| Owner（第一责任人） | IT-钟（待确认） |
| 值班 / 备份联系人 | 待使用者补充 |
| 运行环境 | prod（本机 Docker Compose 单容器） |
| 调度方式 | 手动 / 由上游系统调用 `POST /api/v1/send` |
| 关键依赖（外部系统） | 飞书开放平台（`open.feishu.cn`）：`auth/v3/tenant_access_token/internal`、`im/v1/messages` |
| 数据敏感级别 | 内部；含店铺/运营名与费用口径数据；凭证为飞书应用 secret |

---

## 2. 环境与访问

| 项 | 内容 |
| --- | --- |
| 部署机 / 容器 | 本机 Docker，容器名 `group-message-push-service` |
| 本机 IP / 访问地址 | `192.168.40.34`（有线网卡 Ethernet0）；控制台 `http://192.168.40.34:7609/`，健康检查 `http://192.168.40.34:7609/healthz` |
| 代码路径 | `E:\ZY2026\店铺审查\群消息推送服务` |
| 镜像 tag | `group-message-push-service:2.0.0`（回退用：`shop-perf-alert:1.3.0`） |
| 配置来源 | 项目根 `.env`（Git 忽略；**不要**把真实值写进代码或文档） |
| 凭据存放位置 | 服务器 `.env`（`FEISHU_APP_ID` / `FEISHU_APP_SECRET` / `API_TOKEN`）；本手册不记录具体值 |
| 日志路径 | 容器内 `/app/logs/app.log`（宿主 `./logs/app.log`），`stdout/stderr` 同时输出 |
| 数据/导出物路径 | 容器内 `/app/data/alerts.db`（宿主 `./data/alerts.db`） |
| 数据库地址与库名 | SQLite 单文件 `data/alerts.db`（不含密码） |

**上线 / 更新代码步骤**（实际执行过）：

```bash
# 1) 更新代码后，在项目目录构建并启动（会替换容器）
docker compose up -d --build

# 2) 确认容器与健康状态
docker compose ps

# 3) 确认依赖与版本
curl -s http://127.0.0.1:7609/healthz
```

---

## 3. 日常运行

| 操作 | 命令 / 方式 | 验证是否成功 |
| --- | --- | --- |
| 启动 | `docker compose up -d` | `docker compose ps` 显示 `Up (healthy)` |
| 停止 | `docker compose down` | 容器消失；`data/`、`logs/` 保留 |
| 重启 | `docker compose restart` | `/healthz` 返回 200 |
| 手动触发一次推送 | `curl -X POST http://127.0.0.1:7609/api/v1/send -H "Content-Type: application/json" -d '[[...]]'` | 返回 `code=0`、`sent=true`、`data.record_saved=true` |
| 干跑（dry-run） | 同上请求体加 `"dry_run": true`，或用 `POST /api/v1/preview` | 返回 `status=preview`；**不实际发送**（preview 不落库，dry-run 落一条 `preview` 记录） |
| 健康检查 | `curl -s http://127.0.0.1:7609/healthz` | 200，含端口/通道/就绪状态 |
| 查看实时日志 | `docker compose logs -f --tail=200` | 日志含 `run_id=` |
| 按 run_id 追一次运行 | `grep "<run_id>" logs/app.log` | 能串起该次请求的全部日志 |

**定时任务清单**

| 任务 | 调度表达式 | 预计耗时 | 超时告警阈值 | 失败影响 |
| --- | --- | --- | --- | --- |
| 无（由上游按需调用） | N/A | 单次 < 5s | 无 | 消息未送达，可重发 |

---

## 4. 监控与告警

| 指标 | 正常范围 | 告警阈值 | 收到告警先看什么 |
| --- | --- | --- | --- |
| 推送成功率 | ≥ 99% | 连续 3 次失败 | `logs/app.log` 中 `推送失败` 与该 `run_id` |
| 单次运行耗时 | < 2s | > 10s | 飞书接口耗时、网络连通性 |
| 落库失败 | 0 | ≥ 1 | 日志 `写入推送记录失败`；检查 `data/` 写权限与磁盘 |
| 磁盘占用 | — | `logs/` 超过旋转总量 | 日志轮转是否生效（`LOG_MAX_BYTES` × `LOG_BACKUP_COUNT`） |

**处置顺序**：① 用 `run_id` 确认是否真故障 → ② 判断影响面（消息没发出去 / 发重了）→ ③ 能快速恢复就恢复 → ④ 记录时间线，事后复盘。

---

## 5. 常见故障处置

| 症状 | 判定方式 | 处置步骤 | 升级条件 |
| --- | --- | --- | --- |
| 飞书接口超时 / SSL 错误 | 日志出现 `调用飞书接口异常`、`SSLError`、`Timeout` | 确认网络与代理 → 稍后重发（消息发送不自动重试是刻意设计） | 连续 30 分钟未恢复 |
| 返回「未指定推送目标群」 | `code=1`，message 含该提示 | 在请求里传 `target`，或配置 `FEISHU_DEFAULT_CHAT_ID` / `FEISHU_GROUPS` | 无需升级 |
| 返回 401 | HTTP 401 | 检查 `.env` 是否配置了 `API_TOKEN`；调用方需带 `X-API-Token` | 无需升级 |
| 控制台页面 401 / 空白 | 浏览器请求 `/api/ui/*` 返回 401 | 在页面顶部 Token 输入框填入 `API_TOKEN`（会记住在 localStorage） | 无需升级 |
| 落库失败（`UNIQUE constraint failed`） | 日志 `写入推送记录失败` 含 `UNIQUE` | 属历史缺陷；1.1.0 起每批次只写一条记录，若复现请按事故处理 | **一律升级**（审计丢失） |
| 容器启动即退出 | `docker compose logs` 有报错 | 看是否配置校验失败（会打印字段名、不回显取值）；核对 `.env` | 无法定位时升级 |
| `/app/data` 不可写 | 日志 `[entrypoint] 警告：/app/data 不可写` | 宿主 `data/` 目录需对容器 UID（默认 10001）可写；或构建时 `--build-arg APP_UID=$(id -u)` | 影响数据持久化时升级 |
| 任务报成功但产出为 0 行 | `row_count=0` 且 `status=sent` | 视为高危：查是否解析失败被当 0 → 恢复数据优先 | **一律升级** |

---

## 6. 回滚

**回滚决策条件**（出现即回滚，不用再讨论）：

- 消息发送错误内容或重复发送，且 30 分钟内无法定位修复；
- 接口持续 5xx 导致上游中断；
- 推送记录大范围丢失。

**回滚步骤**：

> **回滚要点（1.2.x）**
> - 消息形态是配置项而非代码：把 `.env` 的 `DEFAULT_MODE` 改回 `card` 再 `docker compose up -d`
>   即可，不必回退镜像。**代价**：@ 名单已换成 `union_id`，卡片模式的 `<at id=on_...>`
>   不被识别，等于放弃 @ 提醒；回滚前先确认这个代价可接受。
> - 镜像级回退：每次发布前把当时的镜像打标 `shop-perf-alert:pre-<版本>`；
>   当前为 `shop-perf-alert:pre-1.3.0`（= 1.2.1 内容）。
> - 1.3.0 的版式回退只需改配置：`DEFAULT_MODE=post`（纯列表）或 `card`，无需回退镜像。

```bash
# 1) 切回上一版本镜像（每次发布前打标 pre-<版本>；1.3.0 的前一版为 pre-1.3.0）
docker compose down
docker tag shop-perf-alert:1.0.0 shop-perf-alert:rollback 2>/dev/null || true
#    修改 docker-compose.yml 的 image 指向 rollback 后：
docker compose up -d

# 2) 数据库：本次为"新增列 run_id"，可逆（旧代码忽略该列即可）
#    无需 downgrade；若执行过 alembic upgrade，可用 `alembic downgrade -1` 回退结构

# 3) 验证
curl -s http://127.0.0.1:7609/healthz

# 4) 通知下游：说明回滚版本与影响时间窗
```

**数据可逆性**

| 本次变更 | 是否可逆 | 不可逆部分的处理方案 |
| --- | --- | --- |
| 新增 `send_batches.run_id` 列 | 可逆 | 旧代码忽略该列 |
| 落库行为由"每群一条"改为"每批次一条" | 可逆（切回旧代码） | 旧行为本身有缺陷（会丢记录），不建议回退 |
| 容器改为非 root 运行 | 可逆 | 若宿主卷权限无法对齐，回退到 root 运行镜像 |
| 默认消息形态 `card` → `post`（1.2.0） | 可逆 | 改 `.env` 的 `DEFAULT_MODE=card` 重建容器即可；但 `union_id` 名单在卡片下全部 @ 失效 |

**演练记录**：回滚演练时间：未演练（标记 `未验证`）。

---

## 7. 密钥轮换

| 密钥 | 用途 | 存放位置 | 轮换方式 | 轮换后如何验证 | 上次轮换 |
| --- | --- | --- | --- | --- | --- |
| `FEISHU_APP_SECRET` | 自建应用获取 tenant_access_token | `.env` | 飞书开放平台重置 → 更新 `.env` → `docker compose up -d` 重建容器 | 发一条 dry_run 之外的测试消息，返回 `sent=true` | 未知（待确认） |
| `API_TOKEN` | 接口鉴权 | `.env` | 生成新令牌 → 更新 `.env` → 重启 → 通知调用方更新 | 无令牌返回 401，正确令牌返回 200 | 未知（当前为空=未启用） |

轮换步骤：更新 `.env` → 重启服务 → 用一次真实调用确认生效 → 确认旧凭据已失效。

---

## 8. 变更与发布

| 日期 | 版本 / tag | 变更摘要 | 发布人 | 是否已回滚 |
| --- | --- | --- | --- | --- |
| 2026-09-12 | 1.0.0 | 首版上线（7609） | IT-钟 | 否 |
| 2026-10-08 | 1.1.0 | 架构升级：pydantic-settings/SecretStr、run_id、日志轮转、端口分层、群发审计修复、非 root、CORS 白名单、测试与文档 | IT-钟 | 否 |
| 2026-10-14 | 1.2.0 | 默认消息形态改为富文本（post）；@ 名单改用 `union_id`（7 人），已实测 7/7 命中 | IT-钟 | 否 |
| 2026-10-20 | 1.2.1 | 修复改名/调岗后 @ 静默失效：@ 匹配改为「整串精确 → 人名兜底」，未命中写 WARNING 并回传 `at_unmatched` | IT-钟 | 否 |
| 2026-11-02 | 1.3.0 | 新增 `post_md`（富文本 + md 表格）并设为默认；测试群实测通过，@ 仍支持 `union_id` | IT-钟 | 否 |

> 上线前 **MUST** 逐项完成 `docs/release-checklist.md`。

---

## 9. 事故响应

| 事故等级 | 判定 | 谁拍板 | 通报时限 | 通报对象 |
| --- | --- | --- | --- | --- |
| P0 | 错误消息已发出 / 群消息重复发送 / 凭据泄露 | Owner | 立即 | 使用者 + 相关群负责人 |
| P1 | 推送失败或审计记录缺失，影响对账 | Owner | 30 分钟内 | 使用者 |
| P2 | 单次推送失败但可重发 | 值班 | 当天 | 使用者 |

**复盘要求**：P0/P1 **MUST** 在 3 个工作日内产出复盘（时间线 + 根因 + 改进项 + 责任人 + 期限），改进项 **MUST** 转化为测试。

---

## 10. 联系与升级路径

1. 值班：待使用者补充
2. 备份：待使用者补充
3. Owner：IT-钟（待确认）
4. 依赖的外部系统支持：飞书开放平台（企业管理员）

---

## 附：数据库迁移怎么跑（已在本机执行验证，容器内路径 `未验证`）

```bash
# 在装有开发依赖的机器上（pip install -e ".[dev]"）
cd "<项目目录>"
export ALERT_DB_PATH="/app/data/alerts.db"   # 指向要迁移的库文件
alembic heads                # 必须只有 1 个 head
alembic current              # 查看当前版本
alembic upgrade head         # 应用迁移
alembic upgrade head --sql   # 需人工复核 SQL 时

# 已有库接入基线（库结构已与基线一致时）
alembic stamp 20261008090000
```
