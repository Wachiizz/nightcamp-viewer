@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Nightcamp Viewer

rem Native desktop app launcher (PySide6 / QtWebEngine).
if not exist ".venv\Scripts\python.exe" call "%~dp0Setup.bat" --from-start
if errorlevel 1 exit /b 1

rem Install the desktop engine if this venv predates the native viewer.
".venv\Scripts\python.exe" -c "import PySide6.QtWebEngineWidgets" >nul 2>&1
if errorlevel 1 (
    echo Installing desktop components for Nightcamp Viewer...
    call "%~dp0Setup.bat" --from-start
    if errorlevel 1 exit /b 1
)

if not exist "config\settings.yaml" (
    ".venv\Scripts\python.exe" tools\setup_config.py
    if errorlevel 1 (
        echo [ERROR] Could not prepare config.
        pause
        exit /b 1
    )
)

set "PYTHONUTF8=1"
if not exist "data\tmp" mkdir "data\tmp"
set "TEMP=%CD%\data\tmp"
set "TMP=%CD%\data\tmp"

if not exist ".venv\Scripts\pythonw.exe" (
    ".venv\Scripts\python.exe" "%~dp0launcher_desktop.py"
    exit /b %ERRORLEVEL%
)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0launcher_desktop.py"
exit /b 0
