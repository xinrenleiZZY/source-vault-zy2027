# 门户 Nginx 配置归属

本目录只管理门户自己的配置，不管理共享 Nginx 安装目录。

## 文件

- `portal.conf`：门户 server 配置，由共享 `nginx.conf` 通过 `include portal.conf;` 引入。
- `portal-https.conf.example`：生产 HTTPS 模板，不从仓库直接加载。

共享 Nginx 的 `nginx.conf`、二进制、日志、证书和其他业务 server 由宿主基础设施维护，不进入门户仓库。

## Windows 发布

```powershell
.\deploy\windows\test-portal-nginx.ps1
.\deploy\windows\install-portal-nginx.ps1
.\deploy\windows\rollback-portal-nginx.ps1
```

安装脚本会先备份线上 `portal.conf`，复制后执行 `nginx -t`。语法测试失败时自动还原，不会执行 reload。

共享 `nginx.conf` 只需要包含一次：

```nginx
include portal.conf;
```
