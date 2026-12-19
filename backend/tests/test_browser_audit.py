"""Silnik przeglądarki (W2): axe → Issue, deduplikacja, polskie komunikaty, blokady sieci, audyt w Edge."""
import re

import pytest
from fastapi.testclient import TestClient

from app.core import browser_audit as ba
from app.core.mhtml_parser import MHTMLParser
from app.core.wcag_validator import Issue
from app.main import app
from tests.test_mhtml_parser import _make_mhtml, _make_mhtml_with_css


def _own(criterion: str, html: str, rule_id: str = "1_1_1_alt_text") -> Issue:
    return Issue(id="", wcag_criterion=criterion, severity="major", description="d", recommendation="r",
                 affected_elements=[{"tag": "img", "html_snippet": html, "html_after": ""}], rule_id=rule_id)


def _rule(rid: str, tags: list[str], nodes: list[str], impact: str = "serious") -> dict:
    return {"id": rid, "impact": impact, "tags": tags, "help": f"pomoc {rid}", "description": "opis",
            "helpUrl": "https://dequeuniversity.com/x", "nodes": [{"html": h, "target": ["#t"]} for h in nodes]}


# ── deduplikacja ─────────────────────────────────────────────────────────────

def test_same_element_with_different_spacing_and_quotes_is_merged():
    own = [_own("1.1.1 Treść nietekstowa", "<img src='a.png'  class=\"x\"/>")]
    axe = {"violations": [_rule("image-alt", ["wcag2a", "wcag111"], ['<IMG src="a.png" class="x">'])]}
    assert [i.rule_id for i in ba.merge_issues(own, axe)] == ["1_1_1_alt_text"]


def test_different_elements_are_not_merged():
    own = [_own("1.1.1 Treść nietekstowa", '<img src="a.png">')]
    axe = {"violations": [_rule("image-alt", ["wcag2a", "wcag111"], ['<img src="b.png">', '<img src="a.png">'])]}
    merged = ba.merge_issues(own, axe)
    assert [i.rule_id for i in merged] == ["1_1_1_alt_text", "axe:image-alt"]
    assert [e["html_snippet"] for e in merged[1].affected_elements] == ['<img src="b.png">']


def test_same_element_under_other_criterion_is_kept():
    own = [_own("1.1.1 Treść nietekstowa", '<img src="a.png">')]
    axe = {"violations": [_rule("aria-x", ["wcag2a", "wcag412"], ['<img src="a.png">'])]}
    assert len(ba.merge_issues(own, axe)) == 2


def test_own_contrast_dropped_only_when_axe_checked_contrast():
    own = [_own("1.4.3 Kontrast (minimum)", "<p>", rule_id="1_4_3_contrast")]
    assert ba.merge_issues(own, {"passes": [{"id": "image-alt", "tags": []}]}) == own
    assert ba.merge_issues(own, {"passes": [{"id": "color-contrast", "tags": []}]}) == []
    assert ba.merge_issues(own, None) == own


def test_ids_renumbered_after_merge():
    own = [_own("1.1.1 Treść nietekstowa", '<img src="a.png">')]
    axe = {"violations": [_rule("image-alt", ["wcag2a", "wcag111"], ['<img src="b.png">'])]}
    assert [i.id for i in ba.merge_issues(own, axe)] == ["i1", "i2"]


# ── mapowanie axe → Issue ────────────────────────────────────────────────────

def test_axe_mapping_severity_criterion_and_manual_check():
    res = {"violations": [_rule("color-contrast", ["wcag2aa", "wcag143"], ['<p class="a">'], "serious")],
           "incomplete": [_rule("color-contrast", ["wcag2aa", "wcag143"], ["<span>"], "serious")]}
    v, inc = ba.axe_to_issues(res)
    assert v.wcag_criterion.startswith("1.4.3 ") and v.severity == "major" and v.rule_id == "axe:color-contrast"
    assert v.affected_elements[0]["selector"] == "#t" and v.affected_elements[0]["tag"] == "p"
    assert inc.severity == "warning" and inc.description.startswith("Do ręcznej weryfikacji:")


def test_rule_without_wcag21_criterion_is_skipped():
    assert ba.axe_to_issues({"violations": [_rule("x", ["wcag2a", "wcag999"], ["<p>"])]}) == []


def test_not_applicable_only_when_every_rule_inapplicable():
    res = {"inapplicable": [{"id": "video-caption", "tags": ["wcag122"]}, {"id": "a", "tags": ["wcag111"]}],
           "passes": [{"id": "b", "tags": ["wcag111"]}]}
    assert ba.not_applicable(res) == ["1.2.2"]


# ── polskie komunikaty ───────────────────────────────────────────────────────

def test_every_axe_rule_has_polish_help():
    src = ba.axe_source()
    rules = set(re.findall(r'\{id:"([a-z0-9-]+)",(?:impact|selector|matches|excludeHidden|enabled|pageLevel|'
                           r'reviewOnFail|tags|actIds|metadata|all|any|none)', src))
    assert len(rules) > 90  # regex nadal trafia w reguły axe
    loc = ba.axe_locale()["rules"]
    assert rules <= set(loc), sorted(rules - set(loc))
    english = re.compile(r"\b(must|should|ensures?|have|has)\b", re.I)  # „Element” jest też polskim słowem
    assert not [r for r in rules if english.search(loc[r]["help"])]


# ── blokady sieci ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("url", ["http://127.0.0.1:8000/api/health", "http://localhost/", "http://10.0.0.5/",
                                 "http://192.168.1.1/", "http://169.254.169.254/latest", "http://[::1]/",
                                 "file:///C:/Windows/win.ini", "ftp://example.com/", "http:///x"])
def test_local_and_non_http_addresses_blocked(url):
    assert ba.blocked_reason(url)


def test_public_address_allowed(monkeypatch):
    monkeypatch.setattr(ba.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("93.184.215.14", 0))])
    assert ba.blocked_reason("https://example.com/") is None
    assert ba.blocked_reason("data:text/plain,x") is None


def test_audit_url_endpoint_rejects_bad_input():
    with TestClient(app, base_url="http://127.0.0.1") as c:
        h = {"X-App-Token": "t"}
        app.state.api_token = "t"

        def detail(body):
            r = c.post("/api/audit-url", json=body, headers=h)
            assert r.status_code == 400
            return r.json()["detail"]
        assert "lokalny lub prywatny" in detail({"url": "http://127.0.0.1:1/"})
        assert "pusta" in detail({"urls": []})
        assert "Podaj adres" in detail({"urls": [1]})
        assert "Najwyżej 100" in detail({"urls": ["https://a.pl/"] * 2 + [f"https://a.pl/{i}" for i in range(100)]})


# ── fallback bez przeglądarki ────────────────────────────────────────────────

def test_mhtml_without_browser_uses_own_rules(monkeypatch):
    monkeypatch.setenv("WCAG_BROWSER", "0")
    audit = ba.audit_mhtml(MHTMLParser().parse(_make_mhtml('<html><body><img src="a.png"></body></html>')))
    assert audit.engine == ba.ENGINE_OWN
    assert any(i.rule_id == "1_1_1_alt_text" for i in audit.issues)


def test_url_without_browser_is_not_scanned(monkeypatch):
    monkeypatch.setenv("WCAG_BROWSER", "0")
    monkeypatch.setattr(ba, "blocked_reason", lambda *a: None)
    with pytest.raises(ba.EngineUnavailable):
        ba.audit_url("https://example.com/")


# ── Edge + axe (pomijane bez Edge) ───────────────────────────────────────────

needs_edge = pytest.mark.skipif(not ba.find_edge(), reason="brak Microsoft Edge")


@needs_edge
def test_edge_audit_of_mhtml(monkeypatch):
    monkeypatch.setenv("WCAG_BROWSER", "1")
    html = ('<html lang="pl"><head><title>t</title><link rel="stylesheet" href="https://example.com/style.css">'
            '<link rel="stylesheet" href="https://example.com/brak.css"></head><body>'
            '<p class="szary">Tekst o kontraście 4,48 do 1</p>'
            '<p style="color:#767676">Tekst o kontraście 4,54 do 1</p><img src="a.png"></body></html>')
    raw = _make_mhtml_with_css(html, ".szary{color:#777777;background:#fff}")
    audit = ba.audit_mhtml(MHTMLParser().parse(raw))
    assert "axe-core 4.14.1" in audit.engine
    assert audit.missing_resources >= 1  # brak.css i a.png spoza archiwum
    contrast = [i for i in audit.issues if i.rule_id == "axe:color-contrast"]
    assert [e["selector"] for i in contrast for e in i.affected_elements] == [".szary"]  # CSS z archiwum zadziałał
    assert not any(i.rule_id == "1_4_3_contrast" for i in audit.issues)
    alt = [i for i in audit.issues if i.wcag_criterion.startswith("1.1.1")]
    assert len([e for i in alt for e in i.affected_elements]) == 1  # img zgłoszony raz mimo dwóch źródeł
    assert "1.2.2" in audit.not_applicable


def test_engine_in_html_and_pdf_header():
    from app.report_generator import generate_html_report, generate_pdf_report
    data = {"filename": "a.mhtml", "analysis_date": "2026-12-19T10:00:00Z", "summary": {}, "issues": [],
            "engine": "Microsoft Edge 1 + axe-core 4.14.1"}
    assert "Silnik analizy: Microsoft Edge 1 + axe-core 4.14.1" in generate_html_report(data).decode("utf-8")
    assert generate_pdf_report(data)[:4] == b"%PDF"
