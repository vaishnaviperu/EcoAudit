from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.compliance.scoring import score_risk
from app.db import session
from app.db.models import AuditRun, ComplianceFinding as F, RiskAssessment as R
from app.workflow.auth import current_organisation

router = APIRouter(prefix="/compliance")
LABELS = {"supported": "Evidence sufficient", "potential_gap": "Potential compliance gap",
          "non_compliance_indicator": "Non-compliance indicator",
          "insufficient_evidence": "Insufficient evidence", "not_applicable": "Not applicable"}

def row(obj):
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}

def owned(organisation_id):
    return select(F).join(AuditRun, F.audit_id == AuditRun.id).where(
        AuditRun.organisation_id == organisation_id,
        F.organisation_id == organisation_id,
    )

def find(db, finding_id, organisation_id):
    finding = db.scalar(owned(organisation_id).where(F.id == finding_id))
    if not finding:
        raise HTTPException(404, "Finding not found")
    return finding

@router.get("/summary")
def summary(audit_id: str = "", membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    """Counts over all stored findings; risk level is each finding's latest assessment."""
    query = owned(membership.organisation_id)
    if audit_id:
        query = query.where(F.audit_id == audit_id)
    ids = query.with_only_columns(F.id)
    latest = select(func.max(R.id)).where(R.finding_id.in_(ids), R.organisation_id == membership.organisation_id).group_by(R.finding_id)
    levels = dict(db.execute(select(R.level, func.count()).where(R.id.in_(latest), R.organisation_id == membership.organisation_id).group_by(R.level)).all())
    cells = db.execute(query.with_only_columns(F.domain, F.status, func.count()).group_by(F.domain, F.status)).all()
    return {"total": sum(n for _, _, n in cells), "risk_assessed": sum(levels.values()), "risk_levels": levels,
            "cells": [{"domain": d, "status": s, "count": n} for d, s, n in cells]}

@router.get("/findings")
def findings(audit_id: str = "", domain: str = "", status: str = "", membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    query = owned(membership.organisation_id).order_by(F.id.desc())
    for column, value in ((F.audit_id, audit_id), (F.domain, domain), (F.status, status)):
        if value:
            query = query.where(column == value)
    return [{**row(f), "label": LABELS[f.status]} for f in db.scalars(query.limit(200))]

@router.get("/findings/{finding_id}")
def finding(finding_id: int, membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    f = find(db, finding_id, membership.organisation_id)
    history = db.scalars(select(R).where(R.finding_id == f.id, R.organisation_id == membership.organisation_id).order_by(R.id))
    return {**row(f), "label": LABELS[f.status], "risk_history": [row(r) for r in history]}

class Factors(BaseModel):
    severity: int = Field(ge=1, le=5)
    likelihood: int = Field(ge=1, le=5)
    environmental_impact: int = Field(ge=1, le=5)
    urgency: int = Field(ge=1, le=5)
    rationale: str = Field(min_length=5, max_length=2000)

@router.post("/findings/{finding_id}/risk", status_code=201)
def assess(finding_id: int, body: Factors, membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    f = find(db, finding_id, membership.organisation_id)
    factors = body.model_dump(exclude={"rationale"})
    score, level = score_risk(*factors.values())
    risk = R(finding_id=f.id, organisation_id=membership.organisation_id, origin="reviewer", factors=factors, score=score, level=level, rationale=body.rationale)
    db.add(risk)
    db.commit()
    return row(risk)
