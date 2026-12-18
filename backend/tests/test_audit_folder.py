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
