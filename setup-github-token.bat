@echo off
title Setup GitHub Token (one-time)
set "PY="
for /f "delims=" %%I in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do if not defined PY set "PY=%%I"
if not defined PY for /f "delims=" %%I in ('where python 2^>nul') do if not defined PY set "PY=%%I"
if not defined PY (
  echo [ERROR] Python 3 not found in PATH.
  echo Please install Python 3 or add it to PATH, then rerun this file.
  pause
  exit /b 1
)
"%PY%" -c "import nacl" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] PyNaCl is not installed for:
  echo         %PY%
  echo Please run: "%PY%" -m pip install pynacl
  echo Then rerun this file.
  pause
  exit /b 1
)
"%PY%" "%~dp0setup_github_token.py"
