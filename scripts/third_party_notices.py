"""Generuje THIRD_PARTY_NOTICES.txt (licencje zależności Pythona i npm) i przerywa przy GPL/AGPL.

    backend\\venv\\Scripts\\python.exe scripts\\third_party_notices.py

Wymaga: pip-licenses w backend\\venv, Node.js (npx license-checker). Kod wyjścia 1 = zakazana licencja.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "THIRD_PARTY_NOTICES.txt"
# Narzędzia budowania na GPL z wyjątkiem pozwalającym dystrybuować zbudowane programy (bootloader).
ALLOWED_GPL = {"pyinstaller", "pyinstaller-hooks-contrib"}
FORBIDDEN = re.compile(r"(?<!L)\bA?GPL|GNU (Affero )?General Public", re.I)

HEADER = """WCAG 2.1 AA Analyzer - informacje o licencjach komponentów zewnętrznych
=======================================================================

Aplikacja jest na licencji MIT (plik LICENSE). Zawiera lub wykorzystuje poniższe komponenty.

- Python (interpreter dołączony do pliku .exe) - Python Software Foundation License, https://docs.python.org/3/license.html
- Czcionki DejaVu (backend/app/fonts) - licencja Bitstream Vera / DejaVu (public domain dla zmian), https://dejavu-fonts.github.io/License.html
- Microsoft Edge WebView2 i Microsoft Edge - komponenty systemu Windows, nie są dołączone do aplikacji
- Node.js (node.exe w sterowniku Playwright) - licencja MIT, https://github.com/nodejs/node/blob/main/LICENSE
"""


def bundled_deps() -> list[dict]:
    """Komponenty dołączone jako pliki, których pip i npm nie widzą."""
    axe = ROOT / "backend" / "app" / "data" / "axe" / "LICENSE"
    import importlib.metadata
    import playwright
    driver = Path(playwright.__file__).parent / "driver" / "package"
    return [
        {"name": "axe-core", "version": "4.14.1", "license": "MPL-2.0",
         "url": "Kod źródłowy: https://github.com/dequelabs/axe-core/tree/v4.14.1 "
                "(plik axe.min.js i locales/pl.json dołączone bez zmian)",
         "text": axe.read_text(encoding="utf-8")},
        {"name": "Playwright (NOTICE sterownika)", "version": importlib.metadata.version("playwright"), "license": "Apache-2.0",
         "url": "https://github.com/microsoft/playwright",
         "text": "\n\n".join((driver / f).read_text(encoding="utf-8") for f in ("NOTICE", "ThirdPartyNotices.txt"))},
    ]



def python_deps() -> list[dict]:
    out = subprocess.run(
        [sys.executable, "-m", "piplicenses", "--from=mixed", "--format=json",
         "--with-urls", "--with-license-files"],
        check=True, capture_output=True, text=True, encoding="utf-8",
    ).stdout
    return [{"name": d["Name"], "version": d["Version"], "license": d["License"],
             "url": d.get("URL", ""), "text": "\n\n".join(d.get("LicenseTexts") or [])}
            for d in json.loads(out)]


def npm_deps() -> list[dict]:
    out = subprocess.run(
        "npx --yes license-checker --production --excludePrivatePackages --json",
        cwd=ROOT / "frontend", check=True, capture_output=True, text=True, encoding="utf-8", shell=True,
    ).stdout
    deps = []
    for key, d in json.loads(out).items():
        name, _, version = key.rpartition("@")
        lic = d.get("licenses", "")
        text = Path(d["licenseFile"]).read_text(encoding="utf-8", errors="replace") if d.get("licenseFile") else ""
        deps.append({"name": name, "version": version, "license": lic if isinstance(lic, str) else ", ".join(lic),
                     "url": d.get("repository", ""), "text": text})
    return deps


def forbidden(deps: list[dict]) -> list[str]:
    return [f"{d['name']} {d['version']}: {d['license'][:80]}" for d in deps
            if FORBIDDEN.search(d["license"]) and d["name"].lower() not in ALLOWED_GPL]


def main() -> int:
    sections = [("Komponenty dołączone jako pliki", bundled_deps()),
                ("Pakiety Python (backend)", python_deps()), ("Pakiety npm (interfejs)", npm_deps())]
    bad = [b for _, deps in sections for b in forbidden(deps)]
    if bad:
        print("Zakazane licencje (GPL/AGPL):\n  " + "\n  ".join(bad), file=sys.stderr)
        return 1
    parts = [HEADER]
    for title, deps in sections:
        parts.append(f"\n\n{title}\n{'=' * len(title)}\n")
        for d in sorted(deps, key=lambda d: d["name"].lower()):
            first_line = d["license"].strip().splitlines()[0] if d["license"].strip() else "UNKNOWN"
            parts.append(f"\n--- {d['name']} {d['version']} ({first_line[:100]})\n{d['url']}\n\n{d['text'].strip()}\n")
    OUT.write_text("".join(parts), encoding="utf-8", newline="\n")
    print(f"Zapisano {OUT} ({sum(len(d) for _, d in sections)} pakietów)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
