"""Relationship and RelationshipEvidence ORM models."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Relationship(Base):
    __tablename__ = "relationships"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_a_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True, nullable=False)
    report_b_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True, nullable=False)
    channel_pair: Mapped[str] = mapped_column(String(64), index=True, nullable=False)

    overall_score: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    priority_tier: Mapped[str] = mapped_column(String(16), index=True, nullable=False)  # high | medium | low | minimal
    exact_entity_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rarity_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    semantic_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    temporal_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    threat_intel_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # Always starts as 'candidate'; only explicit analyst action may confirm/reject
    status: Mapped[str] = mapped_column(String(24), index=True, nullable=False, default="candidate")
    explanation_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    missing_evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    counter_evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    temporal_details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    semantic_model_version: Mapped[str] = mapped_column(String(64), nullable=False, default="tfidf-cosine-v1")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    evidence_items = relationship("RelationshipEvidence", back_populates="relationship_ref", cascade="all, delete-orphan")
    decisions = relationship("AnalystDecision", back_populates="relationship_ref", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("report_a_id", "report_b_id", name="uq_relationship_report_pair"),
    )


class RelationshipEvidence(Base):
    __tablename__ = "relationship_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    relationship_id: Mapped[int] = mapped_column(ForeignKey("relationships.id", ondelete="CASCADE"), index=True, nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(48), nullable=False)  # shared_entity | semantic | temporal | threat_intel | counter_evidence
    indicator_value: Mapped[str] = mapped_column(String(512), nullable=False)
    entity_id: Mapped[Optional[int]] = mapped_column(ForeignKey("entities.id", ondelete="SET NULL"), nullable=True)
    weight_contribution: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rarity_weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    relationship_ref = relationship("Relationship", back_populates="evidence_items")
