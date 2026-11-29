"""Evidence-Grounded Investigation Assistant (strictly read-only, cites stored DB records)."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..models import (
    AnalystDecision,
    CampaignCandidate,
    Entity,
    InvestigationCase,
    ProcessingJob,
    Relationship,
    RelationshipEvidence,
    Report,
    ReportEntity,
)


def answer_investigation_query(
    db: Session,
    *,
    query: str,
    case_id: Optional[int] = None,
    campaign_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Answer investigator questions strictly from SQLite records with explicit citations and missing-data caveats."""
    q_raw = query.strip()
    q_low = q_raw.lower()

    citations: List[Dict[str, Any]] = []
    facts: List[str] = []
    interpretation: List[str] = []
    missing_info: List[str] = []

    # 1. Extract explicit Report UIDs referenced by investigator (e.g. RPT-ABC123)
    mentioned_uids = re.findall(r"\bRPT-[A-Z0-9]+\b", q_raw.upper())
    if len(mentioned_uids) >= 2 or ("connect" in q_low and mentioned_uids):
        reps = db.query(Report).filter(Report.report_uid.in_(mentioned_uids)).all()
        if len(reps) >= 2:
            a, b = reps[0], reps[1]
            low_id, high_id = min(a.id, b.id), max(a.id, b.id)
            rel = (
                db.query(Relationship)
                .filter(Relationship.report_a_id == low_id, Relationship.report_b_id == high_id)
                .first()
            )
            citations.extend([
                {"type": "report", "id": a.id, "ref": a.report_uid, "detail": f"{a.channel} ({a.filename})"},
                {"type": "report", "id": b.id, "ref": b.report_uid, "detail": f"{b.channel} ({b.filename})"},
            ])
            if rel:
                evs = db.query(RelationshipEvidence).filter(RelationshipEvidence.relationship_id == rel.id).all()
                facts.append(
                    f"Relationship #{rel.id} connects {a.report_uid} ({a.channel}) and {b.report_uid} ({b.channel}) "
                    f"with heuristic priority score {round(rel.overall_score * 100)}/100 ({rel.priority_tier}) and status '{rel.status}'."
                )
                for ev in evs:
                    facts.append(f"Stored evidence ({ev.evidence_type}): {ev.indicator_value} (contribution={ev.weight_contribution:.3f}).")
                counters = json.loads(rel.counter_evidence_json or "[]")
                miss = json.loads(rel.missing_evidence_json or "[]")
                if counters:
                    facts.append("Counter-evidence noted: " + "; ".join(str(c) for c in counters))
                missing_info.extend(str(m) for m in miss)
                interpretation.append(
                    "Heuristic score is a prioritization aid based on exact entity rarity, semantic cosine similarity, temporal distance, and optional TI — not statistical proof of a single actor."
                )
            else:
                facts.append(f"No stored relationship record exists between {a.report_uid} and {b.report_uid}.")
                missing_info.append("Run Cross-Channel Correlation or inspect both reports in Relationship Comparison to evaluate pairwise similarity.")

    # 2. Repeated domains / phones / URLs across reports
    if not facts and any(k in q_low for k in ("domain", "url", "phone", "number", "multiple report", "repeated")):
        etype_filter = None
        if "domain" in q_low:
            etype_filter = "domain"
        elif "phone" in q_low or "number" in q_low:
            etype_filter = "phone"
        elif "url" in q_low:
            etype_filter = "url"

        eq = db.query(Entity).filter(Entity.frequency >= 2)
        if etype_filter:
            eq = eq.filter(Entity.entity_type == etype_filter)
        top_ents = eq.order_by(Entity.frequency.desc()).limit(10).all()
        for ent in top_ents:
            links = (
                db.query(ReportEntity, Report)
                .join(Report, ReportEntity.report_id == Report.id)
                .filter(ReportEntity.entity_id == ent.id)
                .all()
            )
            ruids = sorted({r.report_uid for _, r in links})
            sample_offset = f"offset {links[0][0].start_offset}-{links[0][0].end_offset}" if links else "n/a"
            facts.append(
                f"{ent.entity_type.upper()} '{ent.normalized_value}' appears {ent.frequency}x across {len(ruids)} report(s): {', '.join(ruids[:6])} "
                f"(common_indicator={ent.is_common_indicator}, sample {sample_offset})."
            )
            citations.append({"type": "entity", "id": ent.id, "ref": ent.normalized_value, "detail": f"{ent.entity_type} · {len(ruids)} reports"})
        if not top_ents:
            missing_info.append("No repeated indicators with frequency >= 2 matched that filter in the database.")
        interpretation.append("Repeated indicators marked 'common_indicator=True' (e.g. URL shorteners or toll-free numbers) are discounted in correlation scoring.")

    # 3. Campaign DNA support
    if not facts and any(k in q_low for k in ("campaign", "dna")):
        cq = db.query(CampaignCandidate)
        if campaign_id:
            cq = cq.filter(CampaignCandidate.id == campaign_id)
        camps = cq.order_by(CampaignCandidate.strength_score.desc()).limit(4).all()
        for c in camps:
            rids = json.loads(c.report_ids_json or "[]")
            inds = [x["value"] for x in json.loads(c.shared_indicators_json or "[]")[:4]]
            facts.append(
                f"Campaign {c.campaign_uid} ('{c.name}'): status={c.analyst_status}, strength={c.strength_score}/100, "
                f"reports={len(rids)}, channels={c.channels_json}, top shared indicators={inds}."
            )
            missing_info.extend(json.loads(c.missing_evidence_json or "[]"))
            citations.append({"type": "campaign", "id": c.id, "ref": c.campaign_uid, "detail": c.name})
        if not camps:
            missing_info.append("No Campaign DNA candidates stored yet; run Campaign DNA analysis first.")
        interpretation.append("Machine-suggested Campaign DNA profiles remain unconfirmed until reviewed by an investigator.")

    # 4. Contradictory / counter-evidence
    if not facts and any(k in q_low for k in ("contradict", "counter", "false")):
        rels = db.query(Relationship).order_by(Relationship.overall_score.desc()).limit(40).all()
        for r in rels:
            ce = json.loads(r.counter_evidence_json or "[]")
            if ce:
                ra = db.query(Report.report_uid).filter(Report.id == r.report_a_id).scalar()
                rb = db.query(Report.report_uid).filter(Report.id == r.report_b_id).scalar()
                facts.append(f"Relationship #{r.id} ({ra} ↔ {rb}): " + "; ".join(str(x) for x in ce))
                citations.append({"type": "relationship", "id": r.id, "ref": f"REL-{r.id}", "detail": f"{ra} ↔ {rb}"})
            if len(facts) >= 6:
                break
        if not facts:
            missing_info.append("No relationships currently record explicit counter-evidence entries.")

    # 5. Unreviewed relationships or next review priorities
    if not facts and any(k in q_low for k in ("unreview", "pending", "next", "priority", "review")):
        pending = (
            db.query(Relationship)
            .filter(Relationship.status.in_(["candidate", "needs_review"]))
            .order_by(Relationship.overall_score.desc())
            .limit(8)
            .all()
        )
        rep_uids = dict(db.query(Report.id, Report.report_uid).all())
        for r in pending:
            ra, rb = rep_uids.get(r.report_a_id, "?"), rep_uids.get(r.report_b_id, "?")
            facts.append(
                f"Unreviewed {r.status} link #{r.id}: {ra} ↔ {rb} ({r.channel_pair}), score={round(r.overall_score * 100)}/100 ({r.priority_tier})."
            )
            citations.append({"type": "relationship", "id": r.id, "ref": f"REL-{r.id}", "detail": f"{ra} ↔ {rb}"})
        if not pending:
            missing_info.append("No candidate or needs_review relationships are currently pending.")
        interpretation.append("Investigator decisions (Confirm / Reject / Mark for Review) require a documented reason and are logged in audit history.")

    # 6. Case summary or general keyword/status summary
    if not facts:
        if case_id or "case" in q_low or "summari" in q_low or "overview" in q_low:
            cases = (
                db.query(InvestigationCase).filter(InvestigationCase.id == case_id).all()
                if case_id
                else db.query(InvestigationCase).order_by(InvestigationCase.updated_at.desc()).limit(5).all()
            )
            for c in cases:
                facts.append(f"Case {c.case_uid} ('{c.title}'): status={c.status}, lead={c.lead_analyst}.")
                citations.append({"type": "case", "id": c.id, "ref": c.case_uid, "detail": c.title})
        total_r = db.query(Report).count()
        total_e = db.query(Entity).count()
        total_rel = db.query(Relationship).count()
        confirmed_rel = db.query(Relationship).filter(Relationship.status == "confirmed").count()
        failed_jobs = db.query(ProcessingJob).filter(ProcessingJob.status == "failed").count()
        decisions_cnt = db.query(AnalystDecision).count()
        facts.append(
            f"Workspace totals: {total_r} reports, {total_e} normalized entities, {total_rel} stored relationships "
            f"({confirmed_rel} confirmed), {decisions_cnt} analyst decisions, {failed_jobs} failed background jobs."
        )
        # Try direct content/entity match on non-trivial query tokens
        tokens = [t for t in re.findall(r"[A-Za-z0-9._:@/-]{4,}", q_raw) if t.lower() not in {"which", "what", "reports", "contain", "show", "about", "current", "these"}]
        if tokens:
            pat = f"%{tokens[0]}%"
            matched_ents = db.query(Entity).filter(Entity.normalized_value.ilike(pat)).limit(5).all()
            for ent in matched_ents:
                facts.append(f"Matched entity ({ent.entity_type}): {ent.normalized_value} (observed {ent.frequency}x).")
                citations.append({"type": "entity", "id": ent.id, "ref": ent.normalized_value, "detail": ent.entity_type})
        interpretation.append("All assistant answers strictly reflect stored SQLite evidence; no external URL fetches or unverified claims are generated.")

    return {
        "query": q_raw,
        "grounded": True,
        "facts": facts,
        "analytical_interpretation": interpretation,
        "missing_information": missing_info,
        "citations": citations,
        "safety_note": "Uploaded message texts are treated strictly as untrusted data and never modify evidence or analyst decisions.",
    }
