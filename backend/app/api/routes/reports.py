"""Report upload, batch upload, direct text ingestion, listing, detail, and deletion."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session
from ...config import get_settings

from ...core.logging import logger
from ...core.permissions import get_current_user, require_roles
from ...database import get_db
from ...models import Entity, ProcessingJob, Report, ReportEntity, User
from ...schemas.report import (
    DirectTextReportRequest,
    ExtractedEntityOut,
    ReportDetailOut,
    ReportSummaryOut,
)
from ...services.audit_service import record_audit_log
from ...services.classifier import classify_report
from ...services.file_processor import (
    ingest_report_record,
    parse_uploaded_payload,
    remove_failed_upload,
    store_uploaded_bytes,
    validate_report_content,
)
from ...services.notification_service import create_notification
from ...utils.validators import validate_dataset_type
from ...workers.processing_jobs import complete_job, create_job, fail_job

router = APIRouter(prefix="/reports", tags=["reports"])


def _serialize_report_summary(db: Session, r: Report, ent_count=None) -> ReportSummaryOut:
    if ent_count is None:
        ent_count = db.query(ReportEntity).filter(ReportEntity.report_id == r.id).count()
    return ReportSummaryOut(
        id=r.id,
        report_uid=r.report_uid,
        filename=r.filename,
        channel=r.channel,
        source_type=r.source_type,
        dataset_classification=r.dataset_classification,
        processing_status=r.processing_status,
        duplicate_of_report_id=r.duplicate_of_report_id,
        scam_category=r.scam_category,
        ground_truth_label=r.ground_truth_label,
        classification_label=r.classification_label,
        classification_probability=r.classification_probability,
        classifier_model_version=r.classifier_model_version,
        report_timestamp=r.report_timestamp,
        upload_timestamp=r.upload_timestamp,
        entity_count=ent_count,
        excerpt=r.original_content[:180],
    )


def _ingest_file(
    db: Session, file: UploadFile, job: ProcessingJob, channel: str,
    dataset_classification: str, scam_category: str = "Uncategorized",
) -> List[ReportSummaryOut]:
    """Commit all rows of one file together. A running job already exists."""
    filename = file.filename or "upload.txt"
    job_id, actor = job.id, job.actor
    batch = job.job_type == "batch_upload"
    stored_path = None
    try:
        raw_bytes = file.file.read(get_settings().max_upload_bytes + 1)
        parsed_items = parse_uploaded_payload(filename, raw_bytes, channel)
        validate_dataset_type(dataset_classification)
        for item in parsed_items:
            validate_report_content(item["original_content"])
        stored_path = store_uploaded_bytes(filename, raw_bytes)

        created: List[ReportSummaryOut] = []
        for item in parsed_items:
            rep = ingest_report_record(
                db,
                original_content=item["original_content"],
                channel=channel,
                filename=filename,
                source_type="batch_upload" if batch else "file_upload",
                dataset_classification=dataset_classification,
                metadata=item.get("metadata"),
                report_timestamp=item.get("report_timestamp"),
                scam_category=scam_category if scam_category != "Uncategorized" else item.get("scam_category") or scam_category,
                ground_truth_label=item.get("ground_truth_label"),
                campaign_tag=item.get("campaign_tag"),
                stored_file_path=stored_path,
                run_extraction=True,
                actor=actor,
            )
            classify_report(db, rep)
            if not batch and rep.classification_label == "suspicious":
                create_notification(
                    db,
                    category="suspicious_report",
                    severity="warning",
                    title=f"Suspicious {rep.channel} report {rep.report_uid}",
                    message=f"File '{rep.filename}' classified suspicious (prob={rep.classification_probability}).",
                    target_type="report",
                    target_id=rep.id,
                )
            created.append(_serialize_report_summary(db, rep))

        if not batch:
            complete_job(db, job_id, {"uploaded_count": len(created)})
        db.commit()
        return created
    except Exception as exc:
        db.rollback()
        if stored_path is not None:
            remove_failed_upload(stored_path)

        # Failure history must survive independently of the rolled-back file.
        try:
            if not batch:
                fail_job(db, job_id, str(exc))
            record_audit_log(
                db, action="upload_failed", target_type="processing_job", target_id=job_id,
                actor=actor, details={"filename": filename, "error": str(exc)},
            )
            create_notification(
                db, category="upload_failed", severity="critical",
                title=f"Batch item failed: {filename}" if batch else f"Upload failed for {filename}",
                message=str(exc),
            )
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Could not record upload failure for job %s", job_id)
        raise


@router.post("/upload")
def upload_single_report(
    file: UploadFile = File(...),
    channel: str = Form(...),
    dataset_classification: str = Form("synthetic"),
    scam_category: str = Form("Uncategorized"),
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    job = create_job(db, "single_upload", actor=user.email)
    created = _ingest_file(db, file, job, channel, dataset_classification, scam_category)
    return {
        "job_uid": job.job_uid,
        "uploaded_count": len(created),
        "duplicates_detected": sum(1 for c in created if c.duplicate_of_report_id is not None),
        "reports": [c.model_dump() for c in created],
    }


@router.post("/batch-upload")
def batch_upload_reports(
    files: List[UploadFile] = File(...),
    channel: str = Form(...),
    dataset_classification: str = Form("synthetic"),
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    job = create_job(db, "batch_upload", actor=user.email)
    all_created: List[ReportSummaryOut] = []
    errors: List[Dict[str, str]] = []

    for f in files:
        try:
            created = _ingest_file(db, f, job, channel, dataset_classification)
        except Exception as exc:
            errors.append({"filename": f.filename or "unknown", "error": str(exc)})
        else:
            all_created.extend(created)

    complete_job(db, job.id, {"uploaded_count": len(all_created), "errors": len(errors)})
    db.commit()
    return {
        "job_uid": job.job_uid,
        "uploaded_count": len(all_created),
        "duplicates_detected": sum(1 for c in all_created if c.duplicate_of_report_id is not None),
        "errors": errors,
        "reports": [c.model_dump() for c in all_created],
    }


@router.post("/text")
def submit_direct_text_report(
    payload: DirectTextReportRequest,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> ReportSummaryOut:
    meta: Dict[str, Any] = {}
    if payload.sender:
        meta["sender"] = payload.sender
    if payload.subject:
        meta["subject"] = payload.subject

    rep = ingest_report_record(
        db,
        original_content=payload.content,
        channel=payload.channel,
        filename=payload.filename or "direct_submission.txt",
        source_type="direct_text",
        dataset_classification=payload.dataset_classification,
        metadata=meta,
        report_timestamp=payload.report_timestamp,
        scam_category=payload.scam_category or "Uncategorized",
        ground_truth_label=payload.ground_truth_label,
        run_extraction=True,
        actor=user.email,
    )
    classify_report(db, rep)
    db.commit()
    return _serialize_report_summary(db, rep)


@router.get("")
def list_reports(
    channel: Optional[str] = None,
    dataset_classification: Optional[str] = None,
    classification_label: Optional[str] = None,
    scam_category: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    q = db.query(Report)
    if channel and channel != "all":
        q = q.filter(Report.channel == channel)
    if dataset_classification and dataset_classification != "all":
        q = q.filter(Report.dataset_classification == dataset_classification)
    if classification_label and classification_label != "all":
        q = q.filter(Report.classification_label == classification_label)
    if scam_category and scam_category != "all":
        q = q.filter(Report.scam_category == scam_category)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            Report.original_content.ilike(pat)
            | Report.report_uid.ilike(pat)
            | Report.filename.ilike(pat)
        )

    total = q.count()
    items = q.order_by(Report.id.desc()).offset(offset).limit(limit).all()
    counts = dict(db.query(ReportEntity.report_id, func.count(ReportEntity.id))
                  .filter(ReportEntity.report_id.in_([r.id for r in items]))
                  .group_by(ReportEntity.report_id).all()) if items else {}
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_serialize_report_summary(db, r, counts.get(r.id, 0)).model_dump() for r in items],
    }


@router.get("/{report_id}", response_model=ReportDetailOut)
def get_report_detail(report_id: int, db: Session = Depends(get_db)) -> ReportDetailOut:
    r = db.query(Report).filter(Report.id == report_id).first()
    if r is None:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")

    links = (
        db.query(ReportEntity, Entity)
        .join(Entity, ReportEntity.entity_id == Entity.id)
        .filter(ReportEntity.report_id == r.id)
        .order_by(ReportEntity.start_offset.asc())
        .all()
    )
    entities_out = [
        ExtractedEntityOut(
            id=lnk.id,
            entity_id=ent.id,
            original_value=lnk.original_value,
            normalized_value=ent.normalized_value,
            entity_type=ent.entity_type,
            start_offset=lnk.start_offset,
            end_offset=lnk.end_offset,
            extraction_method=lnk.extraction_method,
            confidence=lnk.confidence,
            supporting_excerpt=lnk.supporting_excerpt,
            is_common_indicator=ent.is_common_indicator,
        )
        for lnk, ent in links
    ]

    return ReportDetailOut(
        id=r.id,
        report_uid=r.report_uid,
        filename=r.filename,
        channel=r.channel,
        source_type=r.source_type,
        dataset_classification=r.dataset_classification,
        processing_status=r.processing_status,
        duplicate_of_report_id=r.duplicate_of_report_id,
        scam_category=r.scam_category,
        ground_truth_label=r.ground_truth_label,
        classification_label=r.classification_label,
        classification_probability=r.classification_probability,
        classifier_model_version=r.classifier_model_version,
        report_timestamp=r.report_timestamp,
        upload_timestamp=r.upload_timestamp,
        entity_count=len(entities_out),
        excerpt=r.original_content[:180],
        original_content=r.original_content,
        preprocessed_text=r.preprocessed_text,
        metadata=json.loads(r.metadata_json or "{}"),
        classification_explanation=json.loads(r.classification_explanation_json or "{}"),
        entities=entities_out,
    )


@router.delete("/{report_id}")
def delete_report(
    report_id: int,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    r = db.query(Report).filter(Report.id == report_id).first()
    if r is None:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")
    uid = r.report_uid
    db.delete(r)
    record_audit_log(db, action="report_deleted", target_type="report", target_id=report_id, actor=user.email, details={"report_uid": uid})
    db.commit()
    return {"deleted": True, "report_id": report_id, "report_uid": uid}
