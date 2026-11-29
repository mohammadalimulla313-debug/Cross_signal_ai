"""Persistent notification service originating from real system and forensic events."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..models import Notification


def create_notification(
    db: Session,
    *,
    category: str,
    severity: str,
    title: str,
    message: str,
    target_type: Optional[str] = None,
    target_id: Optional[object] = None,
) -> Notification:
    notif = Notification(
        category=category,
        severity=severity,
        title=title[:255],
        message=message,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        is_read=False,
    )
    db.add(notif)
    db.flush()
    return notif


def list_notifications(
    db: Session,
    unread_only: bool = False,
    limit: int = 50,
) -> Dict[str, Any]:
    q = db.query(Notification)
    if unread_only:
        q = q.filter(Notification.is_read == False)  # noqa: E712
    items = q.order_by(Notification.created_at.desc()).limit(limit).all()
    unread_count = db.query(Notification).filter(Notification.is_read == False).count()  # noqa: E712
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "category": n.category,
                "severity": n.severity,
                "title": n.title,
                "message": n.message,
                "target_type": n.target_type,
                "target_id": n.target_id,
                "is_read": n.is_read,
                "created_at": n.created_at,
            }
            for n in items
        ],
    }
