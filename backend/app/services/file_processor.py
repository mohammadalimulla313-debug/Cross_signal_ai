"""Secure file processor for Email (.eml), SMS (.txt/.csv), and Call Transcripts (.txt/.csv)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import tuple_
from sqlalchemy.orm import Session

from ..config import get_settings
from ..core.exceptions import ValidationFailedError
from ..core.logging import logger
from ..core.security import resolve_safe_path, sanitize_filename
from ..models import Entity, Report, ReportEntity, TimelineEvent
from ..utils.validators import validate_channel, validate_dataset_type, validate_upload_file
from .audit_service import record_audit_log
from .email_parser import parse_eml_bytes
from .entity_extractor import extract_entities_from_text
from .entity_normalizer import parse_timestamp_safe
from .evidence_integrity import record_evidence_acquisition
from .text_preprocessor import preprocess_for_ml


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def parse_uploaded_payload(
    filename: str,
    raw_bytes: bytes,
    channel: str,
) -> List[Dict[str, Any]]:
    """Parse .eml, .txt, or .csv file into one or more normalized report records."""
    settings = get_settings()
    ext = validate_upload_file(filename, raw_bytes, settings.max_upload_bytes)
    ch = validate_channel(channel)

    if ch == "email" and ext == ".eml":
        parsed = parse_eml_bytes(raw_bytes)
        if not any(parsed["metadata"].get(k) for k in ("from", "sender", "subject", "to", "recipient")):
            raise ValidationFailedError("Email needs a sender, recipient or subject")
        return [{
            "original_content": parsed["text"],
            "metadata": parsed["metadata"],
            "report_timestamp": parsed["report_timestamp"],
            "scam_category": "Uncategorized",
            "ground_truth_label": None,
        }]

    decoded = raw_bytes.decode("utf-8", errors="replace")
    if ext == ".txt":
        lines = [ln.strip() for ln in decoded.splitlines() if ln.strip()]
        # For SMS .txt with multiple short lines vs single call transcript
        if ch == "sms" and len(lines) > 1 and not any(k in decoded.lower() for k in ("caller:", "agent:", "speaker", "[00:")):
            # If user uploaded a multi-message SMS .txt where each line looks like a separate message (>15 chars)
            if all(len(ln) > 15 for ln in lines[:5]) and len(lines) <= 200:
                return [
                    {
                        "original_content": ln,
                        "metadata": {"line_number": idx + 1, "format": "txt_lines"},
                        "report_timestamp": None,
                        "scam_category": "Uncategorized",
                        "ground_truth_label": None,
                    }
                    for idx, ln in enumerate(lines)
                ]
        return [{
            "original_content": decoded.strip(),
            "metadata": {"format": "txt", "preserved_speakers": ch == "call_transcript"},
            "report_timestamp": None,
            "scam_category": "Uncategorized",
            "ground_truth_label": None,
        }]

    if ext == ".csv":
        reader = csv.DictReader(io.StringIO(decoded.lstrip("\ufeff")), strict=True)
        try:
            fields = reader.fieldnames
            records = list(reader)
        except csv.Error as exc:
            raise ValidationFailedError("Malformed CSV quoting or oversized field") from exc
        if not fields:
            raise ValidationFailedError("CSV file has no header row")
        rows: List[Dict[str, Any]] = []
        if len(set(f.strip().casefold() for f in fields)) != len(fields):
            raise ValidationFailedError("Duplicate CSV column")
        for idx, row in enumerate(records):
            if None in row or None in row.values():
                raise ValidationFailedError(f"Malformed CSV row {idx+2}")
            norm_row = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k is not None}
            content = (
                norm_row.get("content")
                or norm_row.get("text")
                or norm_row.get("message")
                or norm_row.get("maintext")
                or norm_row.get("transcript")
                or norm_row.get("body")
                or ""
            )
            if not content:
                continue
            speaker = norm_row.get("speaker") or norm_row.get("sender") or ""
            ts_str = norm_row.get("timestamp") or norm_row.get("date") or norm_row.get("timereceived") or ""
            if speaker and ch == "call_transcript" and not content.lower().startswith(speaker.lower()):
                content = f"{speaker}: {content}"
            rows.append({
                "original_content": content,
                "metadata": {
                    "row_index": idx + 1,
                    "sender": speaker,
                    "subject": norm_row.get("subject", ""),
                    "raw_timestamp": ts_str,
                },
                "report_timestamp": parse_timestamp_safe(ts_str),
                "scam_category": norm_row.get("category") or norm_row.get("message categories") or "Uncategorized",
                "ground_truth_label": norm_row.get("label") or norm_row.get("ground_truth_label") or None,
                "campaign_tag": norm_row.get("campaign") or norm_row.get("campaign_tag") or None,
            })
        if not rows:
            raise ValidationFailedError("CSV file contained no valid text/content rows")
        return rows

    raise ValidationFailedError(f"Unsupported extension '{ext}' for channel '{ch}'")


def validate_report_content(text: str) -> str:
    content = (text or "").strip()
    if len(content) < 3:
        raise ValidationFailedError("Report content must be at least 3 characters")
    return content


def ingest_report_record(
    db: Session,
    *,
    original_content: str,
    channel: str,
    filename: str,
    source_type: str,
    dataset_classification: str,
    metadata: Optional[Dict[str, Any]] = None,
    report_timestamp: Optional[datetime] = None,
    scam_category: str = "Uncategorized",
    ground_truth_label: Optional[str] = None,
    campaign_tag: Optional[str] = None,
    stored_file_path: Optional[str] = None,
    run_extraction: bool = True,
    actor: str = "analyst",
) -> Report:
    """Create a Report row, check duplicates, extract entities, and record timeline events."""
    ch = validate_channel(channel)
    ds_class = validate_dataset_type(dataset_classification)
    content = validate_report_content(original_content)

    c_hash = sha256_text(f"{ch}::{content}")
    existing_dup = db.query(Report).filter(Report.content_hash == c_hash).first()

    uid = f"RPT-{uuid.uuid4().hex[:8].upper()}"
    now = datetime.now(timezone.utc)
    report = Report(
        report_uid=uid,
        filename=filename[:255],
        channel=ch,
        source_type=source_type,
        dataset_classification=ds_class,
        processing_status="processed" if run_extraction else "uploaded",
        content_hash=c_hash,
        duplicate_of_report_id=existing_dup.id if existing_dup else None,
        original_content=content,
        preprocessed_text=preprocess_for_ml(content),
        metadata_json=json.dumps(metadata or {}, default=str),
        stored_file_path=stored_file_path,
        report_timestamp=report_timestamp,
        upload_timestamp=now,
        ground_truth_label=ground_truth_label,
        scam_category=scam_category or "Uncategorized",
        campaign_tag=campaign_tag,
    )
    db.add(report)
    db.flush()

    # Record upload timestamp event clearly distinguished from message dates
    db.add(
        TimelineEvent(
            report_id=report.id,
            event_type="report_ingested",
            date_source="upload_time",
            event_timestamp=report.upload_timestamp,
            title=f"Ingested {ch} report {uid}",
            details=f"Source={source_type}, File={filename}, Dataset={ds_class}",
        )
    )
    if report_timestamp is not None:
        db.add(
            TimelineEvent(
                report_id=report.id,
                event_type="report_metadata_timestamp",
                date_source="report_metadata",
                event_timestamp=report_timestamp,
                title=f"Metadata timestamp on {uid}",
                details=f"Channel={ch}",
            )
        )

    if run_extraction:
        extract_and_store_entities(db, report)

    raw_evidence_bytes = (
        Path(stored_file_path).read_bytes()
        if stored_file_path and Path(stored_file_path).exists()
        else content.encode("utf-8", errors="replace")
    )
    record_evidence_acquisition(
        db,
        report=report,
        raw_bytes=raw_evidence_bytes,
        original_filename=filename,
        stored_filename=stored_file_path or "",
        content_type="message/rfc822" if filename.lower().endswith(".eml") else "text/plain",
        uploader_identity=actor,
        source_metadata=metadata,
    )

    record_audit_log(
        db,
        action="report_ingested",
        target_type="report",
        target_id=report.id,
        actor=actor,
        details={"report_uid": uid, "channel": ch, "duplicate_of": report.duplicate_of_report_id},
    )
    return report


def remove_failed_upload(path: str) -> None:
    """Only called for a path this operation created exclusively."""
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        logger.exception("Could not remove failed upload %s", path)


def store_uploaded_bytes(filename: str, raw_bytes: bytes) -> str:
    settings = get_settings()
    safe_name = sanitize_filename(filename)
    dest: Path = resolve_safe_path(settings.upload_dir, safe_name)
    # Never overwrite or clean up an existing file on a name collision.
    stream = dest.open("xb")
    try:
        with stream:
            stream.write(raw_bytes)
    except Exception:
        remove_failed_upload(str(dest))
        raise
    return str(dest)


def extract_and_store_entities(db: Session, report: Report) -> List[ReportEntity]:
    """Run NLP extraction on a report and upsert normalized entities."""
    # Clear existing links for idempotent re-analysis
    existing_links = db.query(ReportEntity).filter(ReportEntity.report_id == report.id).all()
    if existing_links:
        old_ids = {link.entity_id for link in existing_links}
        old = {e.id:e for e in db.query(Entity).filter(Entity.id.in_(old_ids))}
        for link in existing_links:
            ent = old[link.entity_id]
            ent.frequency = max(0, ent.frequency-1)
            db.delete(link)
    db.flush()

    extracted = extract_entities_from_text(report.original_content)
    created_links: List[ReportEntity] = []
    obs_time = report.report_timestamp or report.upload_timestamp or datetime.now(timezone.utc)
    if obs_time.tzinfo is None:
        obs_time = obs_time.replace(tzinfo=timezone.utc)
    else:
        obs_time = obs_time.astimezone(timezone.utc)

    keys = list({(item["entity_type"], item["normalized_value"]) for item in extracted})
    entities = {}
    for i in range(0, len(keys), 400):
        existing = db.query(Entity).filter(
            tuple_(Entity.entity_type, Entity.normalized_value).in_(keys[i:i+400]))
        entities.update({(e.entity_type, e.normalized_value): e for e in existing})
    for item in extracted:
        key = (item["entity_type"], item["normalized_value"])
        ent = entities.get(key)
        if ent is None:
            ent = Entity(
                entity_type=item["entity_type"],
                normalized_value=item["normalized_value"],
                canonical_sample=item["original_value"][:512],
                frequency=1,
                is_common_indicator=bool(item["is_common_indicator"]),
                first_observed=obs_time,
                last_observed=obs_time,
            )
            entities[key] = ent
            db.add(ent)
            db.flush()
            db.add(
                TimelineEvent(
                    report_id=report.id,
                    entity_value=f"{ent.entity_type}:{ent.normalized_value}",
                    event_type="indicator_first_observed",
                    date_source="report_metadata" if report.report_timestamp else "upload_time",
                    event_timestamp=obs_time,
                    title=f"First observed {ent.entity_type}: {ent.normalized_value}",
                    details=f"Extracted via {item['extraction_method']} in {report.report_uid}",
                )
            )
        else:
            ent.frequency += 1
            first_obs = ent.first_observed.replace(tzinfo=timezone.utc) if ent.first_observed.tzinfo is None else ent.first_observed.astimezone(timezone.utc)
            last_obs = ent.last_observed.replace(tzinfo=timezone.utc) if ent.last_observed.tzinfo is None else ent.last_observed.astimezone(timezone.utc)
            if obs_time < first_obs:
                ent.first_observed = obs_time
            if obs_time > last_obs:
                ent.last_observed = obs_time

        if item["entity_type"] == "date":
            parsed_msg_dt = parse_timestamp_safe(item["normalized_value"])
            if parsed_msg_dt is not None:
                db.add(
                    TimelineEvent(
                        report_id=report.id,
                        entity_value=item["normalized_value"],
                        event_type="extracted_message_date",
                        date_source="extracted_message_date",
                        event_timestamp=parsed_msg_dt,
                        title=f"Date mentioned in {report.report_uid}: {item['original_value']}",
                        details=item["supporting_excerpt"],
                    )
                )

        link = ReportEntity(
            report_id=report.id,
            entity_id=ent.id,
            original_value=item["original_value"][:512],
            entity_type=item["entity_type"],
            start_offset=item["start_offset"],
            end_offset=item["end_offset"],
            extraction_method=item["extraction_method"],
            confidence=item["confidence"],
            supporting_excerpt=item["supporting_excerpt"],
        )
        db.add(link)
        created_links.append(link)

    report.processing_status = "analysed"
    db.flush()
    return created_links
