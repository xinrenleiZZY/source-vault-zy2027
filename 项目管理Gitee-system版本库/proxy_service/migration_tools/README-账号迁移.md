# 领星账号迁移

本目录应位于 `proxy_service\migration_tools`。

本工具只迁移领星账号和保存的账号凭据，不迁移旧代理用户、调用日志、配额或业务数据。
账号导出同时包含各账号的 TOTP 配置。

## 从旧环境导出

在旧环境 `proxy_service` 目录执行：

```powershell
python .\migration_tools\export_accounts.py `
  --output ".\migration_tools\lingxing-accounts.json"
```

如果旧环境配置了 `.venv`，也可以使用
`.\.venv\Scripts\python.exe` 代替 `python`。脚本从
`127.0.0.1:6379` 读取 Redis，并以 `lx:gacct_index` 中的实际全局账号为准，
不会批量导入测试用户的历史快照。

导出文件包含 Token 和混淆后的账号密码，属于敏感文件，不要发到公开渠道。
其中也包含身份验证器 Secret。

## 仅迁移 TOTP 配置

如果新环境账号已经导入，只缺 MFA Secret：

```powershell
python .\migration_tools\export_mfa.py `
  --output ".\migration_tools\lingxing-mfa.json"

python .\migration_tools\import_mfa.py `
  --file ".\migration_tools\lingxing-mfa.json"

python .\migration_tools\import_mfa.py `
  --file ".\migration_tools\lingxing-mfa.json" `
  --apply
```

## 导出浏览器 profile

先停止旧环境主服务，再复制 profile：

```powershell
docker stop lingxing-proxy

docker cp `
  lingxing-proxy:/app/browser_profiles/. `
  ".\migration_tools\browser_profiles"
```

复制完成后如仍需旧服务，可以重新启动：

```powershell
docker start lingxing-proxy
```

## 在新环境预演

先把 `lingxing-accounts.json` 和本目录复制到新 VM 的 `proxy_service` 下。

```powershell
.\.venv\Scripts\python.exe .\migration_tools\import_accounts.py `
  --target-user 新VM代理用户ID `
  --file .\migration_tools\lingxing-accounts.json
```

默认是预演，不会写 Redis。输出中的 `Accounts to import` 应与旧环境全局账号数量一致。

## 正式导入

```powershell
.\.venv\Scripts\python.exe .\migration_tools\import_accounts.py `
  --target-user 新VM代理用户ID `
  --file .\migration_tools\lingxing-accounts.json `
  --apply
```

导入前会自动把目标用户已有的领星账号备份到
`account-import-backup-时间.json`。

## 导入浏览器 profile

把导出的 `browser_profiles` 内容合并到新环境配置的 profile 目录。使用原生启动时通常是：

```text
E:\项目路径\proxy_service\browser_profiles_native
```

使用 `robocopy` 保留隐藏文件：

```powershell
robocopy `
  ".\migration_tools\browser_profiles" `
  ".\browser_profiles_native" `
  /E /COPY:DAT /R:2 /W:2
```

Chrome Cookie 可能使用 Windows DPAPI 加密。跨虚拟机直接复制 profile 不保证 Cookie
可解密；如果验证失败，账号仍可通过已保存的用户名和密码重新登录，可能触发短信或邮箱验证。

## 验收

1. 重启 `proxy_service`。
2. 登录新 VM 的代理用户。
3. 打开“领星账号”页面。
4. 核对账号数量和旧环境全局账号数量一致。
5. 切换一个账号并执行“立即检测登录态”。
6. 调用一个只读接口验证数据和登录态。

