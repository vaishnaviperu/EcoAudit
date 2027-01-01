import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import session
from app.db.models import (
    LoginSession,
    Organisation,
    OrganisationMembership,
    User,
)

router = APIRouter(prefix="/auth")

ROLES = ("viewer", "contributor", "reviewer")
ORGANISATION_ROLES = (
    "organisation_admin",
    "reviewer",
    "contributor",
    "viewer",
)


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.scrypt(
        password.encode(),
        salt=bytes.fromhex(salt),
        n=2**14,
        r=8,
        p=1,
    ).hex()


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(
    authorization: str = Header(""),
    db: Session = Depends(session.get_db),
):
    token = authorization.removeprefix("Bearer ").strip()

    if not token:
        raise HTTPException(401, "Sign in required")

    found = db.get(LoginSession, digest(token))

    if not found or found.expires < datetime.utcnow():
        raise HTTPException(401, "Sign in required")

    user = db.get(User, found.user_id)

    if not user:
        raise HTTPException(401, "Sign in required")

    return user


def current_organisation(
    user: User = Depends(current_user),
    organisation_id: int | None = Header(
        default=None,
        alias="X-Organisation-ID",
    ),
    db: Session = Depends(session.get_db),
):
    """
    Resolve the user's active organisation membership.

    The organisation ID is only a selector. Access is always verified
    against the authenticated user's active membership.
    """

    query = (
        select(OrganisationMembership)
        .join(
            Organisation,
            Organisation.id == OrganisationMembership.organisation_id,
        )
        .where(
            OrganisationMembership.user_id == user.id,
            OrganisationMembership.status == "active",
            Organisation.status == "active",
        )
    )

    if organisation_id is not None:
        query = query.where(
            OrganisationMembership.organisation_id == organisation_id
        )

    memberships = list(db.scalars(query).all())

    if not memberships:
        raise HTTPException(
            403,
            "No active membership found for this organisation",
        )

    if organisation_id is None and len(memberships) > 1:
        raise HTTPException(
            400,
            "Multiple organisations available. Select one using X-Organisation-ID.",
        )

    return memberships[0]


def require(user, *roles):
    """Legacy global-role check retained during migration."""
    if user.role not in roles:
        raise HTTPException(403, "Your role cannot do this")


def require_organisation_role(membership, *roles):
    """Check the role assigned within the active organisation."""
    if membership.role not in roles:
        raise HTTPException(
            403,
            "Your organisation role cannot do this",
        )


class Login(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: Login, db: Session = Depends(session.get_db)):
    user = db.scalar(
        select(User).where(User.username == body.username)
    )

    if not user or not hmac.compare_digest(
        user.password,
        hash_password(body.password, user.password.split("$")[0]),
    ):
        raise HTTPException(401, "Wrong username or password")

    token = secrets.token_urlsafe(32)

    db.add(
        LoginSession(
            token_hash=digest(token),
            user_id=user.id,
            expires=datetime.utcnow() + timedelta(hours=8),
        )
    )
    db.commit()

    return {
        "token": token,
        "username": user.username,
        "role": user.role,
    }
