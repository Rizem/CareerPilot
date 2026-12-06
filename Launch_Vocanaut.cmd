@echo off
setlocal
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
    echo Run Install_Vocanaut.cmd first.
    exit /b 1
)
if not exist "release\desktop\Vocanaut.exe" (
    echo Prebuilt package unavailable. See docs\installation.md for a source build.
    exit /b 1
)
start "" "%~dp0release\desktop\Vocanaut.exe"
