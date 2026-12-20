"""Honest per-subsystem System Health endpoint."""

from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ...config import get_settings
from ...database import get_db
from ...ml.model_loader import load_classifier_bundle
from ...models import (
    Cluster,
    Entity,
    EvidenceIntegrity,
    InvestigationCase,
    Notification,
    ProcessingJob,
    Relationship,
    Report,
)
from ...services.semantic_similarity import SEMANTIC_ENGINE

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    settings = get_settings()

    db_status = "available"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"

    storage_ok = (
        Path(settings.upload_dir).exists()
        and Path(settings.export_dir).exists()
        and Path(settings.backup_dir).exists()
    )
    bundle = load_classifier_bundle()
    ti_configured = bool(settings.urlhaus_api_key.strip())

    from ...services import entity_extractor
    lazy = not SEMANTIC_ENGINE._st_checked and settings.semantic_provider != "tfidf"
    sem_status = "degraded" if SEMANTIC_ENGINE.fallback_reason else "available"

    failed_jobs = db.query(ProcessingJob).filter(ProcessingJob.status == "failed").count() if db_status == "available" else 0
    jobs_status = "degraded" if failed_jobs > 0 else "available"

    return {
        "status": "ok" if db_status == "available" else "degraded",
        "app": settings.app_name,
        "version": settings.app_version,
        "database": "connected" if db_status == "available" else "disconnected",
        "ml_model_available": bundle is not None,
        "ml_model_version": bundle["version_tag"] if bundle else None,
        "urlhaus_configured": ti_configured,
        "subsystems": {
            "api": {"status": "available", "detail": "FastAPI operational"},
            "database": {"status": db_status, "detail": "SQLite + SQLAlchemy"},
            "file_processing": {"status": "available" if storage_ok else "unavailable", "detail": "Upload/Export/Backup directories"},
            "ml_model": {
                "status": "available" if bundle is not None else "unavailable",
                "detail": bundle["version_tag"] if bundle else "No trained artifact loaded",
            },
            "semantic_model": {
                "status": sem_status, "detail": "pending first use" if lazy else SEMANTIC_ENGINE.model_version,
                "configured": settings.semantic_provider, "active": None if lazy else SEMANTIC_ENGINE.provider,
                "fallback": SEMANTIC_ENGINE.fallback_reason,
            },
            "english_ner": {"status": "available" if entity_extractor._SPACY_NLP is not None else
                            "unavailable" if entity_extractor._SPACY_CHECKED else "pending",
                            "detail": "English spaCy NER"},
            "threat_intelligence": {
                "status": "available" if ti_configured else "not_configured",
                "detail": "URLhaus API key present" if ti_configured else "URLHAUS_API_KEY not set",
            },
            "background_jobs": {
                "status": jobs_status,
                "detail": f"{failed_jobs} failed job(s)" if failed_jobs > 0 else "Worker tracker operational",
            },
        },
        "counts": {
            "reports": db.query(Report).count(),
            "entities": db.query(Entity).count(),
            "relationships": db.query(Relationship).count(),
            "clusters": db.query(Cluster).count(),
            "cases": db.query(InvestigationCase).count(),
            "evidence": db.query(EvidenceIntegrity).count(),
            "unread_notifications": db.query(Notification).filter(Notification.is_read == False).count(),  # noqa: E712
        },
    }
