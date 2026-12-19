"""
Wspólne teksty raportów. Narzędzie nigdy samo nie orzeka zgodności:
status deklaracji wybiera człowiek po weryfikacji ręcznej (issue #4).
"""

import re

#: Mianownik zawsze 50 — kryteria WCAG 2.1 A + AA.
TOTAL_CRITERIA = 50

STATUS_TBD = "[status do określenia po weryfikacji ręcznej]"

#: Statusy z ustawy; wybiera audytor w aplikacji (issue #11). „zgodna” tylko bez naruszeń i po weryfikacji ręcznej.
DECLARATION_STATUSES = ("zgodna", "częściowo zgodna", "niezgodna")


#: Rodzaj podmiotu (G3): publiczny — ustawa z 2019 r., prywatny — Europejski akt o dostępności (EAA).
ENTITY_PUBLIC, ENTITY_PRIVATE = "publiczny", "prywatny"
ACT_2019 = ("ustawa z dnia 4 kwietnia 2019 r. o dostępności cyfrowej stron internetowych "
            "i aplikacji mobilnych podmiotów publicznych")
ACT_EAA = ("ustawa z dnia 26 kwietnia 2024 r. o zapewnianiu spełniania wymagań dostępności "
           "niektórych produktów i usług przez podmioty gospodarcze (EAA)")
EAA_NOTICE = ("Podmiot prywatny: deklaracja dostępności według ustawy z 4 kwietnia 2019 r. go nie dotyczy. "
              "Usługodawca publikuje informacje o sposobie spełniania wymagań dostępności zgodnie z "
              f"{ACT_EAA}; wymagania te obejmują m.in. WCAG 2.1 AA (przez normę EN 301 549). "
              "Poniższy wzór deklaracji traktuj wyłącznie jako materiał roboczy.")


def entity_info(report: dict) -> dict:
    """Rodzaj podmiotu wybrany w aplikacji; domyślnie publiczny (dotychczasowe zachowanie)."""
    if report.get("entity_type") == ENTITY_PRIVATE:
        return {"type": ENTITY_PRIVATE, "label": "prywatny (Europejski akt o dostępności, EAA)",
                "act": ACT_EAA, "notice": EAA_NOTICE}
    return {"type": ENTITY_PUBLIC, "label": "publiczny", "act": ACT_2019, "notice": ""}


def declaration_status(report: dict) -> str:
    """Status wybrany przez audytora albo znacznik do uzupełnienia."""
    status = report.get("declaration_status")
    return status if status in DECLARATION_STATUSES else STATUS_TBD

DISCLAIMER = (
    "Raport z testów automatycznych. Nie jest audytem zgodności i nie może być jedyną "
    "podstawą deklaracji dostępności (ustawa z 4 kwietnia 2019 r.). Testy automatyczne "
    "wykrywają tylko część problemów. Kryteria, których narzędzie nie sprawdza "
    "automatycznie, wymagają weryfikacji ręcznej."
)

_CRITERION_ID_RE = re.compile(r"(\d+\.\d+\.\d+)")


def violated_criteria(issues) -> int:
    """Liczba różnych kryteriów WCAG z naruszeniami (ostrzeżenia się nie liczą)."""
    ids = set()
    for issue in issues or []:
        get = issue.get if isinstance(issue, dict) else lambda k, d="": getattr(issue, k, d)
        if get("severity", "") == "warning":
            continue
        m = _CRITERION_ID_RE.search(get("wcag_criterion", "") or "")
        if m:
            ids.add(m.group(1))
    return len(ids)


def finding(issues) -> str:
    """Werdykt jednokierunkowy: może wykluczyć status „zgodna”, nigdy go nie nadaje."""
    n = violated_criteria(issues)
    if n:
        return (f"Testy automatyczne wykryły naruszenia {n} z {TOTAL_CRITERIA} kryteriów "
                "WCAG 2.1 AA, więc deklaracja nie może mieć statusu „zgodna”.")
    from app.services.issue_mapper import COVERAGE_MANUAL, coverage_matrix  # leniwie: brak cyklu importów
    manual = sum(1 for c in coverage_matrix(issues or []) if c["status"] == COVERAGE_MANUAL)
    return ("Testy automatyczne nie wykryły naruszeń. Nie oznacza to zgodności: "
            f"{manual} kryteriów wymaga testu ręcznego.")
