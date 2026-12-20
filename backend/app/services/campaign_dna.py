"""Campaign DNA Intelligence service: discovers recurring cross-channel scam campaign patterns."""

from __future__ import annotations

import json
import re
import uuid
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

import networkx as nx
from sqlalchemy.orm import Session

from ..core.exceptions import ResourceNotFoundError, ValidationFailedError
from ..models import (
    CampaignCandidate,
    Entity,
    Relationship,
    Report,
    ReportEntity,
)
from .audit_service import record_audit_log
from .semantic_similarity import SEMANTIC_ENGINE

ACTION_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("Credential / Account Verification Link", re.compile(r"\b(verify|confirm|reactivate|unlock|login|kyc|update account)\b", re.I)),
    ("Urgency / Account Suspension Threat", re.compile(r"\b(urgent|immediately|24 hours|suspended|locked|blocked|compromised)\b", re.I)),
    ("Parcel Redelivery / Customs Fee", re.compile(r"\b(parcel|package|delivery|redelivery|warehouse|customs|usps|fedex|dhl)\b", re.I)),
    ("Direct Payment / Transfer / Gift Card", re.compile(r"\b(pay|fee|transfer|wire|gift card|crypto|wallet|refund|settlement)\b", re.I)),
    ("Callback Telephone Solicitation", re.compile(r"\b(call|dial|desk|agent|representative|support line)\b", re.I)),
]


def _extract_action_tags(texts: List[str]) -> List[str]:
    counts: Counter[str] = Counter()
    for t in texts:
        for label, pat in ACTION_PATTERNS:
            if pat.search(t):
                counts[label] += 1
    return [f"{lbl} ({cnt} rpts)" for lbl, cnt in counts.most_common(5)]


def _extract_language_motifs(texts: List[str]) -> List[str]:
    motif_terms = [
        "urgent", "verify", "locked", "suspended", "fee", "parcel",
        "security alert", "confirm", "account", "immediately", "refund", "gift card",
    ]
    lowered = [t.lower() for t in texts]
    hits: List[Tuple[str, int]] = []
    for term in motif_terms:
        cnt = sum(1 for t in lowered if term in t)
        if cnt >= 2:
            hits.append((term, cnt))
    hits.sort(key=lambda x: x[1], reverse=True)
    return [f'"{term}" ({cnt} reports)' for term, cnt in hits[:8]]


def _serialize_campaign(db: Session, camp: CampaignCandidate, include_reports: bool = False) -> Dict[str, Any]:
    report_ids: List[int] = json.loads(camp.report_ids_json or "[]")
    data: Dict[str, Any] = {
        "id": camp.id,
        "campaign_uid": camp.campaign_uid,
        "name": camp.name,
        "analyst_status": camp.analyst_status,
        "strength_score": camp.strength_score,
        "channel_diversity": camp.channel_diversity,
        "channels": json.loads(camp.channels_json or "[]"),
        "report_ids": report_ids,
        "shared_indicators": json.loads(camp.shared_indicators_json or "[]"),
        "impersonated_brands": json.loads(camp.impersonated_brands_json or "[]"),
        "requested_actions": json.loads(camp.requested_actions_json or "[]"),
        "monetary_patterns": json.loads(camp.monetary_patterns_json or "[]"),
        "language_patterns": json.loads(camp.language_patterns_json or "[]"),
        "temporal_pattern": json.loads(camp.temporal_pattern_json or "{}"),
        "supporting_evidence": json.loads(camp.supporting_evidence_json or "[]"),
        "counter_evidence": json.loads(camp.counter_evidence_json or "[]"),
        "missing_evidence": json.loads(camp.missing_evidence_json or "[]"),
        "analyst_note": camp.analyst_note,
        "created_at": camp.created_at,
        "updated_at": camp.updated_at,
    }
    if include_reports and report_ids:
        reps = db.query(Report).filter(Report.id.in_(report_ids)).all()
        data["reports"] = [
            {
                "id": r.id,
                "report_uid": r.report_uid,
                "channel": r.channel,
                "filename": r.filename,
                "scam_category": r.scam_category,
                "classification_label": r.classification_label,
                "classification_probability": r.classification_probability,
                "dataset_classification": r.dataset_classification,
                "report_timestamp": r.report_timestamp,
                "upload_timestamp": r.upload_timestamp,
                "excerpt": r.original_content[:260],
            }
            for r in reps
        ]
    elif include_reports:
        data["reports"] = []
    return data


def analyze_campaign_dna(db: Session, min_score: float = 0.25, actor: str = "system") -> Dict[str, Any]:
    """Build Campaign DNA profiles from stored non-rejected cross-report relationships and shared infrastructure."""
    rels = (
        db.query(Relationship)
        .filter(Relationship.overall_score >= min_score, Relationship.status.notin_(("rejected", "suppressed")))
        .all()
    )
    if not rels:
        return {"generated_count": 0, "items": list_campaigns(db)}

    graph = nx.Graph()
    edge_scores: Dict[Tuple[int, int], Relationship] = {}
    for rel in rels:
        graph.add_edge(rel.report_a_id, rel.report_b_id, score=rel.overall_score)
        key = (min(rel.report_a_id, rel.report_b_id), max(rel.report_a_id, rel.report_b_id))
        edge_scores[key] = rel

    # Preserve analyst-reviewed campaigns; refresh machine-suggested candidates deterministically
    db.query(CampaignCandidate).filter(CampaignCandidate.analyst_status == "machine_suggested").delete()
    db.flush()

    existing_confirmed_sets = [
        set(json.loads(c.report_ids_json or "[]"))
        for c in db.query(CampaignCandidate).filter(CampaignCandidate.analyst_status != "machine_suggested").all()
    ]

    created: List[CampaignCandidate] = []
    for comp in sorted(nx.connected_components(graph), key=lambda c: len(c), reverse=True):
        rep_ids = sorted(comp)
        if len(rep_ids) < 2:
            continue
        if any(set(rep_ids) == es for es in existing_confirmed_sets):
            continue

        reps = db.query(Report).filter(Report.id.in_(rep_ids)).order_by(Report.id.asc()).all()
        if len(reps) < 2:
            continue
        channels = sorted({r.channel for r in reps})
        texts = [r.original_content for r in reps]

        ent_rows = (
            db.query(ReportEntity, Entity)
            .join(Entity, ReportEntity.entity_id == Entity.id)
            .filter(ReportEntity.report_id.in_(rep_ids))
            .all()
        )
        ent_report_map: Dict[int, set[int]] = {}
        ent_obj: Dict[int, Entity] = {}
        amounts: List[str] = []
        brands: Counter[str] = Counter()
        for re_lnk, ent in ent_rows:
            ent_obj[ent.id] = ent
            ent_report_map.setdefault(ent.id, set()).add(re_lnk.report_id)
            if ent.entity_type == "amount":
                amounts.append(ent.normalized_value)
            elif ent.entity_type == "organisation":
                brands[ent.normalized_value] += 1

        shared_indicators: List[Dict[str, Any]] = []
        rare_shared_count = 0
        common_shared_count = 0
        for eid, rset in ent_report_map.items():
            if len(rset) >= 2:
                ent = ent_obj[eid]
                shared_indicators.append({
                    "entity_id": ent.id,
                    "entity_type": ent.entity_type,
                    "value": ent.normalized_value,
                    "report_count": len(rset),
                    "is_common_indicator": ent.is_common_indicator,
                })
                if ent.is_common_indicator:
                    common_shared_count += 1
                else:
                    rare_shared_count += 1
        shared_indicators.sort(key=lambda x: (x["is_common_indicator"], -x["report_count"]))

        # Compute component relationship scores
        comp_rels = [
            edge_scores[(a, b)]
            for i, a in enumerate(rep_ids)
            for b in rep_ids[i + 1 :]
            if (a, b) in edge_scores
        ]
        avg_score = sum(r.overall_score for r in comp_rels) / max(1, len(comp_rels))
        strength_100 = round(min(100.0, avg_score * 100.0), 1)

        # Pairwise semantic similarity across member reports
        sem_vals: List[float] = []
        for i in range(len(texts)):
            for j in range(i + 1, min(len(texts), i + 4)):
                sim, _, _ = SEMANTIC_ENGINE.compute_similarity(texts[i], texts[j])
                sem_vals.append(sim)
        avg_sem = round(sum(sem_vals) / max(1, len(sem_vals)), 3) if sem_vals else None

        timestamps = [r.report_timestamp or r.upload_timestamp for r in reps if (r.report_timestamp or r.upload_timestamp)]
        temporal_info: Dict[str, Any] = {}
        if timestamps:
            temporal_info = {
                "first_seen": min(timestamps).isoformat(),
                "last_seen": max(timestamps).isoformat(),
                "span_hours": round((max(timestamps) - min(timestamps)).total_seconds() / 3600.0, 2),
                "source_dates_present": sum(1 for r in reps if r.report_timestamp is not None),
            }

        lead_ind = next((s["value"] for s in shared_indicators if not s["is_common_indicator"]), None)
        lead_brand = brands.most_common(1)[0][0] if brands else None
        camp_name = (
            f"{lead_brand or reps[0].scam_category} — {lead_ind}"
            if lead_ind
            else f"{reps[0].scam_category} Multi-Report Pattern ({len(reps)} rpts)"
        )

        supporting: List[str] = [
            f"{rare_shared_count} rare shared infrastructure indicator(s) across {len(reps)} reports.",
            f"Channels observed: {', '.join(channels)} ({len(channels)} channel(s)).",
        ]
        if avg_sem is not None:
            supporting.append(f"Average pairwise semantic similarity: {avg_sem:.3f} ({SEMANTIC_ENGINE.model_version}).")

        counter_ev: List[str] = []
        if common_shared_count > 0:
            counter_ev.append(
                f"{common_shared_count} shared indicator(s) are common/public entities or shorteners (discounted against false linkage)."
            )
        if len(channels) == 1:
            counter_ev.append("Single-channel cluster so far; no cross-channel pivot observed yet.")

        missing: List[str] = []
        if sum(1 for r in reps if r.report_timestamp is not None) < len(reps):
            missing.append("One or more reports lack extracted original source message dates.")
        if not any(s["entity_type"] == "phone" for s in shared_indicators):
            missing.append("No shared telephone callback indicator linked across all reports.")

        camp = CampaignCandidate(
            campaign_uid=f"DNA-{uuid.uuid4().hex[:8].upper()}",
            name=camp_name[:195],
            analyst_status="machine_suggested",
            strength_score=strength_100,
            channel_diversity=len(channels),
            channels_json=json.dumps(channels),
            report_ids_json=json.dumps(rep_ids),
            shared_indicators_json=json.dumps(shared_indicators[:20]),
            impersonated_brands_json=json.dumps([b for b, _ in brands.most_common(6)]),
            requested_actions_json=json.dumps(_extract_action_tags(texts)),
            monetary_patterns_json=json.dumps(sorted(set(amounts))[:10]),
            language_patterns_json=json.dumps(_extract_language_motifs(texts)),
            temporal_pattern_json=json.dumps(temporal_info),
            supporting_evidence_json=json.dumps(supporting),
            counter_evidence_json=json.dumps(counter_ev),
            missing_evidence_json=json.dumps(missing),
        )
        db.add(camp)
        created.append(camp)

    record_audit_log(
        db,
        action="campaign_dna_analysed",
        target_type="campaign_dna",
        target_id="batch",
        actor=actor,
        details={"generated_count": len(created), "min_score": min_score},
    )
    db.commit()
    return {"generated_count": len(created), "items": list_campaigns(db)}


def list_campaigns(db: Session) -> List[Dict[str, Any]]:
    rows = db.query(CampaignCandidate).order_by(CampaignCandidate.strength_score.desc(), CampaignCandidate.id.desc()).all()
    return [_serialize_campaign(db, r, include_reports=False) for r in rows]


def get_campaign_detail(db: Session, campaign_id: int) -> Dict[str, Any]:
    camp = db.query(CampaignCandidate).filter(CampaignCandidate.id == campaign_id).first()
    if camp is None:
        raise ResourceNotFoundError(f"Campaign candidate {campaign_id} not found")
    return _serialize_campaign(db, camp, include_reports=True)


def decide_campaign(
    db: Session,
    campaign_id: int,
    decision: str,
    analyst_name: str,
    note: str = "",
) -> Dict[str, Any]:
    allowed = {"confirmed", "rejected", "needs_review", "machine_suggested"}
    dec = decision.strip().lower()
    if dec not in allowed:
        raise ValidationFailedError(f"Invalid campaign decision '{decision}'")
    camp = db.query(CampaignCandidate).filter(CampaignCandidate.id == campaign_id).first()
    if camp is None:
        raise ResourceNotFoundError(f"Campaign candidate {campaign_id} not found")
    prev = camp.analyst_status
    camp.analyst_status = dec
    if note.strip():
        camp.analyst_note = f"[{analyst_name}] {note.strip()}"
    record_audit_log(
        db,
        action="campaign_decision_recorded",
        target_type="campaign_candidate",
        target_id=camp.campaign_uid,
        actor=analyst_name,
        details={"previous_status": prev, "new_status": dec, "note": note.strip()},
    )
    db.commit()
    return _serialize_campaign(db, camp, include_reports=True)
