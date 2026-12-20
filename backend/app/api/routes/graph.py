"""Interactive Evidence Graph endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...database import get_db
from ...services.graph_builder import build_evidence_graph, expand_graph_neighborhood

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get("")
def get_global_graph(
    node_types: Optional[str] = Query(default=None, description="Comma-separated node types"),
    relationship_status: Optional[str] = Query(default="all"),
    min_score: float = Query(default=0.0, ge=0.0, le=1.0),
    limit_reports: int = Query(default=28, ge=5, le=200),
    db: Session = Depends(get_db),
):
    types_list = [t.strip() for t in node_types.split(",") if t.strip()] if node_types else None
    return build_evidence_graph(
        db,
        node_types=types_list,
        relationship_status=relationship_status,
        min_score=min_score,
        limit_reports=limit_reports,
    )


@router.get("/expand/{node_id}")
@router.get("/neighborhood/{node_id}")
def expand_node(node_id: str, db: Session = Depends(get_db)):
    return expand_graph_neighborhood(db, node_id)


@router.get("/{cluster_id}")
def get_cluster_graph(
    cluster_id: int,
    limit_reports: Optional[int] = Query(default=None, ge=1, le=200),
    node_types: Optional[str] = Query(default=None),
    relationship_status: Optional[str] = Query(default="all"),
    min_score: float = Query(default=0.0, ge=0.0, le=1.0),
    db: Session = Depends(get_db),
):
    types_list = [t.strip() for t in node_types.split(",") if t.strip()] if node_types else None
    return build_evidence_graph(
        db,
        cluster_id=cluster_id,
        limit_reports=limit_reports,
        node_types=types_list,
        relationship_status=relationship_status,
        min_score=min_score,
    )
