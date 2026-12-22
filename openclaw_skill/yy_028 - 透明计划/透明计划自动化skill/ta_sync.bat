@echo off
chcp 65001 >nul
rem Stage 2 - Sync Transparency plan to Lingxing (equiv. to: python main.py sync ...)
"%~dp0runner.exe" sync %*
exit /b %errorlevel%
