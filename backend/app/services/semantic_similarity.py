"""Semantic similarity engine with optional Sentence Transformers & deterministic TF-IDF fallback."""

from __future__ import annotations

import re
from collections import OrderedDict
from pathlib import Path
from threading import RLock
from unicodedata import normalize
from typing import Dict, List, Tuple

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .text_preprocessor import preprocess_for_ml
from ..config import get_settings


def script_features(text: str, excluded: set[str]):
    """Ordered content shingles. Extracted indicators cannot corroborate themselves."""
    normalized = preprocess_for_ml(text).casefold()
    tokens = [w for w in re.findall(r"[^\W\d_]+", normalized)
              if len(w) >= 3 and w not in ENGLISH_STOP_WORDS and w not in excluded]
    phrases = {tuple(tokens[i:i+7]) for i in range(len(tokens)-6)}
    return normalized, len(set(tokens)), {p for p in phrases if len(set(p)) == 7}


class SemanticSimilarityEngine:
    """Computes cosine similarity across report texts with caching and version tracking."""

    def __init__(self) -> None:
        self.model_version = "tfidf-word-char-cosine-v1"
        self._st_model = None
        self._st_checked = False
        self._embedding_cache = OrderedDict()
        self._lock = RLock()

    def _try_load_sentence_transformer(self) -> None:
        if self._st_checked:
            return
        self._st_checked = True
        settings = get_settings()
        path = Path(settings.semantic_model_path)
        if (settings.semantic_provider.lower() != "sentence_transformer"
                or not settings.semantic_model_path or not path.is_dir()):
            return
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore

            self._st_model = SentenceTransformer(str(path.resolve()), local_files_only=True,
                                                 trust_remote_code=False)
            self.model_version = ("sentence-transformers/" + path.resolve().name)[:64]
        except Exception:
            self._st_model = None
            self.model_version = "tfidf-word-char-cosine-v1"

    def compute_similarity_matrix(self, texts: List[str]) -> Tuple[np.ndarray, str]:
        """Compute deterministic NxN cosine similarity matrix in [0, 1]."""
        if not texts:
            return np.zeros((0, 0), dtype=float), self.model_version

        cleaned = [normalize("NFKC", preprocess_for_ml(t)) or "empty" for t in texts]
        with self._lock:
            self._try_load_sentence_transformer()
            if self._st_model is not None:
                try:
                    return self._encode(cleaned), self.model_version
                except Exception:
                    self._embedding_cache.clear()
                    self._st_model = None
                    self.model_version = "tfidf-word-char-cosine-v1"

        # Deterministic TF-IDF cosine fallback (word + char_wb ngrams capture script similarity across channels)
        vec_word = TfidfVectorizer(ngram_range=(1, 2), min_df=1, stop_words="english")
        vec_char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, max_features=6000)
        try:
            m_w = vec_word.fit_transform(cleaned)
        except ValueError as exc:
            if "empty vocabulary" not in str(exc):
                raise
            return np.zeros((len(texts), len(texts))), self.model_version
        m_c = vec_char.fit_transform(cleaned)
        sim_w = cosine_similarity(m_w)
        sim_c = cosine_similarity(m_c)
        sim = np.clip(0.65 * sim_w + 0.35 * sim_c, 0.0, 1.0)
        return sim, self.model_version

    def _encode(self, cleaned):
        cfg = get_settings()
        cache = self._embedding_cache
        vectors = {}
        missing = []
        for text in dict.fromkeys(cleaned):
            if text in cache:
                vectors[text] = cache[text]
                cache.move_to_end(text)
            else:
                missing.append(text)
        if missing:
            encoded = self._st_model.encode(missing, batch_size=max(1, cfg.semantic_batch_size),
                                            normalize_embeddings=True, show_progress_bar=False)
            for text, vector in zip(missing, encoded, strict=True):
                vectors[text] = cache[text] = np.asarray(vector).copy()
                while len(cache) > max(0, cfg.semantic_cache_size):
                    cache.popitem(last=False)
        matrix = np.vstack([vectors[text] for text in cleaned])
        if not np.isfinite(matrix).all():
            raise ValueError("Non-finite local embeddings")
        return np.clip(matrix @ matrix.T, 0.0, 1.0)

    def compute_similarity(self, text_a: str, text_b: str) -> Tuple[float, str, str]:
        """Compute deterministic cosine similarity in [0, 1] between two report texts."""
        mat, ver = self.compute_similarity_matrix([text_a, text_b])
        score = float(mat[0, 1]) if mat.shape == (2, 2) else 0.0
        method = "sentence_transformer" if "sentence-transformers" in ver else "tfidf_cosine_fallback"
        return round(score, 4), ver, method


SEMANTIC_ENGINE = SemanticSimilarityEngine()
