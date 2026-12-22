# HCC 3.2 自动更新 QA 验收报告

- 验收人：qa-dev（QA）
- 验收时间：2026-11-16
- 唯一契约：`docs/HCC-3.2-自动更新契约.md`
- 写作用域：`tests/`、`README.md`、`docs/`（契约文档与实现文件均未改动；`server/`、`collector/`、`admin_tray.py`、`server/static/` 零改动）

## 1. 验收命令与结果

| 项目 | 命令 | 结果 |
|---|---|---|
| 全量测试 | `python -m pytest -q` | **76 passed, 13 warnings in 19.85s**（wall≈22.2s；0 failed / 0 skipped / 0 xfail） |
| 语法编译 | `python -m compileall -q -x "build\|__pycache__" .` | 通过（51 个 .py，exit 0；排除 `build/`、`__pycache__`） |
| 版本号 | 服务端/员工端/管理端/默认资料/静态资源/`main.py --version` | 全部 **3.2.0**（自动化断言见 §2.4） |

构成：3.1 既有 38 条用例全部保持通过 + 3.2 新增 38 条（`tests/test_32_updater.py` 31 条、`tests/test_32_manifest.py` 7 条）。
测试均在 TestClient + fake PortalAuth + 临时 artifacts/APPDATA/LOCALAPPDATA 下运行，不联网、不启动真实 PowerShell 升级、不弹 Tk。

## 2. 测试用例清单

### 2.1 版本断言同步（3.1.0 → 3.2.0）
- `tests/test_api.py`：`/api/version` 断言与注册 `托盘版本`。
- `tests/test_31_features.py`：注册 `托盘版本`、静态资源 `styles.css?v=` / `app.js?v=`。
- `tests/test_31_collector.py`：`profile_store.DEFAULTS["托盘版本"]` 与 `load()` 默认值。
- 3.1 的全部行为用例（领用档案/配件变更/解绑回收/归还验收/409 重登/老库迁移/collector 409 等）保持全绿。

### 2.2 新增 `tests/test_32_updater.py`（31 条）
| 分组 | 用例要点 |
|---|---|
| sha256 | `sha256_file` 与 hashlib 一致 |
| download_package | 成功写入目标文件 + progress 回调 + `.part` 不残留；**size 不符**抛 `UpdateError` 且目标/.part 清理；**SHA 不符**同样清理；HTTP 404 包装为 `UpdateError` 并清理；manifest 缺 sha256 拒绝下载 |
| fetch_manifest | 成功解析（URL/`target=admin`/timeout/User-Agent 正确）；HTTPError → `UpdateError`；URLError → `UpdateError`；缺 `version`、非法 JSON、JSON 非对象各自报错；未配置服务器报错 |
| build_update_script | 含 `Wait-Process`、`Get-FileHash`、`robocopy`（`/E /NFL /NDL /NJH /NJS /R:2 /W:1`，不含 `/MIR`）、`tar.exe`、`Expand-Archive`、`Start-Process`、install_dir/exe/log/`$parentPid`/expected sha/version；**单引号路径转义**（`O'Brien`→`O''Brien`）；parent pid 缺省=0 |
| apply_update | monkeypatch `sys.frozen=True`：下载校验后以隐藏 PowerShell `-EncodedCommand` 启动，解码脚本文本含关键命令/路径/parent pid/expected sha，`CREATE_NO_WINDOW`、stdin/stdout DEVNULL，Python 侧写 update.log；非 frozen 抛「仅打包版支持自动更新」且不下载；缺 version 抛错；下载失败写日志并抛错 |
| Agent 自动更新策略 | 自动更新=False / `HCC_NO_AUTO_UPDATE=1` → 不 apply（只提醒一次）；自动更新=True → apply 一次并退出（`stop_event`+`icon.stop`）；无新版本不 apply；manifest 失败托盘继续运行；自动关闭时**手动**确认仍可更新；手动取消不更新；apply 失败保持托盘可用 |
| AdminTray 自动更新策略 | auto_update=False / `HCC_NO_AUTO_UPDATE=1` → 不 apply；auto_update=True → apply 并退出；无新版本不 apply；**`--check` 自检模式绝不触发更新**（mock fetch_manifest 断言未被调用）；apply 失败保持托盘可用 |
| 版本号 | 服务端 `APP_VERSION`、`agent.VERSION`、`admin_tray.VERSION`、`profile_store.DEFAULTS`、`updater.USER_AGENT` 均 3.2.0；`main.py --version` 输出 `HCC Agent 3.2.0` |

### 2.3 新增 `tests/test_32_manifest.py`（7 条）
| 用例 | 覆盖契约 |
|---|---|
| agent 清单与下载字节一致 | `/api/source/version?target=agent` 200、version 3.2.0/date/target/name/download/notes；`sha256/size` 与 `GET /api/source/download?target=agent` 字节一致；确认是对动态注入 `agent_seed.json` 后的字节计算（seed.server=请求 base URL，且与源码 zip 原始字节不同） |
| admin 清单与下载字节一致 | `sha256/size` 与 `HCCAdminTray.zip` 文件字节一致，下载内容逐字节相等 |
| 缓存与发布说明 | 连续两次清单完全一致；`HCC_RELEASE_NOTES` 变化只影响 `notes`，`sha256/size/date` 不变（两 target 均验证） |
| 缺产物 503 | agent/admin 清单与下载均 503 且 detail 含「安装包尚未生成」；`/api/version` 仍 200、新字段为空值不 500 |
| 部分产物缺失 | 仅 agent 存在时 agent 200、admin 503 |
| 非法 target 404 | `web/source/bad-target/空值` → 404；download 非法 target → 404 |
| `/api/version` 新字段 | agent/admin 的 `sha256/size/date` 与清单一致、旧字段保留、`/api/agent/version` 别名一致；web 不需要清单字段（空值） |

## 3. 文档更新

- `README.md`：标题/版本 `V3.1.0` → `V3.2.0`；新增「3.2 自动更新」章节（启动 + 每 6 小时自动检查、SHA256 校验、静默覆盖安装并自动重启、保留 `agent_seed.json`/管理端 `config.json`、失败回退旧版并写 `update.log`、ZIP 下载仅首次安装、`HCC_NO_AUTO_UPDATE=1` 关闭后台自动应用、`/api/source/version` 与 `/api/version` 新字段）；「已实现」与「部署员工端」同步；关键配置表新增 `HCC_NO_AUTO_UPDATE`。
- `docs/HCC-2.0-实施说明.md`：当前发布版本改 `V3.2.0`，补充 3.2 自动更新说明并指向 3.2 契约；保留 3.1 说明。
- 契约文档 `docs/HCC-3.2-自动更新契约.md` 未改动。

## 4. 发现的问题（未改实现，交由对应 owner/Lead 判断）

**未发现阻塞级实现问题**；自动化全部通过。以下为低危观察项：

1. **非打包（源码）模式默认自动更新开启**：`Agent`/`AdminTray` 默认 `自动更新=True`，源码运行（无 `sys.frozen`）时若服务端有更高版本，每 6 小时会尝试一次并在托盘提示「仅打包版支持自动更新」。不影响打包版与契约；开发/QA 机器建议设 `HCC_NO_AUTO_UPDATE=1`（契约已支持）。可选优化：非 frozen 模式自动检查静默降级为「提示下载页」。
2. **检查失败后的重试节奏**：沿用 `UPDATE_CHECK_SECONDS`（6 小时）后才重试，断网恢复不会立即复查；契约未要求更快重试，属后续可优化项。
3. **manifest 缺少 `size` 时**：`download_package` 只校验 SHA256（服务端清单始终返回 size，实际无影响）；如要严格可按契约要求缺 size 即报错。
4. **脚本编码排查提示（非产品问题）**：更新脚本以 `-EncodedCommand` UTF-16LE 传给 PowerShell，中文/日志正常；QA 另用 PowerShell 5.1 Parser 校验生成的脚本文本，UTF-8 BOM 文件解析 **PARSE_OK**。若把脚本另存为无 BOM UTF-8 再用 `ParseFile` 会被按 ANSI 误读（仅手工排查注意事项）。

## 5. 需 Lead 真机演练的点（自动化无法覆盖）

1. **3.2.0 产物 + Docker 重建**：`build_release.ps1` 生成新 `HostCollector.zip`/`HCCAdminTray.zip` 后 `docker compose up -d --build`，核对 `/api/source/version` 的 `sha256/size` 与下载字节、`date` 为打包日期（自动化已覆盖逻辑，真机确认 artifacts 挂载与缓存失效/版本刷新）。
2. **真实升级演练（员工端）**：把 3.2.0 产物解压到临时安装目录、临时 `%APPDATA%` 启动 `HostCollector.exe`；临时服务端/脚本让 manifest 报 `9.9.9` 指向同包 → 观察 `update.log` 开始/校验/完成记录、托盘退出 → 更新子进程 `Wait-Process` → `robocopy /E` 覆盖 → `Start-Process` 重启；确认 `agent_seed.json`、桌面/开始菜单快捷方式与自启项保留；结束后清理进程与临时目录。
3. **管理端同链路**：`HCCAdminTray.exe`（target=admin）升级后 `%LOCALAPPDATA%\HCCAdminTray\config.json`（门户账号/DPAPI 加密 token）不丢、菜单/轮询正常。
4. **失败回退演练**：断网或篡改 manifest `sha256`/`size` → 托盘保持运行、`update.log` 写 ERROR、旧版本仍可启动；确认不会出现「更新后托盘消失」。
5. **手动入口与开关**：托盘菜单「检查版本更新 / 立即更新到 Vx」「自动更新：开/关」、`HCC_NO_AUTO_UPDATE=1` 行为；手动更新确认弹窗与重启时序。
6. **版本一致性**：升级后服务端 `/api/version`、两端托盘版本提示、`main.py --version` 均为 3.2.0；Web 部署页显示「当前发布版本 V3.2.0（日期）」。

## 6. 未覆盖/说明
- 未真正执行 PowerShell 升级脚本（避免在验收机覆盖安装目录），只做脚本文本断言、`-EncodedCommand` 解码断言与 PowerShell Parser 语法校验；真实 `Wait-Process`/`robocopy`/`Start-Process` 时序由 Lead 真机演练。
- 未跑 `docker compose`（由 Lead 集成）；未做真实多机并发与代理反向代理场景（`HCC_PUBLIC_URL` 下清单/下载一致性已用 TestClient 额外冒烟验证通过）。
- 浏览器 UI 视觉未做像素级验收，只断言部署页自动更新说明、版本展示接线与资源版本串。

## 7. 最终结论
- 3.2 自动更新三块实现（server 清单接口、collector/updater + 两端托盘策略、Web 部署页）通过全量自动化验收：**76 条用例全部通过（3.1 既有 38 + 3.2 新增 38），0 failed / 0 skipped / 0 xfail，19.85s**；`compileall` 51 个 .py 通过；三端版本号统一 3.2.0。
- 未发现阻塞级实现缺陷；剩余为需 Lead 在真实 Windows 环境完成的升级演练与 Docker 集成验证（见 §5），以及 §4 的低危观察项。
