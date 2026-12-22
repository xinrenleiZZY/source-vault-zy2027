@echo off
setlocal

REM Default debug port (Google Chrome 16600)
set PORT=16600
if not "%1"=="" set PORT=%1

REM Find browser: prefer Chrome, fallback Edge
set BROWSER=
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" set BROWSER=C:\Program Files\Google\Chrome\Application\chrome.exe
if defined BROWSER goto :found
if exist "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" set BROWSER=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe
if defined BROWSER goto :found
if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" set BROWSER=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe
if defined BROWSER goto :found
if exist "C:\Program Files\Microsoft\Edge\Application\msedge.exe" set BROWSER=C:\Program Files\Microsoft\Edge\Application\msedge.exe
if defined BROWSER goto :found
if exist "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" set BROWSER=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
if defined BROWSER goto :found

echo [ERROR] Chrome/Edge not found.
pause
exit /b 1

:found
echo ============================================
echo Browser   : %BROWSER%
echo Debug port: %PORT%
echo Profile   : %USERPROFILE%\.chrome-with-login
echo ============================================
echo.
echo Launching browser... please login LingXing, keep this window and browser open.
echo.

start "" "%BROWSER%" --remote-debugging-port=%PORT% --user-data-dir="%USERPROFILE%\.chrome-with-login" --no-first-run --no-default-browser-check --start-maximized "https://huizhixin.lingxing.com/erp/upcManage"

echo Browser started. CDP port: %PORT%
echo Press any key to close this window (browser stays open).
pause >nul
