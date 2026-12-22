@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Browser Launcher (CDP port 18800) ===
echo.
echo Browser will stay open even if script fails.
echo Login to ERP manually, then run in another terminal:
echo    python main.py --asin B0XXXXX
echo.
echo Press Ctrl+C to close browser
echo.
python browser\browser_starter.py --no-cleanup
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] exit code: %errorlevel%
    pause
)
