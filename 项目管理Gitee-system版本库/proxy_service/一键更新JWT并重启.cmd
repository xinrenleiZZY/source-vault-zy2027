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

echo [1/3] Installing dependencies...
"%PYTHON%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :failed

echo [2/3] Checking source...
"%PYTHON%" -m py_compile proxy_service.py modules\config.py modules\proxy_engine.py modules\data_store.py modules\account_browser.py modules\browser_auth.py modules\portal_auth.py modules\storage.py
if errorlevel 1 goto :failed

echo [3/3] Updating and restarting Lingxing API proxy...
pwsh.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0mhc_restart.ps1"
if errorlevel 1 goto :failed
exit /b 0

:failed
echo.
echo JWT update failed. Review the error above.
pause
exit /b 1
