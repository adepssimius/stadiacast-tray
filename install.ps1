# Installs Stadiacast Tray for the current user. Needs no admin rights and downloads nothing.
param(
    [string]$Target = "$env:LOCALAPPDATA\Programs\StadiacastTray",
    [string]$Shortcuts = [Environment]::GetFolderPath('Programs'),
    [switch]$NoLaunch
)
$ErrorActionPreference = 'Stop'

function Find-Python {
    # Ask each candidate where it lives; the Microsoft Store placeholder fails this check.
    foreach ($c in @(@('py', '-3'), @('python'), @('python3'))) {
        if (-not (Get-Command $c[0] -ErrorAction Ignore)) { continue }
        $rest = @($c | Select-Object -Skip 1)
        $code = 'import sys, tkinter; assert sys.version_info >= (3, 11); print(sys.executable)'
        try { $exe = & $c[0] @rest -c $code 2>$null } catch { continue }
        if ($LASTEXITCODE -eq 0 -and $exe) { return "$exe".Trim() }
    }
}

$python = Find-Python
if (-not $python) {
    Write-Host 'Python 3.11 or newer (with tcl/tk) was not found.' -ForegroundColor Yellow
    Write-Host 'Install it from https://www.python.org/downloads/windows/ and run Install.cmd again.'
    exit 1
}
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
if (-not (Test-Path $pythonw)) { $pythonw = $python }

New-Item -ItemType Directory -Force $Target | Out-Null
if ((Resolve-Path $Target).Path.TrimEnd('\') -ne $PSScriptRoot.TrimEnd('\')) {
    foreach ($item in 'stadiacast_tray', 'Stadiacast Tray.pyw', 'Uninstall.cmd', 'uninstall.ps1', 'LICENSE', 'README.md') {
        Copy-Item -Recurse -Force -LiteralPath (Join-Path $PSScriptRoot $item) -Destination $Target
    }
}

$link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $Shortcuts 'Stadiacast Tray.lnk'))
$link.TargetPath = $pythonw
$link.Arguments = "`"$Target\Stadiacast Tray.pyw`""
$link.WorkingDirectory = $Target
$link.Description = 'Stadia controllers over Wi-Fi'
$link.Save()

Write-Host "Installed to $Target" -ForegroundColor Green
Write-Host 'Open "Stadiacast Tray" from the Start menu. The icon may be under the ^ arrow of the taskbar.'
if (-not $NoLaunch) { Start-Process $pythonw "`"$Target\Stadiacast Tray.pyw`"" -WorkingDirectory $Target }
