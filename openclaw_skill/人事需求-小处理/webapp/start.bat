@echo off
chcp 65001 >nul
echo ========================================
echo  汇挚鑫-人事部管理系统
echo ========================================
echo.
echo 请选择启动方式：
echo  1 - Docker 启动（推荐）
echo  2 - Python 直接启动
echo.
set /p choice="请输入数字 (1 或 2，默认 1): "

if "%choice%"=="2" (
    echo.
    echo 正在检查 Python 环境...
    python --version >nul 2>&1
    if errorlevel 1 (
        echo 错误：未找到 Python，请先安装 Python 3.8+
        pause
        exit /b 1
    )
    echo 正在安装依赖...
    pip install -r requirements.txt -q
    echo.
    echo 启动服务：http://localhost:8000
    python main.py
) else (
    echo.
    echo 正在检查 Docker...
    docker --version >nul 2>&1
    if errorlevel 1 (
        echo 错误：未找到 Docker，请先安装 Docker Desktop
        pause
        exit /b 1
    )
    echo 正在构建 Docker 镜像...
    docker compose up --build
)

pause
