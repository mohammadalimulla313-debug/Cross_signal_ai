"""Lightweight DB-backed background job tracker for batch/expensive operations."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from ..models import ProcessingJob


def create_job(db: Session, job_type: str, actor: str = "system") -> ProcessingJob:
    job = ProcessingJob(
        job_uid=f"JOB-{uuid.uuid4().hex[:8].upper()}",
        job_type=job_type,
        status="running",
        progress_pct=10,
        actor=actor,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def complete_job(db: Session, job_id: int, result: Dict[str, Any]) -> None:
    """Stage completion in the caller's transaction."""
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if job:
        job.status = "completed"
        job.progress_pct = 100
        job.result_json = json.dumps(result, default=str)
        job.updated_at = datetime.now(timezone.utc)


def fail_job(db: Session, job_id: int, error_message: str) -> None:
    """Stage failure after the caller has rolled back ingestion."""
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if job:
        job.status = "failed"
        job.error_message = error_message[:2000]
        job.updated_at = datetime.now(timezone.utc)


def serialize_job(job: ProcessingJob) -> Dict[str, Any]:
    return {
        "id": job.id,
        "job_uid": job.job_uid,
        "job_type": job.job_type,
        "status": job.status,
        "progress_pct": job.progress_pct,
        "actor": job.actor,
        "result": json.loads(job.result_json or "{}"),
        "error_message": job.error_message,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
    }
