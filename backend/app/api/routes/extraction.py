"""Report NLP extraction and Entity Intelligence endpoints."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ...core.permissions import require_roles
from ...database import get_db
from ...models import Entity, Report, ReportEntity, User
from ...schemas.entity import EntityReportOccurrence, EntitySummaryOut
from ...services.classifier import classify_report
from ...services.file_processor import extract_and_store_entities
from .reports import get_report_detail

router = APIRouter(tags=["extraction-and-entities"])


@router.post("/analysis/{report_id}")
def run_report_analysis(
    report_id: int,
    _user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    rep = db.query(Report).filter(Report.id == report_id).first()
    if rep is None:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")
    extract_and_store_entities(db, rep)
    classify_report(db, rep)
    db.commit()
    return get_report_detail(report_id, db)


@router.get("/analysis/{report_id}")
def get_report_analysis(report_id: int, db: Session = Depends(get_db)):
    return get_report_detail(report_id, db)


@router.get("/entities")
def list_entities(
    entity_type: Optional[str] = None,
    search: Optional[str] = None,
    common_only: Optional[bool] = None,
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    q = db.query(Entity)
    if entity_type and entity_type != "all":
        q = q.filter(Entity.entity_type == entity_type)
    if common_only is not None:
        q = q.filter(Entity.is_common_indicator == common_only)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(Entity.normalized_value.ilike(pat) | Entity.canonical_sample.ilike(pat))

    total = q.count()
    entities = q.order_by(Entity.frequency.desc()).offset(offset).limit(limit).all()

    items = []
    by_entity = {e.id: [] for e in entities}
    if by_entity:
        for eid, rid, channel in (db.query(ReportEntity.entity_id, Report.id, Report.channel)
                                  .join(Report, ReportEntity.report_id == Report.id)
                                  .filter(ReportEntity.entity_id.in_(by_entity)).distinct()):
            by_entity[eid].append((rid, channel))
    for ent in entities:
        rep_links = by_entity[ent.id]
        items.append(
            EntitySummaryOut(
                id=ent.id,
                entity_type=ent.entity_type,
                normalized_value=ent.normalized_value,
                canonical_sample=ent.canonical_sample,
                frequency=ent.frequency,
                is_common_indicator=ent.is_common_indicator,
                first_observed=ent.first_observed,
                last_observed=ent.last_observed,
                report_count=len(rep_links),
                channels=sorted({ch for _, ch in rep_links}),
            ).model_dump()
        )

    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/entities/{entity_id}")
def get_entity_detail(entity_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    ent = db.query(Entity).filter(Entity.id == entity_id).first()
    if ent is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found")
    occurrences = get_entity_reports(entity_id, db)
    return {
        "entity": EntitySummaryOut(
            id=ent.id,
            entity_type=ent.entity_type,
            normalized_value=ent.normalized_value,
            canonical_sample=ent.canonical_sample,
            frequency=ent.frequency,
            is_common_indicator=ent.is_common_indicator,
            first_observed=ent.first_observed,
            last_observed=ent.last_observed,
            report_count=len({o["report_id"] for o in occurrences}),
            channels=sorted({o["channel"] for o in occurrences}),
        ).model_dump(),
        "occurrences": occurrences,
    }


@router.get("/entities/{entity_id}/reports")
def get_entity_reports(entity_id: int, db: Session = Depends(get_db)):
    ent = db.query(Entity).filter(Entity.id == entity_id).first()
    if ent is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found")

    rows = (
        db.query(ReportEntity, Report)
        .join(Report, ReportEntity.report_id == Report.id)
        .filter(ReportEntity.entity_id == entity_id)
        .order_by(Report.upload_timestamp.desc())
        .all()
    )
    return [
        EntityReportOccurrence(
            report_id=rep.id,
            report_uid=rep.report_uid,
            channel=rep.channel,
            filename=rep.filename,
            dataset_classification=rep.dataset_classification,
            original_value=lnk.original_value,
            start_offset=lnk.start_offset,
            end_offset=lnk.end_offset,
            extraction_method=lnk.extraction_method,
            confidence=lnk.confidence,
            supporting_excerpt=lnk.supporting_excerpt,
            upload_timestamp=rep.upload_timestamp,
        ).model_dump()
        for lnk, rep in rows
    ]
