"""Classifier evaluation retrieval helpers."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from ..models import ModelVersion


def get_latest_model_metrics(db: Session) -> Dict[str, Any]:
    latest = db.query(ModelVersion).order_by(ModelVersion.trained_at.desc()).first()
    if latest is None:
        return {"available": False, "message": "No trained classifier model found."}
    return {
        "available": True,
        "version_tag": latest.version_tag,
        "algorithm": latest.algorithm,
        "dataset_scope": latest.dataset_scope,
        "train_size": latest.train_size,
        "test_size": latest.test_size,
        "accuracy": latest.accuracy,
        "precision": latest.precision,
        "recall": latest.recall,
        "f1_score": latest.f1_score,
        "false_positive_rate": latest.false_positive_rate,
        "metrics": json.loads(latest.metrics_json or "{}"),
        "trained_at": latest.trained_at,
    }


def list_model_versions(db: Session) -> List[Dict[str, Any]]:
    rows = db.query(ModelVersion).order_by(ModelVersion.trained_at.desc()).all()
    return [
        {
            "version_tag": r.version_tag,
            "algorithm": r.algorithm,
            "dataset_scope": r.dataset_scope,
            "accuracy": r.accuracy,
            "precision": r.precision,
            "recall": r.recall,
            "f1_score": r.f1_score,
            "false_positive_rate": r.false_positive_rate,
            "trained_at": r.trained_at,
        }
        for r in rows
    ]
