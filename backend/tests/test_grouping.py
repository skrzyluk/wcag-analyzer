"""US-007: jeden model Issue, grupowanie problemów wspólnych, prefiksy S001, summary bez procentów."""
import datetime

import openpyxl
from bs4 import BeautifulSoup

from app import main
from app.core.wcag_validator import Issue, WCAGValidator
from app.services import issue_mapper
from app.services.issue_mapper import IssueMapper, group_issues, resolve_page_prefix
from tests.test_audit_folder import _run_audit
from tests.test_mhtml_parser import _make_mhtml


def _issue(snippet, crit="1.1.1 Treść nietekstowa", rule="1_1_1_alt_text", sev="critical"):
    return Issue(id="i1", wcag_criterion=crit, severity=sev, description="d", recommendation="r",
                 affected_elements=[{"tag": "img", "html_snippet": snippet}], rule_id=rule)


def test_mapper_uses_validator_issue():
    assert issue_mapper.Issue is Issue


def test_validate_sets_rule_id():
    issues = WCAGValidator().validate(BeautifulSoup("<html><body><img src='a.png'></body></html>", "lxml"))
    assert issues and all(i.rule_id for i in issues)
    assert any(i.rule_id == "1_1_1_alt_text" for i in issues)


def test_group_issues_merges_same_element_across_pages():
    groups = group_issues([
        ("a", [_issue('<img  SRC="logo.png">'), _issue('<img src="x.png">')]),
        ("b", [_issue('<img src="logo.png">')]),  # inna wielkość liter i spacje = ten sam element
    ])
    assert [g.pages for g in groups] == [["a", "b"], ["a"]]
    assert groups[0].shared and not groups[1].shared


def test_group_key_includes_rule_and_criterion():
    groups = group_issues([("a", [_issue("<img>")]), ("b", [_issue("<img>", rule="inna")])])
    assert len(groups) == 2


def test_classify_status_shared():
    assert IssueMapper.classify_status("minor", 2) == "WSPÓLNE"
    assert IssueMapper.classify_status("critical", 1) == "KRYTYCZNE"
    assert IssueMapper.classify_status("major") == "NOWE"


def test_page_prefixes_are_sequential_and_unique():
    assert [resolve_page_prefix(i) for i in (1, 2, 12)] == ["S001", "S002", "S012"]


def test_build_summary_counts_failed_criteria_not_percent():
    s = main._build_summary([_issue("<img>"), _issue("<a>", crit="2.4.4 Cel łącza", rule="x"),
                             _issue("<p>", crit="1.4.3 Kontrast", rule="y", sev="warning")])
    assert s["failed_criteria"] == 2 and s["total_criteria"] == 50
    assert "compliance_percentage" not in s


def test_audit_puts_shared_issues_once(tmp_path, monkeypatch):
    src = tmp_path / "zrodlo"
    src.mkdir()
    page = "<html><body><img src='logo.png'></body></html>"  # bez lang i title, ten sam img
    (src / "a.mhtml").write_bytes(_make_mhtml(html=page))
    (src / "b.mhtml").write_bytes(_make_mhtml(html=page))
    monkeypatch.setattr(main, "_desktop_dir", lambda: tmp_path)

    _run_audit(src)

    wb = openpyxl.load_workbook(tmp_path / f"Wynik audytu {datetime.date.today().isoformat()}" / main.SUMMARY_XLSX)
    assert wb.sheetnames[:2] == ["Podsumowanie", "Wspólne"] and "Pokrycie" in wb.sheetnames
    ids = [r[0] for ws in wb.worksheets[1:] for r in ws.iter_rows(min_row=4, values_only=True)
           if r[0] and "-R" in str(r[0])]
    shared = wb["Wspólne"]
    statuses = {r[1] for r in shared.iter_rows(min_row=4, values_only=True) if r[0] and "-R" in str(r[0])}
    assert statuses == {"WSPÓLNE"}
    assert all(i.startswith("WSP-") for i in ids)  # identyczne strony: wszystko wspólne, nic osobno
    assert len(ids) == len(set(ids))


# --- US-008: macierz 50 kryteriów ---

from app.services.issue_mapper import (  # noqa: E402
    AUTOMATED_CRITERIA, COVERAGE_MANUAL, COVERAGE_NO_FINDINGS, COVERAGE_VIOLATION, coverage_matrix,
)
from app.services.xlsx_report_generator import XLSXReportGenerator  # noqa: E402
from app.services.docx_report_generator import DOCXReportGenerator  # noqa: E402


def test_automated_criteria_are_the_20_rules():
    assert len(AUTOMATED_CRITERIA) == 20 and "1.1.1" in AUTOMATED_CRITERIA


def test_coverage_matrix_statuses():
    rows = coverage_matrix([_issue("<img>"), _issue("<p>", crit="2.4.4 Cel", rule="x", sev="warning")])
    by_id = {r["id"]: r["status"] for r in rows}
    assert len(rows) == 50
    assert by_id["1.1.1"] == COVERAGE_VIOLATION
    assert by_id["2.4.4"] == COVERAGE_MANUAL        # samo ostrzeżenie = do sprawdzenia ręcznie
    assert by_id["2.4.2"] == COVERAGE_NO_FINDINGS   # reguła jest, naruszeń brak
    assert by_id["1.2.1"] == COVERAGE_MANUAL        # brak reguły
    assert not any("spełnion" in r["status"].lower() for r in rows)


def test_xlsx_and_docx_contain_coverage_table():
    import io
    import openpyxl
    from docx import Document
    issues = [_issue("<img>")]
    page = IssueMapper().map_page(issues, sheet_name="Strona")
    wb = openpyxl.load_workbook(io.BytesIO(
        XLSXReportGenerator().generate_bytes([page], coverage=coverage_matrix(issues))))
    ws = wb["Pokrycie"]
    assert [c.value for c in ws[2]] == ["Kryterium", "Nazwa", "Poziom", "Wynik testów automatycznych", "Ocena audytora"]
    assert ws.max_row == 52 and all(ws.cell(r, 5).value is None for r in range(3, 53))
    doc = Document(io.BytesIO(DOCXReportGenerator().generate_bytes({"issues": [vars(i) for i in issues]})))
    table = next(t for t in doc.tables if t.rows[0].cells[-1].text == "Ocena audytora")
    assert len(table.rows) == 51


# --- US-009: raport dla zleceniodawcy ---

from app.services.issue_mapper import client_summary  # noqa: E402


def _docx_text(report):
    import io
    from docx import Document
    doc = Document(io.BytesIO(DOCXReportGenerator().generate_bytes(report)))
    return doc


def test_client_summary_top_and_order():
    issues = [{**vars(_issue("<a>", crit="2.4.4 Cel", rule="x", sev="minor")), "page_count": 3},
              {**vars(_issue("<img>")), "page_count": 1},
              {**vars(_issue("<b>", crit="1.4.3 Kontrast", rule="y", sev="warning"))}]
    cs = client_summary({"issues": issues, "page_url": "https://www.example.pl/o-nas",
                         "analysis_date": "2026-12-19T10:00:00Z"})
    assert cs["site"] == "www.example.pl" and cs["date"] == "19.12.2026" and cs["pages"] == 1
    assert [t["criterion"][:5] for t in cs["top"]] == ["1.1.1", "2.4.4"]  # krytyczne najpierw, bez ostrzeżeń
    assert cs["fix_order"][0].startswith("Problemy krytyczne (1)")
    assert any(o.startswith("Problemy wspólne (1)") for o in cs["fix_order"])


def test_clean_verdict_names_manual_count():
    cs = client_summary({"issues": []})
    assert cs["verdict"] == ("Testy automatyczne nie wykryły naruszeń. Nie oznacza to zgodności: "
                             "30 kryteriów wymaga testu ręcznego.")


def test_docx_page_one_is_accessible():
    doc = _docx_text({"issues": [vars(_issue("<img>"))], "filename": "a.mhtml"})
    body = doc.element.body
    first_break = next(i for i, el in enumerate(body.iter()) if el.tag.endswith("}br")
                       and el.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}type") == "page")
    page1 = " ".join(t.text or "" for i, t in enumerate(body.iter()) if i < first_break and t.tag.endswith("}t"))
    for text in ("Wynik", "Najważniejsze problemy", "Kolejność napraw", "Zastrzeżenie", "Pokrycie"):
        assert text in page1
    assert doc.paragraphs[0].style.name == "Title"
    assert doc.core_properties.title
    assert all(t.rows[0]._tr.trPr is not None and "tblHeader" in t.rows[0]._tr.trPr.xml for t in doc.tables)
