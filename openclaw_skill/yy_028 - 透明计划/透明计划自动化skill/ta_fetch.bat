@echo off
chcp 65001 >nul
rem Stage 3 prep - Fetch Lingxing Transparency item data (equiv. to: python scripts\fetch_transparency_api.py ...)
"%~dp0runner.exe" script scripts\fetch_transparency_api.py %*
exit /b %errorlevel%
