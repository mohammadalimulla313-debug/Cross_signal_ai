"""Entity and ReportEntity ORM models."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Entity(Base):
    __tablename__ = "entities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(512), index=True, nullable=False)
    canonical_sample: Mapped[str] = mapped_column(String(512), nullable=False)
    frequency: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_common_indicator: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    first_observed: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_observed: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    report_links = relationship("ReportEntity", back_populates="entity", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("entity_type", "normalized_value", name="uq_entity_type_norm"),
    )


class ReportEntity(Base):
    __tablename__ = "report_entities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True, nullable=False)
    entity_id: Mapped[int] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"), index=True, nullable=False)

    original_value: Mapped[str] = mapped_column(String(512), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    start_offset: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    end_offset: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False, default="regex")
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    supporting_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    report = relationship("Report", back_populates="entities")
    entity = relationship("Entity", back_populates="report_links")

    __table_args__ = (
        Index("ix_report_entities_pair", "report_id", "entity_id"),
    )
