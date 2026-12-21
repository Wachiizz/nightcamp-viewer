@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Nightcamp Assistant - Server (keep this window open)

if not exist ".venv\Scripts\python.exe" call "%~dp0Setup.bat" --from-start
if errorlevel 1 exit /b 1
if not exist ".browsers" call "%~dp0Setup.bat" --from-start
if errorlevel 1 exit /b 1

if not exist "config\settings.yaml" (
    echo Preparing config...
    ".venv\Scripts\python.exe" launcher.py init
    if errorlevel 1 goto :config_failed
)

set "PYTHONUTF8=1"
set "PLAYWRIGHT_BROWSERS_PATH=%CD%\.browsers"
if not exist "data\tmp" mkdir "data\tmp"
set "TEMP=%CD%\data\tmp"
set "TMP=%CD%\data\tmp"

".venv\Scripts\python.exe" launcher_messages.py start_banner
if errorlevel 1 echo Starting Nightcamp Assistant - keep this window open.

rem Create/check the token before starting the dashboard helper, so both use the same token.
".venv\Scripts\python.exe" launcher.py token --role api --url >nul 2>&1
if errorlevel 1 goto :token_failed

start "" /B "%~dp0.venv\Scripts\python.exe" "%~dp0launcher.py" dashboard --open --wait 60
".venv\Scripts\python.exe" launcher.py serve --config "config\settings.yaml"
set "RC=%ERRORLEVEL%"

echo.
if not "%RC%"=="0" (
    echo [ERROR] Server stopped with exit code %RC% - see messages above.
    ".venv\Scripts\python.exe" launcher_messages.py start_failed
)
".venv\Scripts\python.exe" launcher_messages.py start_stopped
pause
exit /b %RC%

:config_failed
echo [ERROR] Could not prepare config.
pause
exit /b 1

:token_failed
echo [ERROR] Could not read or create the API token.
pause
exit /b 1
