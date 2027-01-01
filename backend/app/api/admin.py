import re
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import session
from app.db.models import (
    AuditRun,
    ComplianceFinding as F,
    Document,
    Item,
    LoginSession,
    Organisation,
    OrganisationMembership,
    RiskAssessment as R,
    User,
)
from app.workflow.auth import (
    current_user,
    current_organisation,
    digest,
    hash_password,
    require_organisation_role,
)

router = APIRouter()


def guard(
    request: Request,
    user=Depends(current_user),
    membership=Depends(current_organisation),
):
    if (
        membership.role == "viewer"
        and request.method != "GET"
        and not request.url.path.endswith("/rag/query")
    ):
        raise HTTPException(403, "Your organisation role is read-only")
    return membership


class Register(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[\w.-]+$")
    password: str = Field(min_length=10, max_length=200)
    organisation_name: str = Field(default="My Organisation", min_length=2, max_length=200)
    jurisdiction: str = Field(default="", max_length=100)


@router.post("/auth/register", status_code=201)
def register(body: Register, db: Session = Depends(session.get_db)):
    if not get_settings().allow_registration:
        raise HTTPException(403, "Registration is disabled")
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise HTTPException(409, "Username is taken")

    base = re.sub(r"[^a-z0-9]+", "-", body.organisation_name.lower()).strip("-")
    base = base[:90].strip("-") or "organisation"
    slug = base
    suffix = 1
    while db.scalar(select(Organisation.id).where(Organisation.slug == slug)):
        suffix += 1
        slug = f"{base[:90]}-{suffix}"

    org = Organisation(
        name=body.organisation_name,
        jurisdiction=body.jurisdiction,
        slug=slug,
        status="active",
    )
    db.add(org)
    db.flush()

    user = User(
        username=body.username,
        password=hash_password(body.password),
        role="viewer",
    )
    db.add(user)
    db.flush()

    membership = OrganisationMembership(
        user_id=user.id,
        organisation_id=org.id,
        role="organisation_admin",
        status="active",
    )
    db.add(membership)
    db.commit()

    return {
        "username": user.username,
        "role": membership.role,
        "organisation": {"id": org.id, "name": org.name, "slug": org.slug},
    }


@router.get("/auth/me")
def me(
    user=Depends(current_user),
    db: Session = Depends(session.get_db),
):
    rows = db.execute(
        select(OrganisationMembership, Organisation)
        .join(Organisation, Organisation.id == OrganisationMembership.organisation_id)
        .where(
            OrganisationMembership.user_id == user.id,
            OrganisationMembership.status == "active",
            Organisation.status == "active",
        )
        .order_by(Organisation.name)
    ).all()

    return {
        "username": user.username,
        "platform_admin": bool(user.is_platform_admin),
        "organisations": [
            {
                "id": membership.organisation_id,
                "name": org.name,
                "slug": org.slug,
                "role": membership.role,
            }
            for membership, org in rows
        ],
    }


@router.post("/auth/logout", status_code=204)
def logout(
    authorization: str = Header(""),
    db: Session = Depends(session.get_db),
):
    found = db.get(LoginSession, digest(authorization.removeprefix("Bearer ")))
    if found:
        db.delete(found)
        db.commit()


def latest_risks(db, organisation_id):
    newest = (
        select(func.max(R.id))
        .where(R.organisation_id == organisation_id)
        .group_by(R.finding_id)
    )
    return db.execute(
        select(R, F)
        .join(F, R.finding_id == F.id)
        .where(
            R.id.in_(newest),
            R.organisation_id == organisation_id,
            F.organisation_id == organisation_id,
        )
        .order_by(R.score.desc())
    ).all()


@router.get("/risks")
def risks(
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    return [
        {
            "finding_id": f.id,
            "requirement": f.requirement,
            "domain": f.domain,
            "level": r.level,
            "score": r.score,
            "factors": r.factors,
            "rationale": r.rationale,
        }
        for r, f in latest_risks(db, membership.organisation_id)
    ]


@router.get("/dashboard")
def dashboard(
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    org_id = membership.organisation_id

    def counts(column, query):
        rows = db.execute(query.with_only_columns(column, func.count()).group_by(column))
        return [{"name": key, "count": number} for key, number in rows]

    audits = select(AuditRun).where(AuditRun.organisation_id == org_id)
    findings = select(F).where(F.organisation_id == org_id)
    levels = [risk.level for risk, _ in latest_risks(db, org_id)]

    return {
        "documents": counts(
            Document.status,
            select(Document).where(Document.organisation_id == org_id),
        ),
        "audits": counts(AuditRun.status, audits),
        "findings": counts(F.status, findings),
        "risks": [
            {"name": key, "count": levels.count(key)}
            for key in sorted(set(levels))
        ],
        "actions": counts(
            Item.status,
            select(Item).where(
                Item.organisation_id == org_id,
                Item.kind == "action",
            ),
        ),
    }


class Org(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    jurisdiction: str = Field("", max_length=100)


@router.get("/organisation")
def get_org(
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    org = db.get(Organisation, membership.organisation_id)
    if not org:
        raise HTTPException(404, "Organisation not found")
    return {"name": org.name, "jurisdiction": org.jurisdiction}


@router.put("/organisation")
def put_org(
    body: Org,
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    require_organisation_role(membership, "organisation_admin")
    org = db.get(Organisation, membership.organisation_id)
    if not org:
        raise HTTPException(404, "Organisation not found")
    org.name = body.name
    org.jurisdiction = body.jurisdiction
    db.commit()
    return {"name": org.name, "jurisdiction": org.jurisdiction}


@router.get("/users")
def users(
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    require_organisation_role(membership, "organisation_admin")
    rows = db.execute(
        select(User, OrganisationMembership)
        .join(OrganisationMembership, OrganisationMembership.user_id == User.id)
        .where(
            OrganisationMembership.organisation_id == membership.organisation_id,
            OrganisationMembership.status == "active",
        )
        .order_by(User.id)
    ).all()
    return [
        {"id": user.id, "username": user.username, "role": member.role}
        for user, member in rows
    ]


class Role(BaseModel):
    role: str = Field(pattern="^(viewer|contributor|reviewer)$")


@router.patch("/users/{user_id}")
def set_role(
    user_id: int,
    body: Role,
    user=Depends(current_user),
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    require_organisation_role(membership, "organisation_admin")
    target = db.scalar(
        select(OrganisationMembership).where(
            OrganisationMembership.user_id == user_id,
            OrganisationMembership.organisation_id == membership.organisation_id,
            OrganisationMembership.status == "active",
        )
    )
    if not target or target.user_id == user.id:
        raise HTTPException(409, "Choose another active organisation member")
    target.role = body.role
    db.commit()
    return {"id": target.user_id, "role": target.role}
