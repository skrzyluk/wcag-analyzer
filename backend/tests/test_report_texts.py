"""Issue #4: żaden format raportu nie orzeka zgodności i każdy ma zastrzeżenie."""

import io

import pytest
from docx import Document
from openpyxl import load_workbook

from app.data.report_texts import DISCLAIMER, STATUS_TBD, finding, violated_criteria
from app.main import _build_summary
from app.report_generator import generate_html_report, generate_pdf_report
from app.services.docx_report_generator import DOCXReportGenerator
from app.services.issue_mapper import IssueMapper
from app.services.markdown_report_generator import MarkdownReportGenerator
from app.services.xlsx_report_generator import XLSXReportGenerator


def _report(issues):
    return {"analysis_id": "a1", "filename": "strona.mhtml", "analysis_date": "2026-12-18T10:00:00Z",
            "summary": _build_summary(issues), "issues": issues}


def _issue(criterion, severity="critical"):
    return {"id": "1", "wcag_criterion": criterion, "severity": severity,
            "description": "Opis", "recommendation": "Napraw", "affected_elements": []}


CLEAN = _report([])
DIRTY = _report([_issue("1.1.1 Treść nietekstowa"), _issue("1.1.1 Treść nietekstowa", "minor"),
                 _issue("1.4.3 Kontrast (minimum)", "major"), _issue("2.4.2 Tytuł", "warning")])


def _texts(report):
    docx = Document(io.BytesIO(DOCXReportGenerator().generate_bytes(report)))
    page = IssueMapper().map_page(report["issues"], page_url="strona.mhtml")
    wb = load_workbook(io.BytesIO(XLSXReportGenerator().generate_bytes([page])))
    return {
        "html": generate_html_report(report).decode("utf-8"),
        "docx": "\n".join(p.text for p in docx.paragraphs)
                + "\n".join(c.text for t in docx.tables for r in t.rows for c in r.cells),
        "xlsx": str(wb.worksheets[0]["A2"].value),
        "md": MarkdownReportGenerator().generate([report]),
    }


def test_violated_criteria_counts_distinct_and_skips_warnings():
    assert violated_criteria(DIRTY["issues"]) == 2
    assert "2 z 50" in finding(DIRTY["issues"])


@pytest.mark.parametrize("report", [CLEAN, DIRTY], ids=["bez-naruszen", "z-naruszeniami"])
def test_no_format_declares_compliance(report):
    for fmt, text in _texts(report).items():
        assert "w pełni zgodna" not in text, fmt
        assert "% kryteriów spełnionych" not in text, fmt
        assert "Zgodność z WCAG 2.1 AA:" not in text, fmt
        assert DISCLAIMER in text.replace("\n", " ") or DISCLAIMER in text, fmt


@pytest.mark.parametrize("report", [CLEAN, DIRTY], ids=["bez-naruszen", "z-naruszeniami"])
def test_declaration_status_left_to_human(report):
    texts = _texts(report)
    for fmt in ("html", "docx", "md"):
        assert STATUS_TBD in texts[fmt], fmt


def test_clean_scan_is_not_called_compliant():
    assert "Nie oznacza to zgodności" in _texts(CLEAN)["html"]


def test_pdf_still_generates():
    for report in (CLEAN, DIRTY):
        assert generate_pdf_report(report).startswith(b"%PDF")
