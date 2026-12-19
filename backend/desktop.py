"""
desktop.py - WCAG 2.1 AA Analyzer jako aplikacja desktopowa (okno pywebview).

Uruchamia backend FastAPI w watku na wolnym porcie 127.0.0.1, serwuje zbudowany
frontend (frontend/dist) z tego samego adresu i otwiera natywne okno Windows.

    python desktop.py          # tryb dev (wymaga: cd frontend && npm run build)
    WCAG-Analyzer.exe          # po zbudowaniu build_exe.ps1
"""
import json
import os
import secrets
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn
import webview
from fastapi.staticfiles import StaticFiles

from app.main import app

# PyInstaller rozpakowuje dane do sys._MEIPASS; w dev bierzemy frontend/dist z repo
if hasattr(sys, "_MEIPASS"):
    DIST = Path(sys._MEIPASS) / "frontend_dist"
else:
    DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

# localStorage nie przetrwa restartu (losowy port = inne origin), wiec motyw trzymamy w pliku
THEME_FILE = Path(os.environ.get("APPDATA") or Path.home()) / "WCAG-Analyzer" / "theme.txt"

# --smoke (CI): uruchom serwer, odpytaj /api/health, zbadaj mini-MHTML w Edge i zakoncz bez okna; kod 0 = dziala
SMOKE = "--smoke" in sys.argv


class Api:
    """Metody dostepne w JS jako window.pywebview.api.*"""

    def get_token(self):
        return app.state.api_token

    def choose_folder(self):
        result = webview.windows[0].create_file_dialog(webview.FOLDER_DIALOG)
        return result[0] if result else None

    def open_folder(self, path):
        # tylko istniejacy katalog — os.startfile na pliku uruchomilby go
        if path and os.path.isdir(path):
            os.startfile(path)

    def theme(self, value=None):
        """Zapisz motyw ('light'/'dark', gdy podany) i zwroc zapisany albo None."""
        if value in ("light", "dark"):
            THEME_FILE.parent.mkdir(parents=True, exist_ok=True)
            THEME_FILE.write_text(value, encoding="utf-8")
        try:
            return THEME_FILE.read_text(encoding="utf-8").strip() or None
        except OSError:
            return None


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> None:
    if not (DIST / "index.html").exists():
        sys.exit(f"Brak zbudowanego frontendu: {DIST}. Uruchom: cd frontend && npm run build")
    app.state.api_token = secrets.token_urlsafe(32)  # nowy przy kazdym starcie, zna go tylko okno
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            sys.exit("Nie udalo sie uruchomic serwera analizy.")
        time.sleep(0.05)

    if SMOKE:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/health",
                                     headers={"X-App-Token": app.state.api_token})
        with urllib.request.urlopen(req, timeout=10) as r:
            ok = r.status == 200 and json.load(r).get("status") == "ok"
        # silnik z paczki: sterownik Playwright + axe na systemowym Edge (bez sieci)
        from app.core.browser_audit import MHTML_BASE, audit_mhtml
        from app.core.mhtml_parser import MHTMLParser
        mhtml = ('MIME-Version: 1.0\r\nContent-Type: multipart/related; boundary="b"\r\n\r\n--b\r\n'
                 f'Content-Type: text/html\r\nContent-Location: {MHTML_BASE}\r\n\r\n'
                 '<html><body><img src="a.png"></body></html>\r\n--b--\r\n').encode()
        engine = audit_mhtml(MHTMLParser().parse(mhtml)).engine
        server.should_exit = True
        if not ok:
            sys.exit("Smoke: /api/health zwrocil blad")
        sys.exit(0 if "axe-core" in engine else f"Smoke: silnik przegladarki nie dziala ({engine})")

    webview.create_window("WCAG 2.1 AA Analyzer", f"http://127.0.0.1:{port}/",
                          js_api=Api(), width=1280, height=860, min_size=(900, 600),
                          text_select=True)  # zaznaczanie i kopiowanie tekstu (Ctrl+C)
    webview.start()
    server.should_exit = True


if __name__ == "__main__":
    try:
        main()
    except BaseException as exc:
        # pythonw / .exe nie maja konsoli — bez tego blad startu znika bez sladu
        # w --smoke bez okna dialogowego: zablokowaloby CI; wystarczy kod wyjscia
        if not SMOKE and (not isinstance(exc, SystemExit) or exc.code):
            import ctypes
            import traceback
            msg = str(exc.code) if isinstance(exc, SystemExit) else traceback.format_exc()
            ctypes.windll.user32.MessageBoxW(None, msg, "WCAG Analyzer - błąd uruchomienia", 0x10)
        raise
