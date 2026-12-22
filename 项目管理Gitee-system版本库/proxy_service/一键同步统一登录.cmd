@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"

set "SYNC_FILE=%~dp0migration_tools\lingxing-unified-sync-20261111-090040.json"
if not exist "%SYNC_FILE%" goto missing_file

set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python.exe"

echo This will write the latest Lingxing tokens, passwords and TOTP data to Redis.
echo An automatic account backup will be created before writing.
set "CONFIRM="
set /p "CONFIRM=Type YES to continue: "
if /I not "%CONFIRM%"=="YES" goto cancelled

"%PYTHON_EXE%" "%~dp0migration_tools\import_accounts.py" --target-user auto_replenish --file "%SYNC_FILE%" --apply
set "EXIT_CODE=%ERRORLEVEL%"

if "%EXIT_CODE%"=="0" goto success
echo Sync failed. Exit code: %EXIT_CODE%
goto end

:missing_file
echo Sync file not found:
echo %SYNC_FILE%
set "EXIT_CODE=1"
goto end

:cancelled
echo Cancelled.
set "EXIT_CODE=0"
goto end

:success
echo Sync completed. Restart proxy_service now.

:end
pause
exit /b %EXIT_CODE%
