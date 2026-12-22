# 把本项目同步到"部署副本"目录（默认 E:\ZY2026_docker\物流追踪实时库）
#
# 约定（与需求方确认）：
#   - 排除 .venv 与各类缓存：部署副本只保留源码/配置/文档，Docker 方式不需要 venv；
#   - 排除 .ai/：团队规范库属于开发期资料，不进部署副本；
#   - data/ 里的数据库用 SQLite 在线备份放一份**一致快照**，并清掉 WAL/pid/lock 等运行期残留。
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File .\scripts\sync_to_docker_dir.ps1
#   powershell -ExecutionPolicy Bypass -File .\scripts\sync_to_docker_dir.ps1 -Target "E:\ZY2026_docker\物流追踪实时库" -NoBackup

param(
    [string]$Target = "E:\ZY2026_docker\物流追踪实时库",
    [switch]$NoBackup
)

$ErrorActionPreference = "Stop"
$Source = Split-Path -Parent (Split-Path -Parent $PSCommandPath)
$ExcludeDirs = @('.venv', '__pycache__', '.mypy_cache', '.pytest_cache', '.ruff_cache', '.docker-test', '.ai')
$ExcludeFiles = @('*.pyc', '.coverage')

Write-Host "源目录   : $Source"
Write-Host "目标副本 : $Target"

if (-not $NoBackup -and (Test-Path -LiteralPath $Target)) {
    $backup = "$Target.old-$(Get-Date -Format yyyyMMdd_HHmmss)"
    if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Recurse -Force }
    Move-Item -LiteralPath $Target -Destination $backup
    Write-Host "旧副本已备份: $backup" -ForegroundColor Yellow
}

Write-Host "== 镜像同步 ==" -ForegroundColor Cyan
robocopy $Source $Target /E /XD @ExcludeDirs /XF @ExcludeFiles /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -gt 7) { throw "robocopy 失败，退出码 $LASTEXITCODE" }

Write-Host "== 清理被排除的目录（robocopy /XD 不会删除目标里的旧目录） ==" -ForegroundColor Cyan
foreach ($dir in $ExcludeDirs) {
    $path = Join-Path $Target $dir
    if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Recurse -Force }
}

Write-Host "== 数据库一致快照 ==" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path (Join-Path $Target 'data') | Out-Null
foreach ($junk in @('logistics.db-wal', 'logistics.db-shm', 'server.pid', 'logistics.lock')) {
    Remove-Item -LiteralPath (Join-Path $Target "data\$junk") -Force -ErrorAction SilentlyContinue
}
$python = Join-Path $Source '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { $python = 'python' }
& $python -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close(); print('DB 快照完成')" `
    (Join-Path $Source 'data\logistics.db') (Join-Path $Target 'data\logistics.db')

Write-Host "== 校验 ==" -ForegroundColor Cyan
$version = (Select-String -LiteralPath (Join-Path $Target 'app\__init__.py') -Pattern '__version__').Line.Trim()
Write-Host "版本        : $version"
foreach ($f in @('Dockerfile', 'docker-compose.yml', '.dockerignore', '.env', 'pyproject.toml', 'requirements.txt', 'README.md', 'CHANGELOG.md', 'docs\docker.md')) {
    $exists = Test-Path -LiteralPath (Join-Path $Target $f)
    Write-Host ("{0,-22} {1}" -f $f, $exists)
    if (-not $exists) { throw "副本缺少关键文件：$f" }
}
foreach ($dir in $ExcludeDirs) {
    if (Test-Path -LiteralPath (Join-Path $Target $dir)) { throw "副本里仍残留被排除目录：$dir" }
}
$size = [math]::Round((Get-ChildItem $Target -Recurse -File -Force | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "副本体积    : $size MB" -ForegroundColor Green
Write-Host "同步完成。" -ForegroundColor Green
