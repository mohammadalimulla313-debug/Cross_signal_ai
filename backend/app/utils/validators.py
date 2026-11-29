"""Validation helpers for uploaded files and request payloads."""

from __future__ import annotations

from pathlib import Path
from typing import Set

from ..core.exceptions import ValidationFailedError

ALLOWED_EXTENSIONS: Set[str] = {".eml", ".txt", ".csv"}
ALLOWED_CHANNELS: Set[str] = {"email", "sms", "call_transcript"}
ALLOWED_DATASET_TYPES: Set[str] = {"public", "synthetic"}
ALLOWED_DECISIONS: Set[str] = {"confirmed", "rejected", "needs_review", "candidate"}
ALLOWED_CASE_STATUSES: Set[str] = {
    "Open",
    "Under Investigation",
    "Pending Review",
    "Confirmed Links",
    "Closed",
}


def validate_upload_file(filename: str, content_bytes: bytes, max_bytes: int) -> str:
    """Validate extension, non-empty size, and size limit."""
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationFailedError(
            f"Unsupported file format '{ext}'. Allowed formats: .eml, .txt, .csv"
        )
    if not content_bytes or len(content_bytes) == 0:
        raise ValidationFailedError("Uploaded file is empty")
    if len(content_bytes) > max_bytes:
        raise ValidationFailedError(
            f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB"
        )
    return ext


def validate_channel(channel: str) -> str:
    norm = (channel or "").strip().lower()
    if norm in ("call", "transcript", "call transcript", "call_transcript"):
        norm = "call_transcript"
    if norm not in ALLOWED_CHANNELS:
        raise ValidationFailedError(
            f"Invalid channel '{channel}'. Expected one of: email, sms, call_transcript"
        )
    return norm


def validate_dataset_type(dataset_type: str) -> str:
    norm = (dataset_type or "synthetic").strip().lower()
    if norm not in ALLOWED_DATASET_TYPES:
        raise ValidationFailedError("dataset_classification must be 'public' or 'synthetic'")
    return norm
