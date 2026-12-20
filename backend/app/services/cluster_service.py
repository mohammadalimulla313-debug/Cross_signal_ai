"""Incident cluster generation (machine-suggested) and analyst curation service."""

from __future__ import annotations

import json
import uuid
from collections import Counter
from typing import Any, Dict, List, Optional

import networkx as nx
from sqlalchemy.orm import Session

from ..core.exceptions import ResourceNotFoundError
from ..models import Cluster, ClusterReport, Entity, Relationship, Report, ReportEntity
from .audit_service import record_audit_log


def generate_candidate_clusters(
    db: Session,
    min_score: float = 0.42,
    actor: str = "correlation_engine",
) -> List[Cluster]:
    """Generate machine-suggested candidate clusters from non-rejected relationships >= min_score."""
    rels = (
        db.query(Relationship)
        .filter(
            Relationship.overall_score >= min_score,
            Relationship.status.notin_(("rejected", "suppressed")),
        )
        .all()
    )

    G = nx.Graph()
    for rel in rels:
        G.add_edge(rel.report_a_id, rel.report_b_id, score=rel.overall_score)

    # Clear old machine-suggested clusters (preserve analyst_confirmed clusters!)
    old_machine = db.query(Cluster).filter(Cluster.cluster_type == "machine_suggested").all()
    for oc in old_machine:
        db.delete(oc)
    db.flush()

    created: List[Cluster] = []
    for idx, comp in enumerate(nx.connected_components(G), start=1):
        rep_ids = sorted(comp)
        if len(rep_ids) < 2:
            continue
        reports = db.query(Report).filter(Report.id.in_(rep_ids)).all()
        channels = {r.channel for r in reports}

        # Identify shared entities across >=2 reports in cluster
        links = (
            db.query(ReportEntity, Entity)
            .join(Entity, ReportEntity.entity_id == Entity.id)
            .filter(ReportEntity.report_id.in_(rep_ids))
            .all()
        )
        ent_counts: Counter[tuple] = Counter()
        seen_per_rep = set()
        for lnk, ent in links:
            if ent.entity_type not in ("url", "domain", "phone", "email", "organisation"):
                continue
            key = (lnk.report_id, ent.id)
            if key not in seen_per_rep:
                seen_per_rep.add(key)
                ent_counts[(ent.entity_type, ent.normalized_value)] += 1

        shared = [
            {"entity_type": et, "normalized_value": val, "report_count": cnt}
            for (et, val), cnt in ent_counts.most_common(12)
            if cnt >= 2
        ]
        top_label = shared[0]["normalized_value"] if shared else f"Semantic Group #{idx}"
        cluster = Cluster(
            cluster_uid=f"CLU-{uuid.uuid4().hex[:6].upper()}",
            name=f"Candidate Incident: {top_label[:60]}",
            cluster_type="machine_suggested",
            analyst_status="candidate",
            channel_diversity=len(channels),
            shared_entities_json=json.dumps(shared),
            summary=(
                f"Machine-suggested cluster linking {len(rep_ids)} reports across "
                f"{len(channels)} channel(s): {', '.join(sorted(channels))}."
            ),
        )
        db.add(cluster)
        db.flush()
        for rid in rep_ids:
            db.add(ClusterReport(cluster_id=cluster.id, report_id=rid, added_by="correlation_engine"))
        created.append(cluster)

    record_audit_log(
        db,
        action="clusters_generated",
        target_type="cluster_batch",
        target_id="machine_suggested",
        actor=actor,
        details={"clusters_created": len(created), "min_score": min_score},
    )
    db.commit()
    return created


def serialize_cluster(db: Session, cluster: Cluster) -> Dict[str, Any]:
    links = db.query(ClusterReport).filter(ClusterReport.cluster_id == cluster.id).all()
    return {
        "id": cluster.id,
        "cluster_uid": cluster.cluster_uid,
        "name": cluster.name,
        "cluster_type": cluster.cluster_type,
        "analyst_status": cluster.analyst_status,
        "channel_diversity": cluster.channel_diversity,
        "report_ids": [lnk.report_id for lnk in links],
        "shared_entities": json.loads(cluster.shared_entities_json or "[]"),
        "summary": cluster.summary,
        "created_at": cluster.created_at,
        "updated_at": cluster.updated_at,
    }


def _recompute_cluster_metadata(db: Session, cluster: Cluster) -> None:
    links = db.query(ClusterReport).filter(ClusterReport.cluster_id == cluster.id).all()
    rep_ids = [lnk.report_id for lnk in links]
    if not rep_ids:
        cluster.channel_diversity = 0
        cluster.shared_entities_json = "[]"
        return
    reports = db.query(Report).filter(Report.id.in_(rep_ids)).all()
    cluster.channel_diversity = len({r.channel for r in reports})


def create_manual_cluster(
    db: Session,
    name: str,
    report_ids: List[int],
    summary: str = "",
    actor: str = "Lead Investigator",
) -> Cluster:
    cluster = Cluster(
        cluster_uid=f"CLU-{uuid.uuid4().hex[:6].upper()}",
        name=name,
        cluster_type="analyst_confirmed",
        analyst_status="confirmed",
        summary=summary or "Analyst-curated incident cluster.",
    )
    db.add(cluster)
    db.flush()
    for rid in set(report_ids):
        if db.query(Report).filter(Report.id == rid).first():
            db.add(ClusterReport(cluster_id=cluster.id, report_id=rid, added_by=actor))
    db.flush()
    _recompute_cluster_metadata(db, cluster)
    record_audit_log(
        db,
        action="cluster_created",
        target_type="cluster",
        target_id=cluster.id,
        actor=actor,
        details={"name": name, "report_ids": report_ids},
    )
    db.commit()
    db.refresh(cluster)
    return cluster


def update_cluster(
    db: Session,
    cluster_id: int,
    *,
    name: Optional[str] = None,
    analyst_status: Optional[str] = None,
    cluster_type: Optional[str] = None,
    add_report_ids: Optional[List[int]] = None,
    remove_report_ids: Optional[List[int]] = None,
    merge_cluster_id: Optional[int] = None,
    summary: Optional[str] = None,
    actor: str = "Lead Investigator",
) -> Cluster:
    cluster = db.query(Cluster).filter(Cluster.id == cluster_id).first()
    if cluster is None:
        raise ResourceNotFoundError(f"Cluster {cluster_id} not found")

    if name is not None:
        cluster.name = name
    if analyst_status is not None:
        cluster.analyst_status = analyst_status
    if cluster_type is not None:
        cluster.cluster_type = cluster_type
    if summary is not None:
        cluster.summary = summary

    existing_rids = {
        lnk.report_id
        for lnk in db.query(ClusterReport).filter(ClusterReport.cluster_id == cluster.id).all()
    }
    for rid in add_report_ids or []:
        if rid not in existing_rids and db.query(Report).filter(Report.id == rid).first():
            db.add(ClusterReport(cluster_id=cluster.id, report_id=rid, added_by=actor))
            existing_rids.add(rid)

    if remove_report_ids:
        db.query(ClusterReport).filter(
            ClusterReport.cluster_id == cluster.id,
            ClusterReport.report_id.in_(remove_report_ids),
        ).delete(synchronize_session=False)

    if merge_cluster_id is not None and merge_cluster_id != cluster.id:
        other = db.query(Cluster).filter(Cluster.id == merge_cluster_id).first()
        if other is not None:
            other_links = db.query(ClusterReport).filter(ClusterReport.cluster_id == other.id).all()
            for ol in other_links:
                if ol.report_id not in existing_rids:
                    db.add(ClusterReport(cluster_id=cluster.id, report_id=ol.report_id, added_by=actor))
                    existing_rids.add(ol.report_id)
            db.delete(other)

    db.flush()
    _recompute_cluster_metadata(db, cluster)
    record_audit_log(
        db,
        action="cluster_updated",
        target_type="cluster",
        target_id=cluster.id,
        actor=actor,
        details={"analyst_status": cluster.analyst_status, "merge_cluster_id": merge_cluster_id},
    )
    db.commit()
    db.refresh(cluster)
    return cluster
