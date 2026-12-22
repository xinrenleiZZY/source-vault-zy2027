@echo off
chcp 65001 >nul
rem Stage 3 - Enable OPR (equiv. to: python main.py opr ...)
"%~dp0runner.exe" opr %*
exit /b %errorlevel%
