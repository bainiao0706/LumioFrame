@echo off
setlocal
chcp 65001 >nul
if not exist "%~dp0runtime\python\python.exe" (
  if not exist "%~dp0bootstrap\python\python.exe" (
    goto :skill_only
  )
  "%~dp0bootstrap\python\python.exe" -I -B -X utf8 -c "import runpy,sys; sys.path.insert(0,sys.argv[1]); runpy.run_module('bootstrap_runtime',run_name='__main__')" "%~dp0."
  if errorlevel 1 (
    echo [ERROR] Runtime setup failed. Check the network or extract the ZIP to a fresh folder.
    pause
    exit /b 1
  )
)
"%~dp0runtime\python\python.exe" -B -X utf8 "%~dp0toolkit.py" install
goto :result

:skill_only
echo LumioFrame - Installing only the Codex skill from source. Requires Python 3.11+.
python -B -X utf8 "%~dp0toolkit.py" install-skill

:result
set "rc=%errorlevel%"
echo.
if not "%rc%"=="0" echo [ERROR] Exit code %rc%
pause
exit /b %rc%
