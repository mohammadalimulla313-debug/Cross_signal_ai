"""Classifier service bridging Report ORM records with the ML model."""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from ..ml.predict import predict_suspicious_message
from ..models import Report


def classify_report(db: Session, report: Report) -> Report:
    """Classify a single report and store result strictly on the report (separate from correlation)."""
    res = predict_suspicious_message(report.preprocessed_text or report.original_content)
    if res["available"]:
        report.classification_label = res["predicted_label"]
        report.classification_probability = res["suspicious_probability"]
        report.classifier_model_version = res["model_version"]
        report.classification_explanation_json = json.dumps({
            "top_features": res["top_features"],
            "explanation": res["explanation"],
        })
    else:
        report.classification_label = None
        report.classification_probability = None
        report.classifier_model_version = None
        report.classification_explanation_json = json.dumps({
            "top_features": [],
            "explanation": res["explanation"],
        })
    db.flush()
    return report
