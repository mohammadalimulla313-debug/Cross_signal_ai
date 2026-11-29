"""Unified Global Search endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...core.permissions import get_current_user
from ...database import get_db
from ...models import User
from ...services.search_service import run_global_search

router = APIRouter(prefix="/search", tags=["search"])


@router.get("")
def global_search(
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=12, ge=1, le=50),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return run_global_search(db, q, limit=limit)
