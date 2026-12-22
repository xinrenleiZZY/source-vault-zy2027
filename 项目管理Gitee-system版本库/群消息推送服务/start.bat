@echo off
chcp 65001 >nul
title 群消息推送服务 (7609)

echo ============================================================
echo   群消息推送服务  ^|  端口 7609
echo ============================================================
echo.

cd /d "%~dp0"

echo [1/3] 检查 Python 环境…
python --version >nul 2>&1
if errorlevel 1 (
  echo   [错误] 未检测到 Python，请先安装 Python 3.10+
  pause
  exit /b 1
)
python --version

echo.
echo [2/3] 检查依赖…
python -c "import fastapi, uvicorn, pydantic, requests, cryptography" >nul 2>&1
if errorlevel 1 (
  echo   依赖缺失，正在安装…
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo   [错误] 依赖安装失败
    pause
    exit /b 1
  )
) else (
  echo   依赖已就绪
)

echo.
echo [3/3] 启动服务 http://127.0.0.1:7609
echo       接口文档 http://127.0.0.1:7609/docs
echo       按 Ctrl+C 停止
echo.
python -m uvicorn main:app --host 0.0.0.0 --port 7609

pause
