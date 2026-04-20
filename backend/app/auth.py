"""JWT auth + password hashing + role helpers."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import User, Workspace, WorkspaceMember

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def hash_password(raw: str) -> str:
    return pwd_context.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    return pwd_context.verify(raw, hashed)


def create_access_token(user_id: int) -> str:
    s = get_settings()
    payload = {
        "sub": str(user_id),
        "exp": datetime.utcnow() + timedelta(minutes=s.jwt_expire_minutes),
        "iat": datetime.utcnow(),
    }
    return jwt.encode(payload, s.app_secret_key, algorithm=s.jwt_algorithm)


def decode_token(token: str) -> Optional[int]:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.app_secret_key, algorithms=[s.jwt_algorithm])
        return int(payload["sub"])
    except Exception:
        return None


def get_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    uid = decode_token(token)
    if uid is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = db.get(User, uid)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def require_workspace_access(
    workspace_id: int,
    db: Session,
    user: User,
) -> Workspace:
    """Return the workspace if the user can access it; else 403/404."""
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")
    # CPA firm staff can see everything.
    if user.system_role in ("cpa_admin", "cpa_reviewer"):
        return ws
    membership = (
        db.query(WorkspaceMember)
        .filter_by(workspace_id=workspace_id, user_id=user.id)
        .first()
    )
    if not membership:
        raise HTTPException(status_code=403, detail="Forbidden")
    return ws
