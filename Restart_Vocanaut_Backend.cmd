@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0scripts\restart_backend.ps1"
set "CP_RESULT=%errorlevel%"
echo.
if not "%CP_RESULT%"=="0" echo Restart failed. The output above explains why.
pause
exit /b %CP_RESULT%
