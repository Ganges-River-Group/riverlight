# Installs Riverlight for the current Windows user.
#   Double-click "Install Riverlight.bat", or run:  powershell -ExecutionPolicy Bypass -File install.ps1
#   Add -Remove to uninstall.
param([switch]$Remove)
$ErrorActionPreference = "Stop"
$Src   = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$Dest  = Join-Path $env:LOCALAPPDATA "Riverlight"
$Shell = New-Object -ComObject WScript.Shell
$Links = @((Join-Path $Shell.SpecialFolders("Programs") "Riverlight.lnk"),
           (Join-Path $Shell.SpecialFolders("Desktop")  "Riverlight.lnk"))

if ($Remove) {
    $Links | ForEach-Object { Remove-Item $_ -ErrorAction SilentlyContinue }
    Remove-Item $Dest -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "Removed. Settings remain in $env:APPDATA\Riverlight (delete it if you like)."
    exit 0
}

# Find Python 3.10+ (the "py" launcher first, then python.exe; the Microsoft Store stub fails the check)
$py = $null; $pyArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) { $py = "py"; $pyArgs = @("-3") }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $py = "python" }
if ($py) {
    $ok = $null
    try { $ok = & $py @pyArgs -c "import sys; print(sys.version_info >= (3, 10))" 2>$null } catch {}
    if ("$ok".Trim() -ne "True") { $py = $null }
}
if (-not $py) {
    Write-Host "Python 3.10 or newer is needed. Install it with:" -ForegroundColor Yellow
    Write-Host "    winget install -e --id Python.Python.3.13"
    Write-Host "then open a new window and run this installer again."
    exit 1
}

Write-Host "Copying app to $Dest"
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
foreach ($item in "app.py", "delta.py", "peripherals", "web", "requirements.txt") {
    Copy-Item (Join-Path $Src $item) $Dest -Recurse -Force
}
Copy-Item (Join-Path $PSScriptRoot "riverlight.ico") $Dest -Force

Write-Host "Creating Python environment"
& $py @pyArgs -m venv --clear (Join-Path $Dest ".venv")
$venvPy = Join-Path $Dest ".venv\Scripts\python.exe"
& $venvPy -m pip install -q -r (Join-Path $Dest "requirements.txt")
& $venvPy -m pip uninstall -q -y pip  # only needed for setup

# Shortcuts run pythonw.exe so no console window appears
$pythonw = Join-Path $Dest ".venv\Scripts\pythonw.exe"
foreach ($l in $Links) {
    $s = $Shell.CreateShortcut($l)
    $s.TargetPath = $pythonw
    $s.Arguments = "-I `"$Dest\app.py`""
    $s.WorkingDirectory = $Dest
    $s.IconLocation = (Join-Path $Dest "riverlight.ico")
    $s.Description = "Battery, lighting and buttons for Razer and Logitech devices"
    $s.Save()
}
Write-Host ""
Write-Host "Done. Open 'Riverlight' from the Start menu or your desktop." -ForegroundColor Green
