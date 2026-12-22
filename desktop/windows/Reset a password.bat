@echo off
title Reset a password
cd /d "%~dp0"
if not exist "program\python\python.exe" (
  echo Please extract the whole zip file first: right-click it and choose Extract All.
  echo Then open the extracted folder and start from there.
  pause
  exit /b 1
)
"program\python\python.exe" "program\launcher.py" reset-password
echo.
pause
