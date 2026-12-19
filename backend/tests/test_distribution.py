"""US-006: blokada licencji GPL/AGPL w notkach i brak telemetrii."""
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("notices", ROOT / "scripts" / "third_party_notices.py")
notices = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notices)


def _dep(name, lic):
    return {"name": name, "version": "1", "license": lic}


def test_gpl_and_agpl_are_forbidden():
    bad = notices.forbidden([_dep("a", "GPL-3.0"), _dep("b", "GNU Affero General Public License v3"),
                             _dep("c", "AGPL-3.0-only")])
    assert len(bad) == 3


def test_permissive_lgpl_and_pyinstaller_pass():
    assert notices.forbidden([_dep("x", "MIT"), _dep("y", "LGPL-2.1"), _dep("z", "BSD-3-Clause"),
                              _dep("PyInstaller", "GNU General Public License v2 (GPLv2)")]) == []


UPDATE_URL = "https://api.github.com/repos/skrzyluk/wcag-analyzer/releases/latest"


def test_no_outbound_network_code():
    # Aplikacja działa offline: żadnego klienta HTTP w kodzie aplikacji i żadnego eksportera telemetrii.
    py = re.compile(r"^\s*(import|from)\s+(requests|httpx|aiohttp|urllib\.request|http\.client)\b", re.M)
    for f in (ROOT / "backend" / "app").rglob("*.py"):
        assert not py.search(f.read_text(encoding="utf-8")), f
    # desktop.py łączy się tylko z własnym serwerem (--smoke)
    urls = re.findall(r"https?://[^\s\"']+", (ROOT / "backend" / "desktop.py").read_text(encoding="utf-8"))
    assert urls and all(u.startswith("http://127.0.0.1:") for u in urls), urls
    js = re.compile(r"sendBeacon|fetch\(\s*['\"`]https?:|new WebSocket|XMLHttpRequest", re.I)
    external = re.compile(r"https://api\.[a-z0-9.-]+[^\s'\"`]*")
    for f in (ROOT / "frontend" / "src").rglob("*"):
        if f.suffix in (".js", ".vue"):
            text = f.read_text(encoding="utf-8")
            assert not js.search(text), f
            # jedyny adres API w internecie: ręczne „Sprawdź aktualizacje” (G3)
            for url in external.findall(text):
                assert f.name == "UpdateCheck.vue" and url == UPDATE_URL, (f, url)
    assert importlib.util.find_spec("opentelemetry.sdk") is None  # samo API FastAPI = no-op
