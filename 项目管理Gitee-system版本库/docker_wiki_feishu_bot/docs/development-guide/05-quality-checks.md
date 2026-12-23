# 质量检查

## 安装工具

```powershell
python -m pip install -r .\requirements-dev.txt
```

当前固定版本为 Ruff `0.17.8`，配置位于根目录 `ruff.toml`。

## 后端检查

```powershell
python -m ruff check .

Push-Location .\jxspace-api
python -m unittest discover -s tests -v
Pop-Location
```

Ruff 的 FastAPI `Depends()` 误报、历史 `sys.path` 后置导入和异常链风格已按项目
实际约束配置；未定义名称、导入排序、真正未使用的变量等规则保持开启。

## 前端检查

```powershell
Push-Location .\jxspace-web
npm install
npm run build
Pop-Location
```

当前 `package.json` 没有独立 `typecheck` 脚本，Next.js 生产构建会同时执行
TypeScript 检查。

## 容器检查

```powershell
docker compose config --quiet
docker compose build jxspace-api jxspace-web plugin-agent
```

发布链路的故障注入测试位于
`jxspace-api/tests/test_plugin_releases.py`，覆盖升级、失败保留旧版、回滚和卸载数据
保留，同时验证创建人、发布人、回滚人和停用人的审计字段。
