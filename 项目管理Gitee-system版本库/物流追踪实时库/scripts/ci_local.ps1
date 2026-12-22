# 本地门禁：与 .github/workflows/ci.yml 一一对应，本地可一键复现（TS-8）。
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent (Split-Path -Parent $PSCommandPath))
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

Write-Host "== 1/4 ruff ==" -ForegroundColor Cyan
& $py -m ruff check .
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host "== 2/4 mypy --strict ==" -ForegroundColor Cyan
& $py -m mypy app
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host "== 3/4 pytest + 覆盖率门禁 ==" -ForegroundColor Cyan
& $py -m pytest --cov=app --cov-report=term-missing --cov-fail-under=70
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host "== 4/4 可安装性与版本 ==" -ForegroundColor Cyan
& $py -c "import app; print('version:', app.__version__)"
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host "全部通过。" -ForegroundColor Green
