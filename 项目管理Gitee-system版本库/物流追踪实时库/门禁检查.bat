@echo off
rem 本地门禁一键执行：lint → 类型 → 测试+覆盖率 → 可安装性
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\ci_local.ps1"
pause
endlocal
