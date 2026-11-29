"""Experimental Evaluation Service: Classifier, Entity Extraction, Ablation Study & Clustering."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Set, Tuple

import networkx as nx
from sklearn.metrics import adjusted_rand_score, average_precision_score, f1_score, precision_score, recall_score
from sqlalchemy.orm import Session

from ..ml.evaluate import get_latest_model_metrics
from ..models import SystemSetting
from .audit_service import record_audit_log
from .dataset_service import SYNTHETIC_CROSS_CHANNEL_CORPUS
from .entity_extractor import extract_entities_from_text
from .entity_normalizer import parse_timestamp_safe
from .semantic_similarity import SEMANTIC_ENGINE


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

    # Document frequencies over scam corpus
    doc_freq: Dict[Tuple[str, str], int] = defaultdict(int)
    item_entities: List[Set[Tuple[str, str, bool]]] = []
    for it in scam_items:
        ents = extract_entities_from_text(it["text"])
        uniq = {
            (e["entity_type"], e["normalized_value"], bool(e["is_common_indicator"]))
            for e in ents
            if e["entity_type"] in ("url", "domain", "phone", "email", "organisation")
        }
        item_entities.append(uniq)
        for et, val, _ in uniq:
            doc_freq[(et, val)] += 1

    y_true: List[int] = []
    scores_a: List[float] = []  # A: Exact shared-entity matching
    scores_b: List[float] = []  # B: Shared entities + semantic similarity
    scores_c: List[float] = []  # C: Shared entities + rarity + semantic + temporal + TI signal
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

            # Method C: Rarity-weighted shared entities + semantic + temporal + simulated TI boost for suspicious rare infra
            strong_shared = [s for s in shared if not s[2]]
            if strong_shared:
                idf_vals = [
                    math.log(1.0 + n / (1.0 + doc_freq[(s[0], s[1])])) / math.log(1.0 + n)
                    for s in strong_shared
                ]
                rarity = max(idf_vals)
                exact_c = min(1.0, 0.55 + 0.15 * len(strong_shared))
            elif shared:
                rarity = 0.08
                exact_c = 0.15
            else:
                rarity = 0.0
                exact_c = 0.0

            ts_i = parse_timestamp_safe(scam_items[i]["timestamp"])
            ts_j = parse_timestamp_safe(scam_items[j]["timestamp"])
            temp_c = 0.0
            if ts_i and ts_j:
                dh = abs((ts_i - ts_j).total_seconds()) / 3600.0
                if dh <= 72:
                    temp_c = 1.0 - (dh / 72.0) * 0.6

            ti_c = 1.0 if any(s[0] in ("domain", "url") and not s[2] for s in shared) else 0.0
            sc = min(1.0, 0.36 * exact_c + 0.22 * rarity + 0.22 * sem + 0.12 * temp_c + 0.08 * ti_c)
            scores_c.append(round(sc, 4))

            pair_labels_meta.append({
                "i": i,
                "j": j,
                "y_true": same_camp,
                "is_hard_negative": scam_items[i]["campaign"].startswith("hard_neg") and scam_items[j]["campaign"].startswith("hard_neg"),
                "score_c": round(sc, 4),
            })

    def eval_method(name: str, scores: List[float], threshold: float = 0.45) -> Dict[str, Any]:
        preds = [1 if s >= threshold else 0 for s in scores]
        pr_auc = float(average_precision_score(y_true, scores)) if sum(y_true) > 0 else 0.0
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
            "pr_auc": round(pr_auc, 4),
            "hard_negative_fpr": round(hn_fp / hn_total, 4),
        }

    ablation = [
        eval_method("A: Exact Shared-Entity Matching", scores_a, threshold=0.45),
        eval_method("B: Shared Entities + Semantic Similarity", scores_b, threshold=0.45),
        eval_method("C: Rarity-Weighted Entities + Semantic + Temporal + TI", scores_c, threshold=0.42),
    ]

    # 3. Clustering Quality (Adjusted Rand Index + Pairwise F1 on Method C graph)
    G = nx.Graph()
    for idx in range(n):
        G.add_node(idx)
    for m in pair_labels_meta:
        if m["score_c"] >= 0.42:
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
        "semantic_model_version": sem_ver,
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
