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
Push-Location $projectRoot
try {
    Invoke-Check 'Синтаксис веб-интерфейса' { node --check frontend/offline/app.js }
    Invoke-Check 'Сборка сайта' { node website/build.mjs }
    Invoke-Check 'Файлы сайта' { node website/check.mjs }
    Invoke-Check 'Документация' { node scripts/check_docs.mjs }
} finally { Pop-Location }
if ($failures.Count -gt 0) { throw "Failed checks: $($failures -join ', ')" }
