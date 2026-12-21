@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" call "%~dp0Setup.bat" --from-start
if errorlevel 1 exit /b 1

set "PYTHONUTF8=1"
".venv\Scripts\python.exe" launcher.py dashboard --open --wait 10
if errorlevel 1 (
    echo.
    ".venv\Scripts\python.exe" launcher_messages.py open_failed
    pause
    exit /b 1
)

