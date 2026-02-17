param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"

& $Python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) {
    throw "Dependency install failed."
}

& $Python -m PyInstaller --noconfirm --clean --onefile --windowed --name AdamsAutoClicker --icon app_icon.ico main.py
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed."
}

Write-Host "Build complete: dist/AdamsAutoClicker.exe"
