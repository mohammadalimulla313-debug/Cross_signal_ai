"""Forensic evidence integrity verification and chain-of-custody event logging."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..core.exceptions import ResourceNotFoundError
from ..models import EvidenceIntegrity, Report
from .audit_service import record_audit_log


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def record_evidence_acquisition(
    db: Session,
    *,
    report: Report,
    raw_bytes: bytes,
    original_filename: str,
    stored_filename: str = "",
    content_type: str = "text/plain",
    uploader_identity: str = "system",
    source_metadata: Optional[Dict[str, Any]] = None,
) -> EvidenceIntegrity:
    sha = compute_sha256_bytes(raw_bytes)
    now_iso = datetime.now(timezone.utc).isoformat()
    custody = [
        {
            "action": "evidence_acquired",
            "actor": uploader_identity,
            "timestamp": now_iso,
            "details": f"SHA-256={sha[:16]}... size={len(raw_bytes)} bytes",
        },
        {
            "action": "evidence_processed",
            "actor": "crosssignal_pipeline",
            "timestamp": now_iso,
            "details": f"Linked to report {report.report_uid}",
        },
    ]
    ev = EvidenceIntegrity(
        evidence_uid=f"EVD-{uuid.uuid4().hex[:8].upper()}",
        report_id=report.id,
        sha256_hash=sha,
        original_filename=original_filename[:255],
        stored_filename=stored_filename[:512],
        file_size_bytes=len(raw_bytes),
        content_type=content_type[:128],
        uploader_identity=uploader_identity[:128],
        source_metadata_json=json.dumps(source_metadata or {}, default=str),
        custody_events_json=json.dumps(custody),
        verification_status="verified",
        last_verified_at=datetime.now(timezone.utc),
    )
    db.add(ev)
    db.flush()
    return ev


def append_custody_event(
    db: Session,
    report_id: int,
    *,
    action: str,
    actor: str,
    details: str = "",
) -> None:
    ev = db.query(EvidenceIntegrity).filter(EvidenceIntegrity.report_id == report_id).first()
    if ev is None:
        return
    events: List[Dict[str, Any]] = json.loads(ev.custody_events_json or "[]")
    events.append({
        "action": action,
        "actor": actor,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "details": details,
    })
    ev.custody_events_json = json.dumps(events)


def verify_evidence_integrity(
    db: Session,
    evidence_id: int,
    actor: str = "analyst",
) -> Dict[str, Any]:
    ev = db.query(EvidenceIntegrity).filter(EvidenceIntegrity.id == evidence_id).first()
    if ev is None:
        raise ResourceNotFoundError(f"Evidence record {evidence_id} not found")

    report = db.query(Report).filter(Report.id == ev.report_id).first()
    recomputed_hash = ""
    source_checked = "missing"

    if ev.stored_filename and Path(ev.stored_filename).exists():
        recomputed_hash = compute_sha256_bytes(Path(ev.stored_filename).read_bytes())
        source_checked = "stored_file"
    elif report is not None:
        recomputed_hash = compute_sha256_bytes(report.original_content.encode("utf-8", errors="replace"))
        source_checked = "preserved_original_content"

    matches = bool(recomputed_hash and recomputed_hash == ev.sha256_hash)
    ev.verification_status = "verified" if matches else "mismatch_or_missing"
    ev.last_verified_at = datetime.now(timezone.utc)

    events = json.loads(ev.custody_events_json or "[]")
    events.append({
        "action": "integrity_verified" if matches else "integrity_mismatch",
        "actor": actor,
        "timestamp": ev.last_verified_at.isoformat(),
        "details": f"Source={source_checked}, matches={matches}",
    })
    ev.custody_events_json = json.dumps(events)

    record_audit_log(
        db,
        action="evidence_integrity_verified",
        target_type="evidence_integrity",
        target_id=ev.id,
        actor=actor,
        details={"matches": matches, "source_checked": source_checked},
    )
    db.commit()
    db.refresh(ev)
    return serialize_evidence(ev, report)


def serialize_evidence(ev: EvidenceIntegrity, report: Optional[Report] = None) -> Dict[str, Any]:
    return {
        "id": ev.id,
        "evidence_uid": ev.evidence_uid,
        "report_id": ev.report_id,
        "report_uid": report.report_uid if report else f"RPT-{ev.report_id}",
        "channel": report.channel if report else "unknown",
        "sha256_hash": ev.sha256_hash,
        "original_filename": ev.original_filename,
        "stored_filename": ev.stored_filename,
        "file_size_bytes": ev.file_size_bytes,
        "content_type": ev.content_type,
        "uploader_identity": ev.uploader_identity,
        "source_metadata": json.loads(ev.source_metadata_json or "{}"),
        "custody_events": json.loads(ev.custody_events_json or "[]"),
        "verification_status": ev.verification_status,
        "last_verified_at": ev.last_verified_at,
        "acquired_at": ev.acquired_at,
        "disclaimer": "Integrity verification confirms local SHA-256 hash consistency; legal admissibility requires institutional chain-of-custody controls.",
    }
