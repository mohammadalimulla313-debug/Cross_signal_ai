"""PDF & CSV forensic report generator with formula-injection protection."""

from __future__ import annotations

import csv
import io
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from ..config import get_settings
from ..core.exceptions import ResourceNotFoundError
from ..core.security import resolve_safe_path
from ..models import (
    AnalystDecision,
    AuditLog,
    CampaignCandidate,
    CaseReport,
    Cluster,
    ClusterReport,
    Entity,
    InvestigationCase,
    Relationship,
    Report,
    ReportEntity,
    TimelineEvent,
)
from .audit_service import record_audit_log
from .graph_builder import build_evidence_graph

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> Any:
    """Neutralize spreadsheet formula injection payloads on untrusted exported cells."""
    if value is None:
        return ""
    if isinstance(value, (int, float, bool)):
        return value
    s = str(value)
    if s.startswith(_FORMULA_PREFIXES):
        return "'" + s
    return s


def _write_sanitized_rows(writer: Any, rows: Iterable[List[Any]]) -> None:
    for row in rows:
        writer.writerow([sanitize_csv_cell(col) for col in row])


def generate_case_pdf(
    db: Session,
    case_id: int,
    actor: str = "analyst",
    sections: Optional[List[str]] = None,
) -> Path:
    """Generate an explainable PDF forensic investigation report strictly scoped to case_id."""
    selected_sections = set(sections) if sections else {
        "summary", "reports", "entities", "classification",
        "relationships", "campaigns", "graph", "timeline", "decisions", "limitations",
    }
    case = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
    if case is None:
        raise ResourceNotFoundError(f"Case {case_id} not found")

    rep_ids = [cr.report_id for cr in db.query(CaseReport).filter(CaseReport.case_id == case.id).all()]
    reports = db.query(Report).filter(Report.id.in_(rep_ids)).all() if rep_ids else []

    links = (
        db.query(ReportEntity, Entity)
        .join(Entity, ReportEntity.entity_id == Entity.id)
        .filter(ReportEntity.report_id.in_(rep_ids))
        .all()
        if rep_ids
        else []
    )
    rels = (
        db.query(Relationship)
        .filter(Relationship.report_a_id.in_(rep_ids), Relationship.report_b_id.in_(rep_ids))
        .all()
        if rep_ids
        else []
    )
    rel_ids = [r.id for r in rels]
    decisions = (
        db.query(AnalystDecision).filter(AnalystDecision.relationship_id.in_(rel_ids)).all()
        if rel_ids
        else []
    )
    timeline = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.report_id.in_(rep_ids))
        .order_by(TimelineEvent.event_timestamp.asc())
        .limit(40)
        .all()
        if rep_ids
        else []
    )
    matching_campaigns = [
        c for c in db.query(CampaignCandidate).all()
        if any(rid in json.loads(c.report_ids_json or "[]") for rid in rep_ids)
    ] if rep_ids else []

    graph_data = build_evidence_graph(db, limit_reports=len(rep_ids) or 1) if rep_ids else {
        "stats": {"node_count": 0, "edge_count": 0, "connected_components": 0}
    }

    settings = get_settings()
    out_path = resolve_safe_path(settings.export_dir, f"{case.case_uid}_report.pdf")

    doc = SimpleDocTemplate(str(out_path), pagesize=letter, title=f"CrossSignal AI - {case.case_uid}")
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], textColor=colors.HexColor("#0F172A"))
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], textColor=colors.HexColor("#1D4ED8"))
    body = styles["BodyText"]

    story: List[Any] = [
        Paragraph("CrossSignal AI — Explainable Cross-Channel Scam Intelligence Report", h1),
        Paragraph(
            f"<b>Case ID:</b> {case.case_uid} | <b>Status:</b> {case.status} | "
            f"<b>Lead Analyst:</b> {case.lead_analyst} | "
            f"<b>Generated:</b> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            body,
        ),
        Spacer(1, 10),
    ]

    if "summary" in selected_sections:
        story.extend([
            Paragraph("1. Investigation Summary", h2),
            Paragraph(f"<b>Title:</b> {case.title}", body),
            Paragraph(case.description or "No case description provided.", body),
            Spacer(1, 8),
        ])

    if "reports" in selected_sections or "classification" in selected_sections:
        story.append(Paragraph(f"2. Reports Analysed ({len(reports)})", h2))
        if reports:
            rows = [["Report UID", "Channel", "Category", "ML Label (Prob.)", "Dataset"]]
            for r in reports[:30]:
                prob_txt = (
                    f"{r.classification_label or 'Unscored'} ({r.classification_probability or 'N/A'})"
                    if "classification" in selected_sections
                    else "Omitted"
                )
                rows.append([r.report_uid, r.channel, r.scam_category, prob_txt, r.dataset_classification])
            tbl = Table(rows, repeatRows=1)
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
            ]))
            story.append(tbl)
        else:
            story.append(Paragraph("No reports attached to this case.", body))

    if "entities" in selected_sections:
        story.extend([Spacer(1, 8), Paragraph(f"3. Extracted Entities ({len(links)})", h2)])
        if links:
            ent_rows = [["Type", "Normalized Value", "Original", "Method"]]
            for lnk, ent in links[:30]:
                ent_rows.append([ent.entity_type, ent.normalized_value[:45], lnk.original_value[:35], lnk.extraction_method])
            etbl = Table(ent_rows, repeatRows=1)
            etbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
            ]))
            story.append(etbl)
        else:
            story.append(Paragraph("No entities extracted for this case.", body))

    if "relationships" in selected_sections:
        story.extend([Spacer(1, 8), Paragraph(f"4. Candidate & Reviewed Relationships ({len(rels)})", h2)])
        for rel in rels[:20]:
            missing = json.loads(rel.missing_evidence_json or "[]")
            counter = json.loads(rel.counter_evidence_json or "[]")
            story.append(
                Paragraph(
                    f"<b>Pair #{rel.id}</b> (Reports {rel.report_a_id} &amp; {rel.report_b_id}, {rel.channel_pair}) "
                    f"— Score: <b>{rel.overall_score:.3f}</b> ({rel.priority_tier}) | Status: <b>{rel.status}</b><br/>"
                    f"<i>Explanation:</i> {rel.explanation_text}<br/>"
                    f"<i>Counter-evidence:</i> {'; '.join(counter) or 'None recorded'}<br/>"
                    f"<i>Missing info:</i> {'; '.join(missing) or 'None'}",
                    body,
                )
            )
            story.append(Spacer(1, 4))

    if "campaigns" in selected_sections and matching_campaigns:
        story.extend([Spacer(1, 8), Paragraph(f"5. Campaign DNA Findings ({len(matching_campaigns)})", h2)])
        for c in matching_campaigns[:10]:
            story.append(
                Paragraph(
                    f"• <b>{c.campaign_uid}</b> — {c.name} | Status: <b>{c.analyst_status}</b> | Strength: {c.strength_score}/100 | Channels: {c.channels_json}",
                    body,
                )
            )

    if "graph" in selected_sections or "timeline" in selected_sections:
        story.append(Spacer(1, 8))
        story.append(Paragraph("6. Evidence Graph & Chronological Timeline Summary", h2))
        if "graph" in selected_sections:
            story.append(
                Paragraph(
                    f"Graph nodes: {graph_data['stats'].get('node_count', 0)}, "
                    f"Edges: {graph_data['stats'].get('edge_count', 0)}, "
                    f"Connected components: {graph_data['stats'].get('connected_components', 0)}.",
                    body,
                )
            )
        if "timeline" in selected_sections:
            for ev in timeline[:15]:
                story.append(
                    Paragraph(
                        f"• [{ev.event_timestamp.strftime('%Y-%m-%d %H:%M')}] ({ev.date_source}) {ev.title}",
                        body,
                    )
                )

    if "decisions" in selected_sections:
        story.extend([Spacer(1, 8), Paragraph(f"7. Investigator Decisions ({len(decisions)})", h2)])
        if decisions:
            for d in decisions:
                story.append(
                    Paragraph(
                        f"• Relationship #{d.relationship_id}: <b>{d.decision}</b> (prev: {d.previous_decision}) "
                        f"by {d.analyst_name} at {d.decided_at.strftime('%Y-%m-%d %H:%M')} — Reason: {d.reason}",
                        body,
                    )
                )
        else:
            story.append(Paragraph("No analyst decisions recorded for this case yet.", body))

    if "limitations" in selected_sections:
        story.extend([
            Spacer(1, 10),
            Paragraph("8. Limitations & Forensic Disclaimer", h2),
            Paragraph(
                "CrossSignal AI scores are deterministic heuristic prioritisation aids, not calibrated probabilities "
                "or proof of common attribution. Message-level ML classification is independent from cross-report "
                "linkage. Unavailable threat-intelligence lookups are never treated as evidence of safety. "
                "This report is not legally admissible forensic evidence without formal institutional chain-of-custody verification.",
                body,
            ),
        ])

    doc.build(story)
    record_audit_log(
        db,
        action="case_pdf_exported",
        target_type="case",
        target_id=case.id,
        actor=actor,
        details={"pdf_path": str(out_path)},
    )
    db.commit()
    return out_path


def export_reports_csv(db: Session) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "id", "report_uid", "filename", "channel", "dataset_classification",
        "scam_category", "classification_label", "classification_probability",
        "processing_status", "report_timestamp", "upload_timestamp",
    ])
    _write_sanitized_rows(
        writer,
        [
            [
                r.id, r.report_uid, r.filename, r.channel, r.dataset_classification,
                r.scam_category, r.classification_label or "", r.classification_probability or "",
                r.processing_status, r.report_timestamp or "", r.upload_timestamp,
            ]
            for r in db.query(Report).order_by(Report.id.asc()).all()
        ],
    )
    return buf.getvalue()


def export_entities_csv(db: Session) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "id", "entity_type", "normalized_value", "canonical_sample",
        "frequency", "is_common_indicator", "first_observed", "last_observed",
    ])
    _write_sanitized_rows(
        writer,
        [
            [
                e.id, e.entity_type, e.normalized_value, e.canonical_sample,
                e.frequency, e.is_common_indicator, e.first_observed, e.last_observed,
            ]
            for e in db.query(Entity).order_by(Entity.frequency.desc()).all()
        ],
    )
    return buf.getvalue()


def export_relationships_csv(db: Session) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "id", "report_a_id", "report_b_id", "channel_pair", "overall_score",
        "priority_tier", "exact_entity_score", "rarity_score", "semantic_score",
        "temporal_score", "threat_intel_score", "status",
    ])
    _write_sanitized_rows(
        writer,
        [
            [
                rel.id, rel.report_a_id, rel.report_b_id, rel.channel_pair,
                rel.overall_score, rel.priority_tier, rel.exact_entity_score,
                rel.rarity_score, rel.semantic_score, rel.temporal_score,
                rel.threat_intel_score, rel.status,
            ]
            for rel in db.query(Relationship).order_by(Relationship.overall_score.desc()).all()
        ],
    )
    return buf.getvalue()


def export_clusters_csv(db: Session) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "cluster_uid", "name", "cluster_type", "analyst_status", "channel_diversity", "report_count", "created_at"])
    rows = []
    for c in db.query(Cluster).order_by(Cluster.id.asc()).all():
        cnt = db.query(ClusterReport).filter(ClusterReport.cluster_id == c.id).count()
        rows.append([c.id, c.cluster_uid, c.name, c.cluster_type, c.analyst_status, c.channel_diversity, cnt, c.created_at])
    _write_sanitized_rows(writer, rows)
    return buf.getvalue()


def export_timeline_csv(db: Session) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "report_id", "entity_value", "event_type", "date_source", "event_timestamp", "title"])
    _write_sanitized_rows(
        writer,
        [
            [ev.id, ev.report_id or "", ev.entity_value or "", ev.event_type, ev.date_source, ev.event_timestamp, ev.title]
            for ev in db.query(TimelineEvent).order_by(TimelineEvent.event_timestamp.desc()).limit(500).all()
        ],
    )
    return buf.getvalue()


def export_cases_csv(db: Session) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "case_uid", "title", "status", "lead_analyst", "report_count", "created_at", "updated_at"])
    rows = []
    for c in db.query(InvestigationCase).order_by(InvestigationCase.id.asc()).all():
        cnt = db.query(CaseReport).filter(CaseReport.case_id == c.id).count()
        rows.append([c.id, c.case_uid, c.title, c.status, c.lead_analyst, cnt, c.created_at, c.updated_at])
    _write_sanitized_rows(writer, rows)
    return buf.getvalue()


def export_audit_csv(db: Session) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "actor", "action", "target_type", "target_id", "prev_hash", "record_hash", "created_at"])
    _write_sanitized_rows(
        writer,
        [
            [a.id, a.actor, a.action, a.target_type, a.target_id, a.prev_hash, a.record_hash, a.created_at]
            for a in db.query(AuditLog).order_by(AuditLog.id.desc()).limit(500).all()
        ],
    )
    return buf.getvalue()


def create_database_backup(db: Session, actor: str = "administrator") -> Dict[str, Any]:
    settings = get_settings()
    if not settings.database_url.startswith("sqlite:///"):
        raise ResourceNotFoundError("File-level backup only supported for SQLite databases")
    db_path = Path(settings.database_url.replace("sqlite:///", "", 1)).resolve()
    if not db_path.exists():
        raise ResourceNotFoundError("SQLite database file not found")
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = resolve_safe_path(settings.backup_dir, f"crosssignal_backup_{ts}.db")
    shutil.copy2(db_path, backup_path)
    record_audit_log(db, action="database_backup_created", target_type="database", target_id=backup_path.name, actor=actor)
    db.commit()
    return {
        "filename": backup_path.name,
        "path": str(backup_path),
        "size_bytes": backup_path.stat().st_size,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def list_database_backups() -> List[Dict[str, Any]]:
    settings = get_settings()
    bdir = Path(settings.backup_dir)
    if not bdir.exists():
        return []
    files = sorted(bdir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {
            "filename": p.name,
            "size_bytes": p.stat().st_size,
            "modified_at": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat(),
        }
        for p in files
    ]
