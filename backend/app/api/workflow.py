from datetime import date
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.api.audits import find as find_audit
from app.api.compliance import find as find_finding, owned
from app.db import session
from app.db.models import (
    AuditRun, ComplianceFinding, Document, Event, Item, FindingReassessment
)
from app.compliance.reassessment import reassess_finding
from app.workflow.auth import current_user, current_organisation, require_organisation_role
from app.workflow.report import build

router = APIRouter()
REVIEW, DO = ("reviewer",), ("contributor", "reviewer")
# (kind, status, decision): (new status, roles)
MOVES = {
    ("action", "draft", "submit"): ("pending_approval", DO),
    ("action", "pending_approval", "approve"): ("approved", REVIEW),
    ("action", "pending_approval", "reject"): ("rejected", REVIEW),
    ("action", "approved", "start"): ("in_progress", DO),
    ("action", "in_progress", "progress"): ("in_progress", DO),
    ("action", "in_progress", "submit_evidence"): ("evidence_submitted", DO),
    ("action", "evidence_submitted", "accept_completion"): ("completed", REVIEW),
    ("action", "evidence_submitted", "reject_completion"): ("in_progress", REVIEW),
    ("request", "open", "submit_evidence"): ("submitted", DO),
    ("request", "rejected", "submit_evidence"): ("submitted", DO),
    ("request", "submitted", "accept"): ("accepted", REVIEW),
    ("request", "submitted", "reject"): ("rejected", REVIEW),
    **{("finding", s, d): (n, REVIEW) for s in ("pending_review", "approved", "rejected")
       for d, n in (("approve", "approved"), ("reject", "rejected"), ("comment", s))},
}

def allowed(kind, status, membership):
    return [d for (k, s, d), (_, roles) in MOVES.items() if k == kind and s == status and ("reviewer" if membership.role == "organisation_admin" else membership.role) in roles]

def review_status(db, finding_id, organisation_id):
    last = db.scalar(select(Event.new).where(Event.organisation_id == organisation_id, Event.kind == "finding", Event.target_id == str(finding_id))
                     .order_by(Event.id.desc()).limit(1))
    return last or "pending_review"

def log(db, user, membership, kind, target, decision, comment, previous, new, evidence=None):
    db.add(Event(organisation_id=membership.organisation_id, kind=kind, target_id=str(target), username=user.username, role=membership.role, decision=decision,
                 comment=comment, previous=previous, new=new, evidence=evidence or {}))

def show(item, membership):
    due = item.data.get("due_date")
    return {"id": item.id, "kind": item.kind, "finding_id": item.finding_id, "status": item.status,
            "origin": item.origin, "created_by": item.created_by, **item.data,
            "overdue": bool(due and due < date.today().isoformat()
                            and item.status not in ("completed", "rejected", "accepted")),
            "allowed": allowed(item.kind, item.status, membership)}

class NewItem(BaseModel):
    kind: Literal["action", "request"]
    finding_id: int
    description: str = Field(min_length=5, max_length=2000)
    priority: Literal["critical", "high", "medium", "low"] = "medium"
    role: str = Field(min_length=2, max_length=100)
    due_date: date
    outcome: str = Field("", max_length=1000)
    required_evidence: str = Field("", max_length=1000)
    reason: str = Field("", max_length=1000)

@router.post("/workflow/items", status_code=201)
def create(body: NewItem, user=Depends(current_user), membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    require_organisation_role(membership, *(("contributor", "reviewer", "organisation_admin") if body.kind == "action" else ("reviewer", "organisation_admin")))
    find_finding(db, body.finding_id, membership.organisation_id)
    item = Item(organisation_id=membership.organisation_id, kind=body.kind, finding_id=body.finding_id, created_by=user.username,
                status="draft" if body.kind == "action" else "open",
                data=body.model_dump(mode="json", exclude={"kind", "finding_id"}))
    db.add(item)
    db.flush()
    log(db, user, membership, body.kind, item.id, "create", "", "", item.status)
    db.commit()
    return show(item, membership)

@router.post("/workflow/findings/{finding_id}/generate", status_code=201)
def generate(finding_id: int, user=Depends(current_user), membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    """Copy the recommendation agent's suggestion into an unapproved draft."""
    require_organisation_role(membership, "contributor", "reviewer", "organisation_admin")
    finding = find_finding(db, finding_id, membership.organisation_id)
    suggestions = db.get(AuditRun, finding.audit_id).result.get("actions", [])
    s = next((a for a in suggestions if a["requirement_id"] == finding.ref), None)
    if not s:
        raise HTTPException(404, "The agents made no recommendation for this finding")
    if db.scalar(select(Item.id).where(Item.organisation_id == membership.organisation_id, Item.finding_id == finding.id, Item.origin == "ai").limit(1)):
        raise HTTPException(409, "Draft already created")
    item = Item(organisation_id=membership.organisation_id, kind="action", finding_id=finding.id, status="draft", origin="ai", created_by=user.username,
                data={"description": s["action"], "priority": s["priority"], "role": s["role"],
                      "timeline_days": s["timeline_days"], "due_date": None})
    db.add(item)
    db.flush()
    log(db, user, membership, "action", item.id, "create", "From AI recommendation", "", "draft")
    db.commit()
    return show(item, membership)

class Edit(BaseModel):
    description: str = Field(min_length=5, max_length=2000)
    priority: Literal["critical", "high", "medium", "low"]
    role: str = Field(min_length=2, max_length=100)
    due_date: date
    outcome: str = Field(min_length=3, max_length=1000)
    required_evidence: str = Field(min_length=3, max_length=1000)

def get_item(db, item_id, organisation_id):
    item = db.scalar(select(Item).where(Item.id == item_id, Item.organisation_id == organisation_id))
    if not item:
        raise HTTPException(404, "Item not found")
    find_finding(db, item.finding_id, organisation_id)
    return item

@router.patch("/workflow/items/{item_id}")
def edit(item_id: int, body: Edit, user=Depends(current_user), membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    require_organisation_role(membership, "contributor", "reviewer", "organisation_admin")
    item = get_item(db, item_id, membership.organisation_id)
    if item.kind != "action" or item.status != "draft":
        raise HTTPException(409, "Only draft actions can be edited")
    item.data = {**item.data, **body.model_dump(mode="json")}
    log(db, user, membership, "action", item.id, "edit", "", "draft", "draft", item.data)
    db.commit()
    return show(item, membership)

class Decision(BaseModel):
    decision: str
    comment: str = Field("", max_length=1000)
    document_id: str = ""

@router.post("/workflow/{kind}/{target}/decision")
def decide(kind: Literal["action", "request", "finding"], target: int, body: Decision,
           user=Depends(current_user), membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    if kind == "finding":
        find_finding(db, target, membership.organisation_id)
        previous = review_status(db, target, membership.organisation_id)
    else:
        item = get_item(db, target, membership.organisation_id)
        if item.kind != kind:
            raise HTTPException(404, "Item not found")
        previous = item.status
    move = MOVES.get((kind, previous, body.decision))
    if not move:
        raise HTTPException(409, f"Cannot {body.decision} from {previous}")
    roles = ("reviewer", "organisation_admin") if "reviewer" in move[1] else ("contributor", "reviewer", "organisation_admin")
    require_organisation_role(membership, *roles)
    if body.decision in ("reject", "reject_completion", "comment", "progress") and not body.comment.strip():
        raise HTTPException(422, "A comment is required")
    if body.decision == "submit" and not all(item.data.get(k) for k in ("due_date", "outcome", "required_evidence")):
        raise HTTPException(422, "Edit the draft first: due date, outcome and required evidence are needed")
    evidence = {}
    if body.decision == "submit_evidence":
        doc = db.scalar(select(Document).where(Document.id == body.document_id, Document.organisation_id == membership.organisation_id))
        if not doc or doc.status != "completed":
            raise HTTPException(422, "Choose a processed document as evidence")
        evidence = {"document_id": doc.id, "filename": doc.filename, "sha256": doc.sha256}
    if kind != "finding":
        changed = db.execute(update(Item).where(Item.id == target, Item.organisation_id == membership.organisation_id, Item.status == previous)
                             .values(status=move[0])).rowcount
        if not changed:
            raise HTTPException(409, "Changed by someone else; refresh")
    log(db, user, membership, kind, target, body.decision, body.comment, previous, move[0], evidence)
    db.commit()
    return {"status": move[0]}

@router.get("/workflow/queue")
def queue(user=Depends(current_user), membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    findings = []
    for f in db.scalars(owned(membership.organisation_id).order_by(ComplianceFinding.id.desc()).limit(100)):
        status = review_status(db, f.id, membership.organisation_id)
        findings.append({"id": f.id, "audit_id": f.audit_id, "requirement": f.requirement,
                         "classification": f.status, "status": status,
                         "allowed": allowed("finding", status, membership)})
    return {"findings": findings,
            "items": [show(i, membership) for i in db.scalars(select(Item).where(Item.organisation_id == membership.organisation_id).order_by(Item.id.desc()).limit(200))]}

@router.get("/workflow/history")
def history(user=Depends(current_user), membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    rows = db.scalars(select(Event).where(Event.organisation_id == membership.organisation_id).order_by(Event.id.desc()).limit(100))
    return [{c.name: getattr(e, c.name) for c in e.__table__.columns} for e in rows]

@router.get("/reports/{audit_id}.pdf")
def report(audit_id: str, user=Depends(current_user), membership=Depends(current_organisation), db: Session = Depends(session.get_db)):
    audit = find_audit(db, audit_id, membership.organisation_id)
    if audit.status in ("queued", "running"):
        raise HTTPException(409, "Audit is still running")
    return Response(build(db, audit), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="audit-{audit.id}.pdf"'})


class ReassessmentRequest(BaseModel):
    document_id: str = Field(min_length=1, max_length=36)


class ReassessmentDecision(BaseModel):
    decision: Literal["accept", "reject"]
    comment: str = Field("", max_length=1000)


@router.get("/workflow/findings/{finding_id}/reassessments")
def reassessment_history(
    finding_id: int,
    user=Depends(current_user),
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    """Return persisted AI reassessments for one owned finding."""
    find_finding(db, finding_id, membership.organisation_id)
    rows = db.scalars(
        select(FindingReassessment)
        .where(FindingReassessment.finding_id == finding_id, FindingReassessment.organisation_id == membership.organisation_id)
        .order_by(FindingReassessment.created_at.desc())
    ).all()

    return [
        {
            "id": row.id,
            "finding_id": row.finding_id,
            "document_id": row.document_id,
            "assessment_status": row.status,
            "review_status": row.review_status,
            "explanation": row.explanation,
            "missing": row.missing,
            "citations": row.citations,
            "decided_by": row.decided_by,
            "decision_comment": row.decision_comment,
            "created_at": row.created_at,
        }
        for row in rows
    ]


@router.post("/workflow/findings/{finding_id}/reassess", status_code=201)
def create_reassessment(
    finding_id: int,
    body: ReassessmentRequest,
    user=Depends(current_user),
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    """Create a pending AI reassessment from an accepted evidence request."""
    require_organisation_role(membership, "reviewer", "organisation_admin")

    finding = find_finding(db, finding_id, membership.organisation_id)

    document = db.scalar(select(Document).where(Document.id == body.document_id, Document.organisation_id == membership.organisation_id))
    if not document:
        raise HTTPException(404, "Document not found")

    if document.status != "completed":
        raise HTTPException(422, "Document processing is not completed")

    # Require an accepted request for this finding and submitted document.
    requests = db.scalars(
        select(Item).where(
            Item.organisation_id == membership.organisation_id,
            Item.kind == "request",
            Item.finding_id == finding.id,
            Item.status == "accepted",
        )
    ).all()

    valid_request = False
    for request_item in requests:
        submitted_events = db.scalars(
            select(Event).where(
                Event.organisation_id == membership.organisation_id,
                Event.kind == "request",
                Event.target_id == str(request_item.id),
                Event.decision == "submit_evidence",
            )
        ).all()

        submitted = any(
            (event.evidence or {}).get("document_id") == document.id
            for event in submitted_events
        )

        if submitted:
            valid_request = True
            break

    if not valid_request:
        raise HTTPException(
            409,
            "An accepted evidence request linked to this document is required",
        )

    result = reassess_finding(finding, document)

    reassessment = FindingReassessment(
        organisation_id=membership.organisation_id,
        finding_id=finding.id,
        document_id=document.id,
        status=result["status"],
        explanation=result["explanation"],
        missing=result["missing"],
        citations=result["citations"],
        reviewer=user.username,
        reviewer_comment="",
        review_status="pending",
    )

    db.add(reassessment)
    db.commit()
    db.refresh(reassessment)

    return {
        "id": reassessment.id,
        "finding_id": reassessment.finding_id,
        "document_id": reassessment.document_id,
        "assessment_status": reassessment.status,
        "review_status": reassessment.review_status,
        "explanation": reassessment.explanation,
        "missing": reassessment.missing,
        "citations": reassessment.citations,
    }


@router.post("/workflow/reassessments/{reassessment_id}/review")
def decide_reassessment(
    reassessment_id: int,
    body: ReassessmentDecision,
    user=Depends(current_user),
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    """Approve or reject an AI reassessment as a separate reviewer decision."""
    require_organisation_role(membership, "reviewer", "organisation_admin")

    reassessment = db.scalar(select(FindingReassessment).where(FindingReassessment.id == reassessment_id, FindingReassessment.organisation_id == membership.organisation_id))
    if not reassessment:
        raise HTTPException(404, "Reassessment not found")

    finding = find_finding(db, reassessment.finding_id, membership.organisation_id)

    if reassessment.review_status != "pending":
        raise HTTPException(409, "This reassessment has already been reviewed")

    if body.decision == "accept":
        finding.status = reassessment.status
        finding.explanation = reassessment.explanation
        finding.missing = reassessment.missing
        finding.evidence = [
            *(finding.evidence or []),
            *reassessment.citations,
        ]

    reassessment.review_status = (
        "accepted" if body.decision == "accept" else "rejected"
    )
    reassessment.decided_by = user.username
    reassessment.decision_comment = body.comment

    log(
        db,
        user,
        membership,
        "reassess",
        reassessment.id,
        body.decision,
        body.comment,
        "pending",
        reassessment.review_status,
        {"finding_id": finding.id, "document_id": reassessment.document_id},
    )

    db.commit()

    return {
        "id": reassessment.id,
        "finding_id": finding.id,
        "assessment_status": reassessment.status,
        "review_status": reassessment.review_status,
        "finding_status": finding.status,
        "decided_by": reassessment.decided_by,
    }
