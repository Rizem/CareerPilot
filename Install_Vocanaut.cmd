@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
where uv >nul 2>&1
if errorlevel 1 (
    echo Установите uv: https://docs.astral.sh/uv/getting-started/installation/
    exit /b 1
)
where dotnet >nul 2>&1
if errorlevel 1 (
    echo Установите .NET 10 Desktop Runtime: https://dotnet.microsoft.com/download/dotnet/10.0
    exit /b 1
)
dotnet --list-runtimes | findstr /C:"Microsoft.WindowsDesktop.App 10." >nul
if errorlevel 1 (
    echo Требуется .NET 10 Desktop Runtime.
    exit /b 1
)
pushd backend
uv sync --locked --no-dev --python 3.12
if errorlevel 1 (
    popd
    echo Не удалось установить зависимости. Существующие данные не удалены.
    exit /b 1
)
popd
if not exist "release\desktop\Vocanaut.exe" (
    echo Готовая сборка не найдена. Для сборки исходников установите SDK .NET 10 и следуйте docs\installation.md.
    exit /b 1
)
echo Зависимости Vocanaut установлены. Запустите Launch_Vocanaut.cmd.
exit /b 0
