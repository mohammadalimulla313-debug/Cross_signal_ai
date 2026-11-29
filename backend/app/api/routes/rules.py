"""Detection Rule Builder routes (constrained non-executable rule schemas)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...core.permissions import get_current_user, require_roles
from ...database import get_db
from ...models import User
from ...services.detection_rules import (
    create_detection_rule,
    list_detection_rules,
    run_detection_rule,
    update_detection_rule,
)

router = APIRouter(prefix="/rules", tags=["detection-rules"])


class CreateRuleRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=160)
    description: str = Field(default="", max_length=1000)
    rule_type: str = Field(..., max_length=48)
    severity: str = Field(default="medium", max_length=24)
    conditions: Dict[str, Any] = Field(default_factory=dict)
    explanation_template: str = Field(default="", max_length=1000)


class UpdateRuleRequest(BaseModel):
    enabled: Optional[bool] = None
    severity: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    conditions: Optional[Dict[str, Any]] = None
    explanation_template: Optional[str] = None


@router.get("")
def get_rules(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    items = list_detection_rules(db)
    return {"total": len(items), "items": items}


@router.post("")
def post_rule(
    payload: CreateRuleRequest,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return create_detection_rule(
        db,
        name=payload.name,
        description=payload.description,
        rule_type=payload.rule_type,
        severity=payload.severity,
        conditions=payload.conditions,
        explanation_template=payload.explanation_template,
        actor=admin.email,
    )


@router.patch("/{rule_id}")
def patch_rule(
    rule_id: int,
    payload: UpdateRuleRequest,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return update_detection_rule(
        db,
        rule_id,
        enabled=payload.enabled,
        severity=payload.severity,
        name=payload.name,
        description=payload.description,
        conditions=payload.conditions,
        explanation_template=payload.explanation_template,
        actor=admin.email,
    )


@router.post("/{rule_id}/test")
def test_rule(
    rule_id: int,
    dataset_scope: str = Query(default="all"),
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return run_detection_rule(db, rule_id, dataset_scope=dataset_scope, actor=user.email)
