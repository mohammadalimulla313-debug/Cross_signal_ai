"""Cross-channel correlation, analyst decision, and settings schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class CorrelationRunRequest(BaseModel):
    report_ids: Optional[List[int]] = None
    dataset_classification: Optional[str] = None  # public | synthetic | all
    min_score: float = Field(default=0.18, ge=0.0, le=1.0)
    include_threat_intel: bool = False
    limit_reports: int = Field(default=250, ge=2, le=1000)


class RelationshipEvidenceOut(BaseModel):
    id: int
    evidence_type: str
    indicator_value: str
    entity_id: Optional[int] = None
    weight_contribution: float
    rarity_weight: float
    details: Dict[str, Any] = Field(default_factory=dict)


class AnalystDecisionRequest(BaseModel):
    decision: str = Field(..., description="confirmed | rejected | needs_review")
    analyst_name: Optional[str] = Field(
        default=None, min_length=1, max_length=128,
        description="Legacy input, ignored. The authenticated account identifies the analyst.",
    )
    reason: str = Field(..., min_length=3, max_length=2000)
    notes: str = Field(default="", max_length=4000)


class AnalystDecisionOut(BaseModel):
    id: int
    analyst_name: str
    decision: str
    previous_decision: str
    reason: str
    notes: str
    decided_at: datetime


class RelationshipOut(BaseModel):
    id: int
    report_a_id: int
    report_b_id: int
    report_a_uid: str
    report_b_uid: str
    report_a_channel: str
    report_b_channel: str
    report_a_excerpt: str
    report_b_excerpt: str
    channel_pair: str
    overall_score: float
    priority_tier: str
    exact_entity_score: float
    rarity_score: float
    semantic_score: float
    temporal_score: float
    threat_intel_score: float
    status: str
    explanation_text: str
    missing_evidence: List[str] = Field(default_factory=list)
    counter_evidence: List[str] = Field(default_factory=list)
    temporal_details: Dict[str, Any] = Field(default_factory=dict)
    semantic_model_version: str
    evidence_items: List[RelationshipEvidenceOut] = Field(default_factory=list)
    decisions: List[AnalystDecisionOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ScoringConfigUpdate(BaseModel):
    weight_exact_entity: float = Field(..., ge=0.0, le=1.0)
    weight_rarity: float = Field(..., ge=0.0, le=1.0)
    weight_semantic: float = Field(..., ge=0.0, le=1.0)
    weight_temporal: float = Field(..., ge=0.0, le=1.0)
    weight_threat_intel: float = Field(..., ge=0.0, le=1.0)
    high_priority_threshold: float = Field(..., ge=0.1, le=1.0)
    medium_priority_threshold: float = Field(..., ge=0.05, le=1.0)
    low_priority_threshold: float = Field(..., ge=0.01, le=1.0)
    temporal_window_hours: int = Field(..., ge=1, le=720)
