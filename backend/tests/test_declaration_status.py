"""US-010: status deklaracji wybiera audytor; serwer odrzuca „zgodna” przy naruszeniach i bez potwierdzenia."""
import io

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app import main
from app.data.report_texts import STATUS_TBD
from app.main import app

H = {"X-App-Token": "t"}
VIOLATION = {"id": "i1", "wcag_criterion": "1.1.1 Treść nietekstowa", "severity": "critical",
             "description": "Brak alt.", "recommendation": "Dodaj alt.", "affected_elements": []}


@pytest.fixture
def client():
    saved = app.state.api_token
    app.state.api_token = "t"
    main._store["clean"] = {"status": "completed", "filename": "a.mhtml", "issues": [],
                            "summary": main._build_summary([])}
    main._store["dirty"] = {"status": "completed", "filename": "b.mhtml", "issues": [VIOLATION],
                            "summary": main._build_summary([VIOLATION])}
    yield TestClient(app, base_url="http://127.0.0.1")
    app.state.api_token = saved
    main._store.pop("clean"), main._store.pop("dirty")


def _set(client, rid, **body):
    return client.post(f"/api/report/{rid}/declaration-status", json=body, headers=H)


def test_compliant_rejected_when_violations(client):
    assert _set(client, "dirty", status="zgodna", manual_verified=True).status_code == 400
    assert main._store["dirty"].get("declaration_status") is None


def test_compliant_requires_manual_confirmation(client):
    assert _set(client, "clean", status="zgodna").status_code == 400
    assert _set(client, "clean", status="zgodna", manual_verified=True).status_code == 200


def test_unknown_status_rejected(client):
    assert _set(client, "dirty", status="w pełni zgodna").status_code == 400


def test_choice_goes_to_exports_and_null_resets(client):
    assert _set(client, "dirty", status="częściowo zgodna").status_code == 200
    html = client.get("/api/export/dirty/html", headers=H).content.decode()
    assert "<b>częściowo zgodna</b>" in html
    docx = Document(io.BytesIO(client.get("/api/export/dirty/docx", headers=H).content))
    assert any("Status deklaracji: częściowo zgodna" in p.text for p in docx.paragraphs)
    assert client.get("/api/export/dirty/pdf", headers=H).content.startswith(b"%PDF")

    assert _set(client, "dirty", status=None).status_code == 200
    assert STATUS_TBD in client.get("/api/export/dirty/html", headers=H).content.decode()


# --- G3: podmiot publiczny vs prywatny (EAA) ---

def test_entity_type_changes_legal_basis(client):
    assert client.post("/api/report/dirty/entity-type", json={"entity_type": "inny"}, headers=H).status_code == 400
    html = client.get("/api/export/dirty/html", headers=H).content.decode()
    assert "EAA" not in html  # domyślnie podmiot publiczny

    assert client.post("/api/report/dirty/entity-type", json={"entity_type": "prywatny"}, headers=H).status_code == 200
    html = client.get("/api/export/dirty/html", headers=H).content.decode()
    assert "nie dotyczy" in html and "26 kwietnia 2024" in html
    docx = Document(io.BytesIO(client.get("/api/export/dirty/docx", headers=H).content))
    cells = [c.text for t in docx.tables for r in t.rows for c in r.cells]
    assert "Rodzaj podmiotu" in cells and any("EAA" in c for c in cells)
    assert client.get("/api/export/dirty/pdf", headers=H).content.startswith(b"%PDF")
