@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Publish Nightcamp Viewer to GitHub
if not exist "data\tmp" mkdir "data\tmp"
set "TEMP=%CD%\data\tmp"
set "TMP=%CD%\data\tmp"
if not exist ".venv\Scripts\python.exe" (
    echo Run Setup.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" "tools\publish_github.py"
echo.
pause
exit /b %ERRORLEVEL%
