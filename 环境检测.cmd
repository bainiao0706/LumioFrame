@echo off
if not exist "%~dp0runtime\python\python.exe" (
  echo LumioFrame - Extract the portable ZIP and run the installation command first.
  pause
  exit /b 1
)
setlocal
chcp 65001 >nul
"%~dp0runtime\python\python.exe" -B -X utf8 "%~dp0toolkit.py" check --browser
set "rc=%errorlevel%"
echo.
if not "%rc%"=="0" echo [ERROR] Exit code %rc%
pause
exit /b %rc%
