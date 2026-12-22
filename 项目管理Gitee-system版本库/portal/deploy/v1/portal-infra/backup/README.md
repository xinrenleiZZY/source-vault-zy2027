# 本地数据库备份

更新：2026-12-11

## 范围

当前只备份本地 `portal-v1-local-db`：

- `flow_db`
- `file_db`

40.140 正式门户数据库暂不备份：当前账号没有 `BYPASSRLS` 或等价的全库导出权限，`pg_dump` 会被 RLS 拒绝。未获得数据库管理员授权前，不重复尝试远程全库备份。

## 文件

每天生成：

```text
local_flow_<UTC时间>.dump
local_flow_<UTC时间>.dump.sha256
local_file_<UTC时间>.dump
local_file_<UTC时间>.dump.sha256
last_success
```

保留 30 天。只有 flow/file 两个备份都通过 `pg_restore -l` 校验后，才更新 `last_success`。

## 健康检查

`portal-v1-backup` 检查最近 26 小时内存在 `local_*.dump`，否则 unhealthy。

## 已完成的恢复验证

2026-12-11 已在本机执行：

1. 创建临时数据库；
2. 将 flow/file 备份完整恢复；
3. 查询 public schema 表数量；
4. 删除临时数据库。

结果：

```text
flow_restore_tables=5
file_restore_tables=5
```

## 恢复原则

- 临时库必须由对应业务角色拥有；
- 使用 `--no-owner --no-privileges` 恢复；
- 恢复后先核对表和关键行数，再切换服务；
- 不直接覆盖正在运行的 `flow_db` 或 `file_db`。

## 自动恢复验证

```powershell
.\deploy\v1\portal-infra\backup\verify-local-backup.ps1
```

脚本会把最新 flow/file 备份恢复到临时数据库、查询 public 表数量，然后删除临时库。
