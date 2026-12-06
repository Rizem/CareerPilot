@echo off
setlocal
cd /d "%~dp0"
where uv >nul 2>&1
if errorlevel 1 (
    echo Please install uv from https://docs.astral.sh/uv/getting-started/installation/
    exit /b 1
)
where dotnet >nul 2>&1
if errorlevel 1 (
    echo Please install the .NET 10 Desktop Runtime from https://dotnet.microsoft.com/download/dotnet/10.0
    exit /b 1
)
dotnet --list-runtimes | findstr /C:"Microsoft.WindowsDesktop.App 10." >nul
if errorlevel 1 (
    echo .NET 10 Desktop Runtime is required.
    exit /b 1
)
pushd backend
uv sync --locked --no-dev --python 3.12
if errorlevel 1 (
    popd
    echo Dependency installation failed. No existing data was deleted.
    exit /b 1
)
popd
if not exist "release\desktop\CareerPilot.exe" (
    echo No prebuilt release found. For a source installation, install the .NET 10 SDK and follow docs\installation.md.
    exit /b 1
)
echo CareerPilot dependencies installed. Use Launch_CareerPilot.cmd.
exit /b 0
