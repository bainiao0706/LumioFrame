@echo off
if not exist "%~dp0runtime\zipzi_tools\editor\lib\app\zipzi-editor.exe" (
  echo LumioFrame - Extract the portable ZIP and run the installation command first.
  pause
  exit /b 1
)
start "" "%~dp0runtime\zipzi_tools\editor\lib\app\zipzi-editor.exe"
