import hashlib, hmac, secrets
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db import session
from app.db.models import LoginSession, User

router = APIRouter(prefix="/auth")
ROLES = ("viewer", "contributor", "reviewer")

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def current_user(authorization: str = Header(""), db: Session = Depends(session.get_db)):
    found = db.get(LoginSession, digest(authorization.removeprefix("Bearer ")))
    if not found or found.expires < datetime.utcnow():
        raise HTTPException(401, "Sign in required")
    return db.get(User, found.user_id)

def require(user, *roles):
    if user.role not in roles:
        raise HTTPException(403, "Your role cannot do this")

class Login(BaseModel):
    username: str
    password: str

@router.post("/login")
def login(body: Login, db: Session = Depends(session.get_db)):
    user = db.scalar(select(User).where(User.username == body.username))
    if not user or not hmac.compare_digest(user.password, hash_password(body.password, user.password.split("$")[0])):
        raise HTTPException(401, "Wrong username or password")
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=digest(token), user_id=user.id, expires=datetime.utcnow() + timedelta(hours=8)))
    db.commit()
    return {"token": token, "username": user.username, "role": user.role}
