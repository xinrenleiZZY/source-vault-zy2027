@echo off
chcp 65001 >nul
cd /d "%~dp0"
title HCC tray splash preview

where py >nul 2>nul
if not errorlevel 1 (
  py -3 tray-splash-demo.py
  if errorlevel 1 pause
  exit /b
)

where python >nul 2>nul
if not errorlevel 1 (
  python tray-splash-demo.py
  if errorlevel 1 pause
  exit /b
)

echo.
echo Python 3 not found. Install Python 3.12 (with tkinter) and retry.
echo.
pause
