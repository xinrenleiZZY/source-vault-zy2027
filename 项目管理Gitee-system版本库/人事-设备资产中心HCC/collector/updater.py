# -*- coding: utf-8 -*-
"""HCC 托盘自动更新模块（员工端 / 管理端共用，仅依赖标准库）。

流程（与 sync_tray.ps1 的 -SelfUpdate 子进程模式一致）：
    1. `fetch_manifest()` 取服务端 `/api/source/version?target=agent|admin`；
    2. `download_package()` 下载安装包并校验 size + SHA256；
    3. `apply_update()` 生成隐藏 PowerShell 更新脚本（-EncodedCommand UTF-16LE）并启动，
       随后调用方退出托盘；脚本等主进程退出后解压覆盖安装目录并重启托盘。
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

from .version_utils import is_newer, parse_version

MANIFEST_TIMEOUT = 30
DOWNLOAD_TIMEOUT = 180
DOWNLOAD_CHUNK = 1024 * 1024
USER_AGENT = "HCC-Updater/3.5"

__all__ = [
    "UpdateError",
    "fetch_manifest",
    "sha256_file",
    "is_newer",
    "parse_version",
    "download_package",
    "build_update_script",
    "apply_update",
    "normalize_server",
]


class UpdateError(RuntimeError):
    """自动更新失败（网络、校验、打包模式等）。"""


def normalize_server(server: str) -> str:
    """补全 http:// 前缀并去掉末尾斜杠。"""
    value = str(server or "").strip().rstrip("/")
    if value and not value.lower().startswith(("http://", "https://")):
        value = "http://" + value
    return value


def _decode(raw: bytes) -> str:
    if not raw:
        return ""
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _http_detail(exc: urllib.error.HTTPError) -> str:
    try:
        raw = _decode(exc.read())
    except OSError:
        return ""
    try:
        return str((json.loads(raw) or {}).get("detail") or raw)
    except (ValueError, AttributeError):
        return raw


def fetch_manifest(server: str, target: str = "agent", timeout: int = MANIFEST_TIMEOUT) -> dict:
    """GET {server}/api/source/version?target=...，返回 manifest dict（失败抛 UpdateError）。"""
    base = normalize_server(server)
    if not base:
        raise UpdateError("未配置服务器地址")
    url = base + "/api/source/version?target=" + urllib.parse.quote(str(target or "agent"))
    request = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = _decode(response.read())
    except urllib.error.HTTPError as exc:
        detail = _http_detail(exc)
        raise UpdateError("服务器返回 HTTP %s：%s" % (exc.code, detail or "请求失败")) from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise UpdateError("无法连接服务器：%s" % exc) from exc
    try:
        data = json.loads(raw) if raw else {}
    except ValueError as exc:
        raise UpdateError("服务器返回格式异常") from exc
    if not isinstance(data, dict):
        raise UpdateError("服务器返回格式异常")
    if not str(data.get("version") or "").strip():
        raise UpdateError("服务器未返回版本号")
    return data


def sha256_file(path: str) -> str:
    """计算文件 SHA256（小写十六进制）。"""
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        while True:
            chunk = source.read(DOWNLOAD_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _remove_quietly(path: str) -> None:
    try:
        if path and os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass


def _download_url(server: str, manifest: dict) -> str:
    base = normalize_server(server)
    if not base:
        raise UpdateError("未配置服务器地址")
    download = str((manifest or {}).get("download") or "").strip()
    if download.lower().startswith(("http://", "https://")):
        return download
    if not download:
        target = str((manifest or {}).get("target") or "agent").strip() or "agent"
        download = "/api/source/download?target=" + urllib.parse.quote(target)
    if not download.startswith("/"):
        download = "/" + download
    return base + download


def download_package(server: str, manifest: dict, dest_path: str,
                     timeout: int = DOWNLOAD_TIMEOUT, progress=None) -> None:
    """下载安装包到 dest_path，校验 size 与 SHA256，失败抛 UpdateError 并删除临时文件。"""
    manifest = manifest or {}
    expected_sha = str(manifest.get("sha256") or "").strip().lower()
    if not expected_sha:
        raise UpdateError("服务器未提供安装包校验值（sha256），无法自动更新")
    try:
        expected_size = int(manifest.get("size") or 0)
    except (TypeError, ValueError):
        expected_size = 0
    url = _download_url(server, manifest)
    dest_path = os.path.abspath(dest_path)
    parent = os.path.dirname(dest_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    part_path = dest_path + ".part"
    _remove_quietly(part_path)
    _remove_quietly(dest_path)
    request = urllib.request.Request(url, headers={
        "Accept": "application/octet-stream",
        "User-Agent": USER_AGENT,
    })
    downloaded = 0
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            with open(part_path, "wb") as output:
                while True:
                    chunk = response.read(DOWNLOAD_CHUNK)
                    if not chunk:
                        break
                    output.write(chunk)
                    downloaded += len(chunk)
                    if progress is not None:
                        try:
                            progress(downloaded, expected_size or None)
                        except Exception:  # noqa: BLE001 - 进度回调不能影响下载
                            pass
        if expected_size and downloaded != expected_size:
            raise UpdateError("安装包大小不一致（期望 %d 字节，实际 %d 字节）"
                              % (expected_size, downloaded))
        actual_sha = sha256_file(part_path)
        if actual_sha.lower() != expected_sha:
            raise UpdateError("安装包 SHA256 校验失败（期望 %s，实际 %s）"
                              % (expected_sha, actual_sha))
        os.replace(part_path, dest_path)
    except UpdateError:
        _remove_quietly(part_path)
        _remove_quietly(dest_path)
        raise
    except urllib.error.HTTPError as exc:
        _remove_quietly(part_path)
        _remove_quietly(dest_path)
        detail = _http_detail(exc)
        raise UpdateError("下载安装包失败：HTTP %s %s"
                          % (exc.code, detail or "")) from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        _remove_quietly(part_path)
        _remove_quietly(dest_path)
        raise UpdateError("下载安装包失败：%s" % exc) from exc


def _ps_literal(value) -> str:
    """把任意文本转成 PowerShell 单引号字符串字面量（内部单引号翻倍）。"""
    return "'" + str(value if value is not None else "").replace("'", "''") + "'"


# PowerShell 5.1 更新脚本模板。路径/版本/哈希通过 {占位符} 注入（注入前已做单引号转义），
# 其余的 { } 都是 PS 脚本本身的语法，用 str.format 时需写成 {{ }}。
_SCRIPT_TEMPLATE = """# HCC 托盘自动更新脚本（由 collector/updater.py 生成，勿手工修改）
$ErrorActionPreference = 'Continue'
$zipPath = {zip_path}
$installDir = {install_dir}
$exeName = {exe_name}
$logPath = {log_path}
$parentPid = {parent_pid}
$expectedSha = {expected_sha}
$newVersion = {version}
$exePath = Join-Path $installDir $exeName
$workDir = Join-Path $env:TEMP ('hcc-update-' + [guid]::NewGuid().ToString('N'))

# 修正模块搜索路径：托盘可能从 PowerShell 7 等环境启动，继承的 PSModulePath 会让
# Windows PowerShell 5.1 误加载不兼容模块（Get-FileHash/Get-Process 等找不到）。
try {{
    $systemModules = Join-Path $env:SystemRoot 'System32\\WindowsPowerShell\\v1.0\\Modules'
    $programModules = Join-Path $env:ProgramFiles 'WindowsPowerShell\\Modules'
    $env:PSModulePath = $systemModules + ';' + $programModules
}} catch {{ }}

function Write-UpdateLog {{
    param([string]$Level, [string]$Message)
    try {{
        $line = ('[{{0}}] {{1}} {{2}}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Level, $Message)
        Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
    }} catch {{ }}
}}

function Start-HccTray {{
    try {{
        if (Test-Path -LiteralPath $exePath) {{
            Start-Process -FilePath $exePath -WorkingDirectory $installDir | Out-Null
            return $true
        }}
    }} catch {{ }}
    return $false
}}

Write-UpdateLog 'INFO' ('开始更新 -> V' + $newVersion)

# 1. 等待主进程退出（最多 120 秒），再循环确认（最多 60 秒）
if ($parentPid -gt 0) {{
    try {{ Wait-Process -Id $parentPid -Timeout 120 -ErrorAction SilentlyContinue }} catch {{ }}
    $waited = 0
    while ($waited -lt 60) {{
        if (-not (Get-Process -Id $parentPid -ErrorAction SilentlyContinue)) {{ break }}
        Start-Sleep -Seconds 1
        $waited++
    }}
}}

# 2. 终止同名残留进程（托盘单实例，安全）
try {{
    $exeBase = [System.IO.Path]::GetFileNameWithoutExtension($exeName)
    Get-Process -Name $exeBase -ErrorAction SilentlyContinue |
        Where-Object {{ $_.Id -ne $PID }} |
        Stop-Process -Force -ErrorAction SilentlyContinue
}} catch {{ }}

# 3. 校验安装包 SHA256
$shaOk = $false
try {{
    if (Test-Path -LiteralPath $zipPath) {{
        try {{
            $actual = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256 -ErrorAction Stop).Hash
        }} catch {{
            # 兜底：Get-FileHash 不可用时用 .NET 计算
            $sha = [System.Security.Cryptography.SHA256]::Create()
            try {{
                $stream = [System.IO.File]::OpenRead($zipPath)
                try {{
                    $bytes = $sha.ComputeHash($stream)
                    $actual = ([System.BitConverter]::ToString($bytes)).Replace('-', '')
                }} finally {{ $stream.Dispose() }}
            }} finally {{ $sha.Dispose() }}
        }}
        if ($expectedSha -and ($actual.ToLower() -eq $expectedSha.ToLower())) {{
            $shaOk = $true
            Write-UpdateLog 'INFO' '安装包校验通过'
        }} else {{
            Write-UpdateLog 'ERROR' ('安装包校验失败：期望 ' + $expectedSha + '，实际 ' + $actual)
        }}
    }} else {{
        Write-UpdateLog 'ERROR' ('安装包不存在：' + $zipPath)
    }}
}} catch {{
    Write-UpdateLog 'ERROR' ('安装包校验异常：' + $_.Exception.Message)
}}

# 4. 解压到临时目录：tar.exe 优先，失败回退 Expand-Archive
$sourceDir = ''
$extracted = $false
if ($shaOk) {{
    try {{
        New-Item -ItemType Directory -Path $workDir -Force | Out-Null
        $tarExe = Join-Path $env:SystemRoot 'System32\\tar.exe'
        if (Test-Path -LiteralPath $tarExe) {{
            try {{
                & $tarExe -xf $zipPath -C $workDir | Out-Null
                if ($LASTEXITCODE -eq 0) {{ $extracted = $true }}
            }} catch {{ }}
        }}
        if (-not $extracted) {{
            try {{
                Expand-Archive -LiteralPath $zipPath -DestinationPath $workDir -Force
                $extracted = $true
            }} catch {{
                Write-UpdateLog 'ERROR' ('解压失败：' + $_.Exception.Message)
            }}
        }}
        if ($extracted) {{
            $sourceDir = $workDir
            if (-not (Test-Path -LiteralPath (Join-Path $sourceDir $exeName))) {{
                # 兼容压缩包内多包一层目录的产物
                $found = Get-ChildItem -LiteralPath $workDir -Directory -ErrorAction SilentlyContinue |
                    ForEach-Object {{ Join-Path $_.FullName $exeName }} |
                    Where-Object {{ Test-Path -LiteralPath $_ }} |
                    Select-Object -First 1
                if ($found) {{ $sourceDir = Split-Path -Parent $found }}
            }}
            if (-not (Test-Path -LiteralPath (Join-Path $sourceDir $exeName))) {{
                Write-UpdateLog 'ERROR' ('解压结果中没有找到 ' + $exeName)
                $extracted = $false
            }}
        }}
    }} catch {{
        Write-UpdateLog 'ERROR' ('解压异常：' + $_.Exception.Message)
        $extracted = $false
    }}
}}

# 5. robocopy /E 覆盖安装目录（不加 /MIR，保留 config.json/agent_seed.json 等既有文件）
$copied = $false
if ($shaOk -and $extracted) {{
    try {{
        New-Item -ItemType Directory -Path $installDir -Force | Out-Null
        $robocopyExe = Join-Path $env:SystemRoot 'System32\\robocopy.exe'
        & $robocopyExe $sourceDir $installDir /E /NFL /NDL /NJH /NJS /R:2 /W:1 | Out-Null
        $copyCode = $LASTEXITCODE
        if ($copyCode -lt 8) {{
            $copied = $true
        }} else {{
            Write-UpdateLog 'ERROR' ('robocopy 覆盖失败，返回码 ' + $copyCode)
        }}
    }} catch {{
        Write-UpdateLog 'ERROR' ('覆盖安装目录异常：' + $_.Exception.Message)
    }}
}}

# 6. 成功启动新版本；失败仍启动旧版本，保证托盘可用
if ($copied -and (Test-Path -LiteralPath $exePath)) {{
    Write-UpdateLog 'OK' ('更新完成 -> V' + $newVersion)
    if (-not (Start-HccTray)) {{
        Write-UpdateLog 'ERROR' '启动新版本失败，请手动打开托盘'
    }}
}} else {{
    Write-UpdateLog 'ERROR' '更新失败，回退启动旧版本'
    if (-not (Start-HccTray)) {{
        Write-UpdateLog 'ERROR' '旧版本程序不存在，无法自动启动'
    }}
}}

# 7. 清理临时 zip 与解压目录
try {{ if (Test-Path -LiteralPath $workDir) {{ Remove-Item -LiteralPath $workDir -Recurse -Force -ErrorAction SilentlyContinue }} }} catch {{ }}
try {{ if (Test-Path -LiteralPath $zipPath) {{ Remove-Item -LiteralPath $zipPath -Force -ErrorAction SilentlyContinue }} }} catch {{ }}
exit 0
"""


def _safe_version(value: str) -> str:
    text = re.sub(r"[^0-9A-Za-z._-]", "_", str(value or "").strip())
    return text or "update"


def build_update_script(zip_path: str, install_dir: str, exe_name: str,
                        parent_pid: int | None, log_path: str,
                        expected_sha256: str, version: str = "") -> str:
    """生成更新脚本（UTF-8 文本），供 apply_update 与测试断言使用。"""
    try:
        parent = int(parent_pid or 0)
    except (TypeError, ValueError):
        parent = 0
    return _SCRIPT_TEMPLATE.format(
        zip_path=_ps_literal(os.path.abspath(zip_path)),
        install_dir=_ps_literal(os.path.abspath(install_dir)),
        exe_name=_ps_literal(exe_name),
        log_path=_ps_literal(os.path.abspath(log_path)),
        parent_pid=parent,
        expected_sha=_ps_literal(str(expected_sha256 or "").lower()),
        version=_ps_literal(str(version or "").strip() or "最新版本"),
    )


def append_log(log_path: str, level: str, message: str) -> None:
    """从 Python 侧写 update.log（下载/启动阶段的日志），脚本内还会继续追加。"""
    try:
        directory = os.path.dirname(os.path.abspath(log_path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        line = "[%s] %s %s\n" % (
            dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), level, message)
        with open(log_path, "a", encoding="utf-8") as output:
            output.write(line)
    except OSError:
        pass


def _temp_zip_path(target: str, version: str) -> str:
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    name = "hcc-update-%s-%s-%s.zip" % (_safe_version(target), _safe_version(version), stamp)
    return os.path.join(tempfile.gettempdir(), name)


def apply_update(server: str, manifest: dict, install_dir: str, exe_name: str,
                 log_path: str, parent_pid: int | None = None,
                 progress=None) -> None:
    """下载 → 校验 → 启动隐藏 PowerShell 更新脚本后立即返回；调用方随后必须退出托盘。

    非 PyInstaller 打包模式（无 sys.frozen）抛 UpdateError('仅打包版支持自动更新')。
    progress(downloaded, total) 可选：下载进度回调，默认 None 时行为与 3.2 一致。
    """
    if not getattr(sys, "frozen", False):
        raise UpdateError("仅打包版支持自动更新")
    manifest = manifest or {}
    version = str(manifest.get("version") or "").strip()
    if not version:
        raise UpdateError("服务器未返回版本号")
    base = normalize_server(server)
    if not base:
        raise UpdateError("未配置服务器地址")
    install_dir = os.path.abspath(install_dir)
    log_path = os.path.abspath(log_path)
    target = str(manifest.get("target") or "agent").strip() or "agent"
    zip_path = _temp_zip_path(target, version)
    append_log(log_path, "INFO", "开始更新 -> V%s（下载安装包）" % version)
    try:
        download_package(base, manifest, zip_path, progress=progress)
    except UpdateError as exc:
        append_log(log_path, "ERROR", "下载或校验失败：%s" % exc)
        raise
    expected_sha = str(manifest.get("sha256") or "").strip().lower()
    script = build_update_script(
        zip_path=zip_path,
        install_dir=install_dir,
        exe_name=exe_name,
        parent_pid=parent_pid if parent_pid is not None else os.getpid(),
        log_path=log_path,
        expected_sha256=expected_sha,
        version=version,
    )
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    powershell = (shutil.which("powershell.exe") or shutil.which("powershell")
                  or "powershell.exe")
    command = [
        powershell,
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy", "Bypass",
        "-WindowStyle", "Hidden",
        "-EncodedCommand", encoded,
    ]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
            close_fds=True,
        )
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        _remove_quietly(zip_path)
        append_log(log_path, "ERROR", "启动更新子进程失败：%s" % exc)
        raise UpdateError("启动更新子进程失败：%s" % exc) from exc
    append_log(log_path, "INFO",
               "已启动更新子进程（等待主进程退出后覆盖安装）pid=%s"
               % (parent_pid if parent_pid is not None else os.getpid()))
