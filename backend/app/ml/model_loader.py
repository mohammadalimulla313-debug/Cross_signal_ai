"""Model loader for the saved TF-IDF + LogisticRegression artifact."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import joblib

from ..config import get_settings

_CACHED_BUNDLE: Optional[Dict[str, Any]] = None
_CACHED_MTIME: float = 0.0


def load_classifier_bundle() -> Optional[Dict[str, Any]]:
    global _CACHED_BUNDLE, _CACHED_MTIME
    settings = get_settings()
    artifact = Path(settings.model_dir) / "scam_classifier_latest.joblib"
    if not artifact.exists():
        return None
    mtime = artifact.stat().st_mtime
    if _CACHED_BUNDLE is not None and mtime == _CACHED_MTIME:
        return _CACHED_BUNDLE
    _CACHED_BUNDLE = joblib.load(artifact)
    _CACHED_MTIME = mtime
    return _CACHED_BUNDLE


def clear_classifier_cache() -> None:
    global _CACHED_BUNDLE, _CACHED_MTIME
    _CACHED_BUNDLE = None
    _CACHED_MTIME = 0.0
