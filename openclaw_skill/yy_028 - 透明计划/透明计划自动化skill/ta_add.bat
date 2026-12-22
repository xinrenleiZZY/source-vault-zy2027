@echo off
chcp 65001 >nul
rem Stage 1 - Add Transparency labels (equiv. to: python main.py add ...)
"%~dp0runner.exe" add %*
exit /b %errorlevel%
