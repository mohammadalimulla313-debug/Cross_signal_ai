"""Evidence Integrity & Chain-of-Custody verification endpoints."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ...core.permissions import get_current_user, require_roles
from ...database import get_db
from ...models import EvidenceIntegrity, Report, User
from ...services.evidence_integrity import serialize_evidence, verify_evidence_integrity
from ...services.evidence_lineage import get_report_lineage

router = APIRouter(prefix="/evidence", tags=["evidence-integrity"])


@router.get("")
def list_evidence(
    status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=60, ge=1, le=200),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    q = db.query(EvidenceIntegrity)
    if status and status != "all":
        q = q.filter(EvidenceIntegrity.verification_status == status)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            EvidenceIntegrity.evidence_uid.ilike(pat)
            | EvidenceIntegrity.sha256_hash.ilike(pat)
            | EvidenceIntegrity.original_filename.ilike(pat)
        )
    rows = q.order_by(EvidenceIntegrity.acquired_at.desc()).limit(limit).all()
    items = []
    for ev in rows:
        rep = db.query(Report).filter(Report.id == ev.report_id).first()
        items.append(serialize_evidence(ev, rep))
    return {"total": len(items), "items": items}


@router.get("/lineage/{report_id}")
def get_lineage(
    report_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return get_report_lineage(db, report_id)


@router.get("/{evidence_id}")
def get_evidence(
    evidence_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ev = db.query(EvidenceIntegrity).filter(EvidenceIntegrity.id == evidence_id).first()
    if ev is None:
        raise HTTPException(status_code=404, detail=f"Evidence {evidence_id} not found")
    rep = db.query(Report).filter(Report.id == ev.report_id).first()
    return serialize_evidence(ev, rep)


@router.post("/{evidence_id}/verify")
def verify_evidence(
    evidence_id: int,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return verify_evidence_integrity(db, evidence_id, actor=user.email)
