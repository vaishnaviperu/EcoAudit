import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.agents import graph as g
from app.compliance.records import save
from app.compliance.scoring import score_risk
from app.db import session
from app.db.models import AuditRun, Base, Organisation
from app.main import app
from eval.run_scenarios import SCENARIOS, run

@pytest.mark.parametrize("case", SCENARIOS, ids=lambda c: c["domain"])
def test_scenario_pipeline(case, monkeypatch):
    """Scripted model: checks wiring and safety rules, not model accuracy."""
    def fake(task, data, schema):
        if schema is g.Requirements:
            return g.Requirements(requirements=[g.Requirement(
                text=case["rule"], source=1, applicability="confirmed", domain=case["domain"])])
        if schema is g.Mapping:
            return g.Mapping(relevant=[1], summary="", missing=[])
        return g.Verdict(status=case["expected"], explanation="scripted", sources=[1])
    monkeypatch.setattr(g, "ask", fake)
    finding = run(case)[0]
    assert finding["status"] == case["expected"]
    assert len(finding["citations"]) == (2 if case["evidence"] else 1)

def test_score_weights_and_bounds():
    assert score_risk(5, 1, 5, 1) == (3.4, "medium")
    with pytest.raises(ValueError):
        score_risk(6, 1, 1, 1)

def test_persistence_traceability_and_history(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path}/t.db")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(session, "SessionLocal", sessionmaker(engine, expire_on_commit=False))
    source = {"document_name": "r.md", "version": "2", "effective_date": "2026-01-01"}
    result = {"requirements": [{"id": "R1", "domain": "water"}],
              "findings": [{"requirement_id": "R1", "requirement": "x", "status": "potential_gap",
                            "explanation": "y", "citations": [source, {"document_name": "a"}, {"document_name": "b"}]}]}
    with session.SessionLocal() as db:
        db.add(Organisation(id=1, name="Test Organisation", slug="test-organisation", status="active"))
        db.flush()
        audit = AuditRun(id="a", organisation_id=1, owner_id="local", objective="o", result=result)
        db.add(audit)
        save(db, audit)
        save(db, audit)
        db.commit()
    client = TestClient(app)
    rows = client.get("/api/v1/compliance/findings?domain=water").json()
    assert len(rows) == 1 and rows[0]["source"]["effective_date"] == "2026-01-01" and len(rows[0]["evidence"]) == 2
    url = f"/api/v1/compliance/findings/{rows[0]['id']}"
    body = {"severity": 4, "likelihood": 4, "environmental_impact": 4, "urgency": 4, "rationale": "reviewed"}
    for _ in range(2):
        assert client.post(url + "/risk", json=body).status_code == 201
    assert len(client.get(url).json()["risk_history"]) == 2
    summary = client.get("/api/v1/compliance/summary").json()
    assert summary["total"] == 1 and summary["risk_levels"] == {"high": 1}  # latest only
    assert summary["risk_assessed"] == 1
    assert summary["cells"] == [{"domain": "water", "status": "potential_gap", "count": 1}]
    assert client.get("/api/v1/compliance/summary?audit_id=none").json() == {
        "total": 0, "risk_assessed": 0, "risk_levels": {}, "cells": []}


def test_general_waste_generator_applicability_unknown_without_profile():
    requirement = g.Requirement(
        text="Every waste generator shall segregate solid waste at source.",
        source=1,
        applicability="confirmed",
        domain="waste",
    )

    applicability, trigger = g.conservative_applicability(
        requirement,
        "Assess the facility's solid waste management practices.",
    )

    assert applicability == "unknown"
    assert "generates solid waste" in trigger


def test_general_waste_generator_applicability_preserved_with_profile():
    requirement = g.Requirement(
        text="Every waste generator shall segregate solid waste at source.",
        source=1,
        applicability="confirmed",
        domain="waste",
    )

    applicability, trigger = g.conservative_applicability(
        requirement,
        "The facility generates solid waste.",
    )

    assert applicability == "confirmed"


def test_bulk_generator_applicability_unknown_without_classification():
    requirement = g.Requirement(
        text="Every bulk waste generator shall submit annual returns.",
        source=1,
        applicability="conditional",
        domain="reporting",
    )

    applicability, trigger = g.conservative_applicability(
        requirement,
        "Assess solid waste management practices.",
    )

    assert applicability == "unknown"
    assert "bulk waste generator classification" in trigger


def test_bulk_generator_applicability_preserved_with_classification():
    requirement = g.Requirement(
        text="Every bulk waste generator shall submit annual returns.",
        source=1,
        applicability="confirmed",
        domain="reporting",
    )

    applicability, trigger = g.conservative_applicability(
        requirement,
        "The facility is a confirmed bulk waste generator.",
    )

    assert applicability == "confirmed"


@pytest.mark.parametrize(
    "text, objective, expected_trigger",
    [
        (
            "Construction and demolition waste shall be separately handled.",
            "Assess the facility's waste management.",
            "construction and demolition waste",
        ),
        (
            "Horticulture waste shall be separately handled.",
            "Assess the facility's waste management.",
            "horticulture or garden waste",
        ),
        (
            "An occupier generating biomedical waste shall follow applicable rules.",
            "Assess the facility's waste management.",
            "Biomedical Waste Management Rules",
        ),
    ],
)
def test_special_waste_applicability_requires_facility_context(
    text, objective, expected_trigger
):
    requirement = g.Requirement(
        text=text,
        source=1,
        applicability="conditional",
        domain="waste",
    )

    applicability, trigger = g.conservative_applicability(
        requirement, objective
    )

    assert applicability == "unknown"
    assert expected_trigger.lower() in trigger.lower()
