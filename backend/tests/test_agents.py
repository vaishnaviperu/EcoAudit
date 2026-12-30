import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.agents import graph as g
from app.db import session
from app.db.models import Base
from app.main import app
from app.rag import answer, store

HIT = {"document_id": "d", "document_name": "r.md", "page": None, "section": "S", "text": "Log pH daily."}
OUT = {"Plan": g.Plan(topics=["water"]),
       "Requirements": g.Requirements(requirements=[g.Requirement(
            text="Log pH",
            source=1,
            responsible_party="facility",
            obligation_type="facility_duty",
            applicability="confirmed"
        ),
                                                    g.Requirement(text="bad", source=9)]),
       "Mapping": g.Mapping(relevant=[1], summary="log", missing=[]),
       "Verdict": g.Verdict(status="potential_gap", explanation="gaps", sources=[1]),
       "Risk": g.Risk(severity=4, environmental_impact=4, urgency=4, likelihood=4, rationale="x", uncertainties=[]),
       "Action": g.Action(action="Log daily", priority="high", role="EHS", timeline_days=7, rationale="x")}
BASE = {"audit_id": "a", "owner_id": "local", "objective": "Check water", "jurisdiction": ""}

@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    monkeypatch.setattr(answer, "generate", lambda system, prompt, schema: OUT[schema.__name__])
    monkeypatch.setattr(store, "search", lambda *a, **k: [HIT])

def test_each_agent():
    state = dict(BASE, **g.orchestrator(BASE))
    state.update(g.researcher(state))
    assert [r["id"] for r in state["requirements"]] == ["R1"]  # invalid source dropped
    state.update(g.evidence_analyst(dict(BASE, requirement=state["requirements"][0])))
    state.update(g.auditor(state))
    assert state["findings"][0]["status"] == "potential_gap"
    state.update(g.risk_assessor(state))
    assert state["risks"][0]["level"] == "high"
    assert g.recommender(state)["actions"][0]["role"] == "EHS"


def test_applicability_assessor_marks_verified_false_trigger_not_applicable(monkeypatch):
    req = {
        "id": "R1",
        "text": "Facilities that discharge effluent shall file a quarterly report.",
        "responsible_party": "facility",
        "applicability": "conditional",
        "trigger_condition": "discharge effluent",
        "citation": HIT,
    }
    evidence = {
        "requirement_id": "R1",
        "passages": [dict(HIT, text="Verified site description: no effluent is discharged.")],
        "missing": [],
    }
    monkeypatch.setattr(
        g, "ask",
        lambda task, data, schema: g.ApplicabilityAssessment(
            status="not_applicable",
            explanation="Verified site evidence establishes no effluent discharge.",
            sources=[1],
        ),
    )
    result = g.applicability_assessor({
        "requirements": [req],
        "evidence": [evidence],
    })
    assert result["requirements"][0]["applicability_status"] == "not_applicable"
    finding = g.auditor({
        "requirements": result["requirements"],
        "evidence": [evidence],
    })["findings"][0]
    assert finding["status"] == "not_applicable"
    assert len(finding["citations"]) == 2


def test_applicability_assessor_keeps_unverified_trigger_unknown():
    req = {
        "id": "R1",
        "text": "The occupier shall keep signed manifests.",
        "responsible_party": "occupier",
        "applicability": "conditional",
        "trigger_condition": "hazardous waste consignment",
        "citation": HIT,
    }
    result = g.applicability_assessor({
        "requirements": [req],
        "evidence": [{
            "requirement_id": "R1",
            "passages": [],
            "missing": ["Verify whether facility is the occupier."],
        }],
    })
    assert result["requirements"][0]["applicability_status"] == "unknown"



def test_missing_evidence_is_not_non_compliance():
    req = {"id": "R1", "text": "x", "citation": HIT}
    state = {"requirements": [req], "evidence": [{"requirement_id": "R1", "passages": [], "missing": []}]}
    assert g.auditor(state)["findings"][0]["status"] == "insufficient_evidence"

@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path}/t.db")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(session, "SessionLocal", sessionmaker(engine, expire_on_commit=False))
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "database_url", "sqlite://")
    return TestClient(app)

def start(client):
    return "/api/v1/audits/" + client.post("/api/v1/audits/start", json={"objective": "Check water logs"}).json()["id"]

def test_workflow_with_approval(client):
    url = start(client)
    assert client.get(url + "/status").json()["status"] == "awaiting_approval"
    assert {r["agent"] for r in client.get(url + "/agents").json()} == {
        "orchestrator", "researcher", "evidence_analyst", "applicability_assessor", "auditor", "risk_assessor", "recommender"}
    assert client.get(url + "/findings").json()["actions"]
    assert client.post(url + "/approval", json={"decision": "approve"}).status_code == 202
    assert client.get(url + "/status").json()["status"] == "approved"
    assert client.post(url + "/approval", json={"decision": "approve"}).status_code == 409

def test_no_regulations_goes_to_review(client, monkeypatch):
    monkeypatch.setattr(store, "search", lambda *a, **k: [])
    url = start(client)
    assert client.get(url + "/status").json()["status"] == "awaiting_approval"
    assert len(client.get(url + "/agents").json()) == 2

def test_failure_then_retry_resumes(client, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError
    monkeypatch.setattr(store, "search", broken)
    url = start(client)
    assert client.get(url + "/status").json()["status"] == "failed"
    monkeypatch.setattr(store, "search", lambda *a, **k: [HIT])
    client.post(url + "/retry")
    assert client.get(url + "/status").json()["status"] == "awaiting_approval"
    names = [r["agent"] for r in client.get(url + "/agents").json()]
    assert names.count("orchestrator") == 1 and names.count("researcher") == 2


def test_insufficient_evidence_risk_is_undetermined():
    state = {
        "findings": [{
            "requirement_id": "R1",
            "requirement": "Maintain hazardous waste records",
            "status": "insufficient_evidence",
            "explanation": "No records were supplied.",
            "missing": ["Waste register", "Manifest"],
        }]
    }
    result = g.risk_assessor(state)
    risk = result["risks"][0]

    assert risk["level"] == "undetermined"
    assert risk["score"] is None
    assert risk["severity"] is None
    assert risk["environmental_impact"] is None
    assert risk["urgency"] is None
    assert risk["confidence"] == "low"


def test_undetermined_risk_recommends_evidence_collection():
    state = {
        "findings": [{
            "requirement_id": "R1",
            "requirement": "Maintain hazardous waste records",
            "status": "insufficient_evidence",
            "missing": ["Waste register"],
        }],
        "risks": [{
            "requirement_id": "R1",
            "level": "undetermined",
            "score": None,
        }],
    }
    result = g.recommender(state)
    action = result["actions"][0]

    assert action["type"] == "evidence_collection"
    assert "evidence" in action["action"].lower()


def test_audit_list_endpoint(client):
    url = start(client)
    response = client.get("/api/v1/audits")

    assert response.status_code == 200
    assert any(item["id"] == url.rsplit("/", 1)[-1] for item in response.json())


def test_common_facility_requirement_applicability_is_downgraded():
    req = g.Requirement(
        text="The operator of common facility or occupier of a captive facility shall maintain Form 3 records.",
        source=1,
        responsible_party="operator",
        obligation_type="facility_duty",
        applicability="confirmed",
    )
    applicability, trigger = g.conservative_applicability(
        req, "Assess the fictional Greenfield Components facility."
    )
    assert applicability == "unknown"
    assert "common or captive" in trigger


def test_authorisation_condition_requires_context():
    req = g.Requirement(
        text="The person authorised shall implement Emergency Response Procedure for which this authorisation is being granted.",
        source=1,
        responsible_party="authorised_user",
        obligation_type="facility_duty",
        applicability="confirmed",
    )
    applicability, trigger = g.conservative_applicability(
        req, "Assess the facility's hazardous waste management."
    )
    assert applicability == "unknown"
    assert "authorisation" in trigger.lower()


def test_explicit_authorisation_context_preserves_applicability():
    req = g.Requirement(
        text="The person authorised shall implement Emergency Response Procedure for which this authorisation is being granted.",
        source=1,
        responsible_party="authorised_user",
        obligation_type="facility_duty",
        applicability="confirmed",
    )
    applicability, _ = g.conservative_applicability(
        req,
        "Assess the applicable authorisation condition for this facility."
    )
    assert applicability == "confirmed"


def test_conditional_requirement_is_not_promoted():
    req = g.Requirement(
        text="Where an accident occurs, the occupier shall report it.",
        source=1,
        responsible_party="occupier",
        obligation_type="conditional_duty",
        applicability="conditional",
        trigger_condition="Where an accident occurs",
    )
    applicability, trigger = g.conservative_applicability(
        req, "Assess hazardous waste management."
    )
    assert applicability == "conditional"
    assert trigger == "Where an accident occurs"


def test_researcher_semantic_deduplication_preserves_distinct_duties(monkeypatch):
    requirements = g.Requirements(requirements=[
        g.Requirement(
            text="The facility shall segregate waste at source.",
            source=1,
            responsible_party="facility",
            obligation_type="facility_duty",
            applicability="confirmed",
            domain="waste",
        ),
        g.Requirement(
            text="The facility must segregate waste at source.",
            source=1,
            responsible_party="facility",
            obligation_type="facility_duty",
            applicability="confirmed",
            domain="waste",
        ),
        g.Requirement(
            text="The facility shall maintain waste records.",
            source=1,
            responsible_party="facility",
            obligation_type="facility_duty",
            applicability="confirmed",
            domain="waste",
        ),
        g.Requirement(
            text="The facility shall segregate waste at source.",
            source=1,
            responsible_party="facility",
            obligation_type="conditional_duty",
            applicability="conditional",
            trigger_condition="When the facility generates solid waste",
            domain="waste",
        ),
    ])

    monkeypatch.setattr(
        answer, "generate",
        lambda system, prompt, schema: requirements
    )
    monkeypatch.setattr(store, "search", lambda *a, **k: [HIT])

    state = dict(BASE, topics=["solid waste segregation"])
    result = g.researcher(state)
    extracted = result["requirements"]

    assert len(extracted) == 3
    assert any("segregate waste" in r["text"].lower() for r in extracted)
    assert any("maintain waste records" in r["text"].lower() for r in extracted)
    assert any(
        r["applicability"] == "conditional"
        and r["trigger_condition"] == "When the facility generates solid waste"
        for r in extracted
    )
    assert all(r["citation"]["document_id"] == HIT["document_id"] for r in extracted)
