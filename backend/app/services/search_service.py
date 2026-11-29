"""Global unified search across reports, entities, cases, clusters, and evidence."""

from __future__ import annotations

from typing import Any, Dict

from sqlalchemy.orm import Session

from ..models import Cluster, Entity, EvidenceIntegrity, InvestigationCase, Report


def run_global_search(db: Session, query: str, limit: int = 12) -> Dict[str, Any]:
    q = (query or "").strip()
    if not q:
        return {
            "query": "",
            "total": 0,
            "reports": [],
            "entities": [],
            "cases": [],
            "clusters": [],
            "evidence": [],
        }

    pat = f"%{q}%"

    reports = (
        db.query(Report)
        .filter(
            Report.report_uid.ilike(pat)
            | Report.filename.ilike(pat)
            | Report.original_content.ilike(pat)
            | Report.scam_category.ilike(pat)
        )
        .order_by(Report.id.desc())
        .limit(limit)
        .all()
    )
    entities = (
        db.query(Entity)
        .filter(Entity.normalized_value.ilike(pat) | Entity.canonical_sample.ilike(pat))
        .order_by(Entity.frequency.desc())
        .limit(limit)
        .all()
    )
    cases = (
        db.query(InvestigationCase)
        .filter(
            InvestigationCase.case_uid.ilike(pat)
            | InvestigationCase.title.ilike(pat)
            | InvestigationCase.description.ilike(pat)
        )
        .order_by(InvestigationCase.updated_at.desc())
        .limit(limit)
        .all()
    )
    clusters = (
        db.query(Cluster)
        .filter(Cluster.cluster_uid.ilike(pat) | Cluster.name.ilike(pat) | Cluster.summary.ilike(pat))
        .order_by(Cluster.updated_at.desc())
        .limit(limit)
        .all()
    )
    evidence = (
        db.query(EvidenceIntegrity)
        .filter(
            EvidenceIntegrity.evidence_uid.ilike(pat)
            | EvidenceIntegrity.sha256_hash.ilike(pat)
            | EvidenceIntegrity.original_filename.ilike(pat)
        )
        .order_by(EvidenceIntegrity.acquired_at.desc())
        .limit(limit)
        .all()
    )

    total = len(reports) + len(entities) + len(cases) + len(clusters) + len(evidence)
    return {
        "query": q,
        "total": total,
        "reports": [
            {
                "id": r.id,
                "report_uid": r.report_uid,
                "channel": r.channel,
                "filename": r.filename,
                "excerpt": r.original_content[:140],
                "classification_label": r.classification_label,
            }
            for r in reports
        ],
        "entities": [
            {
                "id": e.id,
                "entity_type": e.entity_type,
                "normalized_value": e.normalized_value,
                "frequency": e.frequency,
            }
            for e in entities
        ],
        "cases": [
            {
                "id": c.id,
                "case_uid": c.case_uid,
                "title": c.title,
                "status": c.status,
            }
            for c in cases
        ],
        "clusters": [
            {
                "id": cl.id,
                "cluster_uid": cl.cluster_uid,
                "name": cl.name,
                "cluster_type": cl.cluster_type,
            }
            for cl in clusters
        ],
        "evidence": [
            {
                "id": ev.id,
                "evidence_uid": ev.evidence_uid,
                "report_id": ev.report_id,
                "original_filename": ev.original_filename,
                "sha256_hash": ev.sha256_hash,
                "verification_status": ev.verification_status,
            }
            for ev in evidence
        ],
    }
