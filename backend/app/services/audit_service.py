"""Append-only, hash-linked audit logging service for analyst and system actions."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from ..models import AuditLog


def _compute_audit_hash(
    prev_hash: str,
    actor: str,
    action: str,
    target_type: str,
    target_id: str,
    details_json: str,
) -> str:
    payload = f"{prev_hash}|{actor}|{action}|{target_type}|{target_id}|{details_json}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def record_audit_log(
    db: Session,
    action: str,
    target_type: str,
    target_id: object,
    actor: str = "system",
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    last = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
    prev_hash = (last.record_hash or "LEGACY") if last is not None else "GENESIS"
    details_str = json.dumps(details or {}, default=str, sort_keys=True)
    tid = str(target_id)
    rec_hash = _compute_audit_hash(prev_hash, actor, action, target_type, tid, details_str)

    entry = AuditLog(
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=tid,
        details_json=details_str,
        prev_hash=prev_hash,
        record_hash=rec_hash,
    )
    db.add(entry)
    db.flush()
    return entry


def verify_audit_chain(db: Session) -> Dict[str, Any]:
    """Verify hash-chain links across stored audit entries."""
    rows = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
    if not rows:
        return {
            "total_records": 0,
            "verified_hashed_records": 0,
            "legacy_unhashed_records": 0,
            "broken_links": [],
            "status": "empty",
            "note": "No audit logs recorded yet.",
        }

    verified = 0
    legacy = 0
    broken = []
    expected_prev = "GENESIS"

    for r in rows:
        if not r.record_hash:
            legacy += 1
            expected_prev = "LEGACY"
            continue
        recomputed = _compute_audit_hash(
            r.prev_hash,
            r.actor,
            r.action,
            r.target_type,
            r.target_id,
            r.details_json,
        )
        link_ok = r.prev_hash == expected_prev or (expected_prev == "LEGACY" and r.prev_hash == "LEGACY")
        hash_ok = recomputed == r.record_hash
        if link_ok and hash_ok:
            verified += 1
        else:
            broken.append({"id": r.id, "action": r.action, "link_ok": link_ok, "hash_ok": hash_ok})
        expected_prev = r.record_hash

    return {
        "total_records": len(rows),
        "verified_hashed_records": verified,
        "legacy_unhashed_records": legacy,
        "broken_links": broken,
        "status": "verified" if not broken else "mismatch_detected",
        "note": (
            "Hash-chain integrity verification passed for all hashed audit entries (integrity aid, not a legal tamper-proof guarantee)."
            if not broken
            else f"{len(broken)} audit link verification mismatch(es) detected."
        ),
    }
