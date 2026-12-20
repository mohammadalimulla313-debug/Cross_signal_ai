"""Database-driven Dashboard Overview endpoint (never fabricates metrics)."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...database import get_db
from ...models import (
    Cluster,
    Entity,
    InvestigationCase,
    Relationship,
    Report,
    ReportEntity,
    TimelineEvent,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/overview")
def get_dashboard_overview(
    channel: Optional[str] = Query(default=None),
    scam_category: Optional[str] = Query(default=None),
    dataset_classification: Optional[str] = Query(default=None),
    investigation_status: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rq = db.query(Report)
    if channel and channel != "all":
        rq = rq.filter(Report.channel == channel)
    if scam_category and scam_category != "all":
        rq = rq.filter(Report.scam_category == scam_category)
    if dataset_classification and dataset_classification != "all":
        rq = rq.filter(Report.dataset_classification == dataset_classification)
    if date_from is not None:
        rq = rq.filter(Report.upload_timestamp >= date_from)
    if date_to is not None:
        rq = rq.filter(Report.upload_timestamp <= date_to)

    reports = rq.all()
    rep_ids = [r.id for r in reports]

    suspicious_count = sum(1 for r in reports if r.classification_label == "suspicious")
    non_suspicious_count = sum(1 for r in reports if r.classification_label == "non_suspicious")
    unscored_count = len(reports) - suspicious_count - non_suspicious_count

    # Entity stats scoped to filtered reports
    if rep_ids:
        ent_rows = (
            db.query(Entity)
            .join(ReportEntity, ReportEntity.entity_id == Entity.id)
            .filter(ReportEntity.report_id.in_(rep_ids))
            .distinct()
            .all()
        )
    else:
        ent_rows = []

    unique_urls_domains = sum(1 for e in ent_rows if e.entity_type in ("url", "domain"))
    extracted_phones = sum(1 for e in ent_rows if e.entity_type == "phone")
    extracted_emails = sum(1 for e in ent_rows if e.entity_type == "email")

    rel_q = db.query(Relationship).filter(Relationship.status != "suppressed")
    if channel or scam_category or dataset_classification or date_from or date_to:
        rel_q = rel_q.filter(Relationship.report_a_id.in_(rep_ids), Relationship.report_b_id.in_(rep_ids))
    if investigation_status and investigation_status != "all":
        rel_q = rel_q.filter(Relationship.status == investigation_status)
    rels = rel_q.all()

    confirmed_rels = sum(1 for r in rels if r.status == "confirmed")
    pending_rels = sum(1 for r in rels if r.status in ("candidate", "needs_review"))
    candidate_clusters = db.query(Cluster).count()

    # A. Reports & threats over time
    day_counts: Dict[str, int] = defaultdict(int)
    day_suspicious: Dict[str, int] = defaultdict(int)
    rep_period_map: Dict[int, str] = {}
    for r in reports:
        dt = r.report_timestamp or r.upload_timestamp
        if dt:
            p = dt.strftime("%Y-%m")
            day_counts[p] += 1
            rep_period_map[r.id] = p
            if r.classification_label == "suspicious":
                day_suspicious[p] += 1
    day_rels: Dict[str, int] = defaultdict(int)
    for rel in rels:
        p = rep_period_map.get(rel.report_a_id) or rep_period_map.get(rel.report_b_id)
        if not p and rel.created_at:
            p = rel.created_at.strftime("%Y-%m")
        if p:
            day_rels[p] += 1
    all_periods = sorted(set(day_counts.keys()) | set(day_rels.keys()))
    reports_over_time = [
        {
            "period": k,
            "count": day_counts[k],
            "suspicious": day_suspicious[k],
            "relationships": day_rels[k],
        }
        for k in all_periods
    ]

    # B. Reports by channel
    channel_counts = Counter(r.channel for r in reports)
    reports_by_channel = [{"channel": k, "count": v} for k, v in channel_counts.most_common()]

    # C. Scam categories
    cat_counts = Counter(r.scam_category for r in reports)
    scam_categories = [{"category": k, "count": v} for k, v in cat_counts.most_common(12)]

    # D. Suspicious vs non-suspicious
    suspicious_breakdown = [
        {"label": "suspicious", "count": suspicious_count},
        {"label": "non_suspicious", "count": non_suspicious_count},
        {"label": "unscored", "count": unscored_count},
    ]

    # E. Incident activity timeline (latest 10)
    recent_timeline = (
        db.query(TimelineEvent).order_by(TimelineEvent.event_timestamp.desc()).limit(10).all()
    )
    activity_timeline = [
        {
            "id": ev.id,
            "report_id": ev.report_id,
            "cluster_id": ev.cluster_id,
            "event_type": ev.event_type,
            "date_source": ev.date_source,
            "timestamp": ev.event_timestamp,
            "title": ev.title,
        }
        for ev in recent_timeline
    ]

    # F. Most frequently observed domains
    top_domains = (
        db.query(Entity)
        .filter(Entity.entity_type == "domain")
        .order_by(Entity.frequency.desc())
        .limit(10)
        .all()
    )
    frequent_domains = [
        {
            "id": d.id,
            "domain": d.normalized_value,
            "frequency": d.frequency,
            "is_common_indicator": d.is_common_indicator,
        }
        for d in top_domains
    ]

    # G. Cross-channel connection statistics
    pair_counts = Counter(r.channel_pair for r in rels)
    cross_channel_stats = [
        {"channel_pair": k, "count": v} for k, v in pair_counts.most_common()
    ]

    # H. Recent investigations (Cases)
    recent_cases = (
        db.query(InvestigationCase).order_by(InvestigationCase.updated_at.desc()).limit(8).all()
    )
    recent_investigations = [
        {
            "id": c.id,
            "case_uid": c.case_uid,
            "title": c.title,
            "status": c.status,
            "lead_analyst": c.lead_analyst,
            "updated_at": c.updated_at,
        }
        for c in recent_cases
    ]

    # Priority queue (top candidate/needs_review relationships)
    priority_queue_rows = (
        rel_q
        .filter(Relationship.status.in_(["candidate", "needs_review"]))
        .order_by(Relationship.overall_score.desc())
        .limit(6)
        .all()
    )
    rep_uid_map = {r.id: (r.report_uid, r.channel) for r in reports}
    priority_queue = [
        {
            "id": rel.id,
            "report_a_uid": rep_uid_map.get(rel.report_a_id, (f"RPT-{rel.report_a_id}", ""))[0],
            "report_b_uid": rep_uid_map.get(rel.report_b_id, (f"RPT-{rel.report_b_id}", ""))[0],
            "channel_pair": rel.channel_pair,
            "overall_score": rel.overall_score,
            "priority_tier": rel.priority_tier,
            "status": rel.status,
        }
        for rel in priority_queue_rows
    ]

    # Recent reports (latest 6)
    recent_reports_rows = rq.order_by(Report.id.desc()).limit(6).all()
    recent_reports = [
        {
            "id": r.id,
            "report_uid": r.report_uid,
            "filename": r.filename,
            "channel": r.channel,
            "classification_label": r.classification_label,
            "upload_timestamp": r.upload_timestamp,
        }
        for r in recent_reports_rows
    ]

    # Top entity ranking
    top_entities = [
        {
            "id": e.id,
            "entity_type": e.entity_type,
            "normalized_value": e.normalized_value,
            "frequency": e.frequency,
            "is_common_indicator": e.is_common_indicator,
        }
        for e in db.query(Entity).order_by(Entity.frequency.desc()).limit(8).all()
    ]

    active_cases_count = db.query(InvestigationCase).filter(InvestigationCase.status != "Closed").count()
    failed_jobs_count = 0
    try:
        from ...models import ProcessingJob
        failed_jobs_count = db.query(ProcessingJob).filter(ProcessingJob.status == "failed").count()
    except Exception:
        failed_jobs_count = 0

    unreviewed_suspicious = [
        r for r in reports
        if r.classification_label == "suspicious" and r.dataset_classification == "user_uploaded"
    ]
    unreviewed_count = len(unreviewed_suspicious) or sum(
        1 for r in reports if r.classification_label == "suspicious"
    )
    high_prio_count = sum(1 for r in rels if r.priority_tier == "high" and r.status in ("candidate", "needs_review"))

    investigation_priorities = [
        {
            "key": "high_priority_links",
            "title": "High-Priority Candidate Relationships",
            "count": high_prio_count,
            "severity": "critical" if high_prio_count > 0 else "normal",
            "detail": "Cross-report pairs scoring above the high-priority threshold awaiting investigator confirmation.",
            "target_section": "correlation",
        },
        {
            "key": "suspicious_reports",
            "title": "ML-Flagged Suspicious Reports",
            "count": unreviewed_count,
            "severity": "warning" if unreviewed_count > 0 else "normal",
            "detail": "Reports classified as suspicious; verify extracted indicators and check Campaign DNA.",
            "target_section": "analysis",
        },
        {
            "key": "cross_channel_links",
            "title": "Cross-Channel Shared Infrastructure Pairs",
            "count": sum(1 for r in rels if len({c.strip() for c in r.channel_pair.split("<->")}) > 1),
            "severity": "info",
            "detail": "Links spanning multiple channels (e.g., Email <-> SMS or Call Transcript).",
            "target_section": "correlation",
        },
        {
            "key": "failed_jobs",
            "title": "Failed Background Processing Jobs",
            "count": failed_jobs_count,
            "severity": "critical" if failed_jobs_count > 0 else "normal",
            "detail": "Processing pipeline failures requiring administrator/investigator attention.",
            "target_section": "health",
        },
    ]

    rel_status_counts_map = Counter(r.status for r in rels)
    relationship_status_counts = [
        {"status": st, "count": rel_status_counts_map.get(st, 0)}
        for st in ("candidate", "confirmed", "needs_review", "rejected")
    ]
    top_phones = [
        {"id": p.id, "value": p.normalized_value, "frequency": p.frequency, "is_common_indicator": p.is_common_indicator}
        for p in db.query(Entity).filter(Entity.entity_type == "phone").order_by(Entity.frequency.desc()).limit(6).all()
    ]
    top_organisations = [
        {"id": o.id, "value": o.normalized_value, "frequency": o.frequency, "is_common_indicator": o.is_common_indicator}
        for o in db.query(Entity).filter(Entity.entity_type == "organisation").order_by(Entity.frequency.desc()).limit(6).all()
    ]
    case_status_map = Counter(c.status for c in db.query(InvestigationCase).all())
    investigation_status_counts = [{"status": st, "count": cnt} for st, cnt in case_status_map.most_common()]

    return {
        "metrics": {
            "total_reports": len(reports),
            "suspicious_reports": suspicious_count,
            "non_suspicious_reports": non_suspicious_count,
            "unscored_reports": unscored_count,
            "total_entities": len(ent_rows),
            "unique_urls_domains": unique_urls_domains,
            "extracted_phones": extracted_phones,
            "extracted_emails": extracted_emails,
            "candidate_relationships": sum(r.status == "candidate" for r in rels),
            "candidate_clusters": candidate_clusters,
            "confirmed_relationships": confirmed_rels,
            "pending_investigations": pending_rels,
            "active_cases": active_cases_count,
        },
        "investigation_priorities": investigation_priorities,
        "relationship_status_counts": relationship_status_counts,
        "case_status_counts": investigation_status_counts,
        "investigation_status_counts": investigation_status_counts,
        "frequent_phones": top_phones,
        "frequent_organisations": top_organisations,
        "reports_over_time": reports_over_time,
        "reports_by_channel": reports_by_channel,
        "scam_categories": scam_categories,
        "suspicious_breakdown": suspicious_breakdown,
        "activity_timeline": activity_timeline,
        "frequent_domains": frequent_domains,
        "cross_channel_stats": cross_channel_stats,
        "recent_investigations": recent_investigations,
        "priority_queue": priority_queue,
        "recent_reports": recent_reports,
        "top_entities": top_entities,
        "filter_options": {
            "channels": sorted({r.channel for r in db.query(Report.channel).distinct().all()}),
            "categories": sorted({r.scam_category for r in db.query(Report.scam_category).distinct().all()}),
        },
    }
