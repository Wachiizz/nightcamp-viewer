@echo off
setlocal
cd /d "%~dp0"
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo csc.exe not found. Please install .NET Framework 4.x
  pause
  exit /b 1
)
set "FACADE=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\System.Runtime.dll"
set "REFS=/r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll /r:System.IO.Compression.FileSystem.dll /r:Microsoft.Web.WebView2.Core.dll /r:Microsoft.Web.WebView2.WinForms.dll"
if exist "%FACADE%" set "REFS=%REFS% /r:%FACADE%"
"%CSC%" /nologo /target:winexe /platform:x64 /win32icon:icon.ico /out:NightcampViewerWV2.exe %REFS% src\*.cs
if errorlevel 1 (
  echo.
  echo Build failed. Please send a screenshot of the errors above.
  pause
  exit /b 1
)
echo.
echo Build OK: NightcampViewerWV2.exe
pause
