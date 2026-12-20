"""Incident cluster generation and analyst management endpoints."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, selectinload

from ...core.permissions import require_roles
from ...database import get_db
from ...models import Cluster, User
from ...schemas.graph import ClusterCreateRequest, ClusterUpdateRequest
from ...services.cluster_service import (
    create_manual_cluster,
    generate_candidate_clusters,
    serialize_cluster,
    update_cluster,
)
from ...services.notification_service import create_notification

router = APIRouter(prefix="/clusters", tags=["clusters"])


@router.get("")
def list_clusters(db: Session = Depends(get_db)) -> Dict[str, Any]:
    rows = db.query(Cluster).options(selectinload(Cluster.report_links)).order_by(Cluster.updated_at.desc()).all()
    return {
        "total": len(rows),
        "items": [serialize_cluster(db, c) for c in rows],
    }


@router.post("/generate")
def generate_clusters(
    min_score: float = Query(default=0.42, ge=0.1, le=1.0),
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    created = generate_candidate_clusters(db, min_score=min_score, actor=user.email)
    if created:
        create_notification(
            db,
            category="cluster_generated",
            severity="info",
            title=f"Generated {len(created)} candidate incident cluster(s)",
            message=f"Clusters built from relationships >= {min_score} by {user.email}.",
            target_type="cluster",
            target_id=created[0].id,
        )
        db.commit()
    return {
        "generated_count": len(created),
        "items": [serialize_cluster(db, c) for c in created],
    }


@router.get("/{cluster_id}")
def get_cluster(cluster_id: int, db: Session = Depends(get_db)):
    c = db.query(Cluster).filter(Cluster.id == cluster_id).first()
    if c is None:
        raise HTTPException(status_code=404, detail=f"Cluster {cluster_id} not found")
    return serialize_cluster(db, c)


@router.post("")
def create_cluster(
    payload: ClusterCreateRequest,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    c = create_manual_cluster(
        db,
        name=payload.name,
        report_ids=payload.report_ids,
        summary=payload.summary,
        actor=user.email,
    )
    return serialize_cluster(db, c)


@router.patch("/{cluster_id}")
def patch_cluster(
    cluster_id: int,
    payload: ClusterUpdateRequest,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    c = update_cluster(
        db,
        cluster_id,
        name=payload.name,
        analyst_status=payload.analyst_status,
        cluster_type=payload.cluster_type,
        add_report_ids=payload.add_report_ids,
        remove_report_ids=payload.remove_report_ids,
        merge_cluster_id=payload.merge_cluster_id,
        summary=payload.summary,
        actor=user.email,
    )
    return serialize_cluster(db, c)
