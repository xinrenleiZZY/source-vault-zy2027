# 门户数据库切换记录（2026-11-19）

## 目标

- 原数据库：`192.168.40.194:6682/portal`
- 正式数据库：`192.168.40.140:5432/portal`
- PostgreSQL 版本：源库 `16.15`，目标库 `16.16`
- Alembic：`0006 (head)`

## 备份

| 文件 | 用途 | SHA256 |
|---|---|---|
| `backups/portal_source_pre_cutover_20261119.dump` | 切库前源库全量备份 | `C81210A6A5412A93151E5DD539CAC1445719F468AAB0E1CBEF74420E5F1EAC90` |
| `backups/portal_target_pre_overwrite_20261119.dump` | 覆盖前目标库历史副本 | `C593397591ADC50317EAE1271CC7A2800A6818B36C23F4082C18E33258887F96` |

两份备份均使用 `pg_dump -Fc --no-owner --no-privileges` 生成，并通过
`pg_restore -l` 归档检查。

## 执行记录

1. 停止 `portal-api`，冻结门户写入。
2. 重新备份源库。
3. 单独备份目标库原有历史副本。
4. 使用 `pg_restore --clean --if-exists --no-owner --no-privileges
   --single-transaction` 将源库完整覆盖目标库。
5. 修改门户连接配置，正式 API 连接 `192.168.40.140:5432`。
6. 旧本地 `portal-db` 和 `portal_pgdata` 保留，放入 `legacy-db` profile。

## 校验结果

- 全库 38 张表，逐表行数与内容哈希一致。
- 20 个序列的当前值一致。
- 123 个外键、唯一、主键和检查约束存在。
- `sys_audit_log` 包含 13 个分区子表。
- `alembic_version=0006`。
- 最终快照包含 32 个应用、22 台虚拟机、62 条 IAM 用户角色关系。

## 冒烟结果

- API 健康检查 `GET /api/health`：`200`。
- RS256 JWKS：`200`，返回两个 `kid`。
- 无 token 访问 `/api/apps`：`401`。
- 门户服务账号登录：`200`。
- refresh 轮换：`200`，刷新后可访问当前用户和应用列表。
- 登出：`200`。
- 服务账号按角色可见 24/32 个应用、20/22 台 VM。
- 21 个非空 VM 凭据全部通过新库读取并成功解密，1 台 VM 未配置密码。
- Redis：`PONG`。
- 停止旧 `portal-db` 后，API 仍保持 `healthy`，登录、refresh 和应用读取正常。

## 回滚

应用回滚前先冻结新库写入。根据回滚目标选择：

1. 恢复目标库覆盖前副本：

   ```powershell
   pg_restore -h 192.168.40.140 -p 5432 -U portal -d portal `
     --clean --if-exists --single-transaction `
     backups/portal_target_pre_overwrite_20261119.dump
   ```

2. 或恢复旧本地数据库并把 `DATABASE_URL` 临时改回
   `postgresql://portal:<密码>@portal-db:5432/portal`。

切换后若正式库已经产生新写入，直接回退会丢失这些数据，必须先冻结写入并完成差异导出。

## 正式库备份

后续正式备份必须直接连接 `192.168.40.140:5432`：

```powershell
pg_dump -h 192.168.40.140 -p 5432 -U portal -d portal -Fc `
  -f backups/portal_YYYYMMDD_HHmmss.dump
pg_restore -l backups/portal_YYYYMMDD_HHmmss.dump
```

不能再以 `docker exec portal-db pg_dump` 作为正式数据库备份。
