"""Experimental Evaluation Service: Classifier, Entity Extraction, Ablation Study & Clustering."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Set, Tuple

import networkx as nx
from sklearn.metrics import adjusted_rand_score, average_precision_score, confusion_matrix, f1_score, precision_score, recall_score
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from ..database import Base

from ..ml.evaluate import get_latest_model_metrics
from ..models import Relationship, SystemSetting
from .correlation_engine import get_scoring_config, run_cross_channel_correlation
from .file_processor import ingest_report_record
from .audit_service import record_audit_log
from .dataset_service import SYNTHETIC_CROSS_CHANNEL_CORPUS
from .entity_extractor import extract_entities_from_text
from .entity_normalizer import parse_timestamp_safe
from .semantic_similarity import SEMANTIC_ENGINE


def _production_links(items, config):
    """Use an independent workspace and pass only operational inputs to ingestion."""
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as workspace:
            workspace.add(SystemSetting(key="scoring_config", value_json=json.dumps(config)))
            ids = {}
            for i, item in enumerate(items):
                report = ingest_report_record(
                    workspace, original_content=item["text"], channel=item["channel"],
                    report_timestamp=parse_timestamp_safe(item["timestamp"]),
                    filename="benchmark.txt", source_type="synthetic_dataset",
                    dataset_classification="synthetic")
                ids[report.id] = i
            workspace.commit()
            result = run_cross_channel_correlation(workspace, limit_reports=len(items))
            if result["pairs_evaluated"] != len(items)*(len(items)-1)//2:
                raise RuntimeError("Incomplete operational benchmark")
            links = {(ids[r.report_a_id], ids[r.report_b_id])
                     for r in workspace.query(Relationship).filter_by(status="candidate")}
            return links, SEMANTIC_ENGINE.model_version
    finally:
        engine.dispose()


def run_benchmark_evaluation(db: Session) -> Dict[str, Any]:
    """Evaluate classification, entity extraction, pairwise ablation (A/B/C), and clustering on synthetic benchmark."""
    # 1. Entity Extraction Evaluation (Precision / Recall / F1 by entity type)
    tp_by_type: Dict[str, int] = defaultdict(int)
    fp_by_type: Dict[str, int] = defaultdict(int)
    fn_by_type: Dict[str, int] = defaultdict(int)

    for item in SYNTHETIC_CROSS_CHANNEL_CORPUS:
        gold_set: Set[Tuple[str, str]] = {(et, val) for et, val in item["gold_entities"]}
        extracted = extract_entities_from_text(item["text"])
        pred_set: Set[Tuple[str, str]] = {(e["entity_type"], e["normalized_value"]) for e in extracted}

        for pair in pred_set:
            et = pair[0]
            if pair in gold_set:
                tp_by_type[et] += 1
            else:
                fp_by_type[et] += 1
        for pair in gold_set:
            et = pair[0]
            if pair not in pred_set:
                fn_by_type[et] += 1

    all_types = sorted(set(tp_by_type) | set(fp_by_type) | set(fn_by_type))
    entity_metrics: List[Dict[str, Any]] = []
    for et in all_types:
        tp = tp_by_type[et]
        fp = fp_by_type[et]
        fn = fn_by_type[et]
        prec = tp / max(1, tp + fp)
        rec = tp / max(1, tp + fn)
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        entity_metrics.append({
            "entity_type": et,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1_score": round(f1, 4),
        })

    # 2. Pairwise Relationship Detection Ablation Study (Positive vs Hard-Negative pairs)
    scam_items = [it for it in SYNTHETIC_CROSS_CHANNEL_CORPUS if it["label"] == "suspicious"]
    texts = [it["text"] for it in scam_items]
    sim_mat, sem_ver = SEMANTIC_ENGINE.compute_similarity_matrix(texts)

    config = get_scoring_config(db)
    active, operational_version = _production_links(scam_items, config)
    item_entities: List[Set[Tuple[str, str, bool]]] = []
    for it in scam_items:
        ents = extract_entities_from_text(it["text"])
        uniq = {
            (e["entity_type"], e["normalized_value"], bool(e["is_common_indicator"]))
            for e in ents
            if e["entity_type"] in ("url", "domain", "phone", "email", "organisation")
        }
        item_entities.append(uniq)


    y_true: List[int] = []
    scores_a: List[float] = []  # A: Exact shared-entity matching
    scores_b: List[float] = []  # B: Shared entities + semantic similarity
    scores_c: List[float] = []  # C: persisted production decisions
    pair_labels_meta: List[Dict[str, Any]] = []

    n = len(scam_items)
    for i in range(n):
        for j in range(i + 1, n):
            same_camp = int(
                scam_items[i]["campaign"] == scam_items[j]["campaign"]
                and not scam_items[i]["campaign"].startswith("hard_neg")
            )
            y_true.append(same_camp)

            ents_i = item_entities[i]
            ents_j = item_entities[j]
            shared = ents_i.intersection(ents_j)

            # Method A: Naive exact entity match count (no rarity filtering)
            sa = min(1.0, len(shared) * 0.5) if shared else 0.0
            scores_a.append(round(sa, 4))

            # Method B: Exact match + semantic similarity
            sem = float(sim_mat[i, j])
            sb = min(1.0, 0.55 * sa + 0.45 * sem)
            scores_b.append(round(sb, 4))

            sc = int((i, j) in active)
            scores_c.append(sc)

            pair_labels_meta.append({
                "i": i,
                "j": j,
                "y_true": same_camp,
                "is_hard_negative": scam_items[i]["campaign"].startswith("hard_neg") and scam_items[j]["campaign"].startswith("hard_neg"),
                "score_c": round(sc, 4),
            })

    def eval_method(name: str, scores: List[float], threshold: float | None = 0.45) -> Dict[str, Any]:
        preds = [int(s >= threshold) for s in scores] if threshold is not None else scores
        pr_auc = round(float(average_precision_score(y_true, scores)), 4) if threshold is not None else None
        tn, fp, fn, tp = confusion_matrix(y_true, preds, labels=[0, 1]).ravel().tolist()
        hn_fp = sum(
            1
            for idx, m in enumerate(pair_labels_meta)
            if m["is_hard_negative"] and preds[idx] == 1
        )
        hn_total = max(1, sum(1 for m in pair_labels_meta if m["is_hard_negative"]))
        return {
            "method": name,
            "threshold": threshold,
            "precision": round(float(precision_score(y_true, preds, zero_division=0)), 4),
            "recall": round(float(recall_score(y_true, preds, zero_division=0)), 4),
            "f1_score": round(float(f1_score(y_true, preds, zero_division=0)), 4),
            "pr_auc": pr_auc,
            "confusion_matrix": dict(tp=tp, tn=tn, fp=fp, fn=fn),
            "hard_negative_fpr": round(hn_fp / hn_total, 4),
        }

    ablation = [
        eval_method("A: Exact Shared-Entity Matching", scores_a, threshold=0.45),
        eval_method("B: Shared Entities + Semantic Similarity", scores_b, threshold=0.45),
        eval_method("C: Operational correlation", scores_c, threshold=None),
    ]

    # 3. Connected components of direct operational predictions.
    G = nx.Graph()
    for idx in range(n):
        G.add_node(idx)
    for m in pair_labels_meta:
        if m["score_c"]:
            G.add_edge(m["i"], m["j"])
    pred_cluster_labels = [0] * n
    for cid, comp in enumerate(nx.connected_components(G)):
        for node_idx in comp:
            pred_cluster_labels[node_idx] = cid
    true_cluster_labels = [scam_items[idx]["campaign"] for idx in range(n)]
    ari = round(float(adjusted_rand_score(true_cluster_labels, pred_cluster_labels)), 4)

    # 4. Latest ML Classifier Metrics
    classifier_metrics = get_latest_model_metrics(db)

    result = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "benchmark_scope": "Synthetic Cross-Channel Benchmark (Positive Pairs + Hard Negatives)",
        "semantic_model_version": operational_version,
        "comparison_model_version": sem_ver,
        "scoring_config": config,
        "operational_predictions": sum(scores_c),
        "total_scam_reports": n,
        "total_pairs": len(y_true),
        "positive_pairs": sum(y_true),
        "hard_negative_pairs": sum(1 for m in pair_labels_meta if m["is_hard_negative"]),
        "classifier_evaluation": classifier_metrics,
        "entity_extraction_evaluation": entity_metrics,
        "relationship_ablation": ablation,
        "clustering_evaluation": {
            "adjusted_rand_index": ari,
            "predicted_clusters": len(set(pred_cluster_labels)),
            "true_campaigns": len(set(true_cluster_labels)),
        },
    }

    row = db.query(SystemSetting).filter(SystemSetting.key == "latest_evaluation").first()
    if row is None:
        db.add(SystemSetting(key="latest_evaluation", value_json=json.dumps(result, default=str)))
    else:
        row.value_json = json.dumps(result, default=str)
    record_audit_log(db, action="evaluation_run", target_type="evaluation", target_id="latest", actor="system", details={"ari": ari})
    db.commit()
    return result


def get_latest_evaluation_results(db: Session) -> Dict[str, Any]:
    row = db.query(SystemSetting).filter(SystemSetting.key == "latest_evaluation").first()
    if row is None:
        return {"available": False, "message": "No evaluation run recorded yet. Click 'Run Benchmark Evaluation' to compute real metrics."}
    data = json.loads(row.value_json)
    data["available"] = True
    return data
