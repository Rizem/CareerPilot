$ErrorActionPreference = 'Stop'
$backendRoot = Join-Path (Split-Path -Parent $PSScriptRoot) 'backend'
Push-Location $backendRoot
try {
    & '.\.venv\Scripts\python.exe' -m app.db.backup
    if ($LASTEXITCODE -ne 0) { throw 'Backup failed.' }
} finally { Pop-Location }
