"""Cross-Channel Correlation Engine with Rarity Weighting, Semantic Similarity, Temporal & TI Evidence."""

from __future__ import annotations

import json
import math
import re
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..core.exceptions import ValidationFailedError
from ..schemas.correlation import ScoringConfigUpdate
from ..utils.scoring import weighted_components
from ..models import (
    AnalystDecision,
    Entity,
    Relationship,
    RelationshipEvidence,
    Report,
    ReportEntity,
    SystemSetting,
    ThreatIntelligenceResult,
    TimelineEvent,
    User,
)
from ..utils.scoring import clamp_unit, compute_weighted_relationship_score, normalize_priority_tier
from .audit_service import record_audit_log
from .semantic_similarity import SEMANTIC_ENGINE, script_features
from .semantic_context import compare, contexts
from .temporal_analyzer import analyze_temporal_proximity
from .threat_intelligence import lookup_urlhaus_indicator


def _validated(cfg):
    try:
        values = ScoringConfigUpdate.model_validate(cfg).model_dump()
    except ValueError as exc:
        raise ValidationFailedError("Invalid correlation scoring configuration") from exc
    if not any(v for k, v in values.items() if k.startswith("weight_")):
        raise ValidationFailedError("At least one scoring weight must be positive.")
    if not values["low_priority_threshold"] < values["medium_priority_threshold"] < values["high_priority_threshold"]:
        raise ValidationFailedError("Priority thresholds must increase from low to high.")
    return values


def get_scoring_config(db: Session) -> Dict[str, Any]:
    """Load configurable weights and thresholds from DB SystemSetting or env defaults."""
    settings = get_settings()
    defaults = {
        "weight_exact_entity": settings.weight_exact_entity,
        "weight_rarity": settings.weight_rarity,
        "weight_semantic": settings.weight_semantic,
        "weight_temporal": settings.weight_temporal,
        "weight_threat_intel": settings.weight_threat_intel,
        "high_priority_threshold": settings.high_priority_threshold,
        "medium_priority_threshold": settings.medium_priority_threshold,
        "low_priority_threshold": settings.low_priority_threshold,
        "temporal_window_hours": settings.temporal_window_hours,
    }
    row = db.query(SystemSetting).filter(SystemSetting.key == "scoring_config").first()
    if row is not None:
        try:
            saved = json.loads(row.value_json)
            if not isinstance(saved, dict):
                raise ValueError("Expected an object")
            defaults.update(saved)
        except (ValueError, TypeError) as exc:
            raise ValidationFailedError("Unreadable stored scoring configuration") from exc
    return _validated(defaults)


def save_scoring_config(db: Session, cfg: Dict[str, Any], actor: str = "analyst") -> Dict[str, Any]:
    cfg = _validated(cfg)
    row = db.query(SystemSetting).filter(SystemSetting.key == "scoring_config").first()
    if row is None:
        row = SystemSetting(key="scoring_config", value_json=json.dumps(cfg))
        db.add(row)
    else:
        row.value_json = json.dumps(cfg)
    record_audit_log(db, action="scoring_config_updated", target_type="system_setting", target_id="scoring_config", actor=actor, details=cfg)
    db.commit()
    return get_scoring_config(db)


def _canonical_dedup_key(entity: Entity) -> str:
    """Prevent double-counting URL + its derived domain for the same underlying host."""
    if entity.entity_type == "url":
        parsed = urlparse(entity.normalized_value)
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        return f"host_or_url::{host}"
    if entity.entity_type == "domain":
        return f"host_or_url::{entity.normalized_value}"
    return f"{entity.entity_type}::{entity.normalized_value}"


def _refresh_evidence(db: Session, replacements: Dict[int, List[RelationshipEvidence]]) -> list:
    """Keep unchanged rows and archive superseded evidence in the run audit."""
    def signature(rows):
        return Counter((r.evidence_type, r.indicator_value, r.entity_id, r.weight_contribution,
                        r.rarity_weight, r.details_json) for r in rows)

    archive = []
    ids = list(replacements)
    with db.no_autoflush:
        for start in range(0, len(ids), 500):
            batch = ids[start:start + 500]
            old = defaultdict(list)
            for row in db.query(RelationshipEvidence).filter(RelationshipEvidence.relationship_id.in_(batch)):
                old[row.relationship_id].append(row)
            changed = [rid for rid in batch if signature(old[rid]) != signature(replacements[rid])]
            if not changed:
                continue
            for rid in changed:
                for row in old[rid]:
                    archive.append({c.name: getattr(row, c.name) for c in RelationshipEvidence.__table__.columns})
            db.query(RelationshipEvidence).filter(RelationshipEvidence.relationship_id.in_(changed)).delete()
            for rid in changed:
                db.add_all(replacements[rid])
    return archive


# Provider hosts identify a service, while individual mailboxes can identify a recipient.
_PUBLIC_HOSTS = frozenset({
    "gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com",
    "drive.google.com", "docs.google.com", "forms.gle", "dropbox.com",
    "onedrive.live.com", "sites.google.com", "github.com",
})


def _resource(value):
    url = urlparse(value)
    query = tuple((k, v) for k, v in parse_qsl(url.query, keep_blank_values=True)
                  if not k.lower().startswith("utm_") and k.lower() not in ("gclid", "fbclid"))
    # Retain non-default ports verbatim, including in legacy stored URLs.
    port = url.netloc.rpartition("@")[2].partition(":")[2]
    return port, url.path + (";" + url.params if url.params else ""), query


def _host_reason(host, left, right, df, population):
    """Classify one canonical host. Resource identity can span HTTP and HTTPS."""
    public = host in _PUBLIC_HOSTS or host.endswith((".github.io", ".pages.dev", ".web.app"))
    if any((path and path != "/") or query for _, path, query in left & right):
        return "shared resource"
    if public:
        return "public provider"
    # Conflicting resource selectors, sibling document IDs and tenant directories
    # are not independent evidence just because the DNS name is uncommon.
    if left and right:
        combined = left | right
        if len({port for port, _, _ in combined}) > 1:
            return "different resource selectors"
        if len({path for _, path, _ in combined}) < len(combined):
            return "different resource selectors"
        parents = {path.rpartition("/")[0] for _, path, _ in combined if path.count("/") >= 2}
        if parents and (df >= 3 or len(parents) > 1 or any(
                p.casefold() in ("/user", "/tenant", "/file", "/document", "/share") for p in parents)):
            return "different tenant or document paths"
        if df >= 4 and df * 10 >= population and len(combined) > 1:
            return "prevalent host with divergent resources"
    return "shared host"


def run_cross_channel_correlation(
    db: Session,
    *,
    report_ids: Optional[List[int]] = None,
    dataset_classification: Optional[str] = None,
    min_score: float = 0.18,
    include_threat_intel: bool = False,
    limit_reports: int = 250,
    actor: str = "system",
) -> Dict[str, Any]:
    """Compute explainable pairwise cross-channel correlations and persist candidate relationships."""
    cfg = get_scoring_config(db)
    weights = {
        "exact_entity": cfg["weight_exact_entity"],
        "rarity": cfg["weight_rarity"],
        "semantic": cfg["weight_semantic"],
        "temporal": cfg["weight_temporal"],
        "threat_intel": cfg["weight_threat_intel"],
    }

    # The current workspace is the session's database. Selection filters narrow
    # the pairs to compare, while both rarity counts use the full population.
    population = db.query(Report)
    q = population
    if report_ids:
        q = q.filter(Report.id.in_(report_ids))
    if dataset_classification and dataset_classification in ("public", "synthetic"):
        q = q.filter(Report.dataset_classification == dataset_classification)
    reports = q.order_by(Report.id.desc()).limit(limit_reports).all()
    reports = sorted(reports, key=lambda r: r.id)

    if len(reports) < 2:
        return {"pairs_evaluated": 0, "relationships_saved": 0, "relationships": []}

    # Load entities mapped per report
    rep_ids = [r.id for r in reports]
    links = (
        db.query(ReportEntity, Entity)
        .join(Entity, ReportEntity.entity_id == Entity.id)
        .filter(ReportEntity.report_id.in_(rep_ids))
        .all()
    )

    total_reports_in_db = population.count()
    # Restrict the indicators to those of interest, not the reports counted.
    selected_entities = select(ReportEntity.entity_id).where(ReportEntity.report_id.in_(rep_ids))
    entity_doc_freq = dict(
        population.join(ReportEntity, ReportEntity.report_id == Report.id)
        .filter(ReportEntity.entity_id.in_(selected_entities))
        .with_entities(ReportEntity.entity_id, func.count(Report.id.distinct()))
        .group_by(ReportEntity.entity_id)
        .all()
    )
    report_entities_map: Dict[int, Dict[int, Entity]] = defaultdict(dict)
    report_entity_excerpts: Dict[Tuple[int, int], str] = {}
    reference_sources = {}
    frequent_ids = set()
    resources = defaultdict(set)

    indicator_words = defaultdict(set)
    destinations = defaultdict(set)
    for link, ent in links:
        if ent.entity_type == "upi":
            destinations[link.report_id].add(ent.id)
        if ent.entity_type not in ("person", "location"):
            indicator_words[link.report_id].update(re.findall(r"[^\W\d_]+", link.original_value.casefold()))
        # Exclude dates & amounts from primary infrastructure matching (dates used in temporal module)
        if ent.entity_type == "url":
            resources[link.report_id, _canonical_dedup_key(ent)].add(_resource(ent.normalized_value))
        if ent.entity_type in ("campaign_reference", "upi"):
            key = (link.report_id, ent.id)
            # Prefer an explicit label over an instruction on repeated mentions.
            if key in reference_sources and reference_sources[key]["method"] == "reference_label":
                continue
            reference_sources[key] = dict(original=link.original_value, start=link.start_offset,
                                          end=link.end_offset, method=link.extraction_method)
            df = entity_doc_freq[ent.id]
            # Avoid treating one pair as widespread in a small population.
            if df >= 4 and df * 10 >= total_reports_in_db:
                frequent_ids.add(ent.id)
        if ent.entity_type in ("url", "domain", "phone", "email", "organisation", "campaign_reference", "upi"):
            report_entities_map[link.report_id][ent.id] = ent
            report_entity_excerpts[(link.report_id, ent.id)] = link.supporting_excerpt

    # Precompute semantic similarity matrix across all selected reports
    texts = [r.preprocessed_text or r.original_content for r in reports]
    scripts = [script_features(r.original_content, indicator_words[r.id]) for r in reports]
    context = contexts(texts, [indicator_words[r.id] for r in reports])
    sim_matrix, semantic_version = SEMANTIC_ENGINE.compute_similarity_matrix(texts)

    # Cache threat intelligence statuses for URLs/domains if requested or already cached
    ti_cache: Dict[str, Dict[str, Any]] = {}
    if include_threat_intel:
        for ent_map in report_entities_map.values():
            for ent in ent_map.values():
                if ent.entity_type in ("url", "domain") and ent.normalized_value not in ti_cache:
                    try:
                        ti_cache[ent.normalized_value] = lookup_urlhaus_indicator(
                            db, ent.normalized_value, indicator_type=ent.entity_type
                        )
                    except Exception:
                        pass
    else:
        # Read any existing cached TI lookups without making external calls
        existing_ti = (db.query(ThreatIntelligenceResult).filter_by(source="urlhaus")
                       .order_by(ThreatIntelligenceResult.retrieved_at).all())
        for row in existing_ti:
            ti_cache[row.indicator_value] = {
                "lookup_status": row.lookup_status,
                "threat_level": row.threat_level,
                "source": row.source,
                "retrieved_at": row.retrieved_at,
            }

    existing_pairs = {
        (rel.report_a_id, rel.report_b_id): rel
        for rel in db.query(Relationship).filter(
            Relationship.report_a_id.in_(rep_ids), Relationship.report_b_id.in_(rep_ids)
        )
    }
    saved: List[Relationship] = []
    replacements = defaultdict(list)
    pairs_evaluated = 0

    retrieval_counts = Counter()
    rejection_counts = Counter()
    exclusions = {}
    common_blocked = 0

    def exclude(previous: Optional[Relationship], reason: str) -> None:
        # Keep the last score and evidence as history. Only machine candidates
        # can be retired automatically. Reviewed rows keep the analyst's status.
        rejection_counts[reason.split(' (')[0]] += 1
        if previous is None:
            return
        exclusions[previous.id] = reason
        if previous.status == "candidate":
            previous.status = "suppressed"
            previous.explanation_text = f"Suppressed: {reason}. Previous result: {previous.explanation_text}"

    for i in range(len(reports)):
        rep_a = reports[i]
        ents_a = report_entities_map.get(rep_a.id, {})
        for j in range(i + 1, len(reports)):
            rep_b = reports[j]
            if rep_a.id == rep_b.id:
                continue
            # Ensure canonical ordering a < b
            if rep_a.id > rep_b.id:
                rep_a, rep_b = rep_b, rep_a

            ents_b = report_entities_map.get(rep_b.id, {})
            pairs_evaluated += 1

            existing = existing_pairs.get((rep_a.id, rep_b.id))
            shared_ids = set(ents_a.keys()).intersection(ents_b.keys())
            reference_details = {}
            for eid in list(shared_ids):
                kind = ents_a[eid].entity_type
                if kind not in ("campaign_reference", "upi"):
                    continue
                left = reference_sources[rep_a.id, eid]
                right = reference_sources[rep_b.id, eid]
                if kind == "campaign_reference" and "reference_label" not in (left["method"], right["method"]):
                    shared_ids.remove(eid)
                    continue
                reference_details[eid] = dict(
                    normalized=ents_a[eid].normalized_value, document_frequency=entity_doc_freq[eid],
                    population=total_reports_in_db, frequent=eid in frequent_ids, kind=kind,
                    source_a=left, source_b=right,
                )
            raw_cosine = clamp_unit(float(sim_matrix[i, j]))
            semantic_sim = raw_cosine
            retrieved, contextual_reason, contextual_score, instruction = compare(context[i], context[j])
            different_payees = (bool(destinations[rep_a.id]) and bool(destinations[rep_b.id])
                                 and destinations[rep_a.id].isdisjoint(destinations[rep_b.id]))
            if different_payees:
                contextual_reason, contextual_score = "", 0.
            retrieval = ("shared entity" if shared_ids else "cosine" if raw_cosine >= 0.35
                         else "contextual overlap" if retrieved else "insufficient evidence")

            retrieval_counts[retrieval] += 1
            # Skip weak pairs early if no shared entities and low semantic similarity
            if not shared_ids and semantic_sim < 0.35 and not retrieved:
                exclude(existing, "No eligible shared evidence and insufficient similarity")
                continue
            # Use one semantic signal. A longer account can contain the complete
            # shorter instruction even when raw word overlap is modest.
            if contextual_reason and not shared_ids:
                semantic_sim = max(raw_cosine, clamp_unit(contextual_score))

            # Deduplicate indicators (e.g., url + host domain share canonical key)
            dedup_shared: Dict[str, Tuple[Entity, float]] = {}
            host_reasons = {}
            weak_ids = shared_ids & frequent_ids
            all_matched_entities: List[Entity] = []
            # Host prevalence must come from the domain link, even when a URL
            # was inserted first and is rarer than the corresponding domain.
            for eid in sorted(shared_ids, key=lambda k: (ents_a[k].entity_type == "url", k)):
                ent = ents_a[eid]
                all_matched_entities.append(ent)
                df = entity_doc_freq[eid]
                raw_idf = math.log(1.0 + total_reports_in_db / (1.0 + df)) / math.log(1.0 + total_reports_in_db)
                c_key = _canonical_dedup_key(ent)
                if ent.entity_type in ("domain", "url"):
                    host = c_key.partition("::")[2]
                    if c_key not in host_reasons:
                        host_reasons[c_key] = _host_reason(
                            host, resources.get((rep_a.id, c_key), set()),
                            resources.get((rep_b.id, c_key), set()), df, total_reports_in_db)
                    if host_reasons[c_key] not in ("shared resource", "shared host"):
                        weak_ids.add(eid)
                if ent.is_common_indicator or eid in weak_ids:
                    raw_idf *= 0.15  # Discount common public brands, toll-free numbers & URL shorteners
                if ent.entity_type == "organisation":
                    raw_idf *= 0.65
                if (c_key not in dedup_shared or clamp_unit(raw_idf) > dedup_shared[c_key][1]
                        or (ent.entity_type == "url" and dedup_shared[c_key][0].entity_type == "domain"
                            and clamp_unit(raw_idf) == dedup_shared[c_key][1])):
                    dedup_shared[c_key] = (ent, clamp_unit(raw_idf))

            # Exact entity contribution (with anti-common-indicator guard)
            common_only = False
            if dedup_shared:
                strong_count = sum(1 for ent, _ in dedup_shared.values()
                                   if not ent.is_common_indicator and ent.id not in weak_ids)
                common_only = strong_count == 0
                if common_only:
                    exact_score = clamp_unit(0.16 * min(2, len(dedup_shared)))
                else:
                    exact_score = clamp_unit(min(1.0, 0.45 * strong_count + 0.15 * len(dedup_shared)))
                rarity_score = clamp_unit(max(r for _, r in dedup_shared.values()))
            else:
                exact_score = 0.0
                rarity_score = 0.0

            # Temporal proximity
            temporal = analyze_temporal_proximity(rep_a, rep_b, window_hours=int(cfg["temporal_window_hours"]))
            temporal_score = temporal["score"]

            # Threat intelligence contribution
            ti_hits: List[Dict[str, Any]] = []
            ti_unavailable_count = 0
            for ent in all_matched_entities:
                if ent.entity_type in ("url", "domain"):
                    ti_res = ti_cache.get(ent.normalized_value)
                    if ti_res and ti_res.get("source") == "urlhaus" and ti_res.get("lookup_status") == "confirmed_match":
                        ti_hits.append({"indicator": ent.normalized_value, **ti_res})
                    elif not ti_res or ti_res.get("lookup_status") in ("not_configured", "unavailable"):
                        ti_unavailable_count += 1
            threat_intel_score = 1.0 if ti_hits else 0.0

            overall = compute_weighted_relationship_score(
                exact_entity_score=exact_score,
                rarity_score=rarity_score,
                semantic_score=semantic_sim,
                temporal_score=temporal_score,
                threat_intel_score=threat_intel_score,
                weights=weights,
            )

            # Keep scoring observable even for blocked pairs. Time and the
            # discounted indicators cannot supply independent corroboration.
            weak_only = bool(dedup_shared) and not any(
                ent.entity_type != "organisation" and ent.id not in weak_ids and not ent.is_common_indicator
                for ent, _ in dedup_shared.values()
            )
            diagnostic = False
            script_reason = ""
            if weak_only or not dedup_shared:
                a, b = scripts[i], scripts[j]
                identical = bool(a[0]) and a[0] == b[0]
                if different_payees:
                    exclude(existing, "Conflicting payment destinations without independent support")
                    continue
                if contextual_reason:
                    script_reason = contextual_reason
                elif (weak_only and identical and min(a[1], b[1]) >= 5
                      and not context[i].caution and context[i].anchors):
                    script_reason = "Common indicators corroborated by identical text with five or more distinct content words."
                elif (not weak_only and not a[2].isdisjoint(b[2])
                      and not (context[i].caution or context[j].caution)
                      and len(context[i].anchors & context[j].anchors) >= 2):
                    script_reason = "Shared ordered phrase of seven distinct content words."
                else:
                    common_blocked += int(weak_only)
                    reason = ("Common indicators without independent corroboration" if weak_only
                              else "Insufficient distinctive shared text")
                    if reference_details:
                        reason += " (frequent reference or payment destination requires independent support)"
                    if host_reasons:
                        reason += " (" + ", ".join(host_reasons.values()) + ")"
                    exclude(existing, reason)
                    # Zero-cutoff score inspections retain duplicate scores without
                    # promoting generic duplicates or rewriting reviewed history.
                    if min_score != 0 or not identical or min(a[1], b[1]) < 3:
                        continue
                    if existing is not None:
                        if existing.status == "suppressed":
                            saved.append(existing)
                        continue
                    diagnostic = True
                    script_reason = "Suppressed: " + reason
            if overall < min_score:
                exclude(existing, "Below the requested minimum score")
                continue

            # Counter-evidence & missing evidence
            counter_evidence: List[str] = []
            missing_evidence: List[str] = []

            if different_payees:
                counter_evidence.append("Payment destinations differ despite shared structured evidence.")
            if weak_only:
                counter_evidence.append(
                    "Shared organisations, public indicators or frequent references alone are insufficient to link campaigns."
                )
            if not dedup_shared:
                counter_evidence.append("No shared concrete infrastructure (domain, URL, phone, or email) observed.")
            orgs_a = {e.normalized_value for e in ents_a.values() if e.entity_type == "organisation"}
            orgs_b = {e.normalized_value for e in ents_b.values() if e.entity_type == "organisation"}
            if orgs_a and orgs_b and orgs_a.isdisjoint(orgs_b):
                counter_evidence.append(
                    f"Reports reference different impersonated organisations ({', '.join(sorted(orgs_a))} vs {', '.join(sorted(orgs_b))})."
                )
            if temporal["delta_hours"] is not None and temporal["delta_hours"] > 24 * 60:
                counter_evidence.append(
                    f"Report timestamps are {round(temporal['delta_hours'] / 24.0, 1)} days apart."
                )

            if temporal["source_a"] != "report_metadata" or temporal["source_b"] != "report_metadata":
                missing_evidence.append("Original report metadata timestamp missing on at least one report (upload fallback used).")
            if not ti_hits:
                missing_evidence.append(
                    "External URLhaus threat-intelligence match not confirmed (unavailable or not configured — not treated as clean)."
                )
            if not any(e.entity_type in ("domain", "url", "phone", "email", "upi") for e in all_matched_entities):
                missing_evidence.append("Missing shared technical contact/infrastructure indicator.")

            priority_tier = normalize_priority_tier(
                overall,
                high_thr=cfg["high_priority_threshold"],
                med_thr=cfg["medium_priority_threshold"],
                low_thr=cfg["low_priority_threshold"],
            )
            channels_sorted = sorted([rep_a.channel, rep_b.channel])
            channel_pair = f"{channels_sorted[0]} <-> {channels_sorted[1]}"

            matched_desc = ", ".join(
                f"{ent.entity_type}:{ent.normalized_value}" for ent, _ in dedup_shared.values()
            ) or "none"
            components = weighted_components(
                dict(exact_entity=exact_score, rarity=rarity_score, semantic=semantic_sim,
                     temporal=temporal_score, threat_intel=threat_intel_score), weights)
            contributions = ", ".join(f"{name}={value:.6f}" for name, value in components.items())
            outcome = ("Suppressed by corroboration" if diagnostic else
                       "Eligible through distinctive text" if script_reason else
                       "Eligible through independent structured evidence")
            explanation = (
                f"Heuristic priority score {overall:.4f} ({priority_tier}) for {channel_pair}. "
                f"Shared canonical indicators: {matched_desc}. "
                f"{outcome}. Minimum score {min_score:.4f}. "
                f"Retrieved by {retrieval}. Semantic similarity={semantic_sim:.4f} "
                f"({semantic_version} cosine={raw_cosine:.4f}, context={contextual_score:.4f}). "
                f"Rarity={rarity_score:.4f}. Confirmed URLhaus matches={len(ti_hits)}. "
                f"Normalized contributions {contributions}. "
                f"Temporal proximity={temporal_score:.3f}. "
                f"Requires analyst verification before confirmation."
            )

            if script_reason:
                explanation += " " + script_reason
            for ref in reference_details.values():
                role = "frequent, discounted" if ref["frequent"] else "distinctive contextual match"
                label = "UPI destination" if ref["kind"] == "upi" else "Reference"
                explanation += (f" {label} {ref['normalized']} appears in {ref['document_frequency']}"
                                f" of {total_reports_in_db} reports ({role}).")
            for host_key, reason in host_reasons.items():
                explanation += f" {host_key.partition('::')[2]}: {reason}."
            if existing is None:
                rel = Relationship(
                    report_a_id=rep_a.id,
                    report_b_id=rep_b.id,
                    channel_pair=channel_pair,
                    overall_score=overall,
                    priority_tier=priority_tier,
                    exact_entity_score=exact_score,
                    rarity_score=rarity_score,
                    semantic_score=semantic_sim,
                    temporal_score=temporal_score,
                    threat_intel_score=threat_intel_score,
                    status="suppressed" if diagnostic else "candidate",
                    explanation_text=explanation,
                    missing_evidence_json=json.dumps(missing_evidence),
                    counter_evidence_json=json.dumps(counter_evidence),
                    temporal_details_json=json.dumps(temporal),
                    semantic_model_version=semantic_version,
                )
                db.add(rel)
            else:
                rel = existing
                rel.channel_pair = channel_pair
                rel.overall_score = overall
                rel.priority_tier = priority_tier
                rel.exact_entity_score = exact_score
                rel.rarity_score = rarity_score
                rel.semantic_score = semantic_sim
                rel.temporal_score = temporal_score
                rel.threat_intel_score = threat_intel_score
                # Preserve existing analyst decision if already reviewed; otherwise keep 'candidate'
                if rel.status not in ("confirmed", "rejected", "needs_review"):
                    rel.status = "candidate"
                rel.explanation_text = explanation
                rel.missing_evidence_json = json.dumps(missing_evidence)
                rel.counter_evidence_json = json.dumps(counter_evidence)
                rel.temporal_details_json = json.dumps(temporal)
                rel.semantic_model_version = semantic_version

            # Compare existing evidence in batches before replacing it.
            store = db.add if existing is None else replacements[rel.id].append
            owner = {"relationship_ref": rel} if existing is None else {"relationship_id": rel.id}
            # Allocate the saturated exact total proportionally. Only maximum-IDF
            # indicators share the rarity term, including ties.
            shares = {k: (1 if common_only else .15 if ent.is_common_indicator or ent.id in weak_ids else .6)
                      for k, (ent, _) in dedup_shared.items()}
            share_total = sum(shares.values())
            winners = sum(v == rarity_score for _, v in dedup_shared.values())
            for c_key, (ent, r_weight) in dedup_shared.items():
                exact_part = components["exact_entity"] * shares[c_key] / share_total
                rarity_part = components["rarity"] / winners if r_weight == rarity_score else 0.
                store(
                    RelationshipEvidence(
                        **owner,
                        evidence_type="shared_entity",
                        indicator_value=f"{ent.entity_type}:{ent.normalized_value}",
                        entity_id=ent.id,
                        weight_contribution=exact_part + rarity_part,
                        rarity_weight=r_weight,
                        details_json=json.dumps({
                            "dedup_key": c_key,
                            "document_frequency": entity_doc_freq[ent.id],
                            "population": total_reports_in_db,
                            "exact_contribution": exact_part, "rarity_contribution": rarity_part,
                            "is_common_indicator": ent.is_common_indicator,
                            "independent": ent.id not in weak_ids and not ent.is_common_indicator and ent.entity_type != "organisation",
                            "excerpt_a": report_entity_excerpts.get((rep_a.id, ent.id), ""),
                            "excerpt_b": report_entity_excerpts.get((rep_b.id, ent.id), ""),
                            **reference_details.get(ent.id, {}),
                            **({"host_assessment": host_reasons[c_key]} if c_key in host_reasons else {}),
                        }),
                    )
                )

            store(
                RelationshipEvidence(
                    **owner,
                    evidence_type="semantic",
                    indicator_value=semantic_version,
                    weight_contribution=components["semantic"],
                    rarity_weight=0.0,
                    details_json=json.dumps({"cosine_similarity": raw_cosine, "retrieval": retrieval,
                                             "score_components": components, "weights": weights,
                                             "minimum": min_score, "overall": overall, "priority": priority_tier,
                                             "context_cosine": 0. if instruction else contextual_score,
                                             "instruction_containment": contextual_score if instruction else 0.,
                                             "support": script_reason}),
                )
            )
            store(
                RelationshipEvidence(
                    **owner,
                    evidence_type="temporal",
                    indicator_value=temporal.get("note", ""),
                    weight_contribution=components["temporal"],
                    rarity_weight=0.0,
                    details_json=json.dumps(temporal),
                )
            )
            for hit in ti_hits:
                store(
                    RelationshipEvidence(
                        **owner,
                        evidence_type="threat_intel",
                        indicator_value=hit["indicator"],
                        weight_contribution=components["threat_intel"] / len(ti_hits),
                        rarity_weight=1.0,
                        details_json=json.dumps(hit, default=str),
                    )
                )

            saved.append(rel)

    prior_evidence = _refresh_evidence(db, replacements)
    db.flush()
    # Sessions retain loaded collections across commits. Bulk replacement
    # bypasses those collections, so invalidate them without triggering reads.
    for rel in saved:
        if rel.id in replacements:
            db.expire(rel, ["evidence_items"])
    saved_ids = [rel.id for rel in saved]

    record_audit_log(
        db,
        action="correlation_run",
        target_type="relationship_batch",
        target_id=f"batch_{uuid.uuid4().hex[:8]}",
        actor=actor,
        details={"pairs_evaluated": pairs_evaluated, "relationships_saved": len(saved_ids),
                 "retrieval": dict(retrieval_counts), "rejections": dict(rejection_counts),
                 "common_blocked": common_blocked, "excluded_existing": exclusions,
                 "prior_evidence": prior_evidence},
    )
    db.commit()
    return {
        "pairs_evaluated": pairs_evaluated,
        "relationships_saved": len(saved_ids),
        "relationship_ids": saved_ids,
    }


def record_analyst_decision(
    db: Session,
    relationship_id: int,
    *,
    decision: str,
    analyst: User,
    reason: str,
    notes: str = "",
) -> Relationship:
    rel = db.query(Relationship).filter(Relationship.id == relationship_id).first()
    if rel is None:
        from ..core.exceptions import ResourceNotFoundError
        raise ResourceNotFoundError(f"Relationship {relationship_id} not found")

    prev = rel.status
    rel.status = decision
    rel.updated_at = datetime.now(timezone.utc)

    analyst_name = analyst.full_name.strip() or analyst.email
    dec_row = AnalystDecision(
        relationship_id=rel.id,
        analyst_name=analyst_name,
        decision=decision,
        previous_decision=prev,
        reason=reason,
        notes=notes,
    )
    db.add(dec_row)

    db.add(
        TimelineEvent(
            report_id=rel.report_a_id,
            event_type="analyst_decision",
            date_source="analyst_decision",
            event_timestamp=datetime.now(timezone.utc),
            title=f"Analyst marked pair #{rel.id} as '{decision}' (was '{prev}')",
            details=f"Analyst={analyst_name} (user #{analyst.id}). Reason: {reason}",
        )
    )
    record_audit_log(
        db,
        action="analyst_decision_recorded",
        target_type="relationship",
        target_id=rel.id,
        actor=analyst.email,
        details={"analyst_id": analyst.id, "previous_decision": prev, "decision": decision, "reason": reason},
    )
    db.commit()
    db.refresh(rel)
    return rel
