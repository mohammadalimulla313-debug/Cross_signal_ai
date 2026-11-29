"""Saved Investigation Views and Background Processing Jobs endpoints."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...core.permissions import get_current_user, require_roles
from ...database import get_db
from ...models import ProcessingJob, SavedView, User
from ...workers.processing_jobs import serialize_job

router = APIRouter(tags=["saved-views-and-jobs"])


class SavedViewCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=128)
    target_section: str = Field(..., min_length=2, max_length=64)
    filters: Dict[str, Any] = Field(default_factory=dict)


class SavedViewUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=128)
    filters: Optional[Dict[str, Any]] = None


@router.get("/views")
def list_saved_views(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.query(SavedView).order_by(SavedView.updated_at.desc()).all()
    return {
        "items": [
            {
                "id": v.id,
                "name": v.name,
                "target_section": v.target_section,
                "filters": json.loads(v.filters_json or "{}"),
                "owner_email": v.owner_email,
                "created_at": v.created_at,
                "updated_at": v.updated_at,
            }
            for v in rows
        ]
    }


@router.post("/views")
def create_saved_view(
    payload: SavedViewCreate,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    v = SavedView(
        name=payload.name.strip(),
        target_section=payload.target_section,
        filters_json=json.dumps(payload.filters),
        owner_email=user.email,
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return {
        "id": v.id,
        "name": v.name,
        "target_section": v.target_section,
        "filters": json.loads(v.filters_json or "{}"),
        "owner_email": v.owner_email,
    }


@router.patch("/views/{view_id}")
def rename_saved_view(
    view_id: int,
    payload: SavedViewUpdate,
    _user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    v = db.query(SavedView).filter(SavedView.id == view_id).first()
    if v is None:
        raise HTTPException(status_code=404, detail="Saved view not found")
    if payload.name is not None:
        v.name = payload.name.strip()
    if payload.filters is not None:
        v.filters_json = json.dumps(payload.filters)
    db.commit()
    db.refresh(v)
    return {
        "id": v.id,
        "name": v.name,
        "target_section": v.target_section,
        "filters": json.loads(v.filters_json or "{}"),
    }


@router.delete("/views/{view_id}")
def delete_saved_view(
    view_id: int,
    _user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    v = db.query(SavedView).filter(SavedView.id == view_id).first()
    if v is None:
        raise HTTPException(status_code=404, detail="Saved view not found")
    db.delete(v)
    db.commit()
    return {"deleted": True, "id": view_id}


@router.get("/jobs")
def list_jobs(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.query(ProcessingJob).order_by(ProcessingJob.created_at.desc()).limit(50).all()
    return {"items": [serialize_job(j) for j in rows]}
