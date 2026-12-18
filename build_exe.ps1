<#
.SYNOPSIS
    Buduje WCAG-Analyzer.exe — samodzielną aplikację desktopową (bez Pythona i Node.js na komputerze docelowym).

.DESCRIPTION
    1. npm run build           -> frontend\dist
    2. PyInstaller (--onefile) -> backend\dist\WCAG-Analyzer.exe
    Wymaga: backend\venv z zależnościami z requirements.txt, Node.js.
    Komputer docelowy: Windows 10/11 z WebView2 (wbudowany w Windows 11).
#>
# bez "Stop": PyInstaller/npm pisza logi na stderr; bledy sprawdzamy przez $LASTEXITCODE
$ROOT = $PSScriptRoot

Push-Location (Join-Path $ROOT "frontend")
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "Budowanie frontendu nie powiodło się." }
} finally { Pop-Location }

Push-Location (Join-Path $ROOT "backend")
try {
    & .\venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed --name WCAG-Analyzer `
        --icon app_icon.ico `
        --add-data "..\frontend\dist;frontend_dist" `
        --add-data "app\fonts;app\fonts" `
        desktop.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller zakończył się błędem." }
} finally { Pop-Location }

Write-Host "Gotowe: $ROOT\backend\dist\WCAG-Analyzer.exe" -ForegroundColor Green
