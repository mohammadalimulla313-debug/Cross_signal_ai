"""Campaign DNA Intelligence routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...core.permissions import get_current_user, require_roles
from ...database import get_db
from ...models import User
from ...services.campaign_dna import (
    analyze_campaign_dna,
    decide_campaign,
    get_campaign_detail,
    list_campaigns,
)

router = APIRouter(prefix="/campaigns", tags=["campaign-dna"])


class CampaignDecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(confirmed|rejected|needs_review|machine_suggested)$")
    note: str = Field(default="", max_length=2000)


@router.get("")
def get_campaigns(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    items = list_campaigns(db)
    return {"total": len(items), "items": items}


@router.post("/analyse")
def run_campaign_dna(
    min_score: float = Query(default=0.25, ge=0.05, le=1.0),
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return analyze_campaign_dna(db, min_score=min_score, actor=user.email)


@router.get("/{campaign_id}")
def fetch_campaign(
    campaign_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return get_campaign_detail(db, campaign_id)


@router.post("/{campaign_id}/decision")
def decide_campaign_status(
    campaign_id: int,
    payload: CampaignDecisionRequest,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return decide_campaign(
        db,
        campaign_id=campaign_id,
        decision=payload.decision,
        analyst_name=user.full_name,
        note=payload.note,
    )
