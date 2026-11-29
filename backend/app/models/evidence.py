"""EvidenceIntegrity ORM model for forensic hash verification and chain-of-custody history."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EvidenceIntegrity(Base):
    __tablename__ = "evidence_integrity"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evidence_uid: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False, default="text/plain")
    uploader_identity: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    source_metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    custody_events_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="verified")
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
