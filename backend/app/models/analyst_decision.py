"""Analyst decisions, timeline events, threat intelligence, model versions, audit logs, and settings."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AnalystDecision(Base):
    __tablename__ = "analyst_decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    relationship_id: Mapped[int] = mapped_column(ForeignKey("relationships.id", ondelete="CASCADE"), index=True, nullable=False)
    analyst_name: Mapped[str] = mapped_column(String(128), nullable=False, default="Lead Investigator")
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # confirmed | rejected | needs_review
    previous_decision: Mapped[str] = mapped_column(String(32), nullable=False, default="candidate")
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    relationship_ref = relationship("Relationship", back_populates="decisions")


class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_id: Mapped[Optional[int]] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True, nullable=True)
    cluster_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clusters.id", ondelete="SET NULL"), index=True, nullable=True)
    entity_value: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    event_type: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    # Distinguish upload_time vs extracted_message_date vs analyst_decision vs indicator_first_seen
    date_source: Mapped[str] = mapped_column(String(48), nullable=False, default="upload_time")
    event_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")

    report = relationship("Report", back_populates="timeline_events")


class ThreatIntelligenceResult(Base):
    __tablename__ = "threat_intelligence_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    indicator_value: Mapped[str] = mapped_column(String(512), index=True, nullable=False)
    indicator_type: Mapped[str] = mapped_column(String(32), nullable=False, default="url")
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="urlhaus")
    lookup_status: Mapped[str] = mapped_column(String(32), nullable=False)  # confirmed_match | no_match | unavailable | not_configured
    threat_level: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    raw_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_tag: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    algorithm: Mapped[str] = mapped_column(String(128), nullable=False)
    dataset_scope: Mapped[str] = mapped_column(String(64), nullable=False, default="public+synthetic")
    train_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    test_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accuracy: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    precision: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recall: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    f1_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    false_positive_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    metrics_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    artifact_path: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    action: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    target_type: Mapped[str] = mapped_column(String(48), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="GENESIS")
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
