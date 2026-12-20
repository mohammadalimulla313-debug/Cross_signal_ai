"""Cross-channel correlation execution, relationship inspection, analyst decisions, and settings."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session, selectinload

from ...core.permissions import get_current_user, require_roles
from ...core.security import rate_limit_expensive
from ...database import get_db
from ...models import AnalystDecision, Relationship, RelationshipEvidence, Report, User
from ...schemas.correlation import (
    AnalystDecisionOut,
    AnalystDecisionRequest,
    CorrelationRunRequest,
    RelationshipEvidenceOut,
    RelationshipOut,
    ScoringConfigUpdate,
)
from ...services.correlation_engine import (
    get_scoring_config,
    record_analyst_decision,
    run_cross_channel_correlation,
    save_scoring_config,
)
from ...services.evidence_lineage import compare_reports_side_by_side
from ...services.notification_service import create_notification
from ...utils.validators import ALLOWED_DECISIONS

router = APIRouter(prefix="/correlation", tags=["correlation"])


def _serialize_relationship(db: Session, rel: Relationship, include_evidence: bool = False, reports=None) -> Dict[str, Any]:
    rep_a = db.get(Report, rel.report_a_id) if reports is None else reports.get(rel.report_a_id)
    rep_b = db.get(Report, rel.report_b_id) if reports is None else reports.get(rel.report_b_id)

    ev_items = []
    decs = []
    if include_evidence:
        ev_rows = rel.evidence_items if reports is not None else (
            db.query(RelationshipEvidence)
            .filter(RelationshipEvidence.relationship_id == rel.id)
            .all()
        )
        ev_items = [
            RelationshipEvidenceOut(
                id=ev.id,
                evidence_type=ev.evidence_type,
                indicator_value=ev.indicator_value,
                entity_id=ev.entity_id,
                weight_contribution=ev.weight_contribution,
                rarity_weight=ev.rarity_weight,
                details=json.loads(ev.details_json or "{}"),
            ).model_dump()
            for ev in ev_rows
        ]
        dec_rows = sorted(rel.decisions, key=lambda d: d.decided_at, reverse=True) if reports is not None else (
            db.query(AnalystDecision)
            .filter(AnalystDecision.relationship_id == rel.id)
            .order_by(AnalystDecision.decided_at.desc())
            .all()
        )
        decs = [
            AnalystDecisionOut(
                id=d.id,
                analyst_name=d.analyst_name,
                decision=d.decision,
                previous_decision=d.previous_decision,
                reason=d.reason,
                notes=d.notes,
                decided_at=d.decided_at,
            ).model_dump()
            for d in dec_rows
        ]

    return RelationshipOut(
        id=rel.id,
        report_a_id=rel.report_a_id,
        report_b_id=rel.report_b_id,
        report_a_uid=rep_a.report_uid if rep_a else f"RPT-{rel.report_a_id}",
        report_b_uid=rep_b.report_uid if rep_b else f"RPT-{rel.report_b_id}",
        report_a_channel=rep_a.channel if rep_a else "unknown",
        report_b_channel=rep_b.channel if rep_b else "unknown",
        report_a_excerpt=(rep_a.original_content[:180] if rep_a else ""),
        report_b_excerpt=(rep_b.original_content[:180] if rep_b else ""),
        channel_pair=rel.channel_pair,
        overall_score=rel.overall_score,
        priority_tier=rel.priority_tier,
        exact_entity_score=rel.exact_entity_score,
        rarity_score=rel.rarity_score,
        semantic_score=rel.semantic_score,
        temporal_score=rel.temporal_score,
        threat_intel_score=rel.threat_intel_score,
        status=rel.status,
        explanation_text=rel.explanation_text,
        missing_evidence=json.loads(rel.missing_evidence_json or "[]"),
        counter_evidence=json.loads(rel.counter_evidence_json or "[]"),
        temporal_details=json.loads(rel.temporal_details_json or "{}"),
        semantic_model_version=rel.semantic_model_version,
        evidence_items=ev_items,
        decisions=decs,
        created_at=rel.created_at,
        updated_at=rel.updated_at,
    ).model_dump()


@router.post("/run")
def run_correlation(
    payload: CorrelationRunRequest,
    request: Request,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    rate_limit_expensive(request)
    res = run_cross_channel_correlation(
        db,
        report_ids=payload.report_ids,
        dataset_classification=payload.dataset_classification,
        min_score=payload.min_score,
        include_threat_intel=payload.include_threat_intel,
        limit_reports=payload.limit_reports,
        actor=user.email,
    )
    if res.get("relationships_saved", 0) > 0:
        create_notification(
            db,
            category="correlation_complete",
            severity="info",
            title=f"Correlation returned {res['relationships_saved']} relationship record(s)",
            message=f"Evaluated {res['pairs_evaluated']} pairs (triggered by {user.email}). Review active candidates.",
            target_type="correlation",
            target_id="latest",
        )
        db.commit()
    return res


@router.get("/settings")
def read_scoring_settings(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_scoring_config(db)


@router.put("/settings")
def update_scoring_settings(
    payload: ScoringConfigUpdate,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    return save_scoring_config(db, payload.model_dump(), actor=admin.email)


@router.get("/results")
def list_correlation_results(
    status: Optional[str] = None,
    priority_tier: Optional[str] = None,
    channel_pair: Optional[str] = None,
    min_score: float = Query(default=0.0, ge=0.0, le=1.0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    q = db.query(Relationship).filter(Relationship.overall_score >= min_score)
    if status and status != "all":
        q = q.filter(Relationship.status == status)
    elif not status:
        # Historical rows remain accessible via explicit all/suppressed filters.
        q = q.filter(Relationship.status != "suppressed")
    if priority_tier and priority_tier != "all":
        q = q.filter(Relationship.priority_tier == priority_tier)
    if channel_pair and channel_pair != "all":
        q = q.filter(Relationship.channel_pair == channel_pair)

    total = q.count()
    rows = (q.options(selectinload(Relationship.evidence_items), selectinload(Relationship.decisions))
            .order_by(Relationship.overall_score.desc()).offset(offset).limit(limit).all())
    ids = {rid for r in rows for rid in (r.report_a_id, r.report_b_id)}
    reports = {r.id: r for r in db.query(Report).filter(Report.id.in_(ids))} if ids else {}
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_serialize_relationship(db, rel, include_evidence=True, reports=reports) for rel in rows],
    }


@router.get("/compare")
def compare_reports(
    report_ids: str = Query(..., description="Comma-separated report IDs (e.g., 1,2)"),
    db: Session = Depends(get_db),
):
    parsed = [int(x.strip()) for x in report_ids.split(",") if x.strip().isdigit()]
    return compare_reports_side_by_side(db, parsed)


@router.get("/{relationship_id}")
def get_relationship_detail(relationship_id: int, db: Session = Depends(get_db)):
    rel = db.query(Relationship).filter(Relationship.id == relationship_id).first()
    if rel is None:
        raise HTTPException(status_code=404, detail=f"Relationship {relationship_id} not found")
    return _serialize_relationship(db, rel, include_evidence=True)


@router.post("/{relationship_id}/decision")
def decide_relationship(
    relationship_id: int,
    payload: AnalystDecisionRequest,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    dec = payload.decision.strip().lower()
    if dec not in ALLOWED_DECISIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid decision '{payload.decision}'. Must be one of: confirmed, rejected, needs_review",
        )
    rel = record_analyst_decision(
        db,
        relationship_id,
        decision=dec,
        analyst=user,
        reason=payload.reason,
        notes=payload.notes,
    )
    return _serialize_relationship(db, rel, include_evidence=True)
