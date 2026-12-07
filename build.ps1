# Build the portable Windows app: dist\mould-anything\mould-anything.exe
#
#   powershell -ExecutionPolicy Bypass -File build.ps1
#
# Creates or refreshes .venv, installs the requirements plus PyInstaller, then bundles
# main.py with Python, the libraries, the web UI and the default params.toml into one folder.
# Zip dist\mould-anything to hand it on; it runs from anywhere (no install, no Python needed).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Invoke-Checked {
    & $args[0] @($args | Select-Object -Skip 1)
    if ($LASTEXITCODE -ne 0) { throw "failed ($LASTEXITCODE): $($args -join ' ')" }
}

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Creating .venv"
    if (Get-Command py -ErrorAction SilentlyContinue) { Invoke-Checked py -3 -m venv .venv }
    else { Invoke-Checked python -m venv .venv }
}

Write-Host "Installing requirements + PyInstaller"
Invoke-Checked $py -m pip install --quiet --disable-pip-version-check -r requirements.txt pyinstaller

$build = Join-Path $PSScriptRoot "build"
$pyiArgs = @(
    "--noconfirm", "--clean",
    "--onedir",                  # a folder with the exe + _internal\ (starts fast, unlike --onefile)
    "--windowed",                # no console window
    "--name", "mould-anything",
    "--specpath", $build, "--workpath", $build,
    "--collect-all", "manifold3d",          # compiled extension + its DLLs
    "--collect-data", "trimesh",            # trimesh's resource files
    "--exclude-module", "tkinter",
    "--add-data", "$PSScriptRoot\web;web",                # ui.html + vendored three.js
    "--add-data", "$PSScriptRoot\params.toml;."           # default config
)
$icon = Join-Path $PSScriptRoot "icon.ico"
if (Test-Path $icon) { $pyiArgs += @("--icon", $icon, "--add-data", "$icon;.") }

Write-Host "Running PyInstaller"
Invoke-Checked $py -m PyInstaller @pyiArgs (Join-Path $PSScriptRoot "main.py")

$dist = Join-Path $PSScriptRoot "dist\mould-anything"
$mb = [math]::Round((Get-ChildItem $dist -Recurse | Measure-Object Length -Sum).Sum / 1MB)
Write-Host "Done: $dist\mould-anything.exe ($mb MB)"
