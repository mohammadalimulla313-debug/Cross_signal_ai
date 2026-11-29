"""Text preprocessing utilities for ML classification and similarity."""

from __future__ import annotations

import html
import re


def preprocess_for_ml(text: str) -> str:
    """Normalize text for TF-IDF vectorization and semantic similarity."""
    if not text:
        return ""
    cleaned = html.unescape(text)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()
