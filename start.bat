@echo off
REM ============================================================================
REM WCAG 2.1 AA Analyzer - uruchomienie aplikacji desktopowej (bez przegladarki)
REM ============================================================================
REM Buduje frontend (zawsze aktualny z kodu) i otwiera okno aplikacji.
REM Wersja bez Pythona/Node: zbuduj WCAG-Analyzer.exe skryptem build_exe.ps1.
REM Tryb deweloperski (przegladarka + hot reload): start.ps1
REM ============================================================================

setlocal
set ROOT=%~dp0

echo [Frontend] Budowanie interfejsu...
pushd "%ROOT%frontend"
if not exist node_modules call npm install
call npm run build >nul 2>&1
popd
REM Brak Node.js / blad budowania: uzyj poprzedniej wersji, jesli istnieje
if not exist "%ROOT%frontend\dist\index.html" (echo [BLAD] Budowanie frontendu nie powiodlo sie. & pause & exit /b 1)

cd /d "%ROOT%backend"

REM venv przestaje dzialac po przeniesieniu projektu na inny komputer - wtedy odtwarzamy go
venv\Scripts\python.exe -c "import webview, fastapi, docx, openpyxl" >nul 2>&1
if errorlevel 1 (
    echo [Backend] Przygotowanie srodowiska Python - jednorazowo, moze potrwac kilka minut...
    py -3 -m venv --clear venv 2>nul || python -m venv --clear venv
    if errorlevel 1 (echo [BLAD] Nie znaleziono Pythona 3. Zainstaluj go z python.org. & pause & exit /b 1)
    venv\Scripts\python.exe -m pip install -r requirements.txt
    if errorlevel 1 (echo [BLAD] Instalacja zaleznosci nie powiodla sie. & pause & exit /b 1)
)

start "" venv\Scripts\pythonw.exe desktop.py
endlocal
