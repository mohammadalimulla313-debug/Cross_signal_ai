"""Threat intelligence lookup and cached results endpoints."""

from __future__ import annotations

import json
from typing import Any, Dict

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ...config import get_settings
from ...core.permissions import require_roles
from ...core.security import rate_limit_expensive
from ...database import get_db
from ...models import ThreatIntelligenceResult, User
from ...schemas.case import ThreatIntelLookupRequest
from ...services.threat_intelligence import lookup_urlhaus_indicator

router = APIRouter(prefix="/intelligence", tags=["threat-intelligence"])


@router.post("/lookup")
def lookup_indicator(
    payload: ThreatIntelLookupRequest,
    request: Request,
    _user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    rate_limit_expensive(request)
    return lookup_urlhaus_indicator(db, payload.indicator, indicator_type=payload.indicator_type)


@router.get("/results")
def list_intelligence_results(db: Session = Depends(get_db)) -> Dict[str, Any]:
    settings = get_settings()
    rows = (
        db.query(ThreatIntelligenceResult)
        .order_by(ThreatIntelligenceResult.retrieved_at.desc())
        .limit(100)
        .all()
    )
    return {
        "urlhaus_configured": bool(settings.urlhaus_api_key.strip()),
        "total": len(rows),
        "items": [
            {
                "id": r.id,
                "indicator_value": r.indicator_value,
                "indicator_type": r.indicator_type,
                "source": r.source,
                "lookup_status": r.lookup_status,
                "threat_level": r.threat_level,
                "tags": json.loads(r.tags_json or "[]"),
                "raw_summary": r.raw_summary,
                "retrieved_at": r.retrieved_at,
            }
            for r in rows
        ],
    }
