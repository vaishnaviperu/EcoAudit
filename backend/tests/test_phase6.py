from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.db import session
from app.db.models import Base, User, OrganisationMembership
from app.main import app
from app.workflow.auth import current_user, current_organisation

def test_register_roles_logout_and_dashboard(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path}/t.db")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(session, "SessionLocal", sessionmaker(engine, expire_on_commit=False))
    app.dependency_overrides.pop(current_user, None)
    app.dependency_overrides.pop(current_organisation, None)
    c, cred = TestClient(app), {"username": "asha", "password": "long-password-1"}
    for url in ("/api/v1/documents", "/api/v1/dashboard", "/api/v1/audits"):
        assert c.get(url).status_code == 401
    registered = c.post("/api/v1/auth/register", json=cred)
    assert registered.status_code == 201
    assert registered.json()["role"] == "organisation_admin"
    assert c.post("/api/v1/auth/register", json=cred).status_code == 409
    c.headers["Authorization"] = "Bearer " + c.post("/api/v1/auth/login", json=cred).json()["token"]
    assert c.get("/api/v1/dashboard").json()["findings"] == []
    assert c.get("/api/v1/risks").json() == []
    assert c.put("/api/v1/organisation", json={"name": "Acme"}).status_code == 200
    assert c.put("/api/v1/organisation", json={"name": "Acme"}).status_code == 200
    assert c.get("/api/v1/organisation").json()["name"] == "Acme"
    assert c.post("/api/v1/auth/logout").status_code == 204
    assert c.get("/api/v1/auth/me").status_code == 401
