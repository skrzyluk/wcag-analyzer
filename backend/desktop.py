"""
desktop.py - WCAG 2.1 AA Analyzer jako aplikacja desktopowa (okno pywebview).

Uruchamia backend FastAPI w watku na wolnym porcie 127.0.0.1, serwuje zbudowany
frontend (frontend/dist) z tego samego adresu i otwiera natywne okno Windows.

    python desktop.py          # tryb dev (wymaga: cd frontend && npm run build)
    WCAG-Analyzer.exe          # po zbudowaniu build_exe.ps1
"""
import os
import socket
import sys
import threading
import time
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


class Api:
    """Metody dostepne w JS jako window.pywebview.api.*"""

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
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            sys.exit("Nie udalo sie uruchomic serwera analizy.")
        time.sleep(0.05)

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
        if not isinstance(exc, SystemExit) or exc.code:
            import ctypes
            import traceback
            msg = str(exc.code) if isinstance(exc, SystemExit) else traceback.format_exc()
            ctypes.windll.user32.MessageBoxW(None, msg, "WCAG Analyzer - błąd uruchomienia", 0x10)
        raise
