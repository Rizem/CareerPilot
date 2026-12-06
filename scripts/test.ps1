$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$failures = [System.Collections.Generic.List[string]]::new()
function Invoke-Check([string]$label, [scriptblock]$operation) {
    Write-Host "Checking $label"
    try { & $operation; if ($LASTEXITCODE -ne 0) { $failures.Add($label) } } catch { $failures.Add($label); Write-Warning $_ }
}
Push-Location (Join-Path $projectRoot 'backend')
try {
    $pythonPath = Join-Path $PWD '.venv\Scripts\python.exe'
    Invoke-Check 'backend lint' { & $pythonPath -m ruff check . }
    Invoke-Check 'backend typecheck' { & $pythonPath -m mypy app }
    Invoke-Check 'backend tests' { & $pythonPath -m pytest }
    Invoke-Check 'backend compile' { & $pythonPath -m compileall -q app migrations }
} finally { Pop-Location }
Push-Location (Join-Path $projectRoot 'frontend')
try {
    Invoke-Check 'frontend lint' { npm run lint }
    Invoke-Check 'frontend typecheck' { npm run typecheck }
    Invoke-Check 'frontend tests' { npm test }
    Invoke-Check 'frontend build' { npm run build }
} finally { Pop-Location }
if ($failures.Count -gt 0) { throw "Failed checks: $($failures -join ', ')" }
