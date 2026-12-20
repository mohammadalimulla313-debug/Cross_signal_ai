"""Classifier service bridging Report ORM records with the ML model."""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from ..ml.predict import predict_suspicious_message
from ..models import Report
from .semantic_context import contexts


def suggested_category(text):
    """Rule-based subject suggestion, independent of the binary ML probability."""
    context, = contexts([text], [set()])
    topics = (
        ("Recruitment", {"job", "interview", "salary"}),
        ("Investment", {"invest", "profit"}),
        ("Loan", {"loan"}),
        ("Courier", {"parcel", "customs"}),
        ("Banking", {"bank", "identity", "account"}),
        ("Payment", {"upi", "refund", "qr"}),
    )
    if context.caution or not context.tokens & {"pay", "verify", "share", "fee", "install", "refund", "invest", "scan"}:
        return None
    return next((name for name, terms in topics if context.tokens & terms), None)



def classify_report(db: Session, report: Report) -> Report:
    """Classify a single report and store result strictly on the report (separate from correlation)."""
    res = predict_suspicious_message(report.preprocessed_text or report.original_content)
    if res["available"]:
        report.classification_label = res["predicted_label"]
        report.classification_probability = res["suspicious_probability"]
        report.classifier_model_version = res["model_version"]
        category = None
        if res["predicted_label"] == "suspicious" and report.scam_category in (None, "", "Uncategorized"):
            category = suggested_category(report.original_content)
            if category:
                report.scam_category = category
        report.classification_explanation_json = json.dumps({
            "confidence": res["confidence"],
            "rule_category": category,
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
