"""Cluster and ClusterReport ORM models."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Cluster(Base):
    __tablename__ = "clusters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cluster_uid: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    cluster_type: Mapped[str] = mapped_column(String(32), nullable=False, default="machine_suggested")  # machine_suggested | analyst_confirmed
    analyst_status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="candidate")
    channel_diversity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    shared_entities_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    report_links = relationship("ClusterReport", back_populates="cluster", cascade="all, delete-orphan")


class ClusterReport(Base):
    __tablename__ = "cluster_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(ForeignKey("clusters.id", ondelete="CASCADE"), index=True, nullable=False)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True, nullable=False)
    added_by: Mapped[str] = mapped_column(String(32), nullable=False, default="correlation_engine")
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    cluster = relationship("Cluster", back_populates="report_links")

    __table_args__ = (
        UniqueConstraint("cluster_id", "report_id", name="uq_cluster_report"),
    )
