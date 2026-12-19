"""Session lifecycle tests using real login and the isolated application."""

import base64
import hashlib
import hmac
import json
import secrets
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, inspect
from sqlalchemy.exc import SQLAlchemyError

from backend.app.api.routes import auth
from backend.app.config import get_settings
from backend.app.core import permissions
from backend.app.core.permissions import decode_access_token, hash_password
from backend.app.main import create_app
from backend.app.models import AuditLog, RevokedSession, User


def credentials(sessions, role="investigator"):
    password = secrets.token_urlsafe(24)
    with sessions() as db:
        user = db.query(User).filter_by(role=role).one()
        user.password_hash = hash_password(password)
        db.commit()
        return {"email": user.email, "password": password}


def login(client, account):
    response = client.post("/api/auth/login", json=account)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == account["email"]
    return {"Authorization": "Bearer " + body["access_token"]}


def test_logout_invalidates_session(test_client):
    client, sessions = test_client
    account = credentials(sessions)
    headers = login(client, account)
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    response = client.post("/api/auth/logout", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"logged_out": True}
    after = client.get("/api/auth/me", headers=headers)
    assert after.status_code == 401
    assert client.get("/api/reports", headers=headers).status_code == 401
    assert client.post("/api/auth/logout", headers=headers).status_code == 401
    claims = decode_access_token(headers["Authorization"].removeprefix("Bearer "))
    with sessions() as db:
        revoked = db.query(RevokedSession).one()
        assert revoked.session_id == claims["sid"]
        assert revoked.expires_at == claims["exp"]
        entry = db.query(AuditLog).filter_by(action="user_logout").one()
        assert entry.actor == account["email"]
        assert entry.target_type == "user" and entry.target_id == claims["sub"]
        assert headers["Authorization"].split()[1] not in entry.details_json
    fresh = login(client, account)
    assert client.get("/api/auth/me", headers=fresh).status_code == 200


def test_independent_logins_same_second(test_client, monkeypatch):
    client, sessions = test_client
    now = int(permissions.time.time())
    monkeypatch.setattr(permissions, "time", SimpleNamespace(time=lambda: now))
    account = credentials(sessions)
    first = login(client, account)
    second = login(client, account)
    other = login(client, credentials(sessions, "viewer"))
    assert client.post("/api/auth/logout", headers=first).status_code == 200
    assert client.get("/api/auth/me", headers=first).status_code == 401
    assert client.get("/api/auth/me", headers=second).status_code == 200
    assert client.get("/api/auth/me", headers=other).status_code == 200


def test_restart_preserves_revocation(isolated_app):
    app, sessions = isolated_app
    engine = sessions.kw["bind"]
    with TestClient(app) as client:
        account = credentials(sessions)
        ended = login(client, account)
        active = login(client, account)
        assert client.post("/api/auth/logout", headers=ended).status_code == 200
    assert engine.pool.checkedout() == 0
    engine.dispose()
    with TestClient(create_app()) as restarted:
        assert restarted.get("/api/auth/me", headers=ended).status_code == 401
        assert restarted.get("/api/auth/me", headers=active).status_code == 200
    assert engine.pool.checkedout() == 0


def test_startup_upgrades_existing_database(isolated_app):
    app, sessions = isolated_app
    engine = sessions.kw["bind"]
    User.__table__.create(engine)
    account = {"email": "existing@example.invalid", "password": secrets.token_urlsafe(24)}
    with sessions() as db:
        user = User(email=account["email"], full_name="Existing Analyst", role="investigator",
                    password_hash=hash_password(account["password"]))
        db.add(user)
        db.commit()
        original_id = user.id
    assert not inspect(engine).has_table("revoked_sessions")
    with TestClient(app) as client:
        assert inspect(engine).has_table("revoked_sessions")
        headers = login(client, account)
        assert client.get("/api/auth/me", headers=headers).json()["id"] == original_id
        assert client.post("/api/auth/logout", headers=headers).status_code == 200
        assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_expiration_and_cleanup(test_client, monkeypatch):
    client, sessions = test_client
    account = credentials(sessions)
    now = int(permissions.time.time())
    clock = SimpleNamespace(time=lambda: now)
    monkeypatch.setattr(permissions, "time", clock)
    monkeypatch.setattr(auth, "time", clock)
    monkeypatch.setattr(get_settings(), "access_token_expire_minutes", 1)
    expired = login(client, account)
    ended = login(client, account)
    assert client.post("/api/auth/logout", headers=ended).status_code == 200
    now += 60
    assert client.get("/api/auth/me", headers=expired).status_code == 401
    assert client.post("/api/auth/logout", headers=expired).status_code == 401
    with sessions() as db:
        assert db.query(RevokedSession).count() == 1
    login(client, account)
    with sessions() as db:
        assert db.query(RevokedSession).count() == 0
    assert client.get("/api/auth/me", headers=ended).status_code == 401


def test_invalid_and_pre_upgrade_tokens_rejected(test_client):
    client, sessions = test_client
    headers = login(client, credentials(sessions))
    token = headers["Authorization"].split()[1]
    claims = decode_access_token(token)
    del claims["sid"]
    encoded = base64.urlsafe_b64encode(json.dumps(claims).encode())
    signature = hmac.new(get_settings().secret_key.encode(), encoded, hashlib.sha256).hexdigest()
    for invalid in ("malformed", token + "0", encoded.decode() + "." + signature):
        bad = {"Authorization": "Bearer " + invalid}
        assert client.get("/api/auth/me", headers=bad).status_code == 401
        assert client.post("/api/auth/logout", headers=bad).status_code == 401
    with sessions() as db:
        assert db.query(RevokedSession).count() == 0
        assert db.query(AuditLog).filter_by(action="user_logout").count() == 0


def test_failed_commit_does_not_report_logout(test_client):
    client, sessions = test_client
    headers = login(client, credentials(sessions))

    def fail_commit(session):
        raise SQLAlchemyError("Simulated storage failure")

    event.listen(sessions, "before_commit", fail_commit)
    try:
        response = client.post("/api/auth/logout", headers=headers)
    finally:
        event.remove(sessions, "before_commit", fail_commit)
    assert response.status_code == 503
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    with sessions() as db:
        assert db.query(RevokedSession).count() == 0
        assert db.query(AuditLog).filter_by(action="user_logout").count() == 0


def test_non_session_auth_cannot_claim_logout(test_client, monkeypatch):
    client, sessions = test_client
    settings = get_settings()
    monkeypatch.setattr(settings, "api_auth_token", secrets.token_urlsafe(32))
    monkeypatch.setattr(settings, "require_auth", False)
    for headers in ({}, {"Authorization": "Bearer " + settings.api_auth_token}):
        assert client.get("/api/auth/me", headers=headers).status_code == 200
        assert client.post("/api/auth/logout", headers=headers).status_code == 401
    with sessions() as db:
        assert db.query(AuditLog).filter_by(action="user_logout").count() == 0


@pytest.mark.parametrize("role, users_status, decision_status", [
    ("administrator", 200, 404), ("investigator", 403, 404), ("viewer", 403, 403),
])
def test_role_permissions_and_logout(test_client, role, users_status, decision_status):
    client, sessions = test_client
    headers = login(client, credentials(sessions, role))
    assert client.get("/api/auth/users", headers=headers).status_code == users_status
    # Authorized roles reach the missing relationship, viewers fail the role check.
    url = "/api/correlation/999/decision"
    body = {"decision": "confirmed", "reason": "Permission check"}
    assert client.post(url, headers=headers, json=body).status_code == decision_status
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.post(url, headers=headers, json=body).status_code == 401
