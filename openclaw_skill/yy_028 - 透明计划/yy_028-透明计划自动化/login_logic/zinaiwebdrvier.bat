@echo off
chcp 65001 >nul
setlocal

rem 紫鸟客户端路径在多台机器上不固定（C:\ziniao / D:\ziniao / Program Files 等），
rem 此处按「环境变量 -> Python 智能探测 -> 常见位置扫描」依次定位，勿硬编码盘符。

set "ZINIAO_EXE="

rem 1) 环境变量显式指定
if defined ZINIAO_BROWSER_PATH if exist "%ZINIAO_BROWSER_PATH%" set "ZINIAO_EXE=%ZINIAO_BROWSER_PATH%"

rem 2) 调用 Python 智能探测（与 login_logic/config.py 保持一致）
if not defined ZINIAO_EXE (
    pushd "%~dp0.."
    for /f "delims=" %%P in ('python -c "from login_logic.config import ZINIAO_BROWSER_PATH; print(ZINIAO_BROWSER_PATH)" 2^>nul') do if exist "%%P" set "ZINIAO_EXE=%%P"
    popd
)

rem 3) 兜底：扫描各盘常见安装位置
if not defined ZINIAO_EXE (
    for %%D in (C D E F G H) do if not defined ZINIAO_EXE if exist "%%D:\ziniao\ziniao.exe" set "ZINIAO_EXE=%%D:\ziniao\ziniao.exe"
)

if not defined ZINIAO_EXE (
    echo [错误] 未找到 ziniao.exe，请设置环境变量 ZINIAO_BROWSER_PATH 后重试
    pause
    exit /b 1
)

echo [信息] 使用紫鸟客户端: %ZINIAO_EXE%
start "" "%ZINIAO_EXE%" --run_type=web_driver --ipc_type=http --port=9515
timeout /t 10 /nobreak >nul
exit
