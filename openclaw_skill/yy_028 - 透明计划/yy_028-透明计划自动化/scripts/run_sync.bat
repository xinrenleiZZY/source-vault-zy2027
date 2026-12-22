@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist "data\logs" mkdir "data\logs"
set LOGFILE=data\logs\sync_%date:~0,4%%date:~5,2%%date:~8,2%.log
echo [%date% %time%] 开始透明计划全量同步 >> "%LOGFILE%"
python main.py sync >> "%LOGFILE%" 2>&1
echo [%date% %time%] 同步结束，退出码 %errorlevel% >> "%LOGFILE%"
exit /b %errorlevel%
