"""US-004: lokalne API wymaga tokenu X-App-Token i odrzuca obcy nagłówek Host."""
import pytest
from fastapi.testclient import TestClient

from app.main import app

TOKEN = "test-token"


@pytest.fixture
def client():
    # starlette State nie znosi monkeypatch.setattr (cofanie usuwa atrybut), więc ręcznie
    saved = app.state.api_token
    app.state.api_token = TOKEN
    yield TestClient(app, base_url="http://127.0.0.1")
    app.state.api_token = saved


def test_api_without_token_is_401(client):
    assert client.get("/api/health").status_code == 401


def test_api_with_wrong_token_is_401(client):
    assert client.get("/api/health", headers={"X-App-Token": "zly"}).status_code == 401


def test_api_with_token_is_200(client):
    assert client.get("/api/health", headers={"X-App-Token": TOKEN}).status_code == 200


def test_upload_without_token_is_401(client):
    # zwykły multipart bez preflightu z obcej strony — nie może dojść do analizy
    r = client.post("/api/upload", files={"file": ("a.mhtml", b"x", "multipart/related")})
    assert r.status_code == 401


def test_foreign_host_is_400(client):
    r = client.get("/api/health", headers={"X-App-Token": TOKEN, "Host": "evil.example"})
    assert r.status_code == 400


def test_non_api_path_needs_no_token(client):
    assert client.get("/docs").status_code == 200


def test_no_configured_token_rejects_everything(client):
    app.state.api_token = ""
    assert client.get("/api/health", headers={"X-App-Token": ""}).status_code == 401
