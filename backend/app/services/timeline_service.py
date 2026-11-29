"""Chronological timeline query service distinguishing upload time vs message dates."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..models import ClusterReport, TimelineEvent


def query_timeline_events(
    db: Session,
    *,
    report_id: Optional[int] = None,
    entity_value: Optional[str] = None,
    cluster_id: Optional[int] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    limit: int = 200,
) -> List[Dict[str, Any]]:
    q = db.query(TimelineEvent)
    if report_id is not None:
        q = q.filter(TimelineEvent.report_id == report_id)
    if entity_value:
        q = q.filter(TimelineEvent.entity_value.ilike(f"%{entity_value.strip()}%"))
    if cluster_id is not None:
        rep_ids = [
            cr.report_id
            for cr in db.query(ClusterReport).filter(ClusterReport.cluster_id == cluster_id).all()
        ]
        if not rep_ids:
            return []
        q = q.filter((TimelineEvent.cluster_id == cluster_id) | (TimelineEvent.report_id.in_(rep_ids)))
    if date_from is not None:
        q = q.filter(TimelineEvent.event_timestamp >= date_from)
    if date_to is not None:
        q = q.filter(TimelineEvent.event_timestamp <= date_to)

    events = q.order_by(TimelineEvent.event_timestamp.desc()).limit(limit).all()
    return [
        {
            "id": ev.id,
            "report_id": ev.report_id,
            "cluster_id": ev.cluster_id,
            "entity_value": ev.entity_value,
            "event_type": ev.event_type,
            "date_source": ev.date_source,
            "event_timestamp": ev.event_timestamp,
            "title": ev.title,
            "details": ev.details,
        }
        for ev in events
    ]
