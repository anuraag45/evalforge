import hashlib
import secrets
from datetime import timedelta
from argon2 import PasswordHasher
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from .db import Session, Credential, Membership, Project, User, now
from .configuration import reserved_demo_email

passwords = PasswordHasher()
bearer = HTTPBearer(auto_error=False)


def get_db():
    with Session() as db:
        yield db


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue(db, user_id, project_id=None, name="session"):
    token = ("ef_" if project_id else "efs_") + secrets.token_urlsafe(32)
    key = Credential(
        user_id=user_id,
        project_id=project_id,
        name=name,
        digest=digest(token),
        expires_at=None if project_id else now() + timedelta(hours=12),
    )
    db.add(key)
    db.flush()
    return key, token


def authenticate(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db=Depends(get_db)):
    if not credentials:
        raise HTTPException(401, "Authentication required")
    key = db.scalar(
        select(Credential).where(Credential.digest == digest(credentials.credentials), Credential.revoked == False)
    )
    if not key or (key.expires_at and key.expires_at < now()):
        raise HTTPException(401, "Invalid or expired credential")
    user = db.get(User, key.user_id)
    if not user or reserved_demo_email(user.email):
        raise HTTPException(401, "Invalid or expired credential")
    return key


def member(db, key, workspace_id, owner=False):
    if key.project_id:
        raise HTTPException(403, "Session required")
    membership = db.scalar(
        select(Membership).where(Membership.workspace_id == workspace_id, Membership.user_id == key.user_id)
    )
    if not membership or (owner and membership.role != "owner"):
        raise HTTPException(404, "Workspace not found")
    return membership


def project(db, key, project_id):
    obj = db.get(Project, project_id)
    if not obj or (key.project_id and project_id != key.project_id):
        raise HTTPException(404, "Project not found")
    membership = db.scalar(
        select(Membership).where(Membership.workspace_id == obj.workspace_id, Membership.user_id == key.user_id)
    )
    if not membership:
        raise HTTPException(404, "Project not found")
    return obj


def scoped(db, key, cls, id):
    obj = db.get(cls, id)
    if not obj:
        raise HTTPException(404, "Resource not found")
    project(db, key, obj.project_id)
    return obj
