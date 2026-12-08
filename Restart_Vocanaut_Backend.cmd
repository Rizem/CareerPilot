@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0scripts\restart_backend.ps1"
set "CP_RESULT=%errorlevel%"
echo.
if not "%CP_RESULT%"=="0" echo Перезапуск не удался. Причина указана выше.
pause
exit /b %CP_RESULT%
