# api_raw_responses 归档策略

本策略只处理 `api_raw_responses`，不修改任何业务表。

## 抓取分级

| capture_reason | 条件 | 数据库正文 | 默认保留 |
|---|---|---|---:|
| `failure` | HTTP 失败、`success=false` 或调用异常 | 仅 NAS JSON 路径 | 180 天 |
| `schema_anomaly` | 调用方显式标记的字段/结构异常 | 仅 NAS JSON 路径 | 180 天 |
| `success_sample` | 高频接口按内容哈希确定性采样 | 仅 NAS JSON 路径 | 30 天 |
| `success_full` | 小体积接口的成功响应 | 仅 NAS JSON 路径 | 30 天 |
| `success_metadata` | 高频成功响应但未抽中样本 | 仅保存结构摘要、大小和哈希 | 7 天 |
| `legacy` | 迁移前的历史记录 | 保持原状态 | 90 天 |

高频来源当前包括 `showOnline`、`showOnline_scraper`、`sales_statistics`、
`product_lists`、`profit_report`、`orderListsV2`、`storage_lists`、
`purchase_plan_new`、`purchase_order_board` 和 `ad_campaign_report`。

## 大正文归档

- 所有实际抓取到的完整原始响应统一保存为未压缩 `.json`，不在数据库正文列保留副本。
- 容器内归档目录：`/app/_archive/api_raw/YYYY/MM/DD/<source>/<hash>.json`。
- 数据库 `response_raw` 置空，只保存 NAS `archive_path`、原始字节数和 SHA-256。
- 归档失败时该条记录不入库，保留在内存队列等待重试；大正文不会回写数据库。

可通过 `API_RAW_ARCHIVE_DIR` 修改归档根目录。

容器写入本机 `_archive/api_raw`，Windows 计划任务每 240 分钟执行
`scripts/upload_raw_archive_to_nas.ps1`，把已完成的 `.json`/`.jsonl` 文件移动到：

```text
\\192.168.40.3\home\yy021-Zenyth-Auto-DB\yy021-api-raw-archive\api_raw
```

## 分级清理

默认只预检：

```powershell
python scripts/purge_raw_responses.py
```

确认后按分级策略归档并删除：

```powershell
python scripts/purge_raw_responses.py --archive --yes
```

统一按固定天数清理仍可使用：

```powershell
python scripts/purge_raw_responses.py --mode uniform --days 90 --archive --yes
```

计划任务：

- `YY021_RawArchive_NAS_Sync`：每 240 分钟同步归档文件到 NAS。
- `YY021_RawArchive_Retention`：每天 03:00 执行分级归档和清理。
