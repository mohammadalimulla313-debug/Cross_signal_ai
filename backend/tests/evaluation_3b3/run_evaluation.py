"""Run explicitly with pytest. No access to membership or truth in this phase."""
from collections import Counter, defaultdict
import csv
import ctypes
from datetime import datetime, timezone
from inspect import signature
from itertools import combinations
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter

from sqlalchemy import event
import sklearn

from backend.app.models import Entity, ReportEntity, Report, Relationship, ThreatIntelligenceResult
from backend.app.services import correlation_engine as engine, file_processor, entity_extractor

ROOT = Path(__file__).resolve().parent
OUT = ROOT / ("results_3b4a" if os.getenv("CROSSSIGNAL_EVAL_3B4A") == "1" else "results")
if os.getenv("CROSSSIGNAL_EVAL_BATCH1") == "1":
    OUT = ROOT / "results_batch1"


def peak_bytes():
    if sys.platform != "win32":
        return None
    from ctypes import wintypes as wt

    class Counters(ctypes.Structure):
        _fields_ = [("size", wt.DWORD), ("faults", wt.DWORD), ("peak", ctypes.c_size_t),
                    ("rest", ctypes.c_size_t * 7)]

    data = Counters()
    data.size = ctypes.sizeof(data)
    ok = ctypes.windll.psapi.GetProcessMemoryInfo(
        wt.HANDLE(-1), ctypes.byref(data), data.size)
    return data.peak if ok else None


def test_predict(test_client):
    with (ROOT / "reports.csv").open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 120
    predict(test_client, rows, OUT)


def predict(test_client, rows, output, *, infer_groups=False, real_provider=None):
    start = perf_counter()
    repo = ROOT.parents[2]
    commit = subprocess.check_output(
        ["git", "-c", "safe.directory=" + repo.as_posix(), "rev-parse", "HEAD"],
        cwd=repo, text=True).strip()
    _, sessions = test_client
    mapping, timestamps, channels = {}, {}, {}
    counts = Counter()
    scores, exclusions = {}, {}
    extraction = []
    score_code = engine.compute_weighted_relationship_score.__code__
    extract_code = file_processor.extract_entities_from_text.__code__
    run = engine.run_cross_channel_correlation
    reject_code, = [c for c in run.__code__.co_consts if getattr(c, "co_name", "") == "exclude"]

    def observe(frame, action, value):
        # Read real return values and caller state, never substitute model outputs.
        code = frame.f_code
        if code is extract_code:
            if action == "call":
                extraction.append(perf_counter())
            elif action == "return":
                extraction[-1] = perf_counter() - extraction[-1]
        elif action == "return" and (code is reject_code or code is score_code):
            caller = frame.f_back.f_locals
            pair = caller["rep_a"].id, caller["rep_b"].id
            if code is reject_code:
                exclusions[pair] = (frame.f_locals["reason"], caller["semantic_sim"])
            else:
                scores[pair] = {k: v for k, v in frame.f_locals.items() if k.endswith("_score")}
                scores[pair]["final"] = value

    def count(conn, cursor, sql, *args):
        if sql.lstrip().upper().startswith("SELECT"):
            counts[phase] += 1

    with sessions() as db:
        assert db.query(Report).count() == db.query(ThreatIntelligenceResult).count() == 0
        config = engine.get_scoring_config(db)
        for key in ("min_score", "limit_reports", "include_threat_intel"):
            config[key] = signature(run).parameters[key].default
        assert config["limit_reports"] >= len(rows) and not config["include_threat_intel"]
        bind = db.get_bind()
        event.listen(bind, "before_cursor_execute", count)
        phase = "ingestion"
        old = sys.getprofile()
        try:
            t0 = perf_counter()
            sys.setprofile(observe)
            for r in rows:
                stamp = datetime.fromisoformat(r["report_timestamp"]).astimezone(timezone.utc)
                report = file_processor.ingest_report_record(
                    db, original_content=r["original_content"], channel=r["channel"],
                    report_timestamp=stamp, filename="report.txt", source_type="synthetic_dataset",
                    dataset_classification="synthetic")
                mapping[report.id] = r["report_id"]
                timestamps[report.id] = stamp
                channels[report.id] = r["channel"]
            db.commit()
            sys.setprofile(old)
            ingestion = perf_counter() - t0
            phase = "verification_export"
            db.expire_all()
            loaded = db.query(Report).all()
            assert len(loaded) == len(mapping) == len(set(mapping.values())) == len(extraction) == len(rows)
            for r in loaded:
                assert r.report_timestamp.replace(tzinfo=timezone.utc) == timestamps[r.id]
                assert not r.ground_truth_label and not r.campaign_tag
            # Use a clean identity map as a fresh production request would.
            db.expunge_all()
            phase = "correlation"
            t0 = perf_counter()
            sys.setprofile(observe)
            result = run(db)
            sys.setprofile(old)
            elapsed = perf_counter() - t0
            phase = "verification_export"
            assert result["pairs_evaluated"] == len(rows)*(len(rows)-1)//2
            assert not db.query(ThreatIntelligenceResult).count()
            saved = {(r.report_a_id, r.report_b_id): r for r in db.query(Relationship)}
            assert set(result["relationship_ids"]) == {r.id for r in saved.values()}
            assert len(saved) == db.query(Relationship).count()
            if real_provider:
                from backend.app.models import RelationshipEvidence
                from math import fsum
                parts_by_id = defaultdict(list)
                for rid, part in db.query(RelationshipEvidence.relationship_id,
                                          RelationshipEvidence.weight_contribution):
                    parts_by_id[rid].append(part)
                for rel in saved.values():
                    assert rel.semantic_model_version == engine.SEMANTIC_ENGINE.model_version
                    assert abs(fsum(parts_by_id[rel.id]) - rel.overall_score) <= 0.000050001
            entities = defaultdict(set)
            for rid, kind, value in db.query(ReportEntity.report_id, Entity.entity_type,
                                             Entity.normalized_value).join(Entity, ReportEntity.entity_id == Entity.id):
                entities[rid].add(kind + ":" + value)
            if infer_groups:
                from backend.app.services.campaign_dna import analyze_campaign_dna
                phase = "campaign"
                t0 = perf_counter()
                campaigns = analyze_campaign_dna(db)
                campaign_time = perf_counter() - t0
                groups = [[mapping[rid] for rid in c["report_ids"]] for c in campaigns["items"]]
        finally:
            sys.setprofile(old)
            event.remove(bind, "before_cursor_execute", count)
    assert set(saved).isdisjoint(exclusions)
    assert set(saved) | set(exclusions) == set(combinations(sorted(mapping), 2))
    if real_provider is None:
        assert engine.SEMANTIC_ENGINE.model_version.startswith("tfidf")
        assert entity_extractor._SPACY_NLP is None
    else:
        assert engine.SEMANTIC_ENGINE.provider == real_provider
        assert engine.SEMANTIC_ENGINE.fallback_reason is None
        assert entity_extractor._SPACY_NLP is not None
    predictions = []
    for pair in combinations(sorted(mapping), 2):
        a, b = pair
        x, y = sorted((mapping[a], mapping[b]))
        rel = saved.get(pair)
        parts = scores.get(pair, {}).copy()
        if rel:
            assert rel.status in ("candidate", "suppressed", "rejected")
            assert parts["final"] == rel.overall_score
            stage, reason = rel.status, rel.explanation_text
        else:
            reason, sim = exclusions[pair]
            if parts:
                stage = "minimum" if reason.startswith("Below") else "corroboration"
            else:
                assert reason.startswith("No eligible")
                stage = "prefilter"
                parts["semantic_score"] = sim
        predictions.append(dict(report_a_id=x, report_b_id=y,
                                channels="+".join(sorted((channels[a], channels[b]))),
                                predicted=int(stage == "candidate"), stage=stage,
                                shared_entities=";".join(sorted(entities[a] & entities[b])),
                                reason=reason, **parts))
    output.mkdir(parents=True, exist_ok=True)
    fields = "report_a_id report_b_id channels predicted stage shared_entities exact_entity_score rarity_score semantic_score temporal_score threat_intel_score final reason"
    with (output / "predictions.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields.split(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(predictions, key=lambda p: (p["report_a_id"], p["report_b_id"])))
    meta = dict(commit=commit, config=config, python=platform.python_version(), sklearn=sklearn.__version__,
                semantic=engine.SEMANTIC_ENGINE.model_version, extraction="regex and lexicon, no spaCy",
                reports=len(mapping), evaluated=result["pairs_evaluated"], selects=dict(counts),
                ingestion_s=ingestion, extraction_s=sum(extraction), correlation_s=elapsed,
                prediction_phase_s=perf_counter()-start, pytest_peak_working_set_bytes=peak_bytes())
    if real_provider:
        meta.update(extraction="regex, lexicon and spaCy English NER", provider=real_provider,
                    contributions_verified=len(saved))
    if infer_groups:
        meta["campaign_s"] = campaign_time
        (output / "inferred_groups.json").write_text(json.dumps(groups, indent=2), encoding="utf8")
    if infer_groups or output.name in ("results_3b4a", "results_batch1"):
        from backend.app.config import get_settings
        meta["default_phone_region"] = get_settings().default_phone_region
        meta["phone_reports"] = sum(any(x.startswith("phone:") for x in values)
                                    for values in entities.values())
    (output / "run.json").write_text(json.dumps(meta, indent=2), encoding="utf8")
    print(meta)
