param([Parameter(Mandatory=$true)][string]$BuildDirectory,[Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$build = (Resolve-Path -LiteralPath $BuildDirectory).Path
$desktop = Join-Path $build 'CareerPilot.exe'
if (-not (Test-Path -LiteralPath $desktop)) { throw 'Missing desktop binary' }
$version = ([xml](Get-Content -Raw -LiteralPath (Join-Path $root 'desktop/CareerPilot.Desktop.csproj'))).Project.PropertyGroup.Version
$out = (New-Item -ItemType Directory -Path $OutputDirectory -Force).FullName
$staging = Join-Path $out ('package-' + [Guid]::NewGuid().ToString('N'))
New-Item -Type Directory -Path $staging | Out-Null
# Export only committed files, never a working tree, .env, data, logs or caches.
$sourceZip = Join-Path $staging 'source.zip'
git -C $root archive --format=zip -o $sourceZip HEAD
if ($LASTEXITCODE -ne 0) { throw 'git archive failed' }
$package = Join-Path $staging 'CareerPilot'
Expand-Archive -LiteralPath $sourceZip -DestinationPath $package
$releaseDir = Join-Path $package 'release/desktop'
New-Item -Type Directory -Path $releaseDir -Force | Out-Null
$required = @('CareerPilot.exe','CareerPilot.dll','CareerPilot.deps.json','CareerPilot.runtimeconfig.json')
foreach($name in $required) {
    $file = Join-Path $build $name
    if (-not (Test-Path -LiteralPath $file)) { throw "Missing framework-dependent runtime file: $name" }
    Copy-Item -LiteralPath $file -Destination $releaseDir
}
$archive = Join-Path $out "CareerPilot-$version-Windows-x64.zip"
Compress-Archive -LiteralPath $package -DestinationPath $archive
$hash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $(Split-Path -Leaf $archive)" | Set-Content -LiteralPath ($archive + '.sha256') -Encoding ascii
Write-Host "Prepared $archive; SHA-256: $hash"
