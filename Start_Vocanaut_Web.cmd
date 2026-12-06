@echo off
setlocal
cd /d "%~dp0"
set "VOCANAUT_PORT=8768"
set "VOCANAUT_DATA_DIR=%~dp0data"
powershell.exe -NoProfile -File "%~dp0scripts\dev.ps1" -SkipInstall -OfflineUI
if errorlevel 1 pause
endlocal
