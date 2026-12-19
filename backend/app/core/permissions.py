"""Authentication (PBKDF2-HMAC-SHA256 + signed HMAC tokens) and Role-Based Access Control."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import RevokedSession, User

ROLE_HIERARCHY = {"viewer": 1, "investigator": 2, "administrator": 3}


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_b64, dk_b64 = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(user: User) -> str:
    settings = get_settings()
    exp = int(time.time()) + settings.access_token_expire_minutes * 60
    payload = {
        "sid": secrets.token_hex(16),
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "name": user.full_name,
        "exp": exp,
    }
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    sig = hmac.new(settings.secret_key.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig}"


def decode_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    try:
        payload_b64, sig = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed session token") from exc

    expected_sig = hmac.new(
        settings.secret_key.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session signature")

    try:
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode()).decode())
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Corrupt session payload") from exc

    # Legacy tokens cannot distinguish simultaneous logins by the same user.
    if not payload.get("sid"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Please sign in again")
    if int(payload.get("exp", 0)) <= int(time.time()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session token expired")
    return payload


def seed_default_users(db: Session) -> None:
    """Ensure baseline demo users exist for administrator, investigator, and viewer roles."""
    defaults = [
        ("admin@crosssignal.ai", "System Administrator", "administrator", "Admin@123"),
        ("investigator@crosssignal.ai", "Lead Investigator", "investigator", "Investigator@123"),
        ("viewer@crosssignal.ai", "SOC Viewer", "viewer", "Viewer@123"),
    ]
    changed = False
    for email, name, role, pwd in defaults:
        if db.query(User).filter(User.email == email).first() is None:
            db.add(
                User(
                    email=email,
                    full_name=name,
                    role=role,
                    password_hash=hash_password(pwd),
                    is_active=True,
                )
            )
            changed = True
    if changed:
        db.commit()


@dataclass(frozen=True)
class AuthContext:
    user: User
    session_id: Optional[str] = None
    expires_at: Optional[int] = None


def get_auth_context(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> AuthContext:
    settings = get_settings()

    if not authorization or not authorization.startswith("Bearer "):
        if not settings.require_auth:
            # Fallback to default investigator when auth enforcement is explicitly disabled
            user = db.query(User).filter(User.role == "investigator").first()
            if user:
                return AuthContext(user)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required (Bearer token missing)",
        )

    token = authorization.removeprefix("Bearer ").strip()
    if not token.isascii():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session token")
    if settings.api_auth_token and hmac.compare_digest(token, settings.api_auth_token):
        admin = db.query(User).filter(User.role == "administrator").first()
        if admin:
            return AuthContext(admin)

    payload = decode_access_token(token)
    if db.get(RevokedSession, payload["sid"]) is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked")
    user = db.query(User).filter(User.id == int(payload["sub"]), User.is_active == True).first()  # noqa: E712
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or missing")
    return AuthContext(user, payload["sid"], payload["exp"])


def get_current_user(context: AuthContext = Depends(get_auth_context)) -> User:
    return context.user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' lacks permission. Required: {', '.join(allowed_roles)}",
            )
        return current_user

    return _checker
