"""Load only validated numeric JSON artifacts. Never unpickle a legacy file."""
import hashlib
import json
from pathlib import Path
import re
from threading import RLock

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from ..config import get_settings

_CACHED_BUNDLE = None
_CACHED_MTIME = 0.0
_LOCK = RLock()
_LATEST = "scam_classifier_latest.joblib"
_INDEX = "scam_classifier_latest.json"


def make_vectorizer():
    return TfidfVectorizer(ngram_range=(1, 2), max_features=8000, min_df=2,
                           sublinear_tf=True, stop_words="english")


def publish_model(path, digest):
    """Use the historical alias for new directories. Leave any legacy binary untouched."""
    with _LOCK:
        alias = path.parent / _LATEST
        alternate = path.parent / _INDEX
        if alternate.exists() or alias.is_symlink() or alias.exists():
            alias = alternate
        temp = path.with_suffix(".tmp")
        with temp.open("x") as stream:
            json.dump(dict(version=path.stem, sha256=digest), stream)
        temp.replace(alias)
        clear_classifier_cache()
        return alias


def _restore(data):
    if data["format"] != 1:
        raise ValueError("Unknown format")
    words = data["vocabulary"]
    n = len(words)
    if not (0 < n <= 8000 and all(isinstance(w, str) for w in words) and len(set(words)) == n):
        raise ValueError("Invalid vocabulary")
    idf, coef, bias = (np.asarray(data[k], dtype=float) for k in ("idf", "coef", "intercept"))
    if (idf.shape != (n,) or coef.shape != (1, n) or bias.shape != (1,)
            or not all(np.isfinite(x).all() for x in (idf, coef, bias)) or (idf < 1).any()):
        raise ValueError("Invalid parameters")
    vec = make_vectorizer()
    vec.set_params(vocabulary={w: i for i, w in enumerate(words)})
    vec.idf_ = idf
    clf = LogisticRegression(max_iter=1000, class_weight="balanced",
                             random_state=data["metrics"]["training"]["seed"])
    clf.classes_, clf.n_features_in_ = np.array([0, 1]), n
    clf.coef_, clf.intercept_ = coef, bias
    return dict(vectorizer=vec, classifier=clf, version_tag=data["version_tag"],
                metrics=data["metrics"], trained_at=data["trained_at"])


def load_classifier_bundle():
    global _CACHED_BUNDLE, _CACHED_MTIME
    with _LOCK:
        root = Path(get_settings().model_dir)
        alias = root / _INDEX
        if not alias.exists():
            alias = root / _LATEST
        try:
            if alias.is_symlink() or alias.stat().st_size > 512:
                return None
            index = json.loads(alias.read_bytes())
            tag = index["version"]
            if not re.fullmatch("tfidf-logreg-[0-9a-f]{32}", tag):
                return None
            path = root / (tag + ".json")
            stat = path.stat()
            if path.is_symlink() or stat.st_size > 32_000_000:
                return None
            key = (path.resolve(), stat.st_mtime_ns, stat.st_size, index["sha256"])
            if _CACHED_BUNDLE is not None and key == _CACHED_MTIME:
                return _CACHED_BUNDLE
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != index["sha256"]:
                return None
            data = json.loads(raw)
            if data["version_tag"] != tag:
                return None
            _CACHED_BUNDLE = _restore(data)
            _CACHED_MTIME = key
            return _CACHED_BUNDLE
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            return None


def clear_classifier_cache():
    global _CACHED_BUNDLE, _CACHED_MTIME
    with _LOCK:
        _CACHED_BUNDLE = None
        _CACHED_MTIME = 0.0
