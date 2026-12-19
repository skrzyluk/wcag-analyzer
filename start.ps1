<#
.SYNOPSIS
    WCAG 2.1 AA Analyzer — TRYB DEWELOPERSKI (Backend + Frontend w przeglądarce, hot reload)

.DESCRIPTION
    Aplikacja desktopowa: start.bat lub WCAG-Analyzer.exe (build_exe.ps1).
    Wybór folderu MHTML działa tylko w oknie desktopowym.

    Skrypt uruchamia:
    - Backend FastAPI (port 8000)
    - Frontend Vue.js/Vite (port 5173)
    - Otwiera przeglądarkę na localhost:5173

.PARAMETER NoBrowser
    Jeśli podane, nie otwiera przeglądarki

.EXAMPLE
    .\start.ps1                    # Uruchomi z otwarciem przeglądarki
    .\start.ps1 -NoBrowser         # Uruchomi bez przeglądarki
#>

param(
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

$ROOT = Split-Path -Parent $MyInvocation.MyCommand.Path
$BACKEND_DIR = Join-Path $ROOT "backend"
$FRONTEND_DIR = Join-Path $ROOT "frontend"

Write-Host ""
Write-Host "=== WCAG Analyzer ===" -ForegroundColor Green
Write-Host ""

# Wspolny losowy token: backend (WCAG_API_TOKEN) i Vite (VITE_API_TOKEN) dziedzicza go z tej sesji
$bytes = New-Object byte[] 32
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$env:WCAG_API_TOKEN = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
$env:VITE_API_TOKEN = $env:WCAG_API_TOKEN

# ============================================================================
# Uruchomienie Backend
# ============================================================================
Write-Host "[Backend] Uruchamianie FastAPI na http://localhost:8000..." -ForegroundColor Yellow
Write-Host ""

$backendScript = @"
cd "$BACKEND_DIR"
& .\venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
"@

$backendProcess = Start-Process pwsh -ArgumentList @("-NoExit", "-Command", $backendScript) -WindowStyle Normal -PassThru
$backendProcess | Rename-Process "WCAG Analyzer — Backend (FastAPI)" -ErrorAction SilentlyContinue

# Czekaj na uruchomienie backend
Start-Sleep -Seconds 3

# ============================================================================
# Uruchomienie Frontend
# ============================================================================
Write-Host "[Frontend] Uruchamianie Vite na http://localhost:5173..." -ForegroundColor Yellow
Write-Host ""

$frontendScript = @"
cd "$FRONTEND_DIR"
npm run dev
"@

$frontendProcess = Start-Process pwsh -ArgumentList @("-NoExit", "-Command", $frontendScript) -WindowStyle Normal -PassThru
$frontendProcess | Rename-Process "WCAG Analyzer — Frontend (Vite)" -ErrorAction SilentlyContinue

# Czekaj na uruchomienie frontend
Start-Sleep -Seconds 2

# ============================================================================
# Otwórz przeglądarkę
# ============================================================================
if ($NoBrowser) {
    Write-Host "[Info] Aplikacja uruchomiona bez otwierania przeglądarki." -ForegroundColor Cyan
} else {
    Write-Host "[Browser] Otwieranie http://localhost:5173..." -ForegroundColor Cyan
    Start-Process "http://localhost:5173"
}

Write-Host ""
Write-Host "[OK] Aplikacja jest uruchomiona!" -ForegroundColor Green
Write-Host ""
Write-Host "  Frontend:  http://localhost:5173"
Write-Host "  Backend:   http://localhost:8000"
Write-Host "  API Docs:  http://localhost:8000/docs"
Write-Host ""
Write-Host "Aby zatrzymać aplikację, zamknij oba okna terminala."
Write-Host ""

# Czekaj na procesy (aby okno nie zamknęło się)
Wait-Process -Id $backendProcess.Id -ErrorAction SilentlyContinue
Wait-Process -Id $frontendProcess.Id -ErrorAction SilentlyContinue
