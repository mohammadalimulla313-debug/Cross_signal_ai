"""V2 SQLAlchemy models: Campaign DNA candidates and Detection Rule Builder."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CampaignCandidate(Base):
    __tablename__ = "campaign_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_uid: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    analyst_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="machine_suggested"
    )
    strength_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    channel_diversity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    channels_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    report_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    shared_indicators_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    impersonated_brands_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    requested_actions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    monetary_patterns_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    language_patterns_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    temporal_pattern_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    supporting_evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    counter_evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    missing_evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    analyst_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class DetectionRule(Base):
    __tablename__ = "detection_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_uid: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    rule_type: Mapped[str] = mapped_column(String(48), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="medium")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    conditions_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    explanation_template: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class DetectionRuleRun(Base):
    __tablename__ = "detection_rule_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("detection_rules.id", ondelete="CASCADE"), index=True, nullable=False)
    rule_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    dataset_scope: Mapped[str] = mapped_column(String(48), nullable=False, default="all")
    reports_scanned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    match_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    false_positive_notes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    matches_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    executed_by: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
