from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import create_access_token, hash_password, verify_password
from ..db import get_db
from ..models import User
from ..schemas import LoginIn, SignupIn, TokenOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=TokenOut)
def signup(body: SignupIn, db: Session = Depends(get_db)):
    if db.query(User).filter_by(email=body.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    if body.system_role not in ("client", "cpa_reviewer", "cpa_admin"):
        raise HTTPException(status_code=400, detail="Invalid system_role")
    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        full_name=body.full_name or "",
        system_role=body.system_role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenOut(
        access_token=create_access_token(user.id),
        user_id=user.id,
        email=user.email,
        system_role=user.system_role,
    )


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=body.email).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return TokenOut(
        access_token=create_access_token(user.id),
        user_id=user.id,
        email=user.email,
        system_role=user.system_role,
    )
