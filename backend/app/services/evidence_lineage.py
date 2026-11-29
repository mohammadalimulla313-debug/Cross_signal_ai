"""Evidence Lineage & Relationship Side-by-Side Comparison service."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from ..core.exceptions import ResourceNotFoundError, ValidationFailedError
from ..models import (
    AnalystDecision,
    CaseReport,
    Entity,
    EvidenceIntegrity,
    InvestigationCase,
    Relationship,
    RelationshipEvidence,
    Report,
    ReportEntity,
)
from .semantic_similarity import SEMANTIC_ENGINE


def get_report_lineage(db: Session, report_id: int) -> Dict[str, Any]:
    """Trace a report end-to-end: Original File -> Report -> Entities -> ML -> Relationships -> Decisions -> Cases."""
    rep = db.query(Report).filter(Report.id == report_id).first()
    if rep is None:
        raise ResourceNotFoundError(f"Report {report_id} not found")

    ev = db.query(EvidenceIntegrity).filter(EvidenceIntegrity.report_id == rep.id).first()
    links = (
        db.query(ReportEntity, Entity)
        .join(Entity, ReportEntity.entity_id == Entity.id)
        .filter(ReportEntity.report_id == rep.id)
        .order_by(ReportEntity.start_offset.asc())
        .all()
    )
    rels = (
        db.query(Relationship)
        .filter((Relationship.report_a_id == rep.id) | (Relationship.report_b_id == rep.id))
        .order_by(Relationship.overall_score.desc())
        .all()
    )
    rel_ids = [r.id for r in rels]
    decisions = (
        db.query(AnalystDecision)
        .filter(AnalystDecision.relationship_id.in_(rel_ids))
        .order_by(AnalystDecision.decided_at.desc())
        .all()
        if rel_ids
        else []
    )
    cases = (
        db.query(InvestigationCase)
        .join(CaseReport, CaseReport.case_id == InvestigationCase.id)
        .filter(CaseReport.report_id == rep.id)
        .all()
    )

    other_ids = {r.report_b_id if r.report_a_id == rep.id else r.report_a_id for r in rels}
    other_map = {
        r.id: r.report_uid
        for r in db.query(Report.id, Report.report_uid).filter(Report.id.in_(other_ids)).all()
    } if other_ids else {}

    return {
        "disclaimer": (
            "Traceability chain separates raw preserved source artifacts from machine-derived findings and analyst decisions; "
            "it does not constitute legally certified admissibility without institutional operational controls."
        ),
        "stage_1_original_file": (
            {
                "evidence_uid": ev.evidence_uid,
                "original_filename": ev.original_filename,
                "sha256_hash": ev.sha256_hash,
                "file_size_bytes": ev.file_size_bytes,
                "content_type": ev.content_type,
                "uploader_identity": ev.uploader_identity,
                "verification_status": ev.verification_status,
                "acquired_at": ev.acquired_at,
                "custody_events": json.loads(ev.custody_events_json or "[]"),
            }
            if ev
            else None
        ),
        "stage_2_report": {
            "id": rep.id,
            "report_uid": rep.report_uid,
            "channel": rep.channel,
            "source_type": rep.source_type,
            "dataset_classification": rep.dataset_classification,
            "processing_status": rep.processing_status,
            "upload_timestamp": rep.upload_timestamp,
            "report_timestamp": rep.report_timestamp,
            "original_excerpt": rep.original_content[:360],
        },
        "stage_3_entities": [
            {
                "report_entity_id": lnk.id,
                "entity_id": ent.id,
                "entity_type": ent.entity_type,
                "original_value": lnk.original_value,
                "normalized_value": ent.normalized_value,
                "start_offset": lnk.start_offset,
                "end_offset": lnk.end_offset,
                "extraction_method": lnk.extraction_method,
                "confidence": lnk.confidence,
                "supporting_excerpt": lnk.supporting_excerpt,
                "extracted_at": lnk.created_at,
            }
            for lnk, ent in links
        ],
        "stage_4_classification": {
            "classification_label": rep.classification_label,
            "classification_probability": rep.classification_probability,
            "classifier_model_version": rep.classifier_model_version,
            "explanation": json.loads(rep.classification_explanation_json or "{}"),
        },
        "stage_5_relationships": [
            {
                "relationship_id": r.id,
                "peer_report_id": r.report_b_id if r.report_a_id == rep.id else r.report_a_id,
                "peer_report_uid": other_map.get(
                    r.report_b_id if r.report_a_id == rep.id else r.report_a_id, "UNKNOWN"
                ),
                "channel_pair": r.channel_pair,
                "overall_score": r.overall_score,
                "priority_tier": r.priority_tier,
                "status": r.status,
                "semantic_model_version": r.semantic_model_version,
                "created_at": r.created_at,
            }
            for r in rels
        ],
        "stage_6_decisions": [
            {
                "id": d.id,
                "relationship_id": d.relationship_id,
                "analyst_name": d.analyst_name,
                "decision": d.decision,
                "previous_decision": d.previous_decision,
                "reason": d.reason,
                "notes": d.notes,
                "decided_at": d.decided_at,
            }
            for d in decisions
        ],
        "stage_7_cases": [
            {
                "case_id": c.id,
                "case_uid": c.case_uid,
                "title": c.title,
                "status": c.status,
                "lead_analyst": c.lead_analyst,
                "updated_at": c.updated_at,
            }
            for c in cases
        ],
    }


def compare_reports_side_by_side(db: Session, report_ids: List[int]) -> Dict[str, Any]:
    """Compare 2+ reports using actual stored entities, semantic embeddings, timestamps, and relationship records."""
    unique_ids = list(dict.fromkeys(report_ids))
    if len(unique_ids) < 2:
        raise ValidationFailedError("Select at least 2 distinct reports to compare.")
    if len(unique_ids) > 5:
        raise ValidationFailedError("Compare up to 5 reports at a time.")

    reps = db.query(Report).filter(Report.id.in_(unique_ids)).all()
    rep_map = {r.id: r for r in reps}
    if len(rep_map) < 2:
        raise ResourceNotFoundError("One or more requested reports were not found.")

    ordered = [rep_map[i] for i in unique_ids if i in rep_map]
    links = (
        db.query(ReportEntity, Entity)
        .join(Entity, ReportEntity.entity_id == Entity.id)
        .filter(ReportEntity.report_id.in_([r.id for r in ordered]))
        .all()
    )

    rep_ent_sets: Dict[int, Dict[int, Dict[str, Any]]] = {r.id: {} for r in ordered}
    all_ent_meta: Dict[int, Entity] = {}
    for lnk, ent in links:
        all_ent_meta[ent.id] = ent
        rep_ent_sets[lnk.report_id][ent.id] = {
            "entity_id": ent.id,
            "entity_type": ent.entity_type,
            "normalized_value": ent.normalized_value,
            "original_value": lnk.original_value,
            "start_offset": lnk.start_offset,
            "end_offset": lnk.end_offset,
            "is_common_indicator": ent.is_common_indicator,
        }

    ent_presence: Dict[int, List[int]] = {}
    for rid, emap in rep_ent_sets.items():
        for eid in emap:
            ent_presence.setdefault(eid, []).append(rid)

    shared_indicators: List[Dict[str, Any]] = []
    unique_indicators_by_report: Dict[str, List[Dict[str, Any]]] = {r.report_uid: [] for r in ordered}
    for eid, rids in ent_presence.items():
        ent = all_ent_meta[eid]
        if len(rids) >= 2:
            shared_indicators.append({
                "entity_id": ent.id,
                "entity_type": ent.entity_type,
                "normalized_value": ent.normalized_value,
                "is_common_indicator": ent.is_common_indicator,
                "present_in_report_ids": rids,
            })
        else:
            owner = rep_map[rids[0]]
            unique_indicators_by_report[owner.report_uid].append(rep_ent_sets[owner.id][eid])

    # Pairwise semantic & stored relationship comparison (primary pair A vs B)
    rep_a, rep_b = ordered[0], ordered[1]
    sim, sem_ver, sem_method = SEMANTIC_ENGINE.compute_similarity(rep_a.original_content, rep_b.original_content)

    dt_a = rep_a.report_timestamp or rep_a.upload_timestamp
    dt_b = rep_b.report_timestamp or rep_b.upload_timestamp
    temporal_hours = round(abs((dt_a - dt_b).total_seconds()) / 3600.0, 2) if (dt_a and dt_b) else None

    low_id, high_id = min(rep_a.id, rep_b.id), max(rep_a.id, rep_b.id)
    stored_rel = (
        db.query(Relationship)
        .filter(Relationship.report_a_id == low_id, Relationship.report_b_id == high_id)
        .first()
    )

    counter_ev = json.loads(stored_rel.counter_evidence_json or "[]") if stored_rel else []
    missing_ev = json.loads(stored_rel.missing_evidence_json or "[]") if stored_rel else []
    if rep_a.report_timestamp is None or rep_b.report_timestamp is None:
        missing_ev = list(dict.fromkeys([*missing_ev, "One or both reports lack extracted original source message timestamps."]))
    if any(s["is_common_indicator"] for s in shared_indicators):
        counter_ev = list(
            dict.fromkeys([*counter_ev, "Shared indicator(s) include common/public entities or URL shorteners whose weight is discounted."])
        )

    explanation = (
        stored_rel.explanation_text
        if stored_rel
        else (
            f"Direct forensic comparison between {rep_a.report_uid} and {rep_b.report_uid}: "
            f"{len(shared_indicators)} shared indicator(s), semantic similarity {sim:.3f} ({sem_ver}). "
            "No stored candidate relationship meets persistence threshold yet (or correlation has not been run)."
        )
    )

    return {
        "reports": [
            {
                "id": r.id,
                "report_uid": r.report_uid,
                "channel": r.channel,
                "filename": r.filename,
                "dataset_classification": r.dataset_classification,
                "classification_label": r.classification_label,
                "classification_probability": r.classification_probability,
                "classifier_model_version": r.classifier_model_version,
                "report_timestamp": r.report_timestamp,
                "upload_timestamp": r.upload_timestamp,
                "original_content": r.original_content,
                "entities": list(rep_ent_sets[r.id].values()),
            }
            for r in ordered
        ],
        "shared_indicators": shared_indicators,
        "unique_indicators": unique_indicators_by_report,
        "primary_pair_analysis": {
            "report_a_uid": rep_a.report_uid,
            "report_b_uid": rep_b.report_uid,
            "semantic_similarity": round(sim, 4),
            "semantic_model_version": sem_ver,
            "semantic_method": sem_method,
            "temporal_distance_hours": temporal_hours,
            "stored_relationship": (
                {
                    "id": stored_rel.id,
                    "overall_score": stored_rel.overall_score,
                    "priority_tier": stored_rel.priority_tier,
                    "status": stored_rel.status,
                    "exact_entity_score": stored_rel.exact_entity_score,
                    "rarity_score": stored_rel.rarity_score,
                    "semantic_score": stored_rel.semantic_score,
                    "temporal_score": stored_rel.temporal_score,
                    "threat_intel_score": stored_rel.threat_intel_score,
                    "evidence_items": [
                        {
                            "evidence_type": ev.evidence_type,
                            "indicator_value": ev.indicator_value,
                            "weight_contribution": ev.weight_contribution,
                        }
                        for ev in db.query(RelationshipEvidence).filter(RelationshipEvidence.relationship_id == stored_rel.id).all()
                    ],
                }
                if stored_rel
                else None
            ),
            "counter_evidence": counter_ev,
            "missing_evidence": missing_ev,
            "explanation": explanation,
        },
    }
