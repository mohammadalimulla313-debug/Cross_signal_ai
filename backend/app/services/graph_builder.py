"""NetworkX Evidence Graph Builder with traceable report-entity and relationship edges."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set

import networkx as nx
from sqlalchemy.orm import Session

from ..core.exceptions import ValidationFailedError
from ..models import AnalystDecision, CampaignCandidate, Cluster, ClusterReport, Entity, Relationship, RelationshipEvidence, Report, ReportEntity


def _report_visual_type(channel: str) -> str:
    ch = (channel or "").lower()
    if ch == "sms":
        return "sms"
    if ch == "email":
        return "email"
    if ch in ("call_transcript", "call"):
        return "call"
    return "report"


def _entity_visual_type(entity_type: str) -> str:
    et = (entity_type or "").lower()
    if et == "email":
        return "email_address"
    return et


def _report_passes_filter(channel: str, allowed_types: Optional[Set[str]]) -> bool:
    if allowed_types is None:
        return True
    vtype = _report_visual_type(channel)
    return "report" in allowed_types or vtype in allowed_types


def _entity_passes_filter(entity_type: str, allowed_types: Optional[Set[str]]) -> bool:
    if allowed_types is None:
        return True
    vtype = _entity_visual_type(entity_type)
    # Note: 'email_address' filters email entities specifically; 'email' filters email reports unless no channel distinction requested
    return vtype in allowed_types or (entity_type == "email" and "email_address" in allowed_types)


def build_evidence_graph(
    db: Session,
    *,
    cluster_id: Optional[int] = None,
    node_types: Optional[List[str]] = None,
    relationship_status: Optional[str] = None,
    min_score: float = 0.0,
    limit_reports: Optional[int] = None,
    explicit_report_ids: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Construct an explainable NetworkX graph of reports, entities, and candidate/confirmed edges."""
    allowed_types: Optional[Set[str]] = set(node_types) if node_types else None

    if explicit_report_ids is not None:
        reports = db.query(Report).filter(Report.id.in_(explicit_report_ids)).all() if explicit_report_ids else []
    elif cluster_id is not None:
        members = (db.query(ClusterReport.report_id).filter(ClusterReport.cluster_id == cluster_id)
                   .order_by(ClusterReport.report_id))
        if limit_reports is not None:
            members = members.limit(limit_reports)
        rep_ids = [rid for rid, in members]
        reports = db.query(Report).filter(Report.id.in_(rep_ids)).all() if rep_ids else []
    else:
        limit_reports = 28 if limit_reports is None else limit_reports
        rel_q = db.query(Relationship).filter(Relationship.status != "suppressed").filter(Relationship.overall_score >= min_score)
        if relationship_status and relationship_status != "all":
            rel_q = rel_q.filter(Relationship.status == relationship_status)
        rel_rows = rel_q.order_by(Relationship.overall_score.desc()).limit(100).all()

        rep_id_set: List[int] = []
        seen: Set[int] = set()
        for rel in rel_rows:
            for rid in (rel.report_a_id, rel.report_b_id):
                if rid not in seen:
                    seen.add(rid)
                    rep_id_set.append(rid)
                if len(rep_id_set) >= limit_reports:
                    break
            if len(rep_id_set) >= limit_reports:
                break
        if len(rep_id_set) < limit_reports:
            extra = (
                db.query(Report.id).filter(~Report.id.in_(seen))
                .order_by(Report.id.desc())
                .limit(limit_reports - len(rep_id_set))
                .all()
            )
            for (rid,) in extra:
                if rid not in seen:
                    seen.add(rid)
                    rep_id_set.append(rid)
        reports = db.query(Report).filter(Report.id.in_(rep_id_set)).all() if rep_id_set else []

    rep_map = {r.id: r for r in reports}
    rep_ids = list(rep_map.keys())
    if not rep_ids:
        return {
            "nodes": [],
            "edges": [],
            "stats": {"node_count": 0, "edge_count": 0, "connected_components": 0, "density": 0.0},
        }

    # Map reports to clusters for cluster-based layout
    cluster_rows = (
        db.query(ClusterReport, Cluster)
        .join(Cluster, ClusterReport.cluster_id == Cluster.id)
        .filter(ClusterReport.report_id.in_(rep_ids))
        .all()
    )
    rep_cluster: Dict[int, Dict[str, Any]] = {}
    for cr, cl in cluster_rows:
        if cr.report_id not in rep_cluster:
            rep_cluster[cr.report_id] = {"cluster_id": cl.id, "cluster_uid": cl.cluster_uid, "cluster_name": cl.name}

    campaigns = defaultdict(list)
    visible = set(rep_ids)
    for cid, members in db.query(CampaignCandidate.id, CampaignCandidate.report_ids_json).filter(
            CampaignCandidate.analyst_status != "rejected"):
        for rid in visible.intersection(json.loads(members)):
            campaigns[rid].append(cid)

    # Count stored relationships per report
    all_rep_rels = (
        db.query(Relationship).filter(Relationship.status != "suppressed")
        .filter(Relationship.report_a_id.in_(rep_ids) | Relationship.report_b_id.in_(rep_ids))
        .all()
    )
    rep_rel_count: Dict[int, int] = defaultdict(int)
    for rel in all_rep_rels:
        rep_rel_count[rel.report_a_id] += 1
        rep_rel_count[rel.report_b_id] += 1

    G = nx.Graph()
    nodes_dict: Dict[str, Dict[str, Any]] = {}
    edges_dict: Dict[str, Dict[str, Any]] = {}

    for r in reports:
        if not _report_passes_filter(r.channel, allowed_types):
            continue
        nid = f"report_{r.id}"
        vtype = _report_visual_type(r.channel)
        cinfo = rep_cluster.get(r.id, {})
        nodes_dict[nid] = {
            "id": nid,
            "label": r.report_uid,
            "node_type": "report",
            "visual_type": vtype,
            "status": r.classification_label or r.processing_status,
            "channel": r.channel,
            "degree": 0,
            "metadata": {
                "report_id": r.id,
                "report_uid": r.report_uid,
                "campaign_ids": campaigns[r.id],
                "filename": r.filename,
                "channel": r.channel,
                "visual_type": vtype,
                "scam_category": r.scam_category,
                "dataset_classification": r.dataset_classification,
                "classification_label": r.classification_label,
                "classification_probability": r.classification_probability,
                "relationship_count": rep_rel_count.get(r.id, 0),
                "cluster_id": cinfo.get("cluster_id"),
                "cluster_uid": cinfo.get("cluster_uid"),
                "cluster_name": cinfo.get("cluster_name"),
                "excerpt": r.original_content[:220],
            },
        }
        G.add_node(nid)

    # Entity links (contains_entity)
    entity_links = (
        db.query(ReportEntity, Entity)
        .join(Entity, ReportEntity.entity_id == Entity.id)
        .filter(ReportEntity.report_id.in_(rep_ids))
        .all()
    )
    entity_report_count: Dict[int, Set[int]] = defaultdict(set)
    for lnk, ent in entity_links:
        if ent.entity_type in ("url", "domain", "phone", "email", "organisation", "upi", "campaign_reference", "person", "location"):
            entity_report_count[ent.id].add(lnk.report_id)

    for lnk, ent in entity_links:
        if ent.entity_type not in ("url", "domain", "phone", "email", "organisation", "upi", "campaign_reference", "person", "location"):
            continue
        if not _entity_passes_filter(ent.entity_type, allowed_types):
            continue
        ent_nid = f"entity_{ent.id}"
        rep_nid = f"report_{lnk.report_id}"
        vtype = _entity_visual_type(ent.entity_type)
        if ent_nid not in nodes_dict:
            nodes_dict[ent_nid] = {
                "id": ent_nid,
                "label": ent.normalized_value,
                "node_type": ent.entity_type,
                "visual_type": vtype,
                "status": "common" if ent.is_common_indicator else "specific",
                "channel": "",
                "degree": 0,
                "metadata": {
                    "entity_id": ent.id,
                    "entity_type": ent.entity_type,
                    "visual_type": vtype,
                    "normalized_value": ent.normalized_value,
                    "original_value": lnk.original_value,
                    "source_report_id": lnk.report_id,
                    "extraction_method": lnk.extraction_method,
                    "frequency": ent.frequency,
                    "is_common_indicator": ent.is_common_indicator,
                    "shared_across_reports": len(entity_report_count[ent.id]),
                    "cluster_uid": rep_cluster.get(lnk.report_id, {}).get("cluster_uid"),
                },
            }
            G.add_node(ent_nid)

        if rep_nid in nodes_dict:
            eid = f"{rep_nid}__{ent_nid}"
            if eid not in edges_dict:
                edges_dict[eid] = {
                    "id": eid,
                    "source": rep_nid,
                    "target": ent_nid,
                    "edge_type": "contains_entity",
                    "label": lnk.extraction_method,
                    "weight": 1.0,
                    "relationship_id": None,
                    "metadata": {
                        "original_value": lnk.original_value,
                        "normalized_value": ent.normalized_value,
                        "excerpt": lnk.supporting_excerpt,
                        "offsets": [lnk.start_offset, lnk.end_offset],
                        "source_report_id": lnk.report_id,
                    },
                }
                G.add_edge(rep_nid, ent_nid)

    # Relationship edges between reports
    rel_q = db.query(Relationship).filter(Relationship.status != "suppressed").filter(
        Relationship.report_a_id.in_(rep_ids),
        Relationship.report_b_id.in_(rep_ids),
        Relationship.overall_score >= min_score,
    )
    if relationship_status and relationship_status != "all":
        rel_q = rel_q.filter(Relationship.status == relationship_status)

    rels_to_render = rel_q.all()
    rel_ids_list = [r.id for r in rels_to_render]
    evidence_ids = defaultdict(list)
    latest_dec: Dict[int, str] = {}
    if rel_ids_list:
        for ev_rel_id, ev_id in db.query(RelationshipEvidence.relationship_id, RelationshipEvidence.id).filter(
            RelationshipEvidence.relationship_id.in_(rel_ids_list)
        ).all():
            evidence_ids[ev_rel_id].append(ev_id)
        for dec in (
            db.query(AnalystDecision)
            .filter(AnalystDecision.relationship_id.in_(rel_ids_list))
            .order_by(AnalystDecision.decided_at.asc())
            .all()
        ):
            latest_dec[dec.relationship_id] = f"{dec.decision} by {dec.analyst_name}"

    for rel in rels_to_render:
        src = f"report_{rel.report_a_id}"
        dst = f"report_{rel.report_b_id}"
        if src not in nodes_dict or dst not in nodes_dict:
            continue
        if rel.status == "confirmed":
            etype = "confirmed_relationship"
        elif rel.status == "rejected":
            etype = "rejected_relationship"
        else:
            etype = "candidate_relationship"
        eid = f"rel_{rel.id}"
        score_100 = int(round(rel.overall_score * 100))
        edges_dict[eid] = {
            "id": eid,
            "source": src,
            "target": dst,
            "edge_type": etype,
            "label": f"{score_100}/100 ({rel.status})",
            "weight": round(max(0.2, rel.overall_score), 3),
            "relationship_id": rel.id,
            "metadata": {
                "relationship_id": rel.id,
                "report_a_id": rel.report_a_id,
                "report_b_id": rel.report_b_id,
                "overall_score": rel.overall_score,
                "score_100": score_100,
                "priority_tier": rel.priority_tier,
                "status": rel.status,
                "channel_pair": rel.channel_pair,
                "evidence_count": len(evidence_ids[rel.id]),
                "evidence_ids": evidence_ids[rel.id],
                "analyst_decision": latest_dec.get(rel.id),
                "created_at": rel.created_at.isoformat() if rel.created_at else None,
                "explanation": rel.explanation_text,
                "counter_evidence": json.loads(rel.counter_evidence_json or "[]"),
            },
        }
        G.add_edge(src, dst)

    for nid, node in nodes_dict.items():
        node["degree"] = int(G.degree(nid)) if nid in G else 0

    return {
        "nodes": list(nodes_dict.values()),
        "edges": list(edges_dict.values()),
        "stats": {
            "node_count": G.number_of_nodes(),
            "edge_count": G.number_of_edges(),
            "connected_components": nx.number_connected_components(G) if G.number_of_nodes() > 0 else 0,
            "density": round(nx.density(G), 4) if G.number_of_nodes() > 1 else 0.0,
        },
    }


def expand_graph_neighborhood(db: Session, node_id: str) -> Dict[str, Any]:
    """Retrieve 1-hop related reports and entities for double-click node expansion."""
    prefix, _, value = node_id.partition("_")
    if prefix not in ("report", "entity") or not value.isascii() or not value.isdigit() or len(value) > 18:
        raise ValidationFailedError("Expected report_<id> or entity_<id>")
    report_ids: Set[int] = set()
    if node_id.startswith("report_"):
        rid = int(node_id.removeprefix("report_"))
        report_ids.add(rid)
        for rel in (
            db.query(Relationship).filter(Relationship.status != "suppressed")
            .filter((Relationship.report_a_id == rid) | (Relationship.report_b_id == rid))
            .limit(20)
            .all()
        ):
            report_ids.add(rel.report_a_id)
            report_ids.add(rel.report_b_id)
        ent_ids = [
            e_id
            for (e_id,) in db.query(ReportEntity.entity_id).filter(ReportEntity.report_id == rid).all()
        ]
        if ent_ids:
            for (other_rid,) in (
                db.query(ReportEntity.report_id).filter(ReportEntity.entity_id.in_(ent_ids)).limit(20).all()
            ):
                report_ids.add(other_rid)
    elif node_id.startswith("entity_"):
        eid = int(node_id.removeprefix("entity_"))
        for (rid,) in db.query(ReportEntity.report_id).filter(ReportEntity.entity_id == eid).limit(25).all():
            report_ids.add(rid)

    if not report_ids:
        return {"nodes": [], "edges": [], "stats": {"node_count": 0, "edge_count": 0, "connected_components": 0, "density": 0.0}}
    return build_evidence_graph(db, explicit_report_ids=sorted(report_ids))
