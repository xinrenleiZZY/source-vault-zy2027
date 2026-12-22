@echo off
chcp 65001 >nul
rem Build the launcher: pack runner.py into runner.exe in the same folder (--onefile --console)
rem Run this only on first build, or after the core dir has moved.
rem Daily business-code updates do NOT require repacking.
setlocal
cd /d "%~dp0"

echo [1/2] Packing runner.exe ...
python -m PyInstaller --onefile --console --clean --noconfirm ^
  --name runner ^
  --distpath . ^
  --workpath .\build ^
  --specpath .\build ^
  runner.py
if errorlevel 1 (
    echo [ERROR] Build failed. Make sure PyInstaller is installed: python -m pip install pyinstaller
    pause
    exit /b 1
)

echo [2/2] Done: %~dp0runner.exe
echo Note: .\build is a temp folder and can be deleted.
pause
