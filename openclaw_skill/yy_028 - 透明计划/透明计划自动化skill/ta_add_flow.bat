@echo off
chcp 65001 >nul
rem Stage 1 step-by-step - fetch/pair/build/upload/sync with checkpoints (equiv. to: python scripts\run_add_flow.py ...)
"%~dp0runner.exe" script scripts\run_add_flow.py %*
exit /b %errorlevel%
