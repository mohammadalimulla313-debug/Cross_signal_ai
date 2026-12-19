"""Correlation decisions must identify the authenticated account."""

import json

import pytest

from backend.app.core.permissions import create_access_token
from backend.app.models import AnalystDecision, AuditLog, Relationship, Report, TimelineEvent, User


@pytest.fixture
def pair(test_client):
    client, sessions = test_client
    with sessions() as db:
        a = Report(report_uid="A", channel="sms", original_content="First report", content_hash="a")
        b = Report(report_uid="B", channel="email", original_content="Second report", content_hash="b")
        db.add_all([a, b])
        db.flush()
        rel = Relationship(report_a_id=a.id, report_b_id=b.id, channel_pair="email <-> sms",
                           overall_score=0.8, priority_tier="high")
        db.add(rel)
        # Distinguish the actual user from the old request default.
        db.query(User).filter_by(role="investigator").one().full_name = "Case Reviewer"
        db.commit()
        return client, sessions, rel.id


def auth(sessions, role):
    with sessions() as db:
        user = db.query(User).filter_by(role=role).one()
        return {"Authorization": f"Bearer {create_access_token(user)}"}


@pytest.mark.parametrize("role, supplied", [
    ("investigator", "Case Reviewer"),
    ("investigator", "Different Analyst"),
    ("investigator", None),
    ("administrator", "Different Analyst"),
], ids=["matching", "conflicting", "omitted", "administrator"])
def test_authenticated_analyst(pair, role, supplied):
    client, sessions, rid = pair
    payload = {"decision": "confirmed", "reason": "Shared domain", "notes": "Reviewed"}
    if supplied is not None:
        payload["analyst_name"] = supplied
    response = client.post(f"/api/correlation/{rid}/decision", headers=auth(sessions, role), json=payload)
    assert response.status_code == 200
    with sessions() as db:
        user = db.query(User).filter_by(role=role).one()
        decision = db.query(AnalystDecision).filter_by(relationship_id=rid).one()
        assert decision.analyst_name == user.full_name
        assert response.json()["decisions"][0]["analyst_name"] == user.full_name
        assert (decision.reason, decision.notes) == ("Shared domain", "Reviewed")
        audit = db.query(AuditLog).filter_by(action="analyst_decision_recorded", target_id=str(rid)).one()
        assert audit.actor == user.email
        assert json.loads(audit.details_json)["analyst_id"] == user.id
        event = db.query(TimelineEvent).filter_by(event_type="analyst_decision").one()
        assert event.details == f"Analyst={user.full_name} (user #{user.id}). Reason: Shared domain"


def test_new_decision_preserves_legacy_history(pair):
    client, sessions, rid = pair
    with sessions() as db:
        db.get(Relationship, rid).status = "needs_review"
        old = AnalystDecision(relationship_id=rid, analyst_name="Original Reviewer",
                              decision="needs_review", reason="Initial review", notes="Keep this")
        db.add(old)
        db.commit()
        old_id, timestamp = old.id, old.decided_at

    response = client.post(
        f"/api/correlation/{rid}/decision", headers=auth(sessions, "administrator"),
        json={"decision": "rejected", "reason": "Unrelated reports"},
    )
    assert response.status_code == 200
    with sessions() as db:
        previous, current = db.query(AnalystDecision).order_by(AnalystDecision.id).all()
        assert previous.id == old_id
        # SQLite returns timestamps without the original UTC timezone.
        assert previous.decided_at.replace(tzinfo=None) == timestamp.replace(tzinfo=None)
        assert (previous.analyst_name, previous.decision, previous.reason, previous.notes) == (
            "Original Reviewer", "needs_review", "Initial review", "Keep this",
        )
        assert current.previous_decision == "needs_review"
        assert current.analyst_name == db.query(User).filter_by(role="administrator").one().full_name
        names = {row["id"]: row["analyst_name"] for row in response.json()["decisions"]}
        assert names == {old_id: previous.analyst_name, current.id: current.analyst_name}


@pytest.mark.parametrize("role, decision, missing, status", [
    (None, "confirmed", False, 401),
    ("viewer", "confirmed", False, 403),
    ("investigator", "invalid", False, 422),
    ("administrator", "confirmed", True, 404),
])
def test_failed_decision_leaves_no_writes(pair, role, decision, missing, status):
    client, sessions, rid = pair
    with sessions() as db:
        audit_count = db.query(AuditLog).count()
        updated_at = db.get(Relationship, rid).updated_at
    target = rid + 1 if missing else rid
    response = client.post(
        f"/api/correlation/{target}/decision",
        headers=auth(sessions, role) if role else {},
        json={"decision": decision, "analyst_name": "Administrator", "reason": "Check access"},
    )
    assert response.status_code == status
    with sessions() as db:
        rel = db.get(Relationship, rid)
        assert (rel.status, rel.updated_at) == ("candidate", updated_at)
        assert db.query(AnalystDecision).count() == 0
        assert db.query(TimelineEvent).count() == 0
        assert db.query(AuditLog).count() == audit_count
