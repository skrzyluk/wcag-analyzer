"""
browser_audit.py - audyt wyrenderowanej strony: Playwright + systemowy Microsoft Edge + axe-core.

Kolejność dla każdej strony: page.content() (migawka DOM) → axe przez evaluate → reguły własne
(WCAGValidator) na migawce → deduplikacja. Gdy Edge nie wystartuje, MHTML jest badany samymi
regułami własnymi, a silnik zapisany w raporcie mówi to wprost. Adres URL bez przeglądarki = „nie zbadano”.

Izolacja: efemeryczny kontekst (bez launch_persistent_context), bez file://, pobrania i service
workery wyłączone, WebSockety zamykane. MHTML: offline, zasoby tylko z mapy Content-Location/cid:.
JavaScript musi być włączony — axe.run przy wyłączonym JS nie kończy się (spike #13).
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from app import __version__
from app.core.wcag_validator import Issue, WCAGValidator

AXE_DIR = Path(__file__).resolve().parents[1] / "data" / "axe"
AXE_VERSION = "4.14.1"
AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]
MANUAL_PREFIX = "Do ręcznej weryfikacji"
ENGINE_OWN = "Reguły własne (statyczna analiza HTML)"
MHTML_BASE = "https://mhtml.invalid/"
TIMEOUT_MS = 30_000

# Reguły axe 4.14.1 bez tłumaczenia w pl.json (spike #13, pytanie 6)
PL_FALLBACK = {
    "aria-tab-name": {
        "description": "Każdy element z rolą tab ma dostępną nazwę.",
        "help": "Elementy ARIA tab muszą mieć dostępną nazwę.",
    },
    "summary-name": {
        "description": "Każdy element summary ma rozpoznawalny tekst.",
        "help": "Elementy summary muszą mieć rozpoznawalny tekst.",
    },
}

# impact axe → ważność w raporcie
_SEVERITY = {"critical": "critical", "serious": "major", "moderate": "minor", "minor": "minor"}
_SC_TAG = re.compile(r"^wcag(\d)(\d)(\d+)$")


class EngineUnavailable(RuntimeError):
    """Przeglądarka nie wystartowała (brak Edge, błąd uruchomienia)."""


@dataclass
class PageAudit:
    engine: str
    html: str
    issues: list[Issue]
    missing_resources: int = 0
    not_applicable: list[str] = field(default_factory=list)  # kryteria, dla których axe nie znalazł elementów


# ---------------------------------------------------------------------------
# axe: skrypt i polskie komunikaty
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def axe_source() -> str:
    return (AXE_DIR / "axe.min.js").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def axe_locale() -> dict:
    pl = json.loads((AXE_DIR / "pl.json").read_text(encoding="utf-8"))
    pl["rules"] = {**PL_FALLBACK, **pl["rules"]}
    return pl


def browser_enabled() -> bool:
    """WCAG_BROWSER=0 wyłącza przeglądarkę (testy, komputery bez Edge)."""
    return os.environ.get("WCAG_BROWSER", "1") != "0"


# ---------------------------------------------------------------------------
# Edge
# ---------------------------------------------------------------------------

def find_edge() -> str | None:
    """Najnowszy msedge.exe z Edge\\Application lub EdgeCore (channel="msedge" nie widzi EdgeCore)."""
    roots = [Path(os.environ.get(v, "")) / "Microsoft" for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    found = []
    for root in roots:
        for sub in ("Edge/Application", "EdgeCore"):
            found += list((root / sub).glob("*/msedge.exe")) + list((root / sub).glob("msedge.exe"))

    def ver(p: Path):
        try:
            return tuple(int(x) for x in p.parent.name.split("."))
        except ValueError:
            return (0,)
    return str(max(found, key=ver)) if found else None


def _launch(p):
    from playwright.sync_api import Error as PWError
    try:
        return p.chromium.launch(channel="msedge", headless=True, timeout=TIMEOUT_MS)
    except PWError as exc:
        exe = find_edge()
        if not exe:
            raise EngineUnavailable(f"Nie znaleziono przeglądarki Microsoft Edge ({str(exc).splitlines()[0][:120]})")
        try:
            return p.chromium.launch(executable_path=exe, headless=True, timeout=TIMEOUT_MS)
        except PWError as exc2:
            raise EngineUnavailable(f"Nie udało się uruchomić Microsoft Edge ({str(exc2).splitlines()[0][:120]})")


# ---------------------------------------------------------------------------
# Blokady sieci (audyt URL)
# ---------------------------------------------------------------------------

def blocked_reason(url: str, _cache: dict | None = None) -> str | None:
    """Powód blokady adresu albo None. Loopback (w tym port API), sieci prywatne i lokalne są zablokowane."""
    u = urlparse(url)
    if u.scheme in ("data", "blob", "about"):
        return None
    if u.scheme not in ("http", "https"):
        return f"niedozwolony schemat „{u.scheme}”"
    host = u.hostname or ""
    if not host:
        return "brak nazwy hosta"
    cache = _cache if _cache is not None else {}
    if host not in cache:
        try:
            ips = {ai[4][0] for ai in socket.getaddrinfo(host, None)}
        except OSError:
            cache[host] = "nie można ustalić adresu hosta"
        else:
            bad = [ip for ip in ips if not ipaddress.ip_address(ip.split("%")[0]).is_global]
            cache[host] = f"adres lokalny lub prywatny ({bad[0]})" if bad else None
    return cache[host]


# ---------------------------------------------------------------------------
# axe → Issue, deduplikacja
# ---------------------------------------------------------------------------

def _criterion(tags: list[str]) -> str | None:
    from app.data.wcag_descriptions import WCAG_CRITERIA
    for t in tags:
        m = _SC_TAG.match(t)
        if m and (cid := ".".join(m.groups())) in WCAG_CRITERIA:
            return cid
    return None


def normalize_element(html: str) -> str:
    """Klucz elementu: znacznik otwierający, małe litery, jednolite spacje i cudzysłowy."""
    m = re.match(r"\s*(<[^>]*>)", html or "")
    tag = (m.group(1) if m else html or "").lower().replace("'", '"').replace('=""', "")
    return re.sub(r"\s*/?>$", ">", re.sub(r"\s+", " ", tag).strip())  # <img/> z BeautifulSoup = <img> z axe


def axe_to_issues(result: dict) -> list[Issue]:
    from app.data.wcag_descriptions import WCAG_CRITERIA
    issues = []
    for kind in ("violations", "incomplete"):
        for rule in result.get(kind, []):
            cid = _criterion(rule.get("tags", []))
            if not cid or not rule.get("nodes"):
                continue
            manual = kind == "incomplete"
            help_ = rule.get("help", "")
            issues.append(Issue(
                id="",
                wcag_criterion=f"{cid} {WCAG_CRITERIA[cid]['name']}",
                severity="warning" if manual else _SEVERITY.get(rule.get("impact") or "", "minor"),
                description=(f"{MANUAL_PREFIX}: {help_}" if manual else help_) + f" {rule.get('description', '')}".rstrip(),
                recommendation=f"{rule.get('description', '')} Szczegóły reguły (axe-core): {rule.get('helpUrl', '')}".strip(),
                affected_elements=[{
                    "tag": (re.match(r"\s*<([a-zA-Z0-9-]+)", n.get("html", "")) or [None, ""])[1].lower(),
                    "html_snippet": n.get("html", ""),
                    "html_after": "",
                    "selector": " > ".join(str(t) for t in n.get("target", [])),
                } for n in rule["nodes"]],
                rule_id=f"axe:{rule['id']}",
            ))
    return issues


def merge_issues(own: list[Issue], axe_result: dict | None) -> list[Issue]:
    """
    Reguły własne + axe bez duplikatów: element axe znany już z reguły własnej dla tego samego
    kryterium jest pomijany. Własny kontrast (1.4.3) znika tylko, gdy axe zbadał kontrast.
    """
    if axe_result is None:
        return own
    ran = {r["id"] for k in ("violations", "passes", "incomplete") for r in axe_result.get(k, [])}
    if "color-contrast" in ran:
        own = [i for i in own if i.rule_id != "1_4_3_contrast"]
    seen = {(i.wcag_criterion.split(" ")[0], normalize_element(el.get("html_snippet", "")))
            for i in own for el in i.affected_elements}
    merged = list(own)
    for issue in axe_to_issues(axe_result):
        cid = issue.wcag_criterion.split(" ")[0]
        issue.affected_elements = [el for el in issue.affected_elements
                                   if (cid, normalize_element(el["html_snippet"])) not in seen]
        if issue.affected_elements:
            merged.append(issue)
    for n, issue in enumerate(merged, start=1):
        issue.id = f"i{n}"
    return merged


def not_applicable(result: dict) -> list[str]:
    """Kryteria, których wszystkie reguły axe były „inapplicable” (brak elementów na stronie)."""
    status: dict[str, set] = {}
    for kind in ("violations", "passes", "incomplete", "inapplicable"):
        for rule in result.get(kind, []):
            if cid := _criterion(rule.get("tags", [])):
                status.setdefault(cid, set()).add(kind)
    return sorted(c for c, kinds in status.items() if kinds == {"inapplicable"})


# ---------------------------------------------------------------------------
# Przeglądarka
# ---------------------------------------------------------------------------

def _resource_map(parsed) -> dict[str, tuple[bytes, str]]:
    m = {}
    for r in parsed.resources:
        if r.location:
            m[r.location] = (r.content, r.content_type)
        if r.content_id:
            m["cid:" + r.content_id.strip("<>")] = (r.content, r.content_type)
    return m


def _open_page(browser, url: str, route_handler, offline: bool, user_agent: str | None = None):
    """Otwiera stronę w nowym kontekście, zwraca (migawka DOM, wynik axe, linki, końcowy adres)."""
    from playwright.sync_api import Error as PWError

    ctx = browser.new_context(offline=offline, accept_downloads=False, service_workers="block", user_agent=user_agent)
    try:
        ctx.route_web_socket("**/*", lambda ws: ws.close())
        ctx.route("**/*", route_handler)
        page = ctx.new_page()
        page.set_default_timeout(TIMEOUT_MS)
        try:
            resp = page.goto(url, wait_until="load")
            ctype = resp.headers.get("content-type", "") if resp else ""
            if ctype and "html" not in ctype:
                raise RuntimeError(f"to nie strona HTML ({ctype.split(';')[0]})")
            html = page.content()  # migawka przed wstrzyknięciem axe
            links = page.eval_on_selector_all("a[href], area[href]", "els => els.map(e => e.href)")
            page.evaluate(axe_source())
            page.evaluate("loc => axe.configure({locale: loc})", axe_locale())
            result = page.evaluate(
                """([tags, ms]) => Promise.race([
                    axe.run(document, {runOnly: {type: 'tag', values: tags}, resultTypes: ['violations', 'incomplete']}),
                    new Promise((_, rej) => setTimeout(() => rej(new Error('axe: przekroczono czas')), ms))])""",
                [AXE_TAGS, TIMEOUT_MS * 2])
            return html, result, links, page.url
        except PWError as exc:
            raise RuntimeError(str(exc).splitlines()[0][:200]) from None
    finally:
        try:
            ctx.close()
        except PWError:
            pass  # sterownik zabity przez „Przerwij i zapisz”


def _engine(browser) -> str:
    return f"Microsoft Edge {browser.version} + axe-core {AXE_VERSION}"


def audit_mhtml(parsed) -> PageAudit:
    """Audyt strony z MHTML. Bez przeglądarki: same reguły własne na zapisanym HTML."""
    url = parsed.url if (parsed.url or "").startswith(("http://", "https://")) else MHTML_BASE
    axe_result, engine, missing = None, ENGINE_OWN, 0
    html = parsed.html_content
    if browser_enabled():
        from playwright.sync_api import sync_playwright

        res = _resource_map(parsed)
        stats = {"missing": 0}

        def handle(route):
            req = route.request.url
            if req == url:
                return route.fulfill(body=parsed.html_content, content_type="text/html; charset=utf-8")
            if req in res:
                body, ctype = res[req]
                return route.fulfill(body=body, content_type=ctype or "application/octet-stream")
            if not req.startswith("data:"):
                stats["missing"] += 1
            return route.abort()

        try:
            with sync_playwright() as p:
                browser = _launch(p)
                try:
                    html, axe_result, _, _ = _open_page(browser, url, handle, offline=True)
                    engine = _engine(browser)
                finally:
                    browser.close()
            missing = stats["missing"]
        except EngineUnavailable as exc:
            engine = f"{ENGINE_OWN} — przeglądarka niedostępna: {exc}"
    own = WCAGValidator().validate(BeautifulSoup(html, "lxml"), url=parsed.url)
    return PageAudit(engine=engine, html=html, issues=merge_issues(own, axe_result), missing_resources=missing,
                     not_applicable=not_applicable(axe_result) if axe_result else [])


TOOL_UA = f"WCAG-Analyzer/{__version__} (+https://github.com/skrzyluk/wcag-analyzer)"


class BrowserSession:
    """Jeden Edge na cały audyt adresów (W2) lub crawl (W3). Tylko w jednym wątku (sync API)."""

    def __enter__(self) -> "BrowserSession":
        if not browser_enabled():
            raise EngineUnavailable("przeglądarka wyłączona (WCAG_BROWSER=0)")
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        try:
            self.browser = _launch(self._pw)
        except Exception:
            self._pw.stop()
            raise
        self.engine = _engine(self.browser)
        self.user_agent = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                           f"Edg/{self.browser.version} {TOOL_UA}")
        self._request = self._pw.request.new_context(user_agent=self.user_agent, timeout=TIMEOUT_MS)
        self._dns: dict = {}
        return self

    def __exit__(self, *exc) -> None:
        for close in (self._request.dispose, self.browser.close, self._pw.stop):
            try:
                close()
            except Exception:
                pass  # po „Przerwij i zapisz” sterownik już nie żyje

    def _route(self, route):
        # shortcut: DNS sprawdzany przed przeglądarką (TOCTOU przy DNS rebinding) — wystarcza dla narzędzia audytora
        if blocked_reason(route.request.url, self._dns):
            return route.abort("blockedbyclient")
        return route.continue_()

    def fetch_text(self, url: str) -> str | None:
        """GET pliku tekstowego (robots.txt, sitemap.xml); None przy błędzie lub blokadzie."""
        from playwright.sync_api import Error as PWError
        if blocked_reason(url, self._dns):
            return None
        try:
            # shortcut: przekierowania (do 5) nie są sprawdzane blokadą adresów — dotyczy tylko robots/sitemap
            r = self._request.get(url, max_redirects=5)
            return r.text() if r.ok else None
        except PWError:
            return None

    def visit(self, url: str) -> tuple[PageAudit, list[str], str]:
        """Audyt strony: (wynik, linki ze strony, końcowy adres po przekierowaniach)."""
        if reason := blocked_reason(url, self._dns):
            raise ValueError(f"Adres zablokowany: {reason}")
        html, axe_result, links, final = _open_page(self.browser, url, self._route, offline=False,
                                                    user_agent=self.user_agent)
        own = WCAGValidator().validate(BeautifulSoup(html, "lxml"), url=final)
        audit = PageAudit(engine=self.engine, html=html, issues=merge_issues(own, axe_result),
                          not_applicable=not_applicable(axe_result))
        return audit, links, final


def audit_url(url: str) -> PageAudit:
    """Audyt strony pod adresem URL. Wymaga przeglądarki; błąd = strona „nie zbadano”."""
    if reason := blocked_reason(url):
        raise ValueError(f"Adres zablokowany: {reason}")
    with BrowserSession() as session:
        return session.visit(url)[0]


def kill_browser_processes() -> int:
    """
    „Przerwij i zapisz”: zabija drzewa procesów sterownika Playwright (node.exe → msedge) uruchomionych
    przez ten proces. Trwająca strona kończy się błędem i trafia do raportu jako „nie zbadano”.
    """
    import subprocess
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    query = f"(Get-CimInstance Win32_Process -Filter \"ParentProcessId={os.getpid()} AND Name='node.exe'\").ProcessId"
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", query], capture_output=True, text=True,
                             timeout=30, creationflags=no_window).stdout
    except (OSError, subprocess.TimeoutExpired):
        return 0
    pids = [pid for pid in out.split() if pid.isdigit()]
    for pid in pids:
        subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True, creationflags=no_window)
    return len(pids)
