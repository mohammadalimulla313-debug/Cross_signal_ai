"""Authentication, user profile, and administrator user-management routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...core.permissions import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from ...database import get_db
from ...models import User
from ...services.audit_service import record_audit_log

router = APIRouter(prefix="/auth", tags=["authentication"])


class LoginRequest(BaseModel):
    email: str
    password: str


class CreateUserRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=128)
    role: str = Field(..., pattern="^(administrator|investigator|viewer)$")
    password: str = Field(..., min_length=6, max_length=128)


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    user.last_login = datetime.now(timezone.utc)
    token = create_access_token(user)
    record_audit_log(
        db,
        action="user_login",
        target_type="user",
        target_id=user.id,
        actor=user.email,
        details={"role": user.role},
    )
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        },
    }


@router.post("/logout")
def logout(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Dict[str, Any]:
    record_audit_log(
        db,
        action="user_logout",
        target_type="user",
        target_id=current_user.id,
        actor=current_user.email,
    )
    db.commit()
    return {"logged_out": True}


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "is_active": current_user.is_active,
        "last_login": current_user.last_login,
    }


@router.get("/users")
def list_users(
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    users = db.query(User).order_by(User.id.asc()).all()
    return {
        "items": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "is_active": u.is_active,
                "last_login": u.last_login,
            }
            for u in users
        ]
    }


@router.post("/users")
def create_user(
    payload: CreateUserRequest,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    email_norm = payload.email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=409, detail="Email already exists")
    u = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        role=payload.role,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(u)
    db.flush()
    record_audit_log(
        db,
        action="user_created",
        target_type="user",
        target_id=u.id,
        actor=admin.email,
        details={"email": email_norm, "role": payload.role},
    )
    db.commit()
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role}
