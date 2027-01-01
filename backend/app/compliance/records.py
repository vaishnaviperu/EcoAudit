from sqlalchemy import select
from app.db.models import ComplianceFinding, RiskAssessment

FACTORS = ("severity", "likelihood", "environmental_impact", "urgency")

def save(db, audit):
    """Write findings once per audit; later approval runs do not duplicate them."""
    if db.scalar(select(ComplianceFinding.id).where(ComplianceFinding.audit_id == audit.id).limit(1)):
        return
    requirements = {r["id"]: r for r in audit.result.get("requirements", [])}
    risks = {r["requirement_id"]: r for r in audit.result.get("risks", [])}
    for f in audit.result.get("findings", []):
        row = ComplianceFinding(
            audit_id=audit.id,
            organisation_id=audit.organisation_id,
            ref=f["requirement_id"],
            domain=requirements[f["requirement_id"]].get("domain", "other"), status=f["status"],
            requirement=f["requirement"], explanation=f["explanation"], missing=f.get("missing", []),
            source=f["citations"][0], evidence=f["citations"][1:])
        db.add(row)
        db.flush()
        if risk := risks.get(f["requirement_id"]):
            db.add(RiskAssessment(
                finding_id=row.id,
                organisation_id=audit.organisation_id,
                origin="agent",
                score=risk["score"],
                level=risk["level"],
                                  factors={k: risk.get(k) for k in FACTORS}, rationale=risk["rationale"]))
