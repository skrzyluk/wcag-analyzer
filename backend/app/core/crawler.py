"""
crawler.py - audyt całego serwisu (W3): najpierw sitemap.xml, potem BFS linków na tym samym hoście.

Grzecznie wobec cudzego serwera: strony po kolei, co najmniej 1 s odstępu (lub Crawl-delay z robots.txt),
tylko GET przez linki (formularze nie są wysyłane), robots.txt respektowany, chyba że audytor
zaznaczył „Mam zgodę właściciela” — wtedy raport to odnotowuje.
"""

from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass, field
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

from app.core.browser_audit import BrowserSession

UA_TOKEN = "WCAG-Analyzer"
MAX_PAGES = 100
MAX_DEPTH = 3
DELAY_S = 1.0
MAX_SITEMAPS = 10
SKIP_EXT = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".zip", ".rar", ".7z",
            ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".mp3", ".mp4", ".avi", ".mov", ".xml", ".rss", ".exe")


@dataclass
class CrawlScope:
    start: str
    owner_consent: bool
    found: list[str] = field(default_factory=list)          # adresy serwisu w kolejności odkrycia
    scanned: list[str] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)   # adres → powód
    cancelled: bool = False

    def as_dict(self) -> dict:
        return {"start": self.start, "owner_consent": self.owner_consent, "found": len(self.found),
                "scanned": len(self.scanned), "skipped": list(self.skipped.items()), "cancelled": self.cancelled,
                "limits": f"{MAX_PAGES} stron, głębokość {MAX_DEPTH}, 1 żądanie na {DELAY_S:g} s"}


def _site(hostname: str | None) -> str:
    """example.pl i www.example.pl to ten sam serwis (start często przekierowuje na www)."""
    return (hostname or "").removeprefix("www.")


def clean_url(url: str) -> str | None:
    url = urldefrag(url.strip())[0]
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return None
    return url if u.path else url + "/"


def sitemap_locs(xml_text: str | None) -> tuple[list[str], list[str]]:
    """(adresy stron, adresy zagnieżdżonych map) z sitemap.xml; błędny XML = puste listy."""
    if not xml_text:
        return [], []
    try:
        root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    except ET.ParseError:
        return [], []
    locs = [e.text.strip() for e in root.iter() if e.tag.endswith("loc") and e.text]
    return ([], locs) if root.tag.endswith("sitemapindex") else (locs, [])


def crawl(start: str, on_page, *, owner_consent: bool = False, should_stop=lambda: False,
          session=None, sleep=time.sleep, clock=time.monotonic) -> CrawlScope:
    """
    on_page(adres, PageAudit | Exception) — wołane po każdej odwiedzonej stronie.
    session: BrowserSession lub zamiennik w testach (fetch_text, visit, engine).
    """
    scope = CrawlScope(start=start, owner_consent=owner_consent)
    with (session or BrowserSession()) as s:
        origin = "{0.scheme}://{0.netloc}".format(urlparse(start))
        robots = RobotFileParser()
        robots.parse((s.fetch_text(origin + "/robots.txt") or "").splitlines())
        delay = max(DELAY_S, float(robots.crawl_delay(UA_TOKEN) or 0))
        host = _site(urlparse(start).hostname)
        queue: deque[tuple[str, int]] = deque()
        seen: set[str] = set()

        def add(url: str, depth: int) -> None:
            url = clean_url(urljoin(start, url))
            if not url or url in seen or _site(urlparse(url).hostname) != host:
                return
            seen.add(url)
            scope.found.append(url)
            if url.lower().split("?")[0].endswith(SKIP_EXT):
                scope.skipped[url] = "plik, nie strona HTML"
            elif depth > MAX_DEPTH:
                scope.skipped[url] = f"głębokość większa niż {MAX_DEPTH}"
            elif not owner_consent and not robots.can_fetch(UA_TOKEN, url):
                scope.skipped[url] = "zabronione w robots.txt"
            else:
                queue.append((url, depth))

        add(start, 0)
        maps, pages = [origin + "/sitemap.xml", *(robots.site_maps() or [])], []
        for sm in list(dict.fromkeys(maps))[:MAX_SITEMAPS]:
            locs, nested = sitemap_locs(s.fetch_text(sm))
            pages += locs
            for n in nested[:MAX_SITEMAPS]:
                pages += sitemap_locs(s.fetch_text(n))[0]
        for url in pages:
            add(url, 1)

        last = None
        while queue:
            url, depth = queue.popleft()
            if should_stop():
                scope.cancelled = True
                scope.skipped[url] = "audyt przerwany"
                continue
            if len(scope.scanned) >= MAX_PAGES:
                scope.skipped[url] = f"limit {MAX_PAGES} stron"
                continue
            if last is not None and (wait := delay - (clock() - last)) > 0:
                sleep(wait)
            last = clock()
            scope.scanned.append(url)
            try:
                audit, links, _ = s.visit(url)
            except Exception as exc:  # strona „nie zbadano”, crawl idzie dalej
                on_page(url, exc)
                continue
            on_page(url, audit)
            for link in links:
                add(link, depth + 1)
    return scope
