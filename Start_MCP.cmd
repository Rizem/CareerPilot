@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0backend"
set "VOCANAUT_PORT=8768"
set "VOCANAUT_DATA_DIR=%~dp0data"
set "AGENT_PYTHON=%~dp0backend\.venv\Scripts\python.exe"
if not exist "%AGENT_PYTHON%" (
    >&2 echo Сначала установите зависимости Python Vocanaut.
    exit /b 1
)
"%AGENT_PYTHON%" -m app.integrations.mcp.server
endlocal
