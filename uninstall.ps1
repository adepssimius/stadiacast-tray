# Removes what install.ps1 added. Settings in %APPDATA%\StadiacastTray and Stadiacast itself stay.
param(
    [string]$Target = "$env:LOCALAPPDATA\Programs\StadiacastTray",
    [string]$Shortcuts = [Environment]::GetFolderPath('Programs')
)
$launcher = Join-Path $Target 'Stadiacast Tray.pyw'
$running = Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
    Where-Object { $_.CommandLine -and $_.CommandLine.Contains($launcher) }
if ($running) {
    Write-Host 'Quit Stadiacast Tray from its tray menu first, then run this again.' -ForegroundColor Yellow
    exit 1
}
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$value = (Get-ItemProperty $run).StadiacastTray
if ($value -and $value.Contains($launcher)) { Remove-ItemProperty $run -Name StadiacastTray }

$lnk = Join-Path $Shortcuts 'Stadiacast Tray.lnk'
if (Test-Path $lnk) { Remove-Item -LiteralPath $lnk }
foreach ($item in 'stadiacast_tray', 'Stadiacast Tray.pyw', 'Uninstall.cmd', 'uninstall.ps1', 'LICENSE', 'README.md') {
    $path = Join-Path $Target $item
    if (Test-Path -LiteralPath $path) { Remove-Item -Recurse -Force -LiteralPath $path }
}
if ((Test-Path $Target) -and -not (Get-ChildItem -Force $Target)) { Remove-Item $Target }
Write-Host 'Stadiacast Tray was removed. Your settings are still in %APPDATA%\StadiacastTray.' -ForegroundColor Green
