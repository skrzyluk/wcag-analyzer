"""
test_audit_folder.py - audyt wskazanego folderu -> zbiorczy XLSX + DOCX w 'Wynik audytu <data>'.
"""

import asyncio
import datetime
import os
import sys

import openpyxl

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import main
from tests.test_mhtml_parser import _make_mhtml


def _run_audit(src):
    main._preloaded_analyses.clear()
    main._audit_state.update(running=True, output_dir=None, error=None)
    asyncio.run(main._audit_folder(src, main._find_mhtml_files(src)))
    return dict(main._audit_state)


def test_audit_folder_writes_one_summary_per_format(tmp_path, monkeypatch):
    src = tmp_path / "zrodlo"
    (src / "podfolder").mkdir(parents=True)
    (src / "strona-glowna.mhtml").write_bytes(_make_mhtml(html="<html><body><img src='a.png'></body></html>"))
    (src / "podfolder" / "kontakt.mht").write_bytes(_make_mhtml())
    (src / "pusty.mhtml").write_bytes(b"")
    (src / "notatka.txt").write_text("nie MHTML")
    desktop = tmp_path / "Pulpit"
    monkeypatch.setattr(main, "_desktop_dir", lambda: desktop)

    state = _run_audit(src)

    out = desktop / f"Wynik audytu {datetime.date.today().isoformat()}"
    assert state["error"] is None and state["running"] is False
    assert state["output_dir"] == str(out)
    assert sorted(p.name for p in out.iterdir()) == [main.SUMMARY_DOCX, main.SUMMARY_XLSX]
    sheets = openpyxl.load_workbook(out / main.SUMMARY_XLSX).sheetnames
    assert {"strona-glowna", "kontakt", "Legenda"} <= set(sheets)
    # pusty plik widoczny jako blad, nie przerywa audytu
    statuses = {main._store[a]["filename"]: main._store[a]["status"] for a in main._preloaded_analyses}
    assert statuses == {"strona-glowna.mhtml": "completed", "kontakt.mht": "completed", "pusty.mhtml": "error"}

    # drugi audyt tego samego dnia nie nadpisuje pierwszego
    assert _run_audit(src)["output_dir"] == f"{out} (2)"


def test_audit_folder_reports_error_when_nothing_analyzed(tmp_path, monkeypatch):
    src = tmp_path / "zrodlo"
    src.mkdir()
    (src / "pusty.mhtml").write_bytes(b"")
    monkeypatch.setattr(main, "_desktop_dir", lambda: tmp_path / "Pulpit")

    state = _run_audit(src)

    assert state["output_dir"] is None and state["error"]
    assert not (tmp_path / "Pulpit").exists()


def _cells(ws):
    return [[c for c in row if c is not None] for row in ws.iter_rows(values_only=True)]


def test_summary_lists_engine_not_scanned_and_all_issues(tmp_path, monkeypatch):
    src = tmp_path / "zrodlo"
    src.mkdir()
    (src / "strona.mhtml").write_bytes(_make_mhtml(html="<html><body><img src='a.png'></body></html>"))
    (src / "pusty.mhtml").write_bytes(b"")
    monkeypatch.setattr(main, "_desktop_dir", lambda: tmp_path / "Pulpit")

    wb = openpyxl.load_workbook(os.path.join(_run_audit(src)["output_dir"], main.SUMMARY_XLSX))
    summary = {r[0]: r[1] for r in _cells(wb["Podsumowanie"]) if len(r) == 2}
    assert summary["Silnik analizy"].startswith("Reguły własne")  # testy bez przeglądarki (conftest)
    assert summary["Nie zbadano 1"].startswith("pusty.mhtml — ")
    rows = _cells(wb["Wszystkie problemy"])
    assert rows[1][:2] == ["Strona", "Źródło"]
    assert any(r[0] == "strona.mhtml" and r[1] == "reguły własne" and "img" in r[-1] for r in rows[2:])


def test_audit_urls_marks_failed_page_not_scanned(tmp_path, monkeypatch):
    from app.core import browser_audit as ba
    from app.core.wcag_validator import Issue

    def fake_audit(url):
        if "blad" in url:
            raise RuntimeError("net::ERR_NAME_NOT_RESOLVED")
        issue = Issue(id="i1", wcag_criterion="1.1.1 Treść nietekstowa", severity="critical", description="Brak alt",
                      recommendation="r", affected_elements=[{"html_snippet": "<img>", "selector": "img"}],
                      rule_id="axe:image-alt")
        return ba.PageAudit(engine="Microsoft Edge 1 + axe-core 4.14.1", html="<title>Start</title>",
                            issues=[issue], not_applicable=["1.2.2"])

    monkeypatch.setattr(ba, "audit_url", fake_audit)
    monkeypatch.setattr(main, "_desktop_dir", lambda: tmp_path / "Pulpit")
    main._preloaded_analyses.clear()
    main._audit_state.update(running=True, output_dir=None, error=None)
    asyncio.run(main._audit_urls(["https://example.com/", "https://blad.example.com/"]))

    assert main._audit_state["error"] is None
    wb = openpyxl.load_workbook(os.path.join(main._audit_state["output_dir"], main.SUMMARY_XLSX))
    assert "example.com" in wb.sheetnames
    summary = {r[0]: r[1] for r in _cells(wb["Podsumowanie"]) if len(r) == 2}
    assert summary["Silnik analizy"] == "Microsoft Edge 1 + axe-core 4.14.1"
    assert summary["Nie zbadano 1"].startswith("https://blad.example.com/ — Nie zbadano: net::ERR")
    assert any(r[1] == "axe-core" and r[5] == "img" for r in _cells(wb["Wszystkie problemy"])[2:])
    coverage = {r[0]: r[3] for r in _cells(wb["Pokrycie"])[2:]}
    assert "Nie dotyczy?" in coverage["1.2.2"] and "Nie dotyczy?" not in coverage["1.1.1"]
