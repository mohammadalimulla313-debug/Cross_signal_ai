"""Report ORM model."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Float, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_uid: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False, default="direct_input.txt")
    channel: Mapped[str] = mapped_column(String(32), index=True, nullable=False)  # email | sms | call_transcript
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="upload")
    dataset_classification: Mapped[str] = mapped_column(String(16), index=True, nullable=False, default="synthetic")
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    content_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    duplicate_of_report_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    original_content: Mapped[str] = mapped_column(Text, nullable=False)
    preprocessed_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    stored_file_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    report_timestamp: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    upload_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    # Ground-truth / dataset labels when provided (for supervised ML & evaluation only)
    ground_truth_label: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    scam_category: Mapped[str] = mapped_column(String(64), index=True, nullable=False, default="Uncategorized")
    campaign_tag: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # ML Classifier outputs (kept strictly separate from cross-report relationship scoring)
    classification_label: Mapped[Optional[str]] = mapped_column(String(32), index=True, nullable=True)
    classification_probability: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    classification_explanation_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    classifier_model_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    entities = relationship("ReportEntity", back_populates="report", cascade="all, delete-orphan")
    timeline_events = relationship("TimelineEvent", back_populates="report", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_reports_channel_dataset", "channel", "dataset_classification"),
    )
