@echo off
setlocal
cd /d "%~dp0"
set "CP_PYTHON=%~dp0backend\.venv\Scripts\python.exe"
if not exist "%CP_PYTHON%" (
  echo CareerPilot Python runtime is missing.
  pause
  exit /b 1
)
"%CP_PYTHON%" "%~dp0scripts\desktop_release.py" launch
if errorlevel 1 (
  pause
  exit /b 1
)
endlocal
