"""Explainable prediction using TF-IDF + Logistic Regression."""

from __future__ import annotations

from unicodedata import normalize
from typing import Any, Dict, List

import numpy as np

from ..services.text_preprocessor import preprocess_for_ml
from .model_loader import load_classifier_bundle


def predict_suspicious_message(text: str, top_k: int = 8) -> Dict[str, Any]:
    bundle = load_classifier_bundle()
    if bundle is None:
        return {
            "available": False,
            "predicted_label": None,
            "suspicious_probability": None,
            "model_version": None,
            "top_features": [],
            "explanation": (
                "No trained scam classification model is available yet. "
                "Train the TF-IDF + Logistic Regression model using explicitly labelled datasets first."
            ),
        }

    vectorizer = bundle["vectorizer"]
    clf = bundle["classifier"]
    version_tag = bundle["version_tag"]

    cleaned = normalize("NFKC", preprocess_for_ml(text)).casefold()
    vec = vectorizer.transform([cleaned])
    prob_suspicious = float(clf.predict_proba(vec)[0][1])
    predicted_label = "suspicious" if prob_suspicious >= 0.5 else "non_suspicious"

    confidence = max(prob_suspicious, 1 - prob_suspicious)
    # Extract per-token contribution = tfidf_value * coef
    feature_names = vectorizer.get_feature_names_out()
    coefs = clf.coef_[0]
    row_coo = vec.tocoo()
    contribs: List[Dict[str, Any]] = []
    for col_idx, tfidf_val in zip(row_coo.col, row_coo.data):
        weight = float(tfidf_val * coefs[col_idx])
        contribs.append({
            "feature": str(feature_names[col_idx]),
            "contribution": round(weight, 4),
            "direction": "suspicious" if weight >= 0 else "non_suspicious",
        })
    contribs.sort(key=lambda c: abs(c["contribution"]), reverse=True)
    top_features = contribs[:top_k]

    pos_terms = [f["feature"] for f in top_features if f["contribution"] > 0][:4]
    neg_terms = [f["feature"] for f in top_features if f["contribution"] < 0][:3]
    explanation = (
        f"TF-IDF + Logistic Regression ({version_tag}) predicted '{predicted_label}' "
        f"with model confidence {confidence:.3f} (uncalibrated). "
    )
    if pos_terms:
        explanation += f"Suspicious indicators: {', '.join(pos_terms)}. "
    if neg_terms:
        explanation += f"Benign indicators: {', '.join(neg_terms)}. "
    explanation += "Note: message classification does not imply cross-report linkage."

    return {
        "available": True,
        "predicted_label": predicted_label,
        "suspicious_probability": round(prob_suspicious, 4),
        "model_version": version_tag,
        "confidence": round(confidence, 4),
        "top_features": top_features,
        "explanation": explanation,
    }
