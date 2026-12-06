$ErrorActionPreference = 'Stop'
$backendRoot = Join-Path (Split-Path -Parent $PSScriptRoot) 'backend'
Push-Location $backendRoot
try {
    & '.\.venv\Scripts\python.exe' -m app.integrations.mcp.server
    exit $LASTEXITCODE
} finally { Pop-Location }
