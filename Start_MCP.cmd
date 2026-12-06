@echo off
setlocal
cd /d "%~dp0backend"
set "CAREERPILOT_PORT=8768"
set "CAREERPILOT_DATA_DIR=%~dp0data"
set "AGENT_PYTHON=%~dp0backend\.venv\Scripts\python.exe"
if not exist "%AGENT_PYTHON%" (
    echo Install the CareerPilot Python dependencies first.
    exit /b 1
)
"%AGENT_PYTHON%" -m app.integrations.mcp.server
endlocal
