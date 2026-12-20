"""TF-IDF + Logistic Regression classifier training pipeline (labelled data only)."""

from __future__ import annotations

import hashlib
import json
import platform
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sqlalchemy.orm import Session

from .model_loader import publish_model, make_vectorizer
from ..config import get_settings
from ..core.exceptions import ValidationFailedError
from ..models import ModelVersion
from ..services.text_preprocessor import preprocess_for_ml


def validate_labelled_samples(samples: List[Tuple[str, str]]) -> Tuple[List[str], List[int]]:
    """Validate that every training record has explicit 'suspicious' or 'non_suspicious' label."""
    texts: List[str] = []
    labels: List[int] = []
    seen = {}
    tokenize = make_vectorizer().build_analyzer()
    for raw_text, label in samples:
        norm_label = (label or "").strip().lower()
        if norm_label not in ("suspicious", "non_suspicious"):
            continue
        cleaned = unicodedata.normalize('NFKC', preprocess_for_ml(raw_text)).casefold()
        if len(cleaned) < 3:
            continue
        # Ignore punctuation, whitespace and stop-word differences that the model cannot see.
        key = tuple(tokenize(cleaned))
        if not key:
            continue
        if key in seen:
            if seen[key] != norm_label:
                raise ValidationFailedError("Conflicting labels for equivalent training messages.")
            continue
        seen[key] = norm_label
        texts.append(cleaned)
        labels.append(1 if norm_label == "suspicious" else 0)

    if len(texts) < 20 or min(labels.count(0), labels.count(1)) < 2:
        raise ValidationFailedError(
            "Need at least 20 distinct labelled records with at least two examples per class across both 'suspicious' and 'non_suspicious' classes."
        )
    return texts, labels


def _split(texts, labels, fraction, seed):
    """Keep variable numeric IDs and contact substitutions within a single partition."""
    if not 0 < fraction < 1:
        raise ValidationFailedError("Test fraction must be between zero and one.")
    analyzer = make_vectorizer().build_analyzer()
    mask = re.compile(r"https?://\S+|\S+@\S+|\b\w*\d\w*\b")
    templates = [" ".join(analyzer(mask.sub(" variable ", t))) for t in texts]
    try:
        if len(set(templates)) == len(texts):
            return train_test_split(texts, labels, test_size=fraction, random_state=seed, stratify=labels)
        # Choose a split using only class support and size, never model performance.
        splitter = GroupShuffleSplit(n_splits=32, test_size=fraction, random_state=seed)
        target = np.mean(labels)
        best = None
        for train, test in splitter.split(texts, labels, templates):
            a, b = [labels[i] for i in train], [labels[i] for i in test]
            if min(len(set(a)), len(set(b))) < 2:
                continue
            loss = abs(np.mean(b)-target) + abs(len(test)/len(labels)-fraction)
            if best is None or loss < best[0]:
                best = loss, train, test, a, b
        if best is not None:
            _, train, test, a, b = best
            return [texts[i] for i in train], [texts[i] for i in test], a, b
    except ValueError as exc:
        raise ValidationFailedError("Insufficient groups for a stratified holdout.") from exc
    raise ValidationFailedError("Need more independent message templates in each class.")


def train_and_save_classifier(
    db: Session,
    labelled_samples: List[Tuple[str, str]],
    dataset_scope: str = "labelled_corpus",
    test_size: float = 0.25,
    random_state: int = 42,
) -> Dict[str, Any]:
    """Train TF-IDF + LogisticRegression classifier, evaluate on holdout split, and persist."""
    texts, y = validate_labelled_samples(labelled_samples)
    X_train, X_test, y_train, y_test = _split(texts, y, test_size, random_state)
    if len(set(y_train)) != 2 or len(set(y_test)) != 2:
        raise ValidationFailedError("Both classes must be represented in both partitions.")
    vectorizer = make_vectorizer()
    try:
        X_train_vec = vectorizer.fit_transform(X_train)
    except ValueError as exc:
        raise ValidationFailedError("Insufficient repeated features for TF-IDF.") from exc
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

    metrics["per_class"] = classification_report(
        y_test, y_pred, labels=[0, 1], target_names=["non_suspicious", "suspicious"],
        output_dict=True, zero_division=0)
    def fingerprint(x, labels):
        return hashlib.sha256(json.dumps(list(zip(x, labels))).encode()).hexdigest()

    metrics["training"] = dict(
        seed=random_state, test_fraction=test_size, split_policy="template-disjoint-v1", class_weight=clf.class_weight,
        input_count=len(labelled_samples), unique_count=len(texts), dataset_scope=dataset_scope,
        class_counts=[y.count(i) for i in (0, 1)], python=platform.python_version(),
        sklearn=sklearn.__version__, numpy=np.__version__, preprocessing="nfkc-casefold-v1",
        dataset_sha256=fingerprint(texts, y), train_sha256=fingerprint(X_train, y_train),
        test_sha256=fingerprint(X_test, y_test), max_iter=clf.max_iter, solver=clf.solver,
        ngram_range=list(vectorizer.ngram_range), min_df=vectorizer.min_df,
        max_features=vectorizer.max_features, stop_words=vectorizer.stop_words,
        sublinear_tf=vectorizer.sublinear_tf)
    version_tag = "tfidf-logreg-" + uuid.uuid4().hex
    directory = Path(get_settings().model_dir)
    directory.mkdir(parents=True, exist_ok=True)
    artifact_path = directory / (version_tag + ".json")
    data = json.dumps(dict(
        format=1, version_tag=version_tag, trained_at=datetime.now(timezone.utc).isoformat(),
        vocabulary=vectorizer.get_feature_names_out().tolist(), idf=vectorizer.idf_.tolist(),
        coef=clf.coef_.tolist(), intercept=clf.intercept_.tolist(), metrics=metrics,
    ), allow_nan=False).encode()
    with artifact_path.open("xb") as stream:
        stream.write(data)
    digest = hashlib.sha256(data).hexdigest()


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
        metrics_json=json.dumps(dict(metrics, artifact_sha256=digest)),
        artifact_path=str(artifact_path),
    )
    db.add(mv)
    db.commit()
    pointer = publish_model(artifact_path, digest)

    return {
        "version_tag": version_tag,
        "algorithm": "TF-IDF + LogisticRegression",
        "dataset_scope": dataset_scope,
        "artifact_path": str(pointer),
        "versioned_artifact_path": str(artifact_path),
        **metrics,
    }
