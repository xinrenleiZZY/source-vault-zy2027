@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

set "PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
  echo ERROR: .venv\Scripts\python.exe was not found.
  pause
  exit /b 1
)

echo [1/4] Installing dependencies...
"%PYTHON%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :failed

echo [2/4] Checking source...
"%PYTHON%" -m py_compile proxy_service.py modules\config.py modules\portal_auth.py modules\storage.py
if errorlevel 1 goto :failed

echo [3/4] Stopping old proxy process...
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command ^
  "$targets = Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -match 'proxy_service\.py' }; foreach ($p in $targets) { Stop-Process -Id $p.ProcessId -Force }; Start-Sleep -Seconds 2"
if errorlevel 1 goto :failed

echo [4/4] Starting Lingxing API proxy...
start "LingXing API Proxy" pwsh.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0native_start.ps1" -NoBrowser
exit /b 0

:failed
echo.
echo JWT update failed. Review the error above.
pause
exit /b 1
