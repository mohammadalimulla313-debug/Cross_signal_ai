"""Aggregated Analytics endpoints (Reports, Correlation, Entities, Models) — strictly real DB data."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...database import get_db
from ...ml.evaluate import get_latest_model_metrics, list_model_versions
from ...models import (
    Cluster,
    ClusterReport,
    Entity,
    InvestigationCase,
    Relationship,
    RelationshipEvidence,
    Report,
    ReportEntity,
)
from ...services.evaluation_service import get_latest_evaluation_results

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/reports")
def analytics_reports(
    channel: Optional[str] = Query(default=None),
    classification_label: Optional[str] = Query(default=None),
    dataset_classification: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rq = db.query(Report)
    if channel and channel != "all":
        rq = rq.filter(Report.channel == channel)
    if classification_label and classification_label != "all":
        rq = rq.filter(Report.classification_label == classification_label)
    if dataset_classification and dataset_classification != "all":
        rq = rq.filter(Report.dataset_classification == dataset_classification)
    if date_from is not None:
        rq = rq.filter(Report.upload_timestamp >= date_from)
    if date_to is not None:
        rq = rq.filter(Report.upload_timestamp <= date_to)

    reports = rq.all()
    rep_ids = [r.id for r in reports]

    # 1. Reports over time
    over_time_map: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "public": 0, "synthetic": 0, "upload": 0})
    for r in reports:
        dt = r.report_timestamp or r.upload_timestamp
        if not dt:
            continue
        key = dt.strftime("%Y-%m")
        over_time_map[key]["total"] += 1
        if r.dataset_classification == "public":
            over_time_map[key]["public"] += 1
        else:
            over_time_map[key]["synthetic"] += 1
        if r.source_type in ("file_upload", "batch_upload", "direct_text"):
            over_time_map[key]["upload"] += 1

    reports_over_time = [{"period": k, **v} for k, v in sorted(over_time_map.items())]

    # 2. Channel distribution
    chan_counts = Counter(r.channel for r in reports)
    channel_distribution = [{"channel": k, "count": v} for k, v in chan_counts.most_common()]

    # 3. Scam categories
    cat_counts = Counter(r.scam_category for r in reports)
    scam_categories = [{"category": k, "count": v} for k, v in cat_counts.most_common(12)]

    # 4. Suspicious vs non-suspicious by channel (stacked bar)
    by_chan_cls: Dict[str, Dict[str, int]] = defaultdict(lambda: {"suspicious": 0, "non_suspicious": 0, "unscored": 0})
    for r in reports:
        lbl = r.classification_label if r.classification_label in ("suspicious", "non_suspicious") else "unscored"
        by_chan_cls[r.channel][lbl] += 1
    suspicious_by_channel = [{"channel": ch, **vals} for ch, vals in sorted(by_chan_cls.items())]

    # 5. Analysis pipeline funnel
    with_entities = (
        db.query(ReportEntity.report_id).filter(ReportEntity.report_id.in_(rep_ids)).distinct().count()
        if rep_ids
        else 0
    )
    classified_cnt = sum(1 for r in reports if r.classification_label is not None)
    correlated_ids = set()
    if rep_ids:
        for ra, rb in db.query(Relationship.report_a_id, Relationship.report_b_id).filter(
            Relationship.report_a_id.in_(rep_ids) | Relationship.report_b_id.in_(rep_ids)
        ).all():
            if ra in rep_ids:
                correlated_ids.add(ra)
            if rb in rep_ids:
                correlated_ids.add(rb)
    clustered_cnt = (
        db.query(ClusterReport.report_id).filter(ClusterReport.report_id.in_(rep_ids)).distinct().count()
        if rep_ids
        else 0
    )

    pipeline_funnel = [
        {"stage": "Uploaded / Ingested", "count": len(reports)},
        {"stage": "Entities Extracted", "count": with_entities},
        {"stage": "ML Classified", "count": classified_cnt},
        {"stage": "Correlated (Candidate)", "count": len(correlated_ids)},
        {"stage": "Grouped in Clusters", "count": clustered_cnt},
    ]

    # 6. Day x Hour activity heatmap (only where timestamps exist)
    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    heat_counts: Counter[Tuple[int, int]] = Counter()
    for r in reports:
        dt = r.report_timestamp or r.upload_timestamp
        if dt:
            heat_counts[(dt.weekday(), dt.hour)] += 1
    day_hour_heatmap = [
        {"day": day_names[d], "day_idx": d, "hour": h, "count": heat_counts.get((d, h), 0)}
        for d in range(7)
        for h in range(24)
    ]

    return {
        "record_count": len(reports),
        "filters": {
            "channel": channel or "all",
            "classification_label": classification_label or "all",
            "dataset_classification": dataset_classification or "all",
        },
        "reports_over_time": reports_over_time,
        "channel_distribution": channel_distribution,
        "scam_categories": scam_categories,
        "suspicious_by_channel": suspicious_by_channel,
        "pipeline_funnel": pipeline_funnel,
        "day_hour_heatmap": day_hour_heatmap,
    }


@router.get("/correlation")
def analytics_correlation(
    channel_pair: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    min_score: float = Query(default=0.0, ge=0.0, le=1.0),
    max_score: float = Query(default=1.0, ge=0.0, le=1.0),
    entity_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rq = db.query(Relationship).filter(
        Relationship.overall_score >= min_score,
        Relationship.overall_score <= max_score,
    )
    if channel_pair and channel_pair != "all":
        rq = rq.filter(Relationship.channel_pair == channel_pair)
    if status and status != "all":
        rq = rq.filter(Relationship.status == status)

    rels = rq.all()
    if entity_type and entity_type != "all" and rels:
        rel_ids_with_type = {
            ev.relationship_id
            for ev in db.query(RelationshipEvidence)
            .filter(
                RelationshipEvidence.relationship_id.in_([r.id for r in rels]),
                RelationshipEvidence.indicator_value.ilike(f"{entity_type}:%"),
            )
            .all()
        }
        rels = [r for r in rels if r.id in rel_ids_with_type]

    # 1. 3x3 Cross-channel heatmap (actual counts)
    channels = ["email", "sms", "call_transcript"]
    rep_channel = dict(db.query(Report.id, Report.channel).all())
    heat_matrix: Dict[Tuple[str, str], int] = defaultdict(int)
    for rel in rels:
        ca = rep_channel.get(rel.report_a_id, "unknown")
        cb = rep_channel.get(rel.report_b_id, "unknown")
        if ca in channels and cb in channels:
            heat_matrix[(ca, cb)] += 1
            if ca != cb:
                heat_matrix[(cb, ca)] += 1

    channel_heatmap = [
        {"row": ca, "col": cb, "count": heat_matrix.get((ca, cb), 0)}
        for ca in channels
        for cb in channels
    ]

    # 2. Score distribution histogram (0.0-1.0 in 0.1 bins)
    bins = [0] * 10
    for rel in rels:
        idx = min(9, max(0, int(rel.overall_score * 10)))
        bins[idx] += 1
    score_histogram = [
        {"range": f"{i/10:.1f}-{(i+1)/10:.1f}", "count": bins[i]} for i in range(10)
    ]

    # 3. Candidate vs Confirmed vs Needs Review vs Rejected
    st_counts = Counter(r.status for r in rels)
    status_breakdown = [
        {"status": st, "count": st_counts.get(st, 0)}
        for st in ("candidate", "confirmed", "needs_review", "rejected")
    ]

    # 4. Relationship discovery trend
    trend_map: Dict[str, int] = defaultdict(int)
    for rel in rels:
        if rel.created_at:
            trend_map[rel.created_at.strftime("%Y-%m-%d")] += 1
    discovery_trend = [{"date": k, "count": v} for k, v in sorted(trend_map.items())]

    # 5. Cluster size distribution
    clusters = db.query(Cluster).all()
    size_counts: Counter[int] = Counter()
    for c in clusters:
        sz = db.query(ClusterReport).filter(ClusterReport.cluster_id == c.id).count()
        size_counts[sz] += 1
    cluster_size_distribution = [
        {"size": f"{sz} reports", "count": cnt} for sz, cnt in sorted(size_counts.items())
    ]

    # 6. High-frequency shared entities in relationships
    shared_ent_counter: Counter[str] = Counter()
    if rels:
        ev_rows = (
            db.query(RelationshipEvidence)
            .filter(
                RelationshipEvidence.relationship_id.in_([r.id for r in rels]),
                RelationshipEvidence.evidence_type == "shared_entity",
            )
            .all()
        )
        for ev in ev_rows:
            shared_ent_counter[ev.indicator_value] += 1
    shared_entities_ranking = [
        {"indicator": k, "pair_count": v} for k, v in shared_ent_counter.most_common(12)
    ]

    # 7. Real Channel -> Shared Entity -> Cluster Sankey flows (no artificial links)
    flow_counts: Counter[Tuple[str, str, str]] = Counter()
    cluster_rows = db.query(ClusterReport, Cluster).join(Cluster, ClusterReport.cluster_id == Cluster.id).all()
    rep_to_cluster = {cr.report_id: c.name[:28] for cr, c in cluster_rows}
    if rep_to_cluster:
        re_links = (
            db.query(ReportEntity, Entity)
            .join(Entity, ReportEntity.entity_id == Entity.id)
            .filter(
                ReportEntity.report_id.in_(list(rep_to_cluster.keys())),
                Entity.entity_type.in_(["domain", "phone", "email"]),
            )
            .all()
        )
        for lnk, ent in re_links:
            ch = rep_channel.get(lnk.report_id, "unknown")
            clu = rep_to_cluster.get(lnk.report_id, "")
            if clu:
                flow_counts[(ch, f"{ent.entity_type}:{ent.normalized_value[:24]}", clu)] += 1
    sankey_flows = [
        {"channel": k[0], "entity": k[1], "cluster": k[2], "weight": v}
        for k, v in flow_counts.most_common(15)
    ]

    return {
        "record_count": len(rels),
        "channel_heatmap": channel_heatmap,
        "score_histogram": score_histogram,
        "status_breakdown": status_breakdown,
        "discovery_trend": discovery_trend,
        "cluster_size_distribution": cluster_size_distribution,
        "shared_entities_ranking": shared_entities_ranking,
        "sankey_flows": sankey_flows,
    }


@router.get("/entities")
def analytics_entities(
    entity_type: Optional[str] = Query(default=None),
    dataset_classification: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    eq = db.query(Entity)
    if entity_type and entity_type != "all":
        eq = eq.filter(Entity.entity_type == entity_type)

    if dataset_classification and dataset_classification != "all":
        rep_ids = [
            r.id
            for r in db.query(Report.id).filter(Report.dataset_classification == dataset_classification).all()
        ]
        if not rep_ids:
            return {
                "record_count": 0,
                "top_domains": [],
                "top_phones": [],
                "top_emails": [],
                "entity_type_distribution": [],
                "entity_frequency_over_time": [],
                "entity_cooccurrence": [],
                "first_vs_last_seen": [],
                "treemap_data": [],
            }
        ent_ids = [
            e_id
            for (e_id,) in db.query(ReportEntity.entity_id).filter(ReportEntity.report_id.in_(rep_ids)).distinct().all()
        ]
        eq = eq.filter(Entity.id.in_(ent_ids)) if ent_ids else eq.filter(Entity.id == -1)

    entities = eq.all()

    def top_of_type(t: str, limit: int = 10):
        rows = sorted([e for e in entities if e.entity_type == t], key=lambda x: x.frequency, reverse=True)[:limit]
        return [
            {
                "id": e.id,
                "value": e.normalized_value,
                "frequency": e.frequency,
                "is_common_indicator": e.is_common_indicator,
            }
            for e in rows
        ]

    type_counts = Counter(e.entity_type for e in entities)
    entity_type_distribution = [{"entity_type": k, "count": v} for k, v in type_counts.most_common()]

    # Entity first-observed trend
    obs_map: Dict[str, int] = defaultdict(int)
    for e in entities:
        if e.first_observed:
            obs_map[e.first_observed.strftime("%Y-%m")] += 1
    entity_frequency_over_time = [{"period": k, "new_entities": v} for k, v in sorted(obs_map.items())]

    # Top co-occurring entity pairs in shared reports
    rep_ent_rows = db.query(ReportEntity.report_id, Entity.normalized_value, Entity.entity_type).join(
        Entity, ReportEntity.entity_id == Entity.id
    ).filter(Entity.entity_type.in_(["domain", "phone", "email", "organisation"])).all()
    by_rep: Dict[int, List[str]] = defaultdict(list)
    for rid, val, et in rep_ent_rows:
        label = f"{et}:{val[:24]}"
        if label not in by_rep[rid]:
            by_rep[rid].append(label)
    coocc: Counter[Tuple[str, str]] = Counter()
    for vals in by_rep.values():
        vals_sorted = sorted(vals)[:10]
        for i in range(len(vals_sorted)):
            for j in range(i + 1, len(vals_sorted)):
                coocc[(vals_sorted[i], vals_sorted[j])] += 1
    entity_cooccurrence = [
        {"entity_a": a, "entity_b": b, "cooccurrences": cnt}
        for (a, b), cnt in coocc.most_common(12)
    ]

    first_vs_last_seen = [
        {
            "id": e.id,
            "value": e.normalized_value,
            "entity_type": e.entity_type,
            "frequency": e.frequency,
            "first_observed": e.first_observed.isoformat(),
            "last_observed": e.last_observed.isoformat(),
            "span_hours": round(
                abs((e.last_observed - e.first_observed).total_seconds()) / 3600.0, 1
            ),
        }
        for e in sorted(entities, key=lambda x: x.frequency, reverse=True)[:12]
    ]

    treemap_data = [
        {
            "name": e.normalized_value,
            "size": e.frequency,
            "entity_type": e.entity_type,
            "is_common_indicator": e.is_common_indicator,
        }
        for e in sorted(entities, key=lambda x: x.frequency, reverse=True)[:20]
    ]

    return {
        "record_count": len(entities),
        "top_domains": top_of_type("domain"),
        "top_phones": top_of_type("phone"),
        "top_emails": top_of_type("email"),
        "entity_type_distribution": entity_type_distribution,
        "entity_frequency_over_time": entity_frequency_over_time,
        "entity_cooccurrence": entity_cooccurrence,
        "first_vs_last_seen": first_vs_last_seen,
        "treemap_data": treemap_data,
    }


@router.get("/models")
def analytics_models(db: Session = Depends(get_db)) -> Dict[str, Any]:
    latest = get_latest_model_metrics(db)
    versions = list_model_versions(db)
    evaluation = get_latest_evaluation_results(db)

    # Classification probability histogram from stored report predictions
    probs = [
        p
        for (p,) in db.query(Report.classification_probability)
        .filter(Report.classification_probability.isnot(None))
        .all()
    ]
    prob_bins = [0] * 10
    for p in probs:
        prob_bins[min(9, max(0, int(p * 10)))] += 1
    classification_prob_dist = [
        {"range": f"{i/10:.1f}-{(i+1)/10:.1f}", "count": prob_bins[i]} for i in range(10)
    ]

    # Dataset class distribution (explicitly labelled records only)
    gt_counts = Counter(
        lbl for (lbl,) in db.query(Report.ground_truth_label).filter(Report.ground_truth_label.isnot(None)).all()
    )
    dataset_class_dist = [{"label": k, "count": v} for k, v in gt_counts.items()]

    return {
        "latest_classifier": latest,
        "model_versions": [
            {
                "version_tag": v["version_tag"],
                "accuracy": v["accuracy"],
                "precision": v["precision"],
                "recall": v["recall"],
                "f1_score": v["f1_score"],
                "false_positive_rate": v["false_positive_rate"],
                "trained_at": v["trained_at"],
            }
            for v in reversed(versions)
        ],
        "classification_prob_distribution": classification_prob_dist,
        "dataset_class_distribution": dataset_class_dist,
        "benchmark_evaluation": evaluation,
    }
