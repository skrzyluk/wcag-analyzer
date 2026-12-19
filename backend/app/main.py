"""
main.py - FastAPI Backend dla WCAG 2.1 AA Analyzer
Port: 8000

Endpoints:
  GET  /api/health             - sprawdzenie stanu serwera
  POST /api/upload             - upload pojedynczego pliku MHTML
  POST /api/upload-batch       - upload wielu plików MHTML naraz
  POST /api/audit-folder       - audyt folderu MHTML -> raport zbiorczy na Pulpicie
  POST /api/audit-url          - audyt adresów URL (Edge + axe-core) -> raport zbiorczy na Pulpicie
  POST /api/audit-site         - audyt całego serwisu (sitemap + linki) -> raport zbiorczy na Pulpicie
  POST /api/audit-cancel       - „Przerwij i zapisz”: raport częściowy z dotychczasowych stron
  GET  /api/preloaded          - postęp audytu folderu
  POST /api/analyze/{id}       - uruchom analizę WCAG
  GET  /api/status/{id}        - status analizy (polling)
  GET  /api/report/{id}        - pobierz raport
  GET  /api/export/{id}/{fmt}  - eksport HTML/PDF/JSON/XLSX
"""

from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, Response
from typing import List
from urllib.parse import quote, urlparse
import asyncio
import dataclasses
import os
import re
import secrets
import uuid, time, datetime
from pathlib import Path

from app import __version__
from app.data.report_texts import (
    DECLARATION_STATUSES, ENTITY_PRIVATE, ENTITY_PUBLIC, TOTAL_CRITERIA, violated_criteria,
)
from app.report_generator import generate_html_report, generate_pdf_report

app = FastAPI(
    title="WCAG 2.1 AA Analyzer API",
    description="Lokalna analiza dostępności plików MHTML",
    version=__version__
)

# Token API: desktop.py ustawia losowy przy starcie; tryb dev (start.ps1) podaje go w WCAG_API_TOKEN.
# Bez tokenu API odrzuca wszystko — inna strona w przegladarce nie wysle uploadu/eksportu do serwera.
app.state.api_token = os.environ.get("WCAG_API_TOKEN", "")


@app.middleware("http")
async def require_api_token(request: Request, call_next):
    if request.url.path.startswith("/api"):
        expected = request.app.state.api_token.encode()
        given = request.headers.get("x-app-token", "").encode()
        if not expected or not secrets.compare_digest(given, expected):
            return JSONResponse({"detail": "Brak lub nieprawidłowy token aplikacji."}, status_code=401)
    return await call_next(request)


# Dodany po tokenie = sprawdzany przed nim. Obcy Host (DNS rebinding) -> 400.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

_store: dict = {}
MAX_FILE_SIZE = 50 * 1024 * 1024
MAX_BATCH_FILES = 40

_preloaded_analyses: list[str] = []
_audit_state: dict = {"running": False, "output_dir": None, "error": None, "cancel": False}


def _download_headers(filename: str) -> dict:
    cleaned = re.sub(r"[\r\n\\/]+", "-", filename).strip().strip(".")
    cleaned = cleaned or "raport"
    ascii_fallback = cleaned.encode("ascii", "ignore").decode("ascii")
    ascii_fallback = re.sub(r"[^A-Za-z0-9._ -]+", "-", ascii_fallback).strip()
    ascii_fallback = ascii_fallback or "raport"
    return {
        "Content-Disposition": (
            f'attachment; filename="{ascii_fallback}"; '
            f"filename*=UTF-8''{quote(cleaned, safe='')}"
        )
    }


def _combine_analysis_reports(analysis_ids: List[str]) -> dict:
    reports = []
    for analysis_id in analysis_ids:
        report = _store.get(analysis_id)
        if not report or report.get("status") != "completed":
            raise HTTPException(
                status_code=404,
                detail=f"Raport {analysis_id} nie istnieje lub nie jest zakończony."
            )
        reports.append(report)

    if not reports:
        raise HTTPException(status_code=400, detail="Brak raportów do połączenia.")

    combined_id = str(uuid.uuid4())
    combined_issues = []
    source_reports = []

    for report_index, report in enumerate(reports, start=1):
        filename = report.get("filename", f"plik-{report_index}.mhtml")
        source_reports.append({
            "analysis_id": report.get("analysis_id"),
            "filename": filename,
            "summary": report.get("summary", {}),
        })

        for issue_index, issue in enumerate(report.get("issues", []), start=1):
            combined_issue = dict(issue)
            combined_issue["id"] = f"{report.get('analysis_id', report_index)}-{issue.get('id', issue_index)}"
            combined_issue["source_file"] = filename
            combined_issue["source_analysis_id"] = report.get("analysis_id")
            combined_issues.append(combined_issue)

    summary = _build_summary(combined_issues)

    hosts = [urlparse(r.get("page_url") or "").netloc for r in reports]
    engines = list(dict.fromkeys(r.get("engine") for r in reports if r.get("engine")))
    # „Nie dotyczy?” tylko gdy axe zbadał każdą stronę i na żadnej nie znalazł elementów
    na_sets = [set(r.get("not_applicable") or []) for r in reports]
    na = set.intersection(*na_sets) if all("axe-core" in (r.get("engine") or "") for r in reports) else set()
    combined_report = {
        "site": max(set(hosts) - {""}, key=hosts.count, default=""),  # najczęstszy host
        "analysis_id": combined_id,
        "file_id": None,
        "filename": f"Raport zbiorczy - {len(reports)} plików",
        "status": "completed",
        "progress": 100,
        "analysis_date": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
        "summary": summary,
        "issues": combined_issues,
        "source_reports": source_reports,
        "combined": True,
        "engine": "; ".join(engines),
        "not_applicable": sorted(na),
    }
    _store[combined_id] = combined_report
    return combined_report


def _build_summary(issues: list) -> dict:
    """Buduje słownik summary na podstawie listy Issue (dataclass lub dict). Bez procentu zgodności."""
    def _sev(issue):
        return issue.severity if hasattr(issue, "severity") else issue.get("severity", "")

    sev = [_sev(i) for i in issues]
    return {
        "total_issues":    len(issues),
        "critical_errors": sev.count("critical"),
        "major_errors":    sev.count("major"),
        "minor_errors":    sev.count("minor"),
        "warnings":        sev.count("warning"),
        "failed_criteria": violated_criteria(issues),
        "total_criteria":  TOTAL_CRITERIA,
    }


def _issue_to_dict(issue) -> dict:
    """Konwertuje Issue dataclass do słownika kompatybilnego z API."""
    if isinstance(issue, dict):
        return issue

    affected = []
    for el in (issue.affected_elements or []):
        if isinstance(el, dict):
            affected.append(el)
        else:
            affected.append({
                "tag":          getattr(el, "tag", ""),
                "html_snippet": getattr(el, "html_snippet", ""),
                "html_after":   getattr(el, "html_after", ""),
            })

    return {
        "id":                issue.id,
        "wcag_criterion":    issue.wcag_criterion,
        "severity":          issue.severity,
        "description":       issue.description,
        "recommendation":    issue.recommendation,
        "affected_elements": affected,
        "rule_id":           getattr(issue, "rule_id", ""),
    }


# ----------------------------------------------
# ANALIZA — sync helper (używany przez endpoint i autoload)
# ----------------------------------------------

def _complete(analysis_id: str, audit, page_title: str, page_url: str) -> None:
    _store[analysis_id].update({
        "status":            "completed",
        "progress":          100,
        "analysis_date":     datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
        "summary":           _build_summary(audit.issues),
        "issues":            [_issue_to_dict(i) for i in audit.issues],
        "parsed_html":       audit.html,
        "page_title":        page_title,
        "page_url":          page_url,
        "engine":            audit.engine,
        "missing_resources": audit.missing_resources,
        "not_applicable":    audit.not_applicable,
    })


def _run_analysis_sync(file_id: str, analysis_id: str) -> None:
    """Synchroniczna pipeline analizy WCAG. Zapisuje wynik do _store (bez HTTPException)."""
    try:
        from app.core.browser_audit import audit_mhtml
        from app.core.mhtml_parser import MHTMLParser

        parsed = MHTMLParser().parse(_store[file_id]["content"])
        _complete(analysis_id, audit_mhtml(parsed), parsed.page_title, parsed.url)
    except Exception as exc:
        _store[analysis_id].update({
            "status":       "error",
            "progress":     0,
            "error_detail": str(exc),
        })


def _title(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    return m.group(1).strip() if m else ""


def _new_url_entry(url: str) -> str:
    analysis_id = str(uuid.uuid4())
    _store[analysis_id] = {"analysis_id": analysis_id, "file_id": None, "filename": url,
                           "source_rel_path": url, "status": "pending", "progress": 0,
                           "created_at": time.time(), "preloaded": True}
    _preloaded_analyses.append(analysis_id)
    return analysis_id


CANCELLED = "Nie zbadano: audyt przerwany"


def _run_url_analysis_sync(analysis_id: str, url: str) -> None:
    """Audyt adresu URL w Edge. Błąd (także brak przeglądarki) = strona „nie zbadano”."""
    try:
        from app.core.browser_audit import audit_url

        audit = audit_url(url)
        _complete(analysis_id, audit, _title(audit.html), url)
    except Exception as exc:
        _store[analysis_id].update(status="error", progress=0, error_detail=f"Nie zbadano: {exc}")


# ----------------------------------------------
# AUDYT FOLDERU — analiza wskazanego folderu + raport zbiorczy na Pulpicie
# ----------------------------------------------

SUMMARY_XLSX = "Audyt_WCAG_zbiorczy.xlsx"
SUMMARY_DOCX = "Audyt_WCAG_zbiorczy.docx"
_audit_task: asyncio.Task | None = None  # referencja, by GC nie usunal zadania w tle


def _find_mhtml_files(src: Path) -> list[Path]:
    return sorted(
        p for p in src.rglob("*")
        if p.suffix.lower() in (".mhtml", ".mht") and p.is_file()
    )


def _desktop_dir() -> Path:
    """Pulpit użytkownika — z rejestru, bo może być przeniesiony (np. do OneDrive)."""
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as key:
            return Path(os.path.expandvars(winreg.QueryValueEx(key, "Desktop")[0]))
    except (ImportError, OSError):
        return Path.home() / "Desktop"


def _new_output_dir() -> Path:
    """Tworzy 'Wynik audytu RRRR-MM-DD' na Pulpicie; nie nadpisuje wcześniejszego audytu."""
    base = _desktop_dir() / f"Wynik audytu {datetime.date.today().isoformat()}"
    out, n = base, 2
    while out.exists():
        out = base.with_name(f"{base.name} ({n})")
        n += 1
    out.mkdir(parents=True)
    return out


def _save_audit_summary(analysis_ids: list[str], scope: dict | None = None) -> Path:
    """Zapisuje jeden zbiorczy XLSX i jeden zbiorczy DOCX dla wszystkich ukończonych analiz."""
    from app.services.issue_mapper import (
        IssueMapper, SHARED_PREFIX, all_issue_rows, client_summary, coverage_matrix, group_issues,
        resolve_page_prefix,
    )
    from app.services.xlsx_report_generator import XLSXReportGenerator
    from app.services.docx_report_generator import DOCXReportGenerator

    completed = [a for a in analysis_ids if _store.get(a, {}).get("status") == "completed"]
    if not completed:
        raise RuntimeError("Żadna strona nie została poprawnie przeanalizowana.")

    # Grupy liczone raz; ten sam problem na >=2 stronach = WSPÓLNE (arkusz "Wspólne", jeden wpis w DOCX)
    names = {a: _store[a].get("source_rel_path") or _store[a].get("filename", "") for a in analysis_ids if a in _store}
    groups = group_issues([(a, _store[a].get("issues", [])) for a in completed])
    shared = [g for g in groups if g.shared]

    mapper, pages, used = IssueMapper(), [], {"wspólne"}
    if shared:
        pages.append(mapper.map_page(
            issues=[dataclasses.replace(g.issue, description=(
                f"{g.issue.description}\n\nWystępuje na stronach ({len(g.pages)}): "
                + ", ".join(names[a] for a in g.pages))) for g in shared],
            sheet_name="Wspólne",
            title="Problemy wspólne — ten sam element na co najmniej 2 stronach",
            description="Naprawa w szablonie lub wspólnym komponencie usuwa problem ze wszystkich wymienionych stron.",
            prefix=SHARED_PREFIX,
            shared=True,
        ))
    for index, analysis_id in enumerate(completed, start=1):
        r = _store[analysis_id]
        base = r.get("filename", "raport")
        if base.lower().endswith((".mhtml", ".mht")):
            base = base.rsplit(".", 1)[0]
        else:  # adres URL: host + ścieżka
            base = re.sub(r"^https?://(www\.)?", "", base).rstrip("/")
        # Nazwa arkusza Excel: max 31 znakow, bez []:*?/\ i unikalna
        clean = re.sub(r"[\[\]:*?/\\]", "_", base) or "Analiza"
        sheet, n = clean[:31], 2
        while sheet.lower() in used:
            suffix = f" ({n})"
            sheet = clean[:31 - len(suffix)] + suffix
            n += 1
        used.add(sheet.lower())
        pages.append(mapper.map_page(
            issues=[g.issue for g in groups if g.pages == [analysis_id]],
            sheet_name=sheet,
            title=f"{sheet} — audyt WCAG 2.1 AA",
            description=f"Źródło: {names[analysis_id]} · Silnik: {r.get('engine', '—')}"
                        + (f" · Brakujące zasoby MHTML: {r['missing_resources']}" if r.get("missing_resources") else ""),
            prefix=resolve_page_prefix(index),
        ))

    combined = _combine_analysis_reports(completed)
    combined["issues"] = [
        {**_issue_to_dict(g.issue), "id": f"G{n}", "page_count": len(g.pages),
         "source_file": ", ".join(names[a] for a in g.pages)}
        for n, g in enumerate(groups, start=1)
    ]
    combined["summary"] = _build_summary(combined["issues"])
    combined["not_scanned"] = [{"name": names[a], "reason": _store[a].get("error_detail") or "błąd analizy"}
                               for a in analysis_ids if _store.get(a, {}).get("status") == "error"]
    combined["scope"] = scope or None

    out = _new_output_dir()
    XLSXReportGenerator().generate_file(
        pages, str(out / SUMMARY_XLSX),
        coverage=coverage_matrix(combined["issues"], combined["not_applicable"]),
        client=client_summary(combined),
        all_issues=all_issue_rows([(names[a], _store[a].get("issues", [])) for a in completed]),
        skipped=scope["skipped"] if scope else None,
    )
    DOCXReportGenerator().generate_file(combined, str(out / SUMMARY_DOCX))
    return out


async def _audit_folder(src: Path, files: list[Path]) -> None:
    """Analizuje pliki MHTML ze wskazanego folderu, potem zapisuje raport zbiorczy."""
    semaphore = asyncio.Semaphore(3)

    async def _load_one(path: Path) -> None:
        rel_path = str(path.relative_to(src))
        analysis_id = str(uuid.uuid4())
        _store[analysis_id] = {
            "analysis_id":     analysis_id,
            "file_id":         None,
            "filename":        path.name,
            "source_rel_path": rel_path,
            "status":          "pending",
            "progress":        0,
            "created_at":      time.time(),
            "preloaded":       True,
        }
        _preloaded_analyses.append(analysis_id)

        try:
            content = path.read_bytes()
        except OSError as exc:
            _store[analysis_id].update(status="error", error_detail=f"Nie można odczytać: {exc}")
            return
        if len(content) == 0 or len(content) > MAX_FILE_SIZE:
            _store[analysis_id].update(status="error", error_detail="Plik pusty lub większy niż 50 MB.")
            return

        file_id = str(uuid.uuid4())
        _store[file_id] = {"file_id": file_id, "filename": path.name,
                           "size": len(content), "content": content, "status": "uploaded"}
        _store[analysis_id]["file_id"] = file_id

        async with semaphore:
            if _audit_state["cancel"]:
                _store[analysis_id].update(status="error", error_detail=CANCELLED)
            else:
                await asyncio.to_thread(_run_analysis_sync, file_id, analysis_id)
        _store.pop(file_id, None)  # surowy MHTML nie jest juz potrzebny — zwalniamy pamiec

    await _finish_audit([_load_one(p) for p in files])


async def _audit_urls(urls: list[str]) -> None:
    """Audyt adresów URL w Edge (po dwie strony naraz), potem raport zbiorczy."""
    semaphore = asyncio.Semaphore(2)

    async def _one(url: str) -> None:
        analysis_id = _new_url_entry(url)
        async with semaphore:
            if _audit_state["cancel"]:
                _store[analysis_id].update(status="error", error_detail=CANCELLED)
            else:
                await asyncio.to_thread(_run_url_analysis_sync, analysis_id, url)

    await _finish_audit([_one(u) for u in urls])


async def _audit_site(start: str, owner_consent: bool) -> None:
    """Crawl serwisu (W3) w jednym wątku z jednym Edge; strony trafiają do listy na bieżąco."""
    scope: dict = {}

    def run() -> None:
        from app.core.crawler import crawl

        def on_page(url: str, result) -> None:
            analysis_id = _new_url_entry(url)
            if isinstance(result, Exception):
                _store[analysis_id].update(status="error", progress=0, error_detail=f"Nie zbadano: {result}")
                return
            _complete(analysis_id, result, _title(result.html), url)
            _store[analysis_id].pop("parsed_html", None)  # pamięć nie rośnie z liczbą stron

        scope.update(crawl(start, on_page, owner_consent=owner_consent,
                           should_stop=lambda: _audit_state["cancel"]).as_dict())

    await _finish_audit([asyncio.to_thread(run)], scope)


async def _finish_audit(jobs: list, scope: dict | None = None) -> None:
    try:
        await asyncio.gather(*jobs)
        out = await asyncio.to_thread(_save_audit_summary, list(_preloaded_analyses), scope)
        _audit_state["output_dir"] = str(out)
        print(f"[audyt] Zapisano raport zbiorczy: {out}")
    except Exception as exc:
        _audit_state["error"] = getattr(exc, "detail", None) or str(exc)
        print(f"[audyt] Błąd: {_audit_state['error']}")
    finally:
        _audit_state["running"] = False


# ----------------------------------------------
# HEALTH CHECK
# ----------------------------------------------

@app.get("/api/health")
async def health():
    return {"status": "ok", "version": __version__, "timestamp": time.time()}


# ----------------------------------------------
# UPLOAD MHTML
# ----------------------------------------------

@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in ("mhtml", "mht"):
        raise HTTPException(status_code=400, detail="Dozwolone formaty: .mhtml, .mht")

    file_id = str(uuid.uuid4())
    content = await file.read()

    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Plik jest pusty.")

    if len(content) > MAX_FILE_SIZE:
        size_mb = len(content) / 1024 / 1024
        raise HTTPException(
            status_code=413,
            detail=f"Plik za duży ({size_mb:.2f} MB). Maksimum: 50 MB."
        )

    _store[file_id] = {
        "file_id":  file_id,
        "filename": file.filename,
        "size":     len(content),
        "content":  content,
        "status":   "uploaded",
    }

    return {"file_id": file_id, "filename": file.filename, "size": len(content)}


# ----------------------------------------------
# UPLOAD BATCH
# ----------------------------------------------

@app.post("/api/upload-batch")
async def upload_batch(files: List[UploadFile] = File(...)):
    if not files:
        raise HTTPException(status_code=400, detail="Brak plików w zadaniu.")

    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(
            status_code=400,
            detail=f"Zbyt dużo plików. Maksymalna liczba to {MAX_BATCH_FILES}."
        )

    results = []

    for upload in files:
        filename = upload.filename or ""
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

        if ext not in ("mhtml", "mht"):
            results.append({"filename": filename, "error": "Nieprawidłowy format pliku. Dozwolone: .mhtml, .mht"})
            continue

        content = await upload.read()

        if len(content) == 0:
            results.append({"filename": filename, "error": "Plik jest pusty."})
            continue

        if len(content) > MAX_FILE_SIZE:
            size_mb = len(content) / 1024 / 1024
            results.append({"filename": filename, "error": f"Plik za duży ({size_mb:.2f} MB). Maksimum: 50 MB."})
            continue

        file_id = str(uuid.uuid4())
        _store[file_id] = {
            "file_id":  file_id,
            "filename": filename,
            "size":     len(content),
            "content":  content,
            "status":   "uploaded",
        }
        results.append({"file_id": file_id, "filename": filename, "size": len(content)})

    successful = [r for r in results if "file_id" in r]
    if not successful:
        raise HTTPException(
            status_code=400,
            detail={"message": "Żaden plik nie przeszedł walidacji.", "files": results}
        )

    return {"uploaded": len(successful), "total": len(results), "files": results}


# ----------------------------------------------
# ANALIZA WCAG — PELNY PIPELINE
# ----------------------------------------------

@app.post("/api/analyze/{file_id}")
async def analyze(file_id: str):
    if file_id not in _store:
        raise HTTPException(status_code=404, detail="Plik nie znaleziony")

    analysis_id = str(uuid.uuid4())
    _store[analysis_id] = {
        "analysis_id": analysis_id,
        "file_id":     file_id,
        "filename":    _store[file_id]["filename"],
        "status":      "pending",
        "progress":    0,
        "created_at":  time.time(),
    }

    await asyncio.to_thread(_run_analysis_sync, file_id, analysis_id)

    if _store[analysis_id]["status"] == "error":
        raise HTTPException(
            status_code=500,
            detail=f"Błąd analizy WCAG: {_store[analysis_id].get('error_detail', '')}"
        )

    return {"analysis_id": analysis_id, "status": "completed"}


# ----------------------------------------------
# AUDYT FOLDERU — start + lista analiz z folderu
# ----------------------------------------------

@app.post("/api/audit-folder")
async def audit_folder(payload: dict):
    """Uruchamia w tle audyt wszystkich plików MHTML ze wskazanego folderu."""
    global _audit_task
    path = payload.get("path") if isinstance(payload, dict) else None
    if not isinstance(path, str) or not path.strip():
        raise HTTPException(status_code=400, detail="Pole path musi być ścieżka do folderu.")
    src = Path(path)
    if not src.is_dir():
        raise HTTPException(status_code=400, detail=f"Folder nie istnieje: {path}")
    if _audit_state["running"]:
        raise HTTPException(status_code=409, detail="Audyt już trwa. Poczekaj na jego zakończenie.")

    files = _find_mhtml_files(src)
    if not files:
        raise HTTPException(status_code=400, detail="W folderze nie ma plików .mhtml ani .mht.")

    _preloaded_analyses.clear()
    _audit_state.update(running=True, output_dir=None, error=None, cancel=False)
    _audit_task = asyncio.create_task(_audit_folder(src, files))
    return {"files": len(files)}


MAX_URLS = 100


@app.post("/api/audit-url")
async def audit_url_endpoint(payload: dict):
    """Audyt w tle jednego adresu (url) lub listy (urls). Adresy lokalne i prywatne są odrzucane."""
    global _audit_task
    from app.core.browser_audit import blocked_reason

    raw = payload.get("urls", payload.get("url")) if isinstance(payload, dict) else None
    raw = [raw] if isinstance(raw, str) else raw
    if not isinstance(raw, list) or not all(isinstance(u, str) for u in raw):
        raise HTTPException(status_code=400, detail="Podaj adres (url) albo listę adresów (urls).")
    urls = list(dict.fromkeys(u.strip() for u in raw if u.strip()))
    if not urls:
        raise HTTPException(status_code=400, detail="Lista adresów jest pusta.")
    if len(urls) > MAX_URLS:
        raise HTTPException(status_code=400, detail=f"Najwyżej {MAX_URLS} adresów w jednym audycie.")
    for u in urls:
        if reason := await asyncio.to_thread(blocked_reason, u):
            raise HTTPException(status_code=400, detail=f"Adres {u} odrzucony: {reason}.")
    if _audit_state["running"]:
        raise HTTPException(status_code=409, detail="Audyt już trwa. Poczekaj na jego zakończenie.")

    _preloaded_analyses.clear()
    _audit_state.update(running=True, output_dir=None, error=None, cancel=False)
    _audit_task = asyncio.create_task(_audit_urls(urls))
    return {"urls": len(urls)}


@app.post("/api/audit-site")
async def audit_site_endpoint(payload: dict):
    """Audyt całego serwisu od adresu startowego (sitemap.xml, potem linki na tym samym hoście)."""
    global _audit_task
    from app.core.browser_audit import blocked_reason
    from app.core.crawler import clean_url

    raw = payload.get("url") if isinstance(payload, dict) else None
    start = clean_url(raw) if isinstance(raw, str) else None
    if not start:
        raise HTTPException(status_code=400, detail="Podaj adres startowy serwisu (http lub https).")
    if reason := await asyncio.to_thread(blocked_reason, start):
        raise HTTPException(status_code=400, detail=f"Adres {start} odrzucony: {reason}.")
    if _audit_state["running"]:
        raise HTTPException(status_code=409, detail="Audyt już trwa. Poczekaj na jego zakończenie.")

    _preloaded_analyses.clear()
    _audit_state.update(running=True, output_dir=None, error=None, cancel=False)
    _audit_task = asyncio.create_task(_audit_site(start, payload.get("owner_consent") is True))
    return {"start": start}


@app.post("/api/audit-cancel")
async def audit_cancel():
    """„Przerwij i zapisz”: kolejne strony nie są badane, Edge jest zamykany, raport częściowy zostaje zapisany."""
    from app.core.browser_audit import kill_browser_processes

    if not _audit_state["running"]:
        raise HTTPException(status_code=409, detail="Żaden audyt nie trwa.")
    _audit_state["cancel"] = True
    await asyncio.to_thread(kill_browser_processes)
    return {"cancelled": True}


@app.get("/api/preloaded")
async def get_preloaded():
    """Zwraca analizy bieżącego audytu folderu i jego stan (running / output_dir / error)."""
    result = []
    for analysis_id in _preloaded_analyses:
        r = _store.get(analysis_id)
        if not r:
            continue
        result.append({
            "analysis_id":   r["analysis_id"],
            "filename":      r.get("filename", ""),
            "status":        r.get("status", "pending"),
            "progress":      r.get("progress", 0),
            "analysis_date": r.get("analysis_date"),
            "summary":       r.get("summary"),
            "engine":        r.get("engine"),
            "error_detail":  r.get("error_detail"),
        })
    return {"preloaded": result, "total": len(result), **_audit_state}


# ----------------------------------------------
# STATUS
# ----------------------------------------------

@app.get("/api/status/{analysis_id}")
async def get_status(analysis_id: str):
    if analysis_id not in _store or "analysis_id" not in _store[analysis_id]:
        raise HTTPException(status_code=404, detail="Analiza nie znaleziona")
    r = _store[analysis_id]
    return {
        "analysis_id": r["analysis_id"],
        "status":      r["status"],
        "progress":    r.get("progress", 0),
    }


# ----------------------------------------------
# RAPORT
# ----------------------------------------------

@app.get("/api/report/{analysis_id}")
async def get_report(analysis_id: str):
    r = _store.get(analysis_id)
    if not r or r.get("status") != "completed":
        raise HTTPException(status_code=404, detail="Raport niedostępny")
    # Nie zwracamy surowego HTML do klienta (moze byc duzy)
    safe = {k: v for k, v in r.items() if k not in ("content", "parsed_html")}
    return safe


@app.post("/api/report/{analysis_id}/declaration-status")
async def set_declaration_status(analysis_id: str, payload: dict):
    """Status deklaracji wybrany przez audytora; null = do uzupełnienia. Serwer pilnuje reguł „zgodna”."""
    r = _store.get(analysis_id)
    if not r or r.get("status") != "completed":
        raise HTTPException(status_code=404, detail="Raport niedostępny")
    status = payload.get("status") if isinstance(payload, dict) else None
    if status is not None and status not in DECLARATION_STATUSES:
        raise HTTPException(status_code=400, detail="Nieznany status deklaracji.")
    if status == "zgodna":
        if violated_criteria(r.get("issues", [])):
            raise HTTPException(status_code=400, detail="Status „zgodna” jest niedostępny: testy automatyczne wykryły naruszenia.")
        if payload.get("manual_verified") is not True:
            raise HTTPException(status_code=400, detail="Status „zgodna” wymaga potwierdzenia weryfikacji ręcznej.")
    r["declaration_status"] = status
    return {"declaration_status": status}


@app.post("/api/report/{analysis_id}/entity-type")
async def set_entity_type(analysis_id: str, payload: dict):
    """Rodzaj podmiotu: publiczny (ustawa z 2019 r.) albo prywatny (EAA) — zmienia podstawę prawną w raportach."""
    r = _store.get(analysis_id)
    if not r or r.get("status") != "completed":
        raise HTTPException(status_code=404, detail="Raport niedostępny")
    entity = payload.get("entity_type") if isinstance(payload, dict) else None
    if entity not in (ENTITY_PUBLIC, ENTITY_PRIVATE):
        raise HTTPException(status_code=400, detail="Rodzaj podmiotu: publiczny albo prywatny.")
    r["entity_type"] = entity
    return {"entity_type": entity}


@app.post("/api/reports/combine")
async def combine_reports(payload: dict):
    analysis_ids = payload.get("analysis_ids") if isinstance(payload, dict) else None
    if not isinstance(analysis_ids, list):
        raise HTTPException(status_code=400, detail="Pole analysis_ids musi być lista.")
    analysis_ids = [str(item) for item in analysis_ids if item]
    if len(analysis_ids) > MAX_BATCH_FILES:
        raise HTTPException(
            status_code=400,
            detail=f"Można połączyć maksymalnie {MAX_BATCH_FILES} raportów."
        )
    return _combine_analysis_reports(analysis_ids)


# ----------------------------------------------
# EKSPORT: html / pdf / json / xlsx
# ----------------------------------------------

@app.get("/api/export/{analysis_id}/{format}")
async def export_report(analysis_id: str, format: str):
    """
    Eksportuje raport z analizy WCAG jako:
      - html  - Deklaracja dostępności (HTML, embedded CSS)
      - pdf   - Deklaracja dostępności (PDF, ReportLab, A4)
      - json  - Surowe dane analizy (JSON)
      - xlsx  - Arkusz audytu WCAG 2.1 AA (Excel)
      - docx  - Raport audytu WCAG 2.1 AA (Word)
      - md    - Zbiorczy raport audytowy (Markdown, material do raportu Word)
    """
    if format not in ("html", "pdf", "json", "xlsx", "docx", "md"):
        raise HTTPException(status_code=400, detail="Dozwolone formaty: html, pdf, json, xlsx, docx, md")

    r = _store.get(analysis_id)
    if not r or r.get("status") != "completed":
        raise HTTPException(status_code=404, detail="Analiza nie znaleziona lub nie zakończona.")

    # JSON
    if format == "json":
        import json
        safe = {k: v for k, v in r.items() if k not in ("content", "parsed_html")}
        return Response(
            content=json.dumps(safe, ensure_ascii=False, indent=2),
            media_type="application/json",
            headers=_download_headers(f"deklaracja-wcag-{analysis_id[:8]}.json")
        )

    # HTML
    if format == "html":
        try:
            html_bytes = generate_html_report(r)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Błąd generowania HTML: {exc}")

        filename = r.get("filename", "raport").rsplit(".", 1)[0]
        return Response(
            content=html_bytes,
            media_type="text/html; charset=utf-8",
            headers=_download_headers(f"deklaracja-{filename[:40]}.html")
        )

    # PDF
    if format == "pdf":
        try:
            pdf_bytes = generate_pdf_report(r)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Błąd generowania PDF: {exc}")

        filename = r.get("filename", "raport").rsplit(".", 1)[0]
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers=_download_headers(f"deklaracja-{filename[:40]}.pdf")
        )

    # XLSX
    if format == "xlsx":
        try:
            from app.services.issue_mapper import IssueMapper, client_summary, coverage_matrix, resolve_page_prefix
            from app.services.xlsx_report_generator import XLSXReportGenerator
            from app.services.focus_order_analyzer import FocusOrderAnalyzer

            filename_base = r.get("filename", "raport").rsplit(".", 1)[0]
            sheet_name    = filename_base[:31] or "Analiza"
            prefix        = resolve_page_prefix(1)

            # Analiza kolejnosci fokusa — wymaga HTML z pliku MHTML
            focus_steps = None
            raw_html = r.get("parsed_html")
            if raw_html:
                try:
                    from bs4 import BeautifulSoup
                    soup = BeautifulSoup(raw_html, "lxml")
                    focus_steps = FocusOrderAnalyzer().analyze(soup)
                except Exception:
                    focus_steps = None  # fokus nie blokuje generowania raportu

            mapper = IssueMapper()
            page   = mapper.map_page(
                issues=r.get("issues", []),
                sheet_name=sheet_name,
                title=f"{sheet_name} -- audyt WCAG 2.1 AA",
                description=f"Plik źródłowy: {r.get('filename', '')}",
                prefix=prefix,
            )

            gen        = XLSXReportGenerator()
            xlsx_bytes = gen.generate_bytes([page], focus_steps=focus_steps,
                                            coverage=coverage_matrix(r.get("issues", []), r.get("not_applicable") or ()),
                                            client=client_summary(r))

        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Błąd generowania XLSX: {exc}")

        filename_base = r.get("filename", "raport").rsplit(".", 1)[0]
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers=_download_headers(f"Audyt_WCAG_{filename_base[:30]}.xlsx")
        )

    # DOCX
    if format == "docx":
        try:
            from app.services.docx_report_generator import DOCXReportGenerator
            docx_bytes = DOCXReportGenerator().generate_bytes(r)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Błąd generowania DOCX: {exc}")

        filename_base = r.get("filename", "raport").rsplit(".", 1)[0]
        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers=_download_headers(f"Audyt_WCAG_{filename_base[:30]}.docx")
        )

    # MD (zbiorczy raport audytowy — dla pojedynczej analizy: lista [r])
    if format == "md":
        try:
            from app.services.markdown_report_generator import MarkdownReportGenerator
            md_bytes = MarkdownReportGenerator().generate_bytes([r])
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Błąd generowania MD: {exc}")

        filename_base = r.get("filename", "raport").rsplit(".", 1)[0]
        return Response(
            content=md_bytes,
            media_type="text/markdown; charset=utf-8",
            headers=_download_headers(f"Audyt_WCAG_{filename_base[:30]}.md")
        )
