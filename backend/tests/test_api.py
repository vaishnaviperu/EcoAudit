import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from app.core.config import get_settings
from app.db import session
from app.main import app
from app.services import qdrant

client = TestClient(app)

def test_health():
    assert client.get("/api/v1/health").json() == {"status": "ok"}

def test_info_hides_key():
    body = client.get("/api/v1/system/info").json()
    assert "gemini_api_key" not in body and body["name"] == "EcoAudit AI"

@pytest.mark.parametrize("db_ok,code", [(True, 200), (False, 503)])
def test_ready(monkeypatch, db_ok, code):
    def db():
        if not db_ok:
            raise ConnectionError
    monkeypatch.setattr(session, "check_database", db)
    monkeypatch.setattr(qdrant, "check_qdrant", lambda: None)
    assert client.get("/api/v1/health/ready").status_code == code

def test_gemini_without_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr(""))
    assert client.post("/api/v1/system/gemini-check").status_code == 503

def test_cors():
    r = client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
