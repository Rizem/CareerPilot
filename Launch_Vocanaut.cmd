@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
    echo Сначала выполните Install_Vocanaut.cmd.
    exit /b 1
)
if not exist "release\desktop\Vocanaut.exe" (
    echo Готовый пакет отсутствует. Сборка из исходников описана в docs\installation.md.
    exit /b 1
)
start "" "%~dp0release\desktop\Vocanaut.exe"
