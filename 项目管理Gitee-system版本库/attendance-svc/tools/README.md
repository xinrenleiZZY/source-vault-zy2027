# 工具脚本

开发阶段统一从仓库根目录执行，并显式使用 `src/`：

```powershell
uv sync --frozen --no-install-project
$env:PYTHONPATH = (Resolve-Path src)
$python = ".\.venv\Scripts\python.exe"
```

| 脚本 | 用途 |
| --- | --- |
| `verify_portal_integration.py` | 门户 SSO、RBAC、DS 和 API 代理端到端验收 |
| `verify_phase.py` | 排班阶段产物和参考结果核对 |
| `inspect_all.py` | 批量检查输入工作簿结构 |
| `inspect_xlsx.py` | 检查单个工作簿 |
| `analyze_dec26.py` | 分析 2026 年 12 月排班数据 |
| `provision_feishu_connectors.py` | 初始化飞书连接器配置 |
| `seed_hr_attendance_prototype.py` | 导入本地原型数据 |
| `test_feishu_readonly_matrix.py` | 只读飞书接口矩阵验证 |

涉及真实员工数据或飞书写操作的脚本只能在受控环境执行。
