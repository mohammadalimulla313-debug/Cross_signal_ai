"""Constrained, non-executable Detection Rule Builder & Execution History service."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..core.exceptions import ResourceNotFoundError, ValidationFailedError
from ..models import DetectionRule, DetectionRuleRun, Entity, Report, ReportEntity
from .audit_service import record_audit_log

ALLOWED_RULE_TYPES = {
    "shared_domain",
    "shared_phone",
    "high_freq_url",
    "brand_impersonation",
    "payment_request",
    "cross_channel_infra",
}
ALLOWED_SEVERITIES = {"low", "medium", "high", "critical"}

DEFAULT_RULES: List[Dict[str, Any]] = [
    {
        "name": "Repeated Suspicious Non-Shortener Domain",
        "description": "Flags domains appearing in 2+ reports when not classified as a common public indicator.",
        "rule_type": "shared_domain",
        "severity": "high",
        "conditions": {"min_reports": 2, "exclude_common": True},
        "explanation_template": "Domain appears across multiple reports without common-shortener exclusion; warrants linkage review.",
    },
    {
        "name": "Cross-Channel Shared Infrastructure",
        "description": "Detects non-common domains, URLs, or phones observed across 2+ distinct communication channels.",
        "rule_type": "cross_channel_infra",
        "severity": "high",
        "conditions": {"min_channels": 2, "exclude_common": True},
        "explanation_template": "Indicator spans multiple channels (e.g., Email + SMS or Call), prioritizing investigator triage.",
    },
    {
        "name": "Recurring Unusual Callback Phone",
        "description": "Identifies phone numbers repeated across 2+ reports excluding toll-free/public numbers.",
        "rule_type": "shared_phone",
        "severity": "medium",
        "conditions": {"min_reports": 2, "exclude_common": True},
        "explanation_template": "Non-toll-free phone indicator observed in multiple incidents.",
    },
    {
        "name": "Brand Impersonation + Payment Request Pattern",
        "description": "Highlights reports combining an extracted organisation with a monetary amount or payment keyword.",
        "rule_type": "payment_request",
        "severity": "medium",
        "conditions": {"keywords": ["fee", "verify", "locked", "refund", "gift card", "crypto"]},
        "explanation_template": "Report combines brand context with urgent verification or payment language (potential false positives with legitimate billing).",
    },
]


def _serialize_rule(db: Session, rule: DetectionRule, include_runs: bool = False) -> Dict[str, Any]:
    runs = (
        db.query(DetectionRuleRun)
        .filter(DetectionRuleRun.rule_id == rule.id)
        .order_by(DetectionRuleRun.executed_at.desc())
        .limit(8 if include_runs else 1)
        .all()
    )
    latest = runs[0] if runs else None
    out: Dict[str, Any] = {
        "id": rule.id,
        "rule_uid": rule.rule_uid,
        "name": rule.name,
        "description": rule.description,
        "rule_type": rule.rule_type,
        "severity": rule.severity,
        "enabled": rule.enabled,
        "version": rule.version,
        "conditions": json.loads(rule.conditions_json or "{}"),
        "explanation_template": rule.explanation_template,
        "created_by": rule.created_by,
        "created_at": rule.created_at,
        "updated_at": rule.updated_at,
        "last_match_count": latest.match_count if latest else None,
        "last_run_at": latest.executed_at if latest else None,
    }
    if include_runs:
        out["runs"] = [
            {
                "id": r.id,
                "rule_version": r.rule_version,
                "dataset_scope": r.dataset_scope,
                "reports_scanned": r.reports_scanned,
                "match_count": r.match_count,
                "false_positive_notes_count": r.false_positive_notes_count,
                "matches": json.loads(r.matches_json or "[]"),
                "executed_by": r.executed_by,
                "executed_at": r.executed_at,
            }
            for r in runs
        ]
    return out


def seed_default_detection_rules(db: Session) -> int:
    if db.query(DetectionRule).count() > 0:
        return 0
    for item in DEFAULT_RULES:
        db.add(
            DetectionRule(
                rule_uid=f"RULE-{uuid.uuid4().hex[:6].upper()}",
                name=item["name"],
                description=item["description"],
                rule_type=item["rule_type"],
                severity=item["severity"],
                enabled=True,
                version=1,
                conditions_json=json.dumps(item["conditions"]),
                explanation_template=item["explanation_template"],
                created_by="system",
            )
        )
    db.commit()
    return len(DEFAULT_RULES)


def list_detection_rules(db: Session) -> List[Dict[str, Any]]:
    rows = db.query(DetectionRule).order_by(DetectionRule.id.asc()).all()
    return [_serialize_rule(db, r, include_runs=True) for r in rows]


def create_detection_rule(
    db: Session,
    *,
    name: str,
    description: str,
    rule_type: str,
    severity: str,
    conditions: Dict[str, Any],
    explanation_template: str,
    actor: str,
) -> Dict[str, Any]:
    rt = rule_type.strip().lower()
    sev = severity.strip().lower()
    if rt not in ALLOWED_RULE_TYPES:
        raise ValidationFailedError(f"Unsupported rule_type '{rule_type}'")
    if sev not in ALLOWED_SEVERITIES:
        raise ValidationFailedError(f"Unsupported severity '{severity}'")

    # Constrain condition keys — never store or evaluate executable strings
    safe_cond: Dict[str, Any] = {
        "min_reports": max(1, min(50, int(conditions.get("min_reports", 2)))),
        "min_channels": max(1, min(3, int(conditions.get("min_channels", 2)))),
        "exclude_common": bool(conditions.get("exclude_common", True)),
        "keywords": [str(k).strip()[:60] for k in (conditions.get("keywords") or []) if str(k).strip()][:15],
        "brand_filter": str(conditions.get("brand_filter", "")).strip()[:80],
    }

    rule = DetectionRule(
        rule_uid=f"RULE-{uuid.uuid4().hex[:6].upper()}",
        name=name.strip()[:160],
        description=description.strip(),
        rule_type=rt,
        severity=sev,
        enabled=True,
        version=1,
        conditions_json=json.dumps(safe_cond),
        explanation_template=explanation_template.strip(),
        created_by=actor,
    )
    db.add(rule)
    db.flush()
    record_audit_log(
        db,
        action="detection_rule_created",
        target_type="detection_rule",
        target_id=rule.rule_uid,
        actor=actor,
        details={"rule_type": rt, "severity": sev},
    )
    db.commit()
    return _serialize_rule(db, rule, include_runs=True)


def update_detection_rule(
    db: Session,
    rule_id: int,
    *,
    enabled: Optional[bool] = None,
    severity: Optional[str] = None,
    name: Optional[str] = None,
    description: Optional[str] = None,
    conditions: Optional[Dict[str, Any]] = None,
    explanation_template: Optional[str] = None,
    actor: str = "administrator",
) -> Dict[str, Any]:
    rule = db.query(DetectionRule).filter(DetectionRule.id == rule_id).first()
    if rule is None:
        raise ResourceNotFoundError(f"Detection rule {rule_id} not found")

    bump_version = False
    if enabled is not None:
        rule.enabled = bool(enabled)
    if severity is not None:
        sev = severity.strip().lower()
        if sev not in ALLOWED_SEVERITIES:
            raise ValidationFailedError(f"Unsupported severity '{severity}'")
        rule.severity = sev
        bump_version = True
    if name is not None and name.strip():
        rule.name = name.strip()[:160]
    if description is not None:
        rule.description = description.strip()
    if explanation_template is not None:
        rule.explanation_template = explanation_template.strip()
    if conditions is not None:
        prev = json.loads(rule.conditions_json or "{}")
        safe_cond = {
            "min_reports": max(1, min(50, int(conditions.get("min_reports", prev.get("min_reports", 2))))),
            "min_channels": max(1, min(3, int(conditions.get("min_channels", prev.get("min_channels", 2))))),
            "exclude_common": bool(conditions.get("exclude_common", prev.get("exclude_common", True))),
            "keywords": [
                str(k).strip()[:60]
                for k in (conditions.get("keywords", prev.get("keywords", [])) or [])
                if str(k).strip()
            ][:15],
            "brand_filter": str(conditions.get("brand_filter", prev.get("brand_filter", ""))).strip()[:80],
        }
        rule.conditions_json = json.dumps(safe_cond)
        bump_version = True
    if bump_version:
        rule.version += 1

    record_audit_log(
        db,
        action="detection_rule_updated",
        target_type="detection_rule",
        target_id=rule.rule_uid,
        actor=actor,
        details={"enabled": rule.enabled, "version": rule.version},
    )
    db.commit()
    return _serialize_rule(db, rule, include_runs=True)


def run_detection_rule(
    db: Session,
    rule_id: int,
    *,
    dataset_scope: str = "all",
    actor: str = "administrator",
) -> Dict[str, Any]:
    """Execute a constrained declarative detection rule safely against permitted stored reports."""
    rule = db.query(DetectionRule).filter(DetectionRule.id == rule_id).first()
    if rule is None:
        raise ResourceNotFoundError(f"Detection rule {rule_id} not found")

    cond = json.loads(rule.conditions_json or "{}")
    rq = db.query(Report)
    if dataset_scope in ("public", "synthetic", "user_uploaded"):
        rq = rq.filter(Report.dataset_classification == dataset_scope)
    reports = rq.all()
    rep_map = {r.id: r for r in reports}
    rep_ids = list(rep_map.keys())

    links = (
        db.query(ReportEntity, Entity)
        .join(Entity, ReportEntity.entity_id == Entity.id)
        .filter(ReportEntity.report_id.in_(rep_ids))
        .all()
        if rep_ids
        else []
    )

    ent_reports: Dict[int, set[int]] = defaultdict(set)
    ent_map: Dict[int, Entity] = {}
    rep_entities: Dict[int, List[Entity]] = defaultdict(list)
    for lnk, ent in links:
        ent_map[ent.id] = ent
        ent_reports[ent.id].add(lnk.report_id)
        rep_entities[lnk.report_id].append(ent)

    matches: List[Dict[str, Any]] = []
    fp_notes = 0
    min_rpts = int(cond.get("min_reports", 2))
    min_ch = int(cond.get("min_channels", 2))
    exclude_common = bool(cond.get("exclude_common", True))

    if rule.rule_type in ("shared_domain", "shared_phone", "high_freq_url"):
        target_etype = {"shared_domain": "domain", "shared_phone": "phone", "high_freq_url": "url"}[rule.rule_type]
        for eid, rids in ent_reports.items():
            ent = ent_map[eid]
            if ent.entity_type != target_etype:
                continue
            if exclude_common and ent.is_common_indicator:
                continue
            if len(rids) >= min_rpts:
                rlist = [rep_map[i] for i in sorted(rids)]
                is_benign_mix = any(r.ground_truth_label == "non_suspicious" for r in rlist)
                if is_benign_mix:
                    fp_notes += 1
                matches.append({
                    "indicator": ent.normalized_value,
                    "entity_type": ent.entity_type,
                    "report_uids": [r.report_uid for r in rlist[:12]],
                    "report_count": len(rids),
                    "possible_false_positive": is_benign_mix or ent.is_common_indicator,
                    "note": "Includes non-suspicious labelled record(s)" if is_benign_mix else "Signal match (does not auto-confirm linkage)",
                })
    elif rule.rule_type == "cross_channel_infra":
        for eid, rids in ent_reports.items():
            ent = ent_map[eid]
            if ent.entity_type not in ("domain", "url", "phone", "email"):
                continue
            if exclude_common and ent.is_common_indicator:
                continue
            channels = sorted({rep_map[i].channel for i in rids})
            if len(channels) >= min_ch:
                rlist = [rep_map[i] for i in sorted(rids)]
                is_benign_mix = any(r.ground_truth_label == "non_suspicious" for r in rlist)
                if is_benign_mix:
                    fp_notes += 1
                matches.append({
                    "indicator": ent.normalized_value,
                    "entity_type": ent.entity_type,
                    "channels": channels,
                    "report_uids": [r.report_uid for r in rlist[:12]],
                    "report_count": len(rids),
                    "possible_false_positive": is_benign_mix,
                    "note": f"Observed across {len(channels)} channels",
                })
    elif rule.rule_type in ("brand_impersonation", "payment_request"):
        kws = [k.lower() for k in (cond.get("keywords") or ["verify", "fee", "locked"])]
        brand_filter = str(cond.get("brand_filter", "")).lower()
        for rid, rep in rep_map.items():
            ents = rep_entities.get(rid, [])
            orgs = [e.normalized_value for e in ents if e.entity_type == "organisation"]
            amts = [e.normalized_value for e in ents if e.entity_type == "amount"]
            low = rep.original_content.lower()
            hit_kws = [k for k in kws if k in low]
            if brand_filter and not any(brand_filter in o.lower() for o in orgs):
                continue
            cond_ok = (orgs and hit_kws) if rule.rule_type == "brand_impersonation" else ((amts or hit_kws) and bool(orgs or hit_kws))
            if cond_ok:
                is_fp = rep.ground_truth_label == "non_suspicious"
                if is_fp:
                    fp_notes += 1
                matches.append({
                    "indicator": ", ".join(orgs[:2]) or (hit_kws[0] if hit_kws else "pattern"),
                    "entity_type": "pattern",
                    "report_uids": [rep.report_uid],
                    "report_count": 1,
                    "possible_false_positive": is_fp,
                    "note": f"Keywords={hit_kws[:3]} Amounts={amts[:2]} (Truth={rep.ground_truth_label or 'unlabelled'})",
                })

    matches.sort(key=lambda m: -int(m.get("report_count", 1)))
    run_rec = DetectionRuleRun(
        rule_id=rule.id,
        rule_version=rule.version,
        dataset_scope=dataset_scope,
        reports_scanned=len(reports),
        match_count=len(matches),
        false_positive_notes_count=fp_notes,
        matches_json=json.dumps(matches[:40]),
        executed_by=actor,
    )
    db.add(run_rec)
    record_audit_log(
        db,
        action="detection_rule_tested",
        target_type="detection_rule",
        target_id=rule.rule_uid,
        actor=actor,
        details={"reports_scanned": len(reports), "match_count": len(matches), "possible_fp": fp_notes},
    )
    db.commit()
    return {
        "rule": _serialize_rule(db, rule, include_runs=True),
        "latest_run": {
            "id": run_rec.id,
            "rule_version": run_rec.rule_version,
            "dataset_scope": dataset_scope,
            "reports_scanned": run_rec.reports_scanned,
            "match_count": run_rec.match_count,
            "false_positive_notes_count": run_rec.false_positive_notes_count,
            "matches": matches[:40],
            "executed_by": actor,
            "executed_at": run_rec.executed_at,
        },
    }
