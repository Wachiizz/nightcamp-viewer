@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
title Nightcamp Assistant - Setup

echo ============================================================
echo   Nightcamp Assistant - First-time Setup
echo ============================================================
echo.

if exist ".venv\Scripts\python.exe" goto :deps

set "PY="
for %%V in (3.13 3.12 3.11) do (
    if not defined PY (
        py -%%V -c "import sys" >nul 2>&1
        if not errorlevel 1 set "PY=py -%%V"
    )
)
if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY=python"
)
if not defined PY goto :no_python

echo Creating virtual environment .venv ...
!PY! -m venv ".venv"
if errorlevel 1 goto :venv_failed
if not exist ".venv\Scripts\python.exe" goto :venv_failed

:deps
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "PLAYWRIGHT_BROWSERS_PATH=%CD%\.browsers"

".venv\Scripts\python.exe" launcher_messages.py setup_banner
if errorlevel 1 echo Nightcamp Assistant - Setup

echo [1/4] Installing Python packages...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :pip_failed
rem Optional: register this project for the console script when build tools already exist.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-build-isolation --no-deps -e . >nul 2>&1

echo [2/4] Installing Chromium for Playwright...
".venv\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 goto :browser_failed

echo [3/4] Preparing config...
".venv\Scripts\python.exe" launcher.py init
if errorlevel 1 goto :config_failed

echo [4/4] Validating config...
".venv\Scripts\python.exe" launcher.py validate
if errorlevel 1 goto :config_failed

echo.
".venv\Scripts\python.exe" launcher_messages.py setup_done
if /i "%~1"=="--from-start" exit /b 0
echo.
pause
exit /b 0

:no_python
echo [ERROR] Python 3.11 or newer was not found.
echo Download from: https://www.python.org/downloads/windows/
echo During install, tick "Add python.exe to PATH", then run Setup.bat again.
echo.
pause
exit /b 1

:venv_failed
echo [ERROR] Could not create .venv. Install Python 3.11+ from python.org and run Setup.bat again.
echo.
pause
exit /b 1

:pip_failed
echo [ERROR] Could not install Python packages. Check your internet connection, then run Setup.bat again.
echo.
pause
exit /b 1

:browser_failed
echo [ERROR] Could not download Chromium. Check your internet connection, then run Setup.bat again.
echo.
pause
exit /b 1

:config_failed
echo [ERROR] Could not prepare config. See the messages above.
echo.
pause
exit /b 1
