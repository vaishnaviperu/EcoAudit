import uuid
from typing import Literal
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select, update
from sqlalchemy.orm import Session
from app.agents import runner
from app.db import session
from app.db.models import AgentExecution, AuditRun
from app.workflow.auth import current_organisation

router = APIRouter(prefix="/audits")

class Start(BaseModel):
    objective: str = Field(min_length=10, max_length=1000)
    jurisdiction: str = Field("", max_length=100)

class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    comment: str = Field("", max_length=1000)

def find(db, audit_id, organisation_id):
    audit = db.scalar(select(AuditRun).where(AuditRun.id == audit_id, AuditRun.organisation_id == organisation_id))
    if not audit:
        raise HTTPException(404, "Audit not found")
    return audit

def claim(db, audit_id, expected, organisation_id):
    """Atomic status change so two requests cannot resume the same audit."""
    find(db, audit_id, organisation_id)
    changed = db.execute(update(AuditRun).where(AuditRun.id == audit_id, AuditRun.organisation_id == organisation_id, AuditRun.status == expected)
                         .values(status="queued")).rowcount
    db.commit()
    if not changed:
        raise HTTPException(409, f"Audit is not {expected}")

@router.get("")
def list_audits(membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    rows = db.scalars(
        select(AuditRun)
        .where(AuditRun.organisation_id == membership.organisation_id)
        .order_by(desc(AuditRun.created_at))
        .limit(50)
    )
    return [
        {
            "id": a.id,
            "objective": a.objective,
            "jurisdiction": a.jurisdiction,
            "status": a.status,
            "error": a.error,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "approval": a.result.get("approval"),
        }
        for a in rows
    ]


@router.post("/start", status_code=202)
def start(
    body: Start,
    tasks: BackgroundTasks,
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    audit = AuditRun(
        id=str(uuid.uuid4()),
        owner_id="local",
        organisation_id=membership.organisation_id,
        **body.model_dump(),
    )
    db.add(audit)
    db.commit()
    tasks.add_task(runner.run, audit.id)
    return {"id": audit.id, "status": "queued"}

@router.get("/{audit_id}/status")
def status(audit_id: str, membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    a = find(db, audit_id, membership.organisation_id)
    return {"id": a.id, "status": a.status, "error": a.error, "approval": a.result.get("approval")}

@router.get("/{audit_id}/agents")
def agents(audit_id: str, membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    find(db, audit_id, membership.organisation_id)
    rows = db.scalars(select(AgentExecution).where(AgentExecution.audit_id == audit_id, AgentExecution.organisation_id == membership.organisation_id).order_by(AgentExecution.id))
    return [{k: getattr(r, k) for k in ("agent", "status", "output", "error", "started_at", "finished_at")}
            for r in rows]

@router.get("/{audit_id}/findings")
def findings(audit_id: str, membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    result = find(db, audit_id, membership.organisation_id).result
    return {k: result.get(k, []) for k in ("requirements", "findings", "risks", "actions")}

@router.post("/{audit_id}/approval", status_code=202)
def approve(audit_id: str, body: Decision, tasks: BackgroundTasks, membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    claim(db, audit_id, "awaiting_approval", membership.organisation_id)
    tasks.add_task(runner.run, audit_id, "resume", body.model_dump())
    return {"status": "queued"}

@router.post("/{audit_id}/retry", status_code=202)
def retry(audit_id: str, tasks: BackgroundTasks, membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    claim(db, audit_id, "failed", membership.organisation_id)
    tasks.add_task(runner.run, audit_id, "retry")
    return {"status": "queued"}
