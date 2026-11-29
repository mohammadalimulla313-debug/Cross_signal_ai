"""Evidence-Grounded Investigation Assistant routes."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...core.permissions import get_current_user
from ...database import get_db
from ...models import User
from ...services.investigation_assistant import answer_investigation_query

router = APIRouter(prefix="/assistant", tags=["investigation-assistant"])


class AssistantQueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000)
    case_id: Optional[int] = None
    campaign_id: Optional[int] = None


@router.post("/query")
def query_assistant(
    payload: AssistantQueryRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return answer_investigation_query(
        db,
        query=payload.query,
        case_id=payload.case_id,
        campaign_id=payload.campaign_id,
    )
