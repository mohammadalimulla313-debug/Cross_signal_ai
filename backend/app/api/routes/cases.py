"""Investigation Case Management endpoints."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ...core.permissions import require_roles
from ...database import get_db
from ...models import CaseReport, InvestigationCase, Report, User
from ...schemas.case import (
    CaseAddNoteRequest,
    CaseAddReportsRequest,
    CaseCreateRequest,
    CaseOut,
    CaseUpdateStatusRequest,
)
from ...services.audit_service import record_audit_log
from ...services.notification_service import create_notification
from ...utils.validators import ALLOWED_CASE_STATUSES

router = APIRouter(prefix="/cases", tags=["cases"])


def _serialize_case(db: Session, case: InvestigationCase, rep_ids=None) -> Dict[str, Any]:
    if rep_ids is None:
        rep_ids = [cr.report_id for cr in db.query(CaseReport).filter(CaseReport.case_id == case.id).all()]
    return CaseOut(
        id=case.id,
        case_uid=case.case_uid,
        title=case.title,
        description=case.description,
        status=case.status,
        lead_analyst=case.lead_analyst,
        report_ids=rep_ids,
        linked_cluster_ids=json.loads(case.linked_cluster_ids_json or "[]"),
        notes=json.loads(case.notes_json or "[]"),
        created_at=case.created_at,
        updated_at=case.updated_at,
    ).model_dump()


@router.post("")
def create_case(
    payload: CaseCreateRequest,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    case = InvestigationCase(
        case_uid=f"CASE-{uuid.uuid4().hex[:6].upper()}",
        title=payload.title,
        description=payload.description,
        status="Open",
        lead_analyst=payload.lead_analyst or user.full_name,
        linked_cluster_ids_json=json.dumps(payload.cluster_ids),
    )
    db.add(case)
    db.flush()

    for rid, in db.query(Report.id).filter(Report.id.in_(payload.report_ids)):
        db.add(CaseReport(case_id=case.id, report_id=rid))

    record_audit_log(
        db,
        action="case_created",
        target_type="case",
        target_id=case.id,
        actor=user.email,
        details={"case_uid": case.case_uid, "title": payload.title},
    )
    create_notification(
        db,
        category="case_created",
        severity="info",
        title=f"New investigation case {case.case_uid}",
        message=f"'{case.title}' opened by {user.full_name}.",
        target_type="case",
        target_id=case.id,
    )
    db.commit()
    db.refresh(case)
    return _serialize_case(db, case)


@router.get("")
def list_cases(db: Session = Depends(get_db)) -> Dict[str, Any]:
    rows = db.query(InvestigationCase).order_by(InvestigationCase.updated_at.desc()).all()
    members = {row.id: [] for row in rows}
    for case_id, report_id in db.query(CaseReport.case_id, CaseReport.report_id):
        members[case_id].append(report_id)
    return {
        "total": len(rows),
        "items": [_serialize_case(db, c, members[c.id]) for c in rows],
    }


@router.get("/{case_id}")
def get_case(case_id: int, db: Session = Depends(get_db)):
    c = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
    if c is None:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
    return _serialize_case(db, c)


@router.patch("/{case_id}/status")
def update_case_status(
    case_id: int,
    payload: CaseUpdateStatusRequest,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    if payload.status not in ALLOWED_CASE_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid status '{payload.status}'. Allowed: {sorted(ALLOWED_CASE_STATUSES)}",
        )
    c = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
    if c is None:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
    prev = c.status
    c.status = payload.status
    c.updated_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        action="case_status_updated",
        target_type="case",
        target_id=c.id,
        actor=user.email,
        details={"previous": prev, "new_status": payload.status},
    )
    db.commit()
    db.refresh(c)
    return _serialize_case(db, c)


@router.post("/{case_id}/reports")
def add_case_reports(
    case_id: int,
    payload: CaseAddReportsRequest,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    c = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
    if c is None:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
    existing = {cr.report_id for cr in db.query(CaseReport).filter(CaseReport.case_id == c.id).all()}
    added = []
    for rid, in db.query(Report.id).filter(Report.id.in_(set(payload.report_ids)-existing)):
        db.add(CaseReport(case_id=c.id, report_id=rid))
        added.append(rid)
    c.updated_at = datetime.now(timezone.utc)
    record_audit_log(db, action="case_reports_added", target_type="case", target_id=c.id, actor=user.email, details={"added": added})
    db.commit()
    db.refresh(c)
    return _serialize_case(db, c)


@router.post("/{case_id}/notes")
def add_case_note(
    case_id: int,
    payload: CaseAddNoteRequest,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    c = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
    if c is None:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
    notes = json.loads(c.notes_json or "[]")
    notes.append({
        "author": user.full_name.strip() or user.email,
        "note": payload.note,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    c.notes_json = json.dumps(notes)
    c.updated_at = datetime.now(timezone.utc)
    record_audit_log(db, action="case_note_added", target_type="case", target_id=c.id, actor=user.email)
    db.commit()
    db.refresh(c)
    return _serialize_case(db, c)
