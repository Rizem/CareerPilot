param([switch]$SkipInstall, [switch]$NoBrowser, [switch]$BackendOnly)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$backendRoot = Join-Path $projectRoot 'backend'
$env:UV_CACHE_DIR = Join-Path $projectRoot '.cache\uv'
if (-not $SkipInstall) {
    Push-Location $backendRoot
    try {
        uv sync --python 3.12
        if ($LASTEXITCODE -ne 0) { throw 'Backend dependency installation failed.' }
    } finally { Pop-Location }
}
$pythonPath = Join-Path $backendRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Run scripts/dev.ps1 without -SkipInstall first.' }
Push-Location $backendRoot
try {
    $port = & $pythonPath -c 'from app.core.config import Settings; print(Settings().port)'
    if ($LASTEXITCODE -ne 0) { throw 'Invalid configuration.' }
    $baseUrl = "http://127.0.0.1:$port"
    # Uvicorn validates the binding itself. Avoid a separate CIM query, which is
    # unavailable in some restricted Windows environments.
    $logDir = Join-Path $projectRoot 'data\logs'
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    $process = Start-Process -FilePath $pythonPath -ArgumentList @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port',"$port",'--no-access-log') -WorkingDirectory $backendRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logDir 'backend.log') -RedirectStandardError (Join-Path $logDir 'backend-error.log')
    try {
        $ready = $false
        for ($i = 0; $i -lt 30; $i++) {
            if ($process.HasExited) { throw "Vocanaut backend failed to start. See $logDir\backend-error.log" }
            try { $health = Invoke-RestMethod "$baseUrl/api/v1/health" -TimeoutSec 1; if ($health.status -eq 'ok') { $ready = $true; break } } catch { Start-Sleep -Seconds 1 }
        }
        if (-not $ready) { throw "Backend health check timed out. See $logDir\backend-error.log" }
        Write-Host "Vocanaut: $baseUrl"
        if (-not $NoBrowser -and -not $BackendOnly) { Start-Process $baseUrl }
        Wait-Process -Id $process.Id
    } finally { if (-not $process.HasExited) { Stop-Process -Id $process.Id } }
} finally { Pop-Location }
