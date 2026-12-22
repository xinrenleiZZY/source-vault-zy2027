# HCC 3.2 托盘自动更新契约（开发前必读）

> 参考实现：`E:\ZY2026\模型健康监控中心\openclaw-sync-tray\sync_tray.ps1`（`-SelfUpdate` 子进程 + 服务端 `/api/source/version` + `/api/source/download`）。
> HCC 的差异：托盘是 Python/PyInstaller **onedir** 产物（`HostCollector.exe` + `_internal`），安装目录内还有 `agent_seed.json`/`config.json` 需保留。
> 本迭代为**版本 3.2.0**（3.1.0 → 3.2.0），三端版本号必须一起改。

## 0. 版本号

| 位置 | 改为 |
|---|---|
| `server/api.py` 的 `APP_VERSION` | `"3.2.0"` |
| `collector/agent.py` 的 `VERSION` | `"3.2.0"` |
| `admin_tray.py` 的 `VERSION` | `"3.2.0"` |
| `collector/profile_store.py` 默认 `托盘版本` | `"3.2.0"` |
| `server/static/index.html` 的 `styles.css?v=` / `app.js?v=` | `3.2.0` |
| `main.py` 的 `--version` 输出 | `HCC Agent 3.2.0` |
| `README.md`、`docs/HCC-2.0-实施说明.md` | V3.2.0（QA 负责） |
| `tests/` 里的版本断言 | `3.2.0`（QA 负责） |

## 1. 目标

- 员工端托盘、管理端托盘**自动检查并静默升级**，不再让用户下载/解压 zip；下载按钮只用于首次安装。
- 更新过程：检测 → 下载 → 校验 SHA256 → 退出主进程 → 更新子进程等待退出 → 解压覆盖安装目录（保留配置）→ 重启托盘 → 写日志。
- 失败要可回退：更新失败仍启动旧版本托盘并写日志，不能出现"更新后托盘消失"。

## 2. 服务端契约（`server/api.py`）

新增 **免认证** 接口：

```
GET /api/source/version?target=agent|admin
```

响应（200）：

```json
{
  "version": "3.2.0",
  "date": "2026-11-16",
  "target": "agent",
  "name": "HCC HostCollector",
  "size": 29646533,
  "sha256": "3f2a...64位十六进制",
  "download": "/api/source/download?target=agent",
  "notes": "3.2 托盘自动更新"
}
```

要求：
- `sha256`/`size` 必须是 `/api/source/download?target=...` **本次返回字节**的真实值与长度：
  - `target=agent`：下载走现有 `agent_package(_public_base(request))`（动态注入 `agent_seed.json`），
    manifest 也必须用同一份字节计算并缓存（缓存键含 base_url、zip 的 mtime/size、APP_VERSION）；
  - `target=admin`：`server/artifacts/HCCAdminTray.zip` 文件字节，缓存键含 mtime/size/APP_VERSION。
- 产物不存在 → `503 {"detail": "安装包尚未生成，请管理员先在源码目录运行 build_release.ps1"}`。
- `target` 非 agent/admin → 404。
- `download` 为相对路径，客户端自行拼接服务器地址。
- 现有 `GET /api/version` 响应**追加** `sha256`、`size`、`date` 字段（不删除旧字段，保持兼容）。
- 更新完成后服务端无需推送，托盘下一次检查即可（版本对比）。

## 3. 客户端更新模块（新文件 `collector/updater.py`）

只依赖标准库（urllib/json/hashlib/subprocess/tempfile/base64/threading），供两个托盘共用。

```python
class UpdateError(RuntimeError): ...

def fetch_manifest(server: str, target: str = "agent", timeout: int = 30) -> dict:
    """GET {server}/api/source/version?target=...，返回 dict；网络/解析失败抛 UpdateError。"""

def sha256_file(path: str) -> str: ...

def is_newer(remote: str, local: str) -> bool:   # 复用 collector/version_utils.is_newer

def download_package(server: str, manifest: dict, dest_path: str,
                     timeout: int = 180, progress=None) -> None:
    """下载 download 字段到 dest_path；校验 size 与 sha256，不一致抛 UpdateError 并删除文件。"""

def apply_update(server: str, manifest: dict, install_dir: str, exe_name: str,
                 log_path: str, parent_pid: int | None = None) -> None:
    """下载 → 校验 → 生成并启动隐藏 PowerShell 更新脚本后立即返回。
       非 PyInstaller 打包模式（无 sys.frozen）抛 UpdateError('仅打包版支持自动更新')。
       调用方随后必须退出当前进程/托盘。"""

def build_update_script(zip_path, install_dir, exe_name, parent_pid, log_path,
                        expected_sha256) -> str:
    """生成更新脚本文本（UTF-8），供测试断言与 apply_update 使用。"""
```

### 3.1 更新子进程脚本行为（PowerShell 5.1，隐藏窗口，`-EncodedCommand` UTF-16LE）

1. 记录开始时间到 `log_path`（UTF-8 追加：`[时间] 开始更新 -> V版本`）。
2. 等待主进程退出：`Wait-Process -Id <parent_pid> -Timeout 120`，再循环确认进程不存在（最多 60 秒）。
3. 终止同名残留进程：`Get-Process -Name <exe 名去扩展名> | Stop-Process -Force`（托盘单实例，安全）。
4. 校验 zip：`Get-FileHash -Algorithm SHA256` 与期望一致，否则记 ERROR 并跳到第 8 步。
5. 解压到临时目录：优先 `tar.exe -xf`（Win10+ 自带），失败回退 `Expand-Archive -Force`；临时目录内必须存在 `exe_name`，否则记 ERROR 跳第 8 步。
6. 覆盖安装目录：`robocopy <临时目录> <install_dir> /E /NFL /NDL /NJH /NJS /R:2 /W:1`
   （**不加 /MIR**，保证 `agent_seed.json`、`config.json`、uninstall.ps1 等安装目录内既有配置不被删除）。
7. 启动新版本：`Start-Process -FilePath (Join-Path $install_dir $exe_name)`，记 `更新完成 -> V版本`。
8. 失败分支：记 ERROR（含异常信息），若旧 exe 仍存在则 `Start-Process` 旧 exe 保证托盘可用。
9. 清理临时 zip/解压目录；`exit 0`。

脚本中的所有路径用单引号转义写入；日志中文用 UTF-8 追加（脚本内显式 `-Encoding UTF8`）。

### 3.2 自动更新策略（两个托盘一致）

- 本地版本取常量（`VERSION`）；远端取 `fetch_manifest`。
- `is_newer(remote, local)` 才更新；相等/更旧 → 提示"已是最新版本"。
- 环境变量 `HCC_NO_AUTO_UPDATE=1`（或 profile/配置 `自动更新=False`）时**只允许手动更新**，后台不自动应用（QA/e2e 用）。
- 自动检查时机：托盘启动就绪后 + 每 6 小时（沿用现有 `UPDATE_CHECK_SECONDS`）；管理员托盘复用 poll 循环。
- 自动应用：默认开启（`自动更新=True`），发现新版本 → 通知"发现新版本 V3.2.0，正在自动更新…" → `apply_update` 成功 → 提示"正在重启完成更新" → 托盘退出（由子进程重启）。
- 手动入口：托盘菜单「检查版本更新」→ 有新版弹确认（是/否，提示将自动下载并重启）→ `apply_update` → 退出；无新版提示已最新。
- 菜单显示：`可用新版本` 存在时显示「立即更新到 V3.2.0」，否则「检查版本更新」；新增菜单「自动更新：开/关」可切换本地开关。
- 任何失败：写 `%APPDATA%\HostCollector\update.log`（管理端在 `%LOCALAPPDATA%\HCCAdminTray\admin-tray.log` 或同目录 `update.log`，二选一固定），气泡/状态提示失败原因，托盘继续保持可用。
- `--check`（管理端）等检查模式**不得**触发更新。

### 3.3 员工端接入（`collector/agent.py`）

- 新增方法：`check_update(silent=True)` 改造为使用 `updater.fetch_manifest`；`open_update` 改为"立即更新"（调用 `apply_update`），保留"打开下载页"作为兜底。
- `profile_store.DEFAULTS` 增加 `"自动更新": True`。
- 菜单调整（保留现有项，新增/替换更新相关项）。
- 更新成功后：`stop_event.set()`、`icon.stop()`、进程退出（`run()` 返回 0）。
- 更新日志：`%APPDATA%\HostCollector\update.log`（`config.app_dir()` 下）。

### 3.4 管理端接入（`admin_tray.py`）

- 复用 `from collector import updater`。
- `install_dir = os.path.dirname(os.path.abspath(sys.executable))`（打包后是 `%LOCALAPPDATA%\HCCAdminTray`），`exe_name="HCCAdminTray.exe"`，`target="admin"`。
- 菜单新增「检查版本更新」/「立即更新到 Vx」；自动检查在 `poll_loop` 每 6 小时 + 启动就绪后；自动应用默认开启（配置键 `auto_update` 默认 `True`）。
- 更新日志写 `app_dir()\update.log`。
- 成功后退出托盘进程，由更新脚本重启。

## 4. Web 部署页（`server/static/`）

- 「安装部署」页新增说明：**托盘支持自动更新（每 6 小时检查，自动下载并重启），无需手动下载压缩包；下载按钮仅用于首次安装。**
- 部署页显示当前发布版本：`fetch('/api/source/version?target=agent')` → 显示「当前发布版本 V3.2.0（2026-11-16）」；失败静默。
- 版本号/缓存串改 3.2.0；不引入外部库。

## 5. 测试契约（QA）

- 服务端：`/api/source/version?target=agent|admin` 返回 200 且 `sha256/size` 与实际下载字节一致；产物缺失 503；`/api/version` 新字段存在。
- `collector/updater.py`：
  - `sha256_file`/`download_package` 校验成功与不匹配（不匹配抛 UpdateError 且临时文件被删）；
  - `fetch_manifest` 用 monkeypatch urllib 模拟响应/超时；
  - `build_update_script` 文本包含 `Wait-Process`、`robocopy`、`Start-Process`、`Get-FileHash`、日志路径、parent pid、install_dir、exe 名；
  - `apply_update` 打包模式判断（mock `sys.frozen`）、`subprocess.Popen` 被调用且参数含隐藏窗口、源模式抛 UpdateError；
  - 自动更新策略：`自动更新=False` 或 `HCC_NO_AUTO_UPDATE=1` 时不自动应用（agent.check_update mock）。
- 管理端：mock updater 验证 `--check` 不触发更新。
- 版本断言全部改 3.2.0；全量 pytest 全绿。

## 6. 真机验证（Lead 负责）

1. 重建 `build_release.ps1` 产物（3.2.0），`docker compose up -d --build` 后验证 `/api/source/version` 与下载字节哈希一致。
2. 真实升级演练：把 3.2.0 产物解压到临时安装目录，启动托盘（临时 APPDATA），临时服务端 manifest 报 `9.9.9` 且同包 → 观察 `update.log`、进程重启、安装目录被覆盖；结束后清理进程与临时目录。
3. 确认配置保留（`agent_seed.json` / 管理端 `config.json` 不丢）。

## 7. 协作规则

- 写作用域：server-dev=`server/api.py`；agent-dev=`collector/updater.py`、`collector/agent.py`、`collector/profile_store.py`、`admin_tray.py`、`main.py`；web-dev=`server/static/*`；QA=`tests/`、`README.md`、`docs/`。
- 不改他人文件、不新增第三方依赖、不跑 docker（Lead 集成）、中文注释与文案。
- 完成后各自 compileall/import/语法自测，并向 Lead 报告。
