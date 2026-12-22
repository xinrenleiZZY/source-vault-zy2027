@echo off
chcp 65001 >nul
rem Generic script entry (equiv. to: python <relative-script-path> ... in the core dir)
rem Examples: ta_script.bat scripts\read_asins.py "asins.xlsx"
rem           ta_script.bat scripts\update_env.py list
"%~dp0runner.exe" script %*
exit /b %errorlevel%
