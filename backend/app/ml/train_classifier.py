"""TF-IDF + Logistic Regression classifier training pipeline (labelled data only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sqlalchemy.orm import Session

from ..config import get_settings
from ..core.exceptions import ValidationFailedError
from ..models import ModelVersion
from ..services.text_preprocessor import preprocess_for_ml


def validate_labelled_samples(samples: List[Tuple[str, str]]) -> Tuple[List[str], List[int]]:
    """Validate that every training record has explicit 'suspicious' or 'non_suspicious' label."""
    texts: List[str] = []
    labels: List[int] = []
    for raw_text, label in samples:
        norm_label = (label or "").strip().lower()
        if norm_label not in ("suspicious", "non_suspicious"):
            continue
        cleaned = preprocess_for_ml(raw_text)
        if len(cleaned) < 3:
            continue
        texts.append(cleaned)
        labels.append(1 if norm_label == "suspicious" else 0)

    if len(texts) < 20 or len(set(labels)) < 2:
        raise ValidationFailedError(
            "Need at least 20 explicitly labelled records across both 'suspicious' and 'non_suspicious' classes."
        )
    return texts, labels


def train_and_save_classifier(
    db: Session,
    labelled_samples: List[Tuple[str, str]],
    dataset_scope: str = "labelled_corpus",
    test_size: float = 0.25,
    random_state: int = 42,
) -> Dict[str, Any]:
    """Train TF-IDF + LogisticRegression classifier, evaluate on holdout split, and persist."""
    texts, y = validate_labelled_samples(labelled_samples)
    X_train, X_test, y_train, y_test = train_test_split(
        texts, y, test_size=test_size, random_state=random_state, stratify=y
    )

    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        max_features=8000,
        min_df=2,
        sublinear_tf=True,
        stop_words="english",
    )
    X_train_vec = vectorizer.fit_transform(X_train)
    X_test_vec = vectorizer.transform(X_test)

    clf = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=random_state)
    clf.fit(X_train_vec, y_train)

    y_pred = clf.predict(X_test_vec)
    cm = confusion_matrix(y_test, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
    fpr = round(fp / max(1, fp + tn), 4)

    metrics = {
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "false_positive_rate": fpr,
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "train_size": len(X_train),
        "test_size": len(X_test),
    }

    settings = get_settings()
    version_tag = f"tfidf-logreg-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    artifact_path = Path(settings.model_dir) / "scam_classifier_latest.joblib"
    joblib.dump(
        {
            "version_tag": version_tag,
            "vectorizer": vectorizer,
            "classifier": clf,
            "metrics": metrics,
            "trained_at": datetime.now(timezone.utc).isoformat(),
        },
        artifact_path,
    )

    mv = ModelVersion(
        version_tag=version_tag,
        algorithm="TF-IDF + LogisticRegression",
        dataset_scope=dataset_scope,
        train_size=len(X_train),
        test_size=len(X_test),
        accuracy=metrics["accuracy"],
        precision=metrics["precision"],
        recall=metrics["recall"],
        f1_score=metrics["f1_score"],
        false_positive_rate=metrics["false_positive_rate"],
        metrics_json=json.dumps(metrics),
        artifact_path=str(artifact_path),
    )
    db.add(mv)
    db.commit()

    return {
        "version_tag": version_tag,
        "algorithm": "TF-IDF + LogisticRegression",
        "dataset_scope": dataset_scope,
        "artifact_path": str(artifact_path),
        **metrics,
    }
