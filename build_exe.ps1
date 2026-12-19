<#
.SYNOPSIS
    Buduje WCAG-Analyzer.exe — samodzielną aplikację desktopową (bez Pythona i Node.js na komputerze docelowym).

.DESCRIPTION
    1. npm run build           -> frontend\dist
    2. THIRD_PARTY_NOTICES.txt (przerywa przy GPL/AGPL)
    3. PyInstaller (--onedir)  -> backend\dist\WCAG-Analyzer\WCAG-Analyzer.exe (+ LICENSE, notki)
       ze sterownikiem Playwright i axe-core (audyt w Microsoft Edge, ok. 170 MB)
    Wymaga: backend\venv z zależnościami z requirements.txt, Node.js.
    Komputer docelowy: Windows 10/11 z WebView2 i Microsoft Edge (wbudowane w Windows 11).
#>
# bez "Stop": PyInstaller/npm pisza logi na stderr; bledy sprawdzamy przez $LASTEXITCODE
$ROOT = $PSScriptRoot

Push-Location (Join-Path $ROOT "frontend")
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "Budowanie frontendu nie powiodło się." }
} finally { Pop-Location }

# Licencje zaleznosci; kod 1 = GPL/AGPL poza wyjatkami -> nie budujemy
& (Join-Path $ROOT "backend\venv\Scripts\python.exe") (Join-Path $ROOT "scripts\third_party_notices.py")
if ($LASTEXITCODE -ne 0) { throw "Sprawdzenie licencji zależności nie powiodło się." }

Push-Location (Join-Path $ROOT "backend")
try {
    & .\venv\Scripts\pyinstaller.exe --noconfirm --onedir --windowed --name WCAG-Analyzer `
        --icon app_icon.ico `
        --add-data "..\frontend\dist;frontend_dist" `
        --add-data "app\fonts;app\fonts" `
        --add-data "app\data\axe;app\data\axe" `
        desktop.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller zakończył się błędem." }
} finally { Pop-Location }

# Sterownik Playwright: lib\vite (raport HTML testów) i types nie są potrzebne w czasie działania (~5,7 MB)
$driver = Join-Path $ROOT "backend\dist\WCAG-Analyzer\_internal\playwright\driver\package"
if (-not (Test-Path (Join-Path $driver "cli.js"))) { throw "Brak sterownika Playwright w paczce: $driver" }
Remove-Item -Recurse -Force (Join-Path $driver "lib\vite"), (Join-Path $driver "types") -ErrorAction SilentlyContinue

Copy-Item (Join-Path $ROOT "LICENSE"), (Join-Path $ROOT "THIRD_PARTY_NOTICES.txt") (Join-Path $ROOT "backend\dist\WCAG-Analyzer")
Write-Host "Gotowe: $ROOT\backend\dist\WCAG-Analyzer\WCAG-Analyzer.exe" -ForegroundColor Green
