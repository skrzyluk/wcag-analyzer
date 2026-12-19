"""Crawler serwisu (W3) na sztucznej sesji przeglądarki: kolejność, limity, robots.txt, przerwanie, raport."""
import asyncio
import os

import openpyxl
from fastapi.testclient import TestClient

from app import main
from app.core import crawler
from app.core.browser_audit import PageAudit

SITE = "https://www.example.pl"


class FakeSession:
    def __init__(self, links=None, robots="", sitemap=None, fail=()):
        self.links, self.robots, self.sitemap, self.fail = links or {}, robots, sitemap, set(fail)
        self.visited, self.fetched = [], []
        self.engine = "Microsoft Edge 1 + axe-core 4.14.1"

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def fetch_text(self, url):
        self.fetched.append(url)
        if url.endswith("/robots.txt"):
            return self.robots
        return self.sitemap if url.endswith("/sitemap.xml") else None

    def visit(self, url):
        self.visited.append(url)
        if url in self.fail:
            raise RuntimeError("net::ERR_CONNECTION_RESET")
        return (PageAudit(engine=self.engine, html="<title>T</title>", issues=[]),
                [p if p.startswith("http") else SITE + p for p in self.links.get(url.removeprefix(SITE), [])], url)


def _crawl(session, **kw):
    pages = []
    scope = crawler.crawl(SITE + "/", lambda u, r: pages.append((u, r)), session=session,
                          sleep=lambda s: None, **kw)
    return scope, pages


def test_sitemap_first_then_bfs_same_host_only():
    sm = f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>{SITE}/z-mapy</loc></url></urlset>'
    s = FakeSession(sitemap=sm, links={"/": ["/a", "/a#kotwica", "/plik.pdf"], "/a": ["/b"]})
    s.links["/"].append("https://inny.pl/x")
    scope, _ = _crawl(s)
    assert s.fetched[:2] == [SITE + "/robots.txt", SITE + "/sitemap.xml"]
    assert s.visited == [SITE + "/", SITE + "/z-mapy", SITE + "/a", SITE + "/b"]
    assert scope.skipped == {SITE + "/plik.pdf": "plik, nie strona HTML"}
    assert "https://inny.pl/x" not in scope.found


def test_bare_host_and_www_are_same_site():
    s = FakeSession(links={"/": ["https://example.pl/kontakt"]})
    _crawl(s)
    assert s.visited == [SITE + "/", "https://example.pl/kontakt"]


def test_depth_and_page_limits(monkeypatch):
    chain = {f"/{i}" if i else "/": [f"/{i + 1}"] for i in range(10)}
    scope, _ = _crawl(FakeSession(links=chain))
    assert len(scope.scanned) == crawler.MAX_DEPTH + 1
    assert scope.skipped[SITE + f"/{crawler.MAX_DEPTH + 1}"].startswith("głębokość")

    monkeypatch.setattr(crawler, "MAX_PAGES", 3)
    scope, _ = _crawl(FakeSession(links={"/": [f"/{i}" for i in range(6)]}))
    assert len(scope.scanned) == 3 and list(scope.skipped.values()).count("limit 3 stron") == 4


def test_robots_respected_unless_owner_consent():
    robots = "User-agent: *\nDisallow: /admin\nCrawl-delay: 2\n"
    s = FakeSession(robots=robots, links={"/": ["/admin/x", "/ok"]})
    waits = []
    scope = crawler.crawl(SITE + "/", lambda u, r: None, session=s, sleep=waits.append, clock=lambda: 0.0)
    assert scope.skipped == {SITE + "/admin/x": "zabronione w robots.txt"} and SITE + "/ok" in s.visited
    assert waits == [2.0]  # Crawl-delay ważniejszy od domyślnej 1 s

    s = FakeSession(robots=robots, links={"/": ["/admin/x"]})
    scope, _ = _crawl(s, owner_consent=True)
    assert SITE + "/admin/x" in s.visited and scope.as_dict()["owner_consent"] is True


def test_cancel_keeps_done_pages_and_failed_page_reported():
    s = FakeSession(links={"/": ["/a", "/b", "/c"]}, fail={SITE + "/a"})
    scope, pages = _crawl(s, should_stop=lambda: len(s.visited) >= 2)
    assert s.visited == [SITE + "/", SITE + "/a"]
    assert isinstance(pages[1][1], RuntimeError)
    assert scope.cancelled and scope.skipped[SITE + "/b"] == "audyt przerwany"


def test_sitemap_index_and_bad_xml():
    assert crawler.sitemap_locs("<nie xml") == ([], [])
    idx = '<sitemapindex><sitemap><loc>https://a.pl/s1.xml</loc></sitemap></sitemapindex>'
    assert crawler.sitemap_locs(idx) == ([], ["https://a.pl/s1.xml"])


def test_audit_site_writes_scope_and_frees_html(tmp_path, monkeypatch):
    s = FakeSession(links={"/": ["/a", "/plik.pdf"]}, fail={SITE + "/a"})
    monkeypatch.setattr(crawler, "BrowserSession", lambda: s)
    monkeypatch.setattr(main, "_desktop_dir", lambda: tmp_path)
    main._preloaded_analyses.clear()
    main._audit_state.update(running=True, output_dir=None, error=None, cancel=False)
    asyncio.run(main._audit_site(SITE + "/", owner_consent=False))

    assert main._audit_state["error"] is None
    assert not any("parsed_html" in main._store[a] for a in main._preloaded_analyses)
    wb = openpyxl.load_workbook(os.path.join(main._audit_state["output_dir"], main.SUMMARY_XLSX))
    summary = {r[0]: r[1] for r in wb["Podsumowanie"].iter_rows(values_only=True) if r[0]}
    assert summary["Zakres"].startswith(f"Zbadano 2 z 3 adresów serwisu znalezionych od {SITE}/")
    assert summary["Nie zbadano 1"].startswith(SITE + "/a — Nie zbadano: net::")
    assert [r[:2] for r in wb["Pominięte adresy"].iter_rows(min_row=3, values_only=True)] == \
        [(SITE + "/plik.pdf", "plik, nie strona HTML")]


def test_site_and_cancel_endpoints_validate():
    main.app.state.api_token = "t"
    h = {"X-App-Token": "t"}
    with TestClient(main.app, base_url="http://127.0.0.1") as c:
        r = c.post("/api/audit-site", json={"url": "ftp://a.pl"}, headers=h)
        assert r.status_code == 400 and "adres startowy" in r.json()["detail"]
        r = c.post("/api/audit-site", json={"url": "http://10.1.2.3/"}, headers=h)
        assert r.status_code == 400 and "prywatny" in r.json()["detail"]
        main._audit_state["running"] = False
        assert c.post("/api/audit-cancel", headers=h).status_code == 409
