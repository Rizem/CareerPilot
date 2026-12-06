# Repair a stale CareerPilot server without touching other Python processes or data.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$port = 8768
$base = "http://127.0.0.1:$port"
$route = '/api/v1/integrations/chatgpt/status'
$pilotRoute = '/api/v1/applications/reviewed-rag-letters'
$backend = Join-Path $root 'backend'
$log = Join-Path $root 'data\logs\backend-error.log'
$exe = Join-Path $root 'release\CareerPilot.exe'

function Get-ListenerIds {
    # Filtering exact local addresses avoids interpreting outbound connections as listeners.
    $connections = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    if ($connections.Count -gt 0) {
        return @($connections | Select-Object -ExpandProperty OwningProcess -Unique)
    }
    return @(netstat.exe -ano -p TCP | ForEach-Object {
        if ($_ -match '^\s*TCP\s+(?:127\.0\.0\.1|0\.0\.0\.0|\[::\]|\[::1\]):8768\s+\S+\s+LISTENING\s+(\d+)\s*$') { [int]$Matches[1] }
    } | Sort-Object -Unique)
}

function Get-Schema {
    Invoke-RestMethod -Uri "$base/openapi.json" -TimeoutSec 4 -UseBasicParsing
}

function Test-CurrentBackend($schema) {
    if ($schema.info.title -ne 'CareerPilot Agent' -or $null -eq $schema.paths.PSObject.Properties[$route] -or $null -eq $schema.paths.PSObject.Properties[$pilotRoute]) { return $false }
    $health = Invoke-RestMethod -Uri "$base/api/v1/health" -TimeoutSec 3 -UseBasicParsing
    return $health.api_revision -eq 'pilot-13'
}

try {
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'CareerPilot.exe was not found.' }
    if (@(Get-Process -Name CareerPilot -ErrorAction SilentlyContinue).Count -gt 0) {
        throw 'Close all CareerPilot desktop windows first, then run this restart again.'
    }

    $listeners = @(Get-ListenerIds)
    if ($listeners.Count -gt 1) { throw 'Several process IDs listen on port 8768. No process was stopped.' }
    if ($listeners.Count -eq 1) {
        $ownerId = [int]$listeners[0]
        $schema = Get-Schema
        if ($schema.info.title -ne 'CareerPilot Agent') { throw 'Port 8768 belongs to another service. It was not stopped.' }
        if (Test-CurrentBackend $schema) {
            Write-Host 'The running CareerPilot backend is compatible.'
        } else {
            $owner = Get-CimInstance Win32_Process -Filter "ProcessId = $ownerId"
            if (-not $owner -or $owner.Name -notin @('python.exe','pythonw.exe') -or $owner.CommandLine -notmatch '(?i)\s-m\s+uvicorn\s+app\.main:app\s+--host\s+127\.0\.0\.1\s+--port\s+8768(?:\s|$)') {
                throw 'Unable to verify that the listener is the expected Python backend. No process was stopped.'
            }
            $parent = Get-CimInstance Win32_Process -Filter "ProcessId = $($owner.ParentProcessId)" -ErrorAction SilentlyContinue
            $projectMatch = ($owner.CommandLine -like "*$backend*" -or $owner.ExecutablePath -like "$backend\*" -or ($parent -and ($parent.CommandLine -like "*$backend*" -or $parent.ExecutablePath -like "$backend\*")))
            # The earlier web launcher also records the actual Uvicorn PID in its local log.
            $logMatch = $false
            if (Test-Path -LiteralPath $log -PathType Leaf) {
                $started = Select-String -LiteralPath $log -Pattern 'Started server process \[(\d+)\]' | Select-Object -Last 1
                if ($started -and [int]$started.Matches[0].Groups[1].Value -eq $ownerId) {
                    $logMatch = $owner.CreationDate -le (Get-Item -LiteralPath $log).LastWriteTime
                }
            }
            if (-not ($projectMatch -or $logMatch)) { throw 'Backend installation identity is uncertain. No process was stopped.' }
            $current = @(Get-ListenerIds)
            $same = Get-CimInstance Win32_Process -Filter "ProcessId = $ownerId"
            if ($current.Count -ne 1 -or $current[0] -ne $ownerId -or -not $same -or $same.CreationDate -ne $owner.CreationDate) {
                throw 'The listener changed during verification. No process was stopped.'
            }
            Write-Host "Stopping verified stale CareerPilot backend (PID $ownerId)..."
            Stop-Process -Id $ownerId -ErrorAction Stop
            for ($i = 0; $i -lt 15; $i++) {
                if (@(Get-ListenerIds).Count -eq 0) { break }
                Start-Sleep -Seconds 1
            }
            if (@(Get-ListenerIds).Count -ne 0) { throw 'Port 8768 is still occupied after stopping the verified backend.' }
        }
    }
    Write-Host 'Starting CareerPilot desktop...'
    Start-Process -FilePath $exe -WorkingDirectory $root
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $schema = Get-Schema
            if (Test-CurrentBackend $schema) {
                $null = Invoke-RestMethod -Uri "$base$route" -TimeoutSec 3 -UseBasicParsing
                Write-Host 'SUCCESS: ChatGPT integration endpoint is responding.' -ForegroundColor Green
                exit 0
            }
        } catch { }
        Start-Sleep -Seconds 1
    }
    throw 'CareerPilot started, but the ChatGPT endpoint did not respond. Inspect the desktop error and backend logs.'
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
