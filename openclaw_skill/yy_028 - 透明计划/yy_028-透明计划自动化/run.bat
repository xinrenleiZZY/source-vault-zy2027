@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo     透明计划自动化工具
echo ============================================
echo.
echo 请选择操作:
echo  1. 交互菜单模式
echo  2. 全量同步8个店铺到领星
echo  3. 加入透明标签
echo  4. 开启 OPR
echo  5. 注册"工作日12:00"定时同步任务
echo.
set /p choice="请输入 [1-5]: "

if "%choice%"=="1" (
    python main.py
) else if "%choice%"=="2" (
    python main.py sync
) else if "%choice%"=="3" (
    set /p store="请输入紫鸟店铺名: "
    set /p asins="请输入 ASIN（多个用逗号隔开）: "
    python main.py add --store "%store%" --asins "%asins%"
) else if "%choice%"=="4" (
    set /p store="请输入紫鸟店铺名: "
    set /p asins="请输入 ASIN（多个用逗号隔开）: "
    python main.py opr --store "%store%" --asins "%asins%"
) else if "%choice%"=="5" (
    echo.
    echo 正在注册定时任务（工作日 12:00 全量同步）...
    powershell -ExecutionPolicy Bypass -File "%~dp0scripts\register_sync_task.ps1"
) else (
    echo 无效选择
    exit /b 1
)
echo.
echo 提示：程序通过 CDP 连接紫鸟浏览器，退出时不会关闭你已有的浏览器标签页。
echo 运行日志保存在 data\logs 目录。
pause
exit /b 0
