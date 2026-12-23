@echo off
chcp 65001 >nul
title WorkBuddy Auto Signin - Health Check
set "PY="
for /f "delims=" %%I in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do if not defined PY set "PY=%%I"
if not defined PY for /f "delims=" %%I in ('where python 2^>nul') do if not defined PY set "PY=%%I"
if not defined PY (
  echo [ERROR] Python 3 not found in PATH.
  echo Please install Python 3 or add it to PATH, then rerun this file.
  pause
  exit /b 1
)
"%PY%" "%~dp0health_check.py"
echo.
pause
