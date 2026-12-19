"""
issue_mapper.py - Mapowanie wyników WCAGValidator na wiersze raportu Excel.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from app.core.wcag_validator import Issue, WCAGValidator  # Issue: jedyny model problemu
from app.data.wcag_descriptions import WCAG_CRITERIA

Severity = Literal["critical", "major", "minor", "warning"]
Status   = Literal["KRYTYCZNE", "NOWE", "WSPÓLNE", "OK"]


@dataclass
class AffectedElement:
    tag:          str = ""
    html_snippet: str = ""
    html_after:   str = ""


@dataclass
class ExcelRow:
    id:                str
    status:            str
    obszar:            str
    element:           str
    kryterium:         str
    poziom:            str
    opis_ze_standardu: str
    problem:           str
    naprawa:           str
    fragment_kodu:     str = ""
    fragment_kodu_po:  str = ""

    def as_tuple(self) -> tuple:
        return (
            self.id,
            self.status,
            self.obszar,
            self.element,
            self.kryterium,
            self.poziom,
            self.opis_ze_standardu,
            self.problem,
            self.naprawa,
            self.fragment_kodu,
            self.fragment_kodu_po,
        )


@dataclass
class SeparatorRow:
    section_name: str
    section_id:   str


@dataclass
class PageResult:
    sheet_name:  str
    title:       str
    description: str
    prefix:      str
    rows:        list = field(default_factory=list)

    @property
    def issue_count(self) -> int:
        return sum(1 for r in self.rows if isinstance(r, ExcelRow))

    @property
    def critical_count(self) -> int:
        return sum(1 for r in self.rows if isinstance(r, ExcelRow) and r.status == "KRYTYCZNE")


_CRITERION_ID_RE = re.compile(r"(\d+\.\d+\.\d+)")


# Kryteria z regułą automatyczną: check_1_1_1_alt_text -> "1.1.1"
AUTOMATED_CRITERIA = frozenset(
    ".".join(name.split("_")[1:4]) for name in dir(WCAGValidator) if name.startswith("check_")
)
COVERAGE_VIOLATION = "Naruszenie"
COVERAGE_NO_FINDINGS = "Brak wykrytych naruszeń w testach automatycznych"
COVERAGE_MANUAL = "Wymaga testu ręcznego"


NOT_APPLICABLE_HINT = "Nie dotyczy? axe nie znalazł na stronach elementów, których dotyczy kryterium"


def coverage_matrix(issues: list, not_applicable=()) -> list[dict]:
    """
    50 kryteriów WCAG 2.1 A/AA ze statusem testów automatycznych. Nigdy „spełnione”:
    brak naruszeń w teście automatycznym nie dowodzi zgodności. Kryterium z samymi
    ostrzeżeniami (do sprawdzenia) wymaga testu ręcznego. `not_applicable` (z axe) daje
    tylko podpowiedź „Nie dotyczy?” — decyzję podejmuje audytor.
    """
    violated, warned = set(), set()
    for raw in issues:
        issue = Issue.from_dict(raw) if isinstance(raw, dict) else raw
        cid = IssueMapper._extract_criterion_id(issue.wcag_criterion)
        (warned if issue.severity == "warning" else violated).add(cid)
    rows = []
    for cid in sorted(WCAG_CRITERIA, key=lambda c: tuple(int(x) for x in c.split("."))):
        c = WCAG_CRITERIA[cid]
        if cid in violated:
            status = COVERAGE_VIOLATION
        elif cid in AUTOMATED_CRITERIA and cid not in warned:
            status = COVERAGE_NO_FINDINGS
        else:
            status = COVERAGE_MANUAL
        hint = NOT_APPLICABLE_HINT if status != COVERAGE_VIOLATION and cid in not_applicable else ""
        rows.append({"id": cid, "name": c["name"], "level": c["level"], "status": status, "hint": hint})
    return rows


def coverage_text(row: dict) -> str:
    return f"{row['status']}. {row['hint']}" if row.get("hint") else row["status"]


_SOURCE = {True: "axe-core", False: "reguły własne"}
SEVERITY_LABELS = {"critical": "krytyczny", "major": "poważny", "minor": "drobny", "warning": "do sprawdzenia"}


def all_issue_rows(pages: list[tuple[str, list]]) -> list[tuple]:
    """Arkusz „Wszystkie problemy”: wiersz na element — strona, źródło reguły, kryterium, ważność, opis, selektor, kod."""
    rows = []
    for name, issues in pages:
        for raw in issues:
            issue = Issue.from_dict(raw) if isinstance(raw, dict) else raw
            base = (name, _SOURCE[issue.rule_id.startswith("axe:")], issue.wcag_criterion,
                    SEVERITY_LABELS.get(issue.severity, issue.severity), issue.description)
            for el in issue.affected_elements or [{}]:
                rows.append(base + (_first_el(el, "selector"), _first_el(el, "html_snippet")))
    return rows


def _first_el(el, key: str) -> str:
    return (el.get(key) if isinstance(el, dict) else getattr(el, key, "")) or ""


_SEVERITY_RANK = {"critical": 0, "major": 1, "minor": 2}


def scope_rows(scope: dict | None) -> list[tuple[str, str]]:
    """Sekcja zakresu crawla (W3): „zbadano N z M adresów”, zgoda właściciela, pominięte."""
    if not scope:
        return []
    rows = [("Zakres", f"Zbadano {scope['scanned']} z {scope['found']} adresów serwisu znalezionych od "
                       f"{scope['start']} (mapa strony i linki; limity: {scope['limits']})"
                       + (". Audyt przerwany przez audytora — raport częściowy" if scope["cancelled"] else ""))]
    if scope["owner_consent"]:
        rows.append(("Zgoda właściciela", "Tak — ograniczenia robots.txt pominięte na podstawie zgody "
                                          "właściciela serwisu zadeklarowanej przez audytora"))
    if scope["skipped"]:
        rows.append(("Pominięte adresy", f"{len(scope['skipped'])} (lista z powodami w arkuszu "
                                         "„Pominięte adresy” pliku XLSX)"))
    return rows


def client_summary(report: dict) -> dict:
    """
    Treść strony 1 dla zleceniodawcy (DOCX i arkusz „Podsumowanie” XLSX): serwis, data,
    liczba stron, werdykt, pokrycie, 5 najważniejszych problemów, kolejność napraw.
    `page_count` w dict problemu (raport zbiorczy) mówi, na ilu stronach występuje.
    """
    import datetime
    from urllib.parse import urlparse
    from app.data.report_texts import declaration_status, entity_info, finding  # leniwie: cykl importów

    issues = report.get("issues", [])
    date_raw = report.get("analysis_date", "")
    try:
        date = datetime.datetime.fromisoformat(date_raw.rstrip("Z")).strftime("%d.%m.%Y")
    except ValueError:
        date = date_raw or "—"

    def get(i, k, d=None):
        return i.get(k, d) if isinstance(i, dict) else getattr(i, k, d)

    coverage = coverage_matrix(issues)
    counts = {s: sum(1 for c in coverage if c["status"] == s)
              for s in (COVERAGE_VIOLATION, COVERAGE_NO_FINDINGS, COVERAGE_MANUAL)}
    real = [i for i in issues if get(i, "severity") in _SEVERITY_RANK]
    ranked = sorted(real, key=lambda i: (_SEVERITY_RANK[get(i, "severity")], -(get(i, "page_count") or 1)))
    sev = [get(i, "severity") for i in real]
    shared = sum(1 for i in real if (get(i, "page_count") or 1) >= 2)

    order = []
    if sev.count("critical"):
        order.append(f"Problemy krytyczne ({sev.count('critical')}) — blokują korzystanie ze strony "
                     "części użytkowników, naprawić w pierwszej kolejności.")
    if shared:
        order.append(f"Problemy wspólne ({shared}) — jedna poprawka w szablonie lub komponencie "
                     "usuwa je ze wszystkich stron.")
    if sev.count("major"):
        order.append(f"Problemy poważne ({sev.count('major')}).")
    if sev.count("minor"):
        order.append(f"Problemy drobne ({sev.count('minor')}).")
    order.append(f"Weryfikacja ręczna {counts[COVERAGE_MANUAL]} kryteriów, których testy automatyczne "
                 "nie rozstrzygają, a potem wybór statusu deklaracji przez audytora.")

    return {
        "site": report.get("site") or urlparse(report.get("page_url", "")).netloc or report.get("filename", "—"),
        "date": date,
        "pages": len(report.get("source_reports") or []) or 1,
        "verdict": finding(issues),
        "status": declaration_status(report),
        "engine": report.get("engine") or "—",
        "not_scanned": report.get("not_scanned") or [],
        "scope": scope_rows(report.get("scope")),
        "entity": entity_info(report),
        "coverage": counts,
        "coverage_text": (f"{COVERAGE_VIOLATION}: {counts[COVERAGE_VIOLATION]} · "
                          f"{COVERAGE_NO_FINDINGS.lower()}: {counts[COVERAGE_NO_FINDINGS]} · "
                          f"{COVERAGE_MANUAL.lower()}: {counts[COVERAGE_MANUAL]} (z 50 kryteriów)"),
        "top": [{"criterion": get(i, "wcag_criterion", ""), "description": get(i, "description", ""),
                 "pages": get(i, "page_count") or 1} for i in ranked[:5]],
        "fix_order": order,
    }


def resolve_page_prefix(index: int) -> str:
    """Prefiks ID strony w kolejności plików: 1 -> S001. Unikalny, więc ID nie kolidują."""
    return f"S{index:03d}"


SHARED_PREFIX = "WSP"  # prefiks ID problemów wspólnych (arkusz „Wspólne”)

_OPEN_TAG_RE = re.compile(r"<[^>]+>")


@dataclass
class IssueGroup:
    """Ten sam problem (kryterium, reguła, element) na jednej lub wielu stronach."""
    issue: Issue
    pages: list = field(default_factory=list)  # klucze stron w kolejności wystąpienia

    @property
    def shared(self) -> bool:
        return len(self.pages) >= 2


def _group_key(issue: Issue) -> tuple:
    crit = IssueMapper._extract_criterion_id(issue.wcag_criterion)
    snippet = IssueMapper._first(issue, "html_snippet")
    m = _OPEN_TAG_RE.search(snippet)
    tag = " ".join((m.group(0) if m else IssueMapper._first(issue, "tag")).lower().split())
    return crit, issue.rule_id, tag


def group_issues(pages: list[tuple[str, list]]) -> list[IssueGroup]:
    """
    Grupuje problemy wielu stron po (kryterium, rule_id, znormalizowany tag otwierający).
    `pages` = [(klucz strony, lista Issue lub dict)]; wynik w kolejności pierwszego wystąpienia.
    """
    groups: dict[tuple, IssueGroup] = {}
    for page_key, issues in pages:
        for raw in issues:
            issue = Issue.from_dict(raw) if isinstance(raw, dict) else raw
            g = groups.setdefault(_group_key(issue), IssueGroup(issue=issue))
            if page_key not in g.pages:
                g.pages.append(page_key)
    return list(groups.values())


class IssueMapper:

    SECTIONS = {"A": "R1", "AA": "R2"}

    SECTION_LABELS = {
        "R1": "Poziom A",
        "R2": "Poziom AA",
    }

    def map_page(self, issues, *, page_url="", sheet_name="Strona",
                 title="", description="", prefix="S001", shared=False):
        normalized = [
            Issue.from_dict(i) if isinstance(i, dict) else i
            for i in issues
        ]
        buckets = {"R1": [], "R2": []}
        for issue in normalized:
            crit_id = self._extract_criterion_id(issue.wcag_criterion)
            level   = self._get_level(crit_id)
            section = self.SECTIONS.get(level, "R1")
            buckets[section].append(issue)

        rows = []
        counters = {"R1": 0, "R2": 0}
        for section_key in ("R1", "R2"):
            if not buckets[section_key]:
                continue
            rows.append(SeparatorRow(
                section_name=self.SECTION_LABELS[section_key],
                section_id=section_key,
            ))
            for issue in buckets[section_key]:
                counters[section_key] += 1
                rows.append(self._map_issue(issue, prefix, section_key, counters[section_key], shared))

        return PageResult(
            sheet_name=sheet_name,
            title=title or sheet_name,
            description=description or page_url,
            prefix=prefix,
            rows=rows,
        )

    def _map_issue(self, issue, prefix, section, counter, shared=False):
        crit_id   = self._extract_criterion_id(issue.wcag_criterion)
        criterion = WCAG_CRITERIA.get(crit_id)
        poziom    = criterion["level"] if criterion else ""
        obszar    = self._format_obszar(criterion) if criterion else ""
        opis      = criterion["description"] if criterion else ""
        return ExcelRow(
            id=self.generate_id(prefix, section, counter),
            status=self.classify_status(issue.severity, 2 if shared else 1),
            obszar=obszar,
            element=self._extract_element(issue),
            kryterium=issue.wcag_criterion,
            poziom=poziom,
            opis_ze_standardu=opis,
            problem=issue.description,
            naprawa=issue.recommendation,
            fragment_kodu=self._extract_snippet(issue),
            fragment_kodu_po=self._extract_snippet_after(issue),
        )

    @staticmethod
    def classify_status(severity: str, page_count: int = 1) -> str:
        if page_count >= 2:
            return "WSPÓLNE"
        return "KRYTYCZNE" if severity == "critical" else "NOWE"

    @staticmethod
    def generate_id(prefix: str, section: str, counter: int) -> str:
        return f"{prefix}-{section}-{counter:03d}"

    @staticmethod
    def _extract_criterion_id(wcag_criterion: str) -> str:
        m = _CRITERION_ID_RE.search(wcag_criterion or "")
        return m.group(1) if m else ""

    @staticmethod
    def _safe_get_criterion(criterion_id: str):
        if not criterion_id:
            return None
        return WCAG_CRITERIA.get(criterion_id)

    @staticmethod
    def _get_level(criterion_id: str) -> str:
        c = WCAG_CRITERIA.get(criterion_id)
        return c["level"] if c else "A"

    @staticmethod
    def _format_obszar(criterion: dict) -> str:
        num  = criterion.get("pillar_num", "")
        name = criterion.get("pillar", "")
        if num and name:
            return f"{num}. {name}"
        return name or ""

    @staticmethod
    def _first(issue, key: str) -> str:
        """Pole pierwszego elementu problemu (dict z walidatora albo AffectedElement)."""
        if not issue.affected_elements:
            return ""
        e = issue.affected_elements[0]
        return (e.get(key) if isinstance(e, dict) else getattr(e, key, "")) or ""

    @staticmethod
    def _extract_element(issue) -> str:
        tag = IssueMapper._first(issue, "tag")
        return f"<{tag}>" if tag else ""

    @staticmethod
    def _extract_snippet(issue) -> str:
        return IssueMapper._first(issue, "html_snippet")

    @staticmethod
    def _extract_snippet_after(issue) -> str:
        return IssueMapper._first(issue, "html_after")
