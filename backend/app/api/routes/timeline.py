"""Incident timeline explorer endpoint."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...database import get_db
from ...services.timeline_service import query_timeline_events

router = APIRouter(prefix="/timeline", tags=["timeline"])


@router.get("")
def get_timeline(
    report_id: Optional[int] = None,
    entity: Optional[str] = None,
    cluster_id: Optional[int] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    limit: int = Query(default=150, ge=1, le=500),
    db: Session = Depends(get_db),
):
    events = query_timeline_events(
        db,
        report_id=report_id,
        entity_value=entity,
        cluster_id=cluster_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
    )
    return {"total": len(events), "items": events}
