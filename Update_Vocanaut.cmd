@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "CP_PYTHON=%~dp0backend\.venv\Scripts\python.exe"
if not exist "%CP_PYTHON%" (
  echo Не найдена среда Python Vocanaut.
  exit /b 1
)
if "%~1"=="" (
  "%CP_PYTHON%" "%~dp0scripts\desktop_release.py" publish
) else (
  "%CP_PYTHON%" "%~dp0scripts\desktop_release.py" %*
)
exit /b %errorlevel%
