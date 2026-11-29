"""Experimental Evaluation, Dataset Management, and Audit Logs endpoints."""

from __future__ import annotations

import json
from typing import Any, Dict

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ...core.permissions import get_current_user, require_roles
from ...core.security import rate_limit_expensive
from ...database import get_db
from ...models import AuditLog, Report, User
from ...services.audit_service import verify_audit_chain
from ...services.dataset_service import (
    load_public_smishtank_records,
    load_synthetic_benchmark_records,
)
from ...services.evaluation_service import get_latest_evaluation_results, run_benchmark_evaluation
from ...services.notification_service import create_notification

router = APIRouter(tags=["evaluation-and-datasets"])


@router.post("/evaluation/run")
def execute_evaluation(
    request: Request,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    rate_limit_expensive(request)
    res = run_benchmark_evaluation(db)
    create_notification(
        db,
        category="evaluation",
        severity="info",
        title="Model & Correlation Evaluation Completed",
        message=f"ARI={res['clustering_evaluation']['adjusted_rand_index']} across {res['total_pairs']} benchmark pairs (by {user.email}).",
        target_type="evaluation",
        target_id="latest",
    )
    db.commit()
    return res


@router.get("/evaluation/results")
def fetch_evaluation_results(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_latest_evaluation_results(db)


@router.post("/datasets/load-public")
def load_public_dataset(
    limit: int = Query(default=80, ge=10, le=500),
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    return load_public_smishtank_records(db, limit=limit)


@router.post("/datasets/load-synthetic")
def load_synthetic_dataset(
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    return load_synthetic_benchmark_records(db)


@router.get("/datasets/summary")
def dataset_summary(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    pub_count = db.query(Report).filter(Report.dataset_classification == "public").count()
    syn_count = db.query(Report).filter(Report.dataset_classification == "synthetic").count()
    dup_count = db.query(Report).filter(Report.duplicate_of_report_id.is_not(None)).count()
    return {
        "public_reports": pub_count,
        "synthetic_reports": syn_count,
        "duplicate_reports": dup_count,
        "total_reports": pub_count + syn_count,
    }


def _serialize_audit(rows):
    return {
        "total": len(rows),
        "items": [
            {
                "id": a.id,
                "actor": a.actor,
                "action": a.action,
                "target_type": a.target_type,
                "target_id": a.target_id,
                "details": json.loads(a.details_json or "{}"),
                "prev_hash": getattr(a, "prev_hash", ""),
                "record_hash": getattr(a, "record_hash", ""),
                "created_at": a.created_at,
            }
            for a in rows
        ],
    }


@router.get("/audit")
@router.get("/audit-logs")
def get_audit_logs(
    limit: int = Query(default=80, ge=1, le=300),
    _user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()
    return _serialize_audit(rows)


@router.get("/audit/verify")
def verify_audit_integrity(
    _user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return verify_audit_chain(db)
