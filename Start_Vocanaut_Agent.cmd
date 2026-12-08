@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if /i "%~1"=="web" (
  set "VOCANAUT_PORT=8768"
  set "VOCANAUT_DATA_DIR=%~dp0data"
  powershell.exe -NoProfile -File "%~dp0scripts\dev.ps1" -SkipInstall
  exit /b
)
if /i "%~1"=="restart-backend" (
  powershell.exe -NoProfile -File "%~dp0scripts\restart_backend.ps1"
  exit /b
)

set "VOCANAUT_SHOW_HELP="
if /i "%~1"=="help" set "VOCANAUT_SHOW_HELP=1"
if /i "%~1"=="--help" set "VOCANAUT_SHOW_HELP=1"
if "%~1"=="/?" set "VOCANAUT_SHOW_HELP=1"
if defined VOCANAUT_SHOW_HELP (
  echo Start_Vocanaut_Agent.cmd                     Запуск версии из исходников
  echo Start_Vocanaut_Agent.cmd publish [--force]   Проверенная локальная сборка
  echo Start_Vocanaut_Agent.cmd rollback            Возврат предыдущей сборки
  echo Start_Vocanaut_Agent.cmd status              Статус сборки
  echo Start_Vocanaut_Agent.cmd web                 Локальный веб-интерфейс
  echo Start_Vocanaut_Agent.cmd restart-backend     Диагностика и перезапуск ядра
  exit /b 0
)

set "VOCANAUT_PYTHON=%~dp0backend\.venv\Scripts\python.exe"
if not exist "%VOCANAUT_PYTHON%" (
  echo Не найдена среда Python Vocanaut. Инструкция: docs\installation.md
  if "%~1"=="" pause
  exit /b 1
)
if "%~1"=="" (
  "%VOCANAUT_PYTHON%" "%~dp0scripts\desktop_release.py" launch
  if errorlevel 1 (
    pause
    exit /b 1
  )
  exit /b 0
)
"%VOCANAUT_PYTHON%" "%~dp0scripts\desktop_release.py" %*
exit /b %errorlevel%
